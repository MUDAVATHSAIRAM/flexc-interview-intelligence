import io
import re
import unittest

from django.core import mail
from django.core.exceptions import ValidationError
from django.urls import reverse
from pypdf import PdfReader

from apps.core.models import ApplicationSettings
from apps.reports import services
from apps.reports.models import GeneratedReport, ReportDelivery

from .helpers import FlexCTestCase

PDF_OK, PDF_INFO = services.weasyprint_available()


def pdf_text(report):
    with report.file.open("rb") as fh:
        reader = PdfReader(io.BytesIO(fh.read()))
    return reader, "\n".join(page.extract_text() or "" for page in reader.pages)


class ReportConfidentialityTests(FlexCTestCase):
    """HTML-level tests that run even without WeasyPrint's native libraries."""

    def test_reports_require_approval(self):
        app = self.register()
        with self.assertRaises(services.ReportError):
            services.current_approved_assessment(app)

    def test_customer_report_excludes_internal_content(self):
        app = self.approved_application()
        assessment = app.assessments.get(is_current=True)
        html = services.render_report_html(app, assessment, "CUSTOMER")
        self.assertIn("APPROVED-STRENGTH", html)
        self.assertIn("CONFIDENTIAL", html)
        self.assertNotIn("INTERNAL-SECRET-REMARK", html)
        self.assertNotIn("Both interviewers recommend hire", html)  # approver's internal justification

    def test_internal_report_contains_internal_content(self):
        app = self.approved_application()
        html = services.render_report_html(app, app.assessments.get(is_current=True), "INTERNAL")
        self.assertIn("INTERNAL-SECRET-REMARK", html)
        self.assertIn("Approval history", html)

    def test_customer_report_uses_approved_snapshot_not_draft(self):
        app = self.approved_application()
        a = app.assessments.get(is_current=True)
        a.final.approved_strengths = "EDITED-AFTER-APPROVAL"
        a.final.save()
        html = services.render_report_html(app, a, "CUSTOMER")
        self.assertIn("APPROVED-STRENGTH", html)
        self.assertNotIn("EDITED-AFTER-APPROVAL", html)

    def test_merge_handles_corrupted_resume(self):
        from apps.core.pdfgen import simple_pdf
        app = self.register()
        resume = app.current_resume
        with resume.file.open("wb") as fh:
            fh.write(b"%PDF-1.4 corrupted")
        pdf, note = services.merge_resume(simple_pdf(["report"]), resume)
        self.assertIn("could not be read", note)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_merge_appends_valid_resume(self):
        from apps.core.pdfgen import simple_pdf
        app = self.register()
        merged, note = services.merge_resume(simple_pdf(["report"]), app.current_resume)
        self.assertEqual(note, "")
        self.assertEqual(len(PdfReader(io.BytesIO(merged)).pages), 2)


@unittest.skipUnless(PDF_OK, f"WeasyPrint not available: {PDF_INFO}")
class PDFGenerationTests(FlexCTestCase):
    def test_generate_internal_and_customer_pdf_with_resume(self):
        app = self.approved_application()
        self.login(self.hr)
        self.client.post(reverse("reports:generate", args=[app.pk]), {"report_type": "INTERNAL"})
        self.client.post(reverse("reports:generate", args=[app.pk]), {"report_type": "CUSTOMER"})
        internal = GeneratedReport.objects.get(application=app, report_type="INTERNAL")
        customer = GeneratedReport.objects.get(application=app, report_type="CUSTOMER")
        _, itext = pdf_text(internal)
        reader, ctext = pdf_text(customer)
        self.assertIn("INTERNAL-SECRET-REMARK", itext)
        self.assertNotIn("INTERNAL-SECRET-REMARK", ctext)
        self.assertIn("Candidate Assessment Report", ctext)
        self.assertTrue(customer.includes_resume)
        self.assertIn("Fictional resume", reader.pages[-1].extract_text())
        app.refresh_from_db()
        self.assertEqual(app.status, "REPORT_GENERATED")
        r = self.client.get(reverse("reports:download", args=[customer.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_report_versioning(self):
        app = self.approved_application()
        r1 = services.generate_report(app, "CUSTOMER", self.hr)
        r2 = services.generate_report(app, "CUSTOMER", self.hr)
        self.assertEqual((r1.version, r2.version), (1, 2))

    def test_reopen_invalidates_reports(self):
        from apps.assessments.services import reopen_assessment
        app = self.approved_application()
        report = services.generate_report(app, "CUSTOMER", self.hr)
        reopen_assessment(app.assessments.get(is_current=True), self.hr, "Re-evaluation requested")
        report.refresh_from_db()
        self.assertEqual(report.status, "INVALIDATED")
        with self.assertRaises(ValidationError):
            services.deliver_report(report, recipient_email="pat@customer.example", subject="s", body="b",
                                    method="ATTACHMENT", user=self.hr)

    def test_delivery_requires_authorization_and_sends(self):
        app = self.approved_application()
        report = services.generate_report(app, "CUSTOMER", self.hr)
        self.login(self.hr_plain)
        self.assertEqual(self.client.get(reverse("reports:deliver", args=[app.pk])).status_code, 403)
        self.login(self.hr)
        data = {"report": report.pk, "recipient": "customer:pat@customer.example", "subject": "Report",
                "body": "Please find attached.", "method": "ATTACHMENT"}
        r = self.client.post(reverse("reports:deliver", args=[app.pk]), data)  # missing confirmation
        self.assertEqual(ReportDelivery.objects.count(), 0)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse("reports:deliver", args=[app.pk]), dict(data, confirm="on"))
        self.assertRedirects(r, reverse("reports:application", args=[app.pk]))
        d = ReportDelivery.objects.get()
        self.assertEqual(d.status, "DELIVERED")
        msg = mail.outbox[-1]
        self.assertEqual(msg.to, ["pat@customer.example"])
        self.assertEqual(len(msg.attachments), 1)
        app.refresh_from_db()
        self.assertEqual(app.status, "REPORT_DELIVERED")

    def test_unauthorised_recipient_rejected(self):
        app = self.approved_application()
        report = services.generate_report(app, "CUSTOMER", self.hr)
        self.login(self.hr)
        self.client.post(reverse("reports:deliver", args=[app.pk]), {
            "report": report.pk, "recipient": "customer:attacker@evil.example", "subject": "x", "body": "x",
            "method": "ATTACHMENT", "confirm": "on"})
        self.assertEqual(ReportDelivery.objects.count(), 0)

    def test_secure_link_delivery(self):
        cfg = ApplicationSettings.load()
        cfg.report_link_max_downloads = 1
        cfg.save()
        app = self.approved_application()
        report = services.generate_report(app, "CUSTOMER", self.hr)
        with self.captureOnCommitCallbacks(execute=True):
            services.deliver_report(report, recipient_email="pat@customer.example", subject="s", body="b",
                                    method="LINK", user=self.hr)
        raw = re.search(r"/reports/download/([A-Za-z0-9_\-]+)/", mail.outbox[-1].body).group(1)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("reports:secure_download", args=[raw])).status_code, 200)
        self.assertEqual(self.client.get(reverse("reports:secure_download", args=[raw])).status_code, 410)

    def test_internal_report_cannot_be_delivered(self):
        app = self.approved_application()
        report = services.generate_report(app, "INTERNAL", self.hr)
        with self.assertRaises(ValidationError):
            services.deliver_report(report, recipient_email="pat@customer.example", subject="s", body="b",
                                    method="ATTACHMENT", user=self.hr)
