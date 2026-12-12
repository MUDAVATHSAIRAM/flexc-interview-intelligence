from django.urls import reverse

from apps.evaluations.models import CompetencyRating, FeedbackRevision, InterviewFeedback
from apps.evaluations.services import FeedbackLocked, get_or_create_feedback, reopen_feedback, save_feedback

from .helpers import FlexCTestCase


class EvaluationTests(FlexCTestCase):
    def setUp(self):
        self.app = self.register()
        self.a1, self.a2 = self.assign(self.app)
        self.conducted(self.app)

    def post_form(self, assignment, action, data=None, ratings_value="4"):
        fb = get_or_create_feedback(assignment)
        payload = {"action": action}
        payload.update(data or {})
        for tc in fb.template_version.competencies.all():
            payload[f"rating_{tc.pk}"] = ratings_value
            payload[f"remarks_{tc.pk}"] = "Evidence remark long enough for validation."
        return self.client.post(reverse("evaluations:evaluate", args=[assignment.pk]), payload)

    def test_save_draft_allows_incomplete(self):
        self.login(self.int1)
        r = self.post_form(self.a1, "draft", {"key_strengths": "short"})
        self.assertRedirects(r, reverse("evaluations:evaluate", args=[self.a1.pk]))
        fb = InterviewFeedback.objects.get(assignment=self.a1)
        self.assertEqual(fb.status, "DRAFT")
        self.assertEqual(fb.key_strengths, "short")
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, "EVALUATION_IN_PROGRESS")

    def test_mandatory_evidence_validation(self):
        self.login(self.int1)
        r = self.post_form(self.a1, "submit", {"key_strengths": "short"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Please complete the highlighted fields")
        fb = InterviewFeedback.objects.get(assignment=self.a1)
        self.assertEqual(fb.status, "DRAFT")

    def test_evidence_required_for_extreme_ratings(self):
        fb = get_or_create_feedback(self.a1)
        ratings = {tc.pk: (5, False, "") for tc in fb.template_version.competencies.all()}
        errors = save_feedback(fb, self.full_feedback(), ratings, self.int1, submit=True)
        self.assertTrue(any(k.startswith("remarks_") for k in errors))

    def test_mandatory_competency_cannot_be_na(self):
        fb = get_or_create_feedback(self.a1)
        ratings = {tc.pk: (None, True, "x" * 20) for tc in fb.template_version.competencies.all()}
        errors = save_feedback(fb, self.full_feedback(), ratings, self.int1, submit=True)
        self.assertTrue(any("mandatory" in v for v in errors.values()))

    def test_submit_locks_feedback(self):
        self.login(self.int1)
        data = self.full_feedback()
        r = self.post_form(self.a1, "submit", data)
        fb = InterviewFeedback.objects.get(assignment=self.a1)
        self.assertRedirects(r, reverse("evaluations:submitted", args=[fb.pk]))
        self.assertEqual(fb.status, "SUBMITTED")
        self.assertIsNotNone(fb.submitted_at)
        # Further edits are refused.
        r = self.client.get(reverse("evaluations:evaluate", args=[self.a1.pk]))
        self.assertRedirects(r, reverse("evaluations:feedback_detail", args=[fb.pk]))
        with self.assertRaises(FeedbackLocked):
            save_feedback(fb, {"key_strengths": "changed"}, {}, self.int1)
        fb.refresh_from_db()
        self.assertNotEqual(fb.key_strengths, "changed")

    def test_unauthorized_feedback_access(self):
        fb = get_or_create_feedback(self.a1)
        self.login(self.int2)
        self.assertEqual(self.client.get(reverse("evaluations:evaluate", args=[self.a1.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("evaluations:feedback_detail", args=[fb.pk])).status_code, 403)
        with self.assertRaises(FeedbackLocked):
            save_feedback(fb, {"key_strengths": "intrusion"}, {}, self.int2)

    def test_duplicate_feedback_prevented(self):
        fb1 = get_or_create_feedback(self.a1)
        fb2 = get_or_create_feedback(self.a1)
        self.assertEqual(fb1.pk, fb2.pk)
        self.assertEqual(InterviewFeedback.objects.filter(assignment=self.a1).count(), 1)

    def test_authorized_reopen_preserves_version(self):
        fb = get_or_create_feedback(self.a1)
        save_feedback(fb, self.full_feedback(), self.ratings_for(fb), self.int1, submit=True)
        reopen_feedback(fb, self.hr, "Please add evidence for RAG rating.")
        fb.refresh_from_db()
        self.assertEqual(fb.status, "REOPENED")
        self.assertEqual(fb.version, 2)
        rev = FeedbackRevision.objects.get(feedback=fb)
        self.assertEqual(rev.version, 1)
        self.assertEqual(rev.snapshot["status"], "SUBMITTED")

    def test_interviewer_cannot_reopen(self):
        fb = get_or_create_feedback(self.a1)
        save_feedback(fb, self.full_feedback(), self.ratings_for(fb), self.int1, submit=True)
        self.login(self.int1)
        r = self.client.post(reverse("evaluations:reopen", args=[fb.pk]), {"reason": "I want to change it please"})
        self.assertEqual(r.status_code, 403)

    def test_na_is_stored_as_null(self):
        fb = get_or_create_feedback(self.a1)
        save_feedback(fb, self.full_feedback(), self.ratings_for(fb, na_optional=True), self.int1, submit=True)
        self.assertTrue(CompetencyRating.objects.filter(feedback=fb, rating__isnull=True).exists())
