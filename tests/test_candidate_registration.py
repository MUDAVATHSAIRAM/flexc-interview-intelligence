import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.candidates.models import Candidate, CandidateApplication
from apps.core.pdfgen import simple_pdf

from .helpers import FlexCTestCase, pdf_file


class CandidateRegistrationTests(FlexCTestCase):
    def manual_data(self, **extra):
        data = {"full_name": "Manual Person", "email": "manual@cand.example", "phone": "+91 91234 56789",
                "total_experience_years": "7", "relevant_experience_years": "5", "current_company": "Example Ltd",
                "current_designation": "Engineer", "technical_skills": "Python, GCP", "requisition": self.req.pk,
                "resume": pdf_file(), "hr_notes": "Internal note"}
        data.update(extra)
        return data

    def test_manual_registration(self):
        self.login(self.hr)
        r = self.client.post(reverse("candidates:manual"), self.manual_data())
        app = CandidateApplication.objects.get(candidate__email="manual@cand.example")
        self.assertRedirects(r, reverse("candidates:detail", args=[app.pk]))
        self.assertEqual(app.status, "REGISTERED")
        self.assertEqual(app.registration_method, "MANUAL")
        self.assertIsNotNone(app.current_resume)
        self.assertTrue(app.reference.startswith("FLX-"))

    def test_manual_and_invitation_share_models(self):
        from apps.invitations import services
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="share@cand.example", hours=24,
                                                        user=self.hr)
        self.client.post(reverse("invitations:register", args=[raw]), {
            "full_name": "Shared", "phone": "+91 90000 11111", "total_experience_years": "3",
            "relevant_experience_years": "2", "technical_skills": "Python", "privacy_consent": "on", "resume": pdf_file()})
        app = CandidateApplication.objects.get(candidate__email="share@cand.example")
        self.assertEqual(app.stages.get().status, "READY")
        self.assertEqual(app.registration_method, "INVITATION")
        self.assertEqual(app.status, "REGISTERED")
        self.assertEqual(Candidate.objects.filter(email="share@cand.example").count(), 1)

    def test_candidate_cannot_change_invitation_identity(self):
        from apps.invitations import services
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="fixed@cand.example", hours=24,
                                                        user=self.hr)
        self.client.post(reverse("invitations:register", args=[raw]), {
            "full_name": "Fixed", "email": "hacker@evil.example", "requisition": 999, "phone": "+91 90000 22222",
            "total_experience_years": "3", "relevant_experience_years": "2", "technical_skills": "Python",
            "privacy_consent": "on", "resume": pdf_file()})
        self.assertFalse(Candidate.objects.filter(email="hacker@evil.example").exists())
        app = CandidateApplication.objects.get(candidate__email="fixed@cand.example")
        self.assertEqual(app.requisition_id, self.req.pk)

    def test_duplicate_detection_requires_confirmation(self):
        self.register(email="manual@cand.example", name="Manual Person")
        from apps.requisitions.models import JobRequisition
        req2 = JobRequisition.objects.create(customer=self.customer, job_role=self.req.job_role, title="Second",
                                             evaluation_template=self.template)
        req2.rounds.create(name="Screening", template_version=self.template.published_version)
        self.login(self.hr)
        r = self.client.post(reverse("candidates:manual"), self.manual_data(requisition=req2.pk))
        self.assertContains(r, "Possible duplicates")
        r = self.client.post(reverse("candidates:manual"), self.manual_data(requisition=req2.pk, resume=pdf_file(),
                                                                            confirm_duplicate="on"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Candidate.objects.filter(email="manual@cand.example").count(), 1)
        self.assertEqual(CandidateApplication.objects.filter(candidate__email="manual@cand.example").count(), 2)

    def test_resume_upload_validation(self):
        self.login(self.hr)
        bad_ext = SimpleUploadedFile("resume.docx", b"PK\x03\x04", content_type="application/octet-stream")
        r = self.client.post(reverse("candidates:manual"), self.manual_data(resume=bad_ext))
        self.assertContains(r, "Only PDF resumes")
        fake = SimpleUploadedFile("resume.pdf", b"not really a pdf", content_type="application/pdf")
        r = self.client.post(reverse("candidates:manual"), self.manual_data(resume=fake))
        self.assertContains(r, "not a valid PDF")
        corrupt = SimpleUploadedFile("resume.pdf", b"%PDF-1.4\ngarbage", content_type="application/pdf")
        r = self.client.post(reverse("candidates:manual"), self.manual_data(resume=corrupt))
        self.assertContains(r, "corrupted")

    def test_password_protected_pdf_rejected(self):
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(simple_pdf(["x"]))))
        writer.encrypt("secret")
        buf = io.BytesIO()
        writer.write(buf)
        self.login(self.hr)
        r = self.client.post(reverse("candidates:manual"), self.manual_data(
            resume=SimpleUploadedFile("locked.pdf", buf.getvalue(), content_type="application/pdf")))
        self.assertContains(r, "Password-protected")

    def test_resume_size_limit(self):
        from django.test import override_settings
        with override_settings(MAX_RESUME_SIZE_MB=0):
            self.login(self.hr)
            r = self.client.post(reverse("candidates:manual"), self.manual_data())
            self.assertContains(r, "smaller than")

    def test_relevant_experience_cannot_exceed_total(self):
        self.login(self.hr)
        r = self.client.post(reverse("candidates:manual"), self.manual_data(relevant_experience_years="9"))
        self.assertContains(r, "cannot exceed")
