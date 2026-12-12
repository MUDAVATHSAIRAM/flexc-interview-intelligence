from apps.assessments.consolidation import consolidate
from apps.core.models import ApplicationSettings

from .helpers import FlexCTestCase


class ConsolidationTests(FlexCTestCase):
    def setUp(self):
        self.app = self.register()
        self.assign(self.app)
        self.conducted(self.app)

    def test_na_excluded_from_average(self):
        from apps.evaluations.services import get_or_create_feedback, save_feedback
        a1, a2 = self.app.assignments.order_by("id")
        fb1, fb2 = get_or_create_feedback(a1), get_or_create_feedback(a2)
        optional = fb1.template_version.competencies.filter(is_mandatory=False).first()
        r1 = self.ratings_for(fb1, 4)
        r1[optional.pk] = (None, True, "")
        r2 = self.ratings_for(fb2, 2)
        save_feedback(fb1, self.full_feedback(), r1, a1.interviewer, submit=True)
        save_feedback(fb2, self.full_feedback(2), r2, a2.interviewer, submit=True)
        data = consolidate(self.app)
        entry = next(c for c in data["competencies"] if c["competency_id"] == optional.competency_id)
        self.assertEqual(entry["average"], 2.0)  # not (0+2)/2
        self.assertEqual(entry["count"], 1)
        self.assertEqual(entry["na_count"], 1)

    def test_averages_and_disagreement(self):
        self.submit_all(self.app, values=(5, 3))
        data = consolidate(self.app)
        self.assertFalse(data["is_complete"])  # decision still outstanding
        self.assertEqual(data["pending_count"], 0)
        for c in data["competencies"]:
            self.assertEqual(c["average"], 4.0)
            self.assertTrue(c["disagreement"])  # spread 2 >= default threshold 2
        cfg = ApplicationSettings.load()
        cfg.disagreement_threshold = 3
        cfg.save()
        data = consolidate(self.app)
        self.assertFalse(any(c["disagreement"] for c in data["competencies"]))

    def test_weighted_rating_normalised_over_assessed(self):
        self.submit_all(self.app, values=(4, 4))
        data = consolidate(self.app)
        self.assertEqual(data["weighted_overall"], 4.0)
        self.assertEqual(data["coverage"], 1.0)

    def test_insufficient_coverage_and_no_division_by_zero(self):
        data = consolidate(self.app)  # nothing submitted yet
        self.assertFalse(data["is_complete"])
        self.assertIsNone(data["weighted_overall"])
        self.assertTrue(data["insufficient_coverage"])
        self.assertEqual(len(data["unassessed"]), len(data["competencies"]))

    def test_preliminary_excludes_drafts(self):
        from apps.evaluations.services import get_or_create_feedback, save_feedback
        a1, a2 = self.app.assignments.order_by("id")
        fb = get_or_create_feedback(a1)
        save_feedback(fb, self.full_feedback(), self.ratings_for(fb, 1), a1.interviewer, submit=False)
        data = consolidate(self.app)
        self.assertEqual(data["draft_count"], 1)
        self.assertEqual(data["submitted_count"], 0)
        self.assertTrue(all(c["average"] is None for c in data["competencies"]))

    def test_ready_for_approval_after_all_submitted(self):
        self.submit_all(self.app)
        self.assertEqual(self.app.stages.get().status, "AWAITING_APPROVAL")
        self.assertFalse(self.app.assessments.exists())
        self.approve_round(self.app)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, "AWAITING_APPROVAL")
        self.assertEqual(self.app.assessments.get(is_current=True).status, "AWAITING_APPROVAL")
