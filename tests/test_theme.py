from django.template.loader import render_to_string
from django.urls import reverse

from apps.invitations.services import create_candidate_invitation
from apps.reports.services import render_report_html

from .helpers import FlexCTestCase


class ThemeTests(FlexCTestCase):
    def assert_theme(self, html):
        self.assertEqual(html.count("js/theme.js"), 1)
        self.assertLess(html.index("js/theme.js"), html.index("bootstrap.min.css"))
        self.assertEqual(html.count("data-theme-toggle"), 1)

    def test_header_order_for_every_role(self):
        for user, dashboard in ((self.admin, "hr"), (self.hr, "hr"), (self.lead, "panel"),
                                (self.int1, "interviewer")):
            with self.subTest(role=user.role):
                self.login(user)
                response = self.client.get(reverse("dashboard:" + dashboard))
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                self.assert_theme(html)
                header = html.split("<header", 1)[1].split("</header>", 1)[0]
                self.assertLess(header.index("bi-bell"), header.index("data-theme-toggle"))
                self.assertLess(header.index("data-theme-toggle"), header.index('aria-label="User menu"'))

    def test_public_and_error_pages(self):
        for template in ("errors/403.html", "errors/404.html", "errors/500.html", "errors/csrf.html"):
            with self.subTest(template=template):
                self.assert_theme(render_to_string(template))
        _, token = create_candidate_invitation(requisition=self.req, email="demo@candidate.example",
                                               hours=24, user=self.hr)
        for url in (reverse("accounts:login"), reverse("accounts:password_reset"),
                    reverse("invitations:register", args=[token])):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assert_theme(response.content.decode())

    def test_pdf_templates_keep_print_styles(self):
        app = self.approved_application()
        assessment = app.assessments.get(is_current=True)
        for report in ("INTERNAL", "CUSTOMER"):
            with self.subTest(report=report):
                html = render_report_html(app, assessment, report)
                self.assertIn("@page", html)
                self.assertNotIn("theme.js", html)
                self.assertNotIn("data-bs-theme", html)
                self.assertNotIn("css/main.css", html)
