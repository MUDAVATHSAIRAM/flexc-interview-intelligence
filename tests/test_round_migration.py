"""Run the actual upgrade on populated historical tables in Django's isolated test DB."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class HistoricalDataTests(TransactionTestCase):
    def test_upgrade_preserves_assessments_and_ambiguous_rounds(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        old = [("interviews", "0001_initial"), ("evaluations", "0002_initial"),
               ("candidates", "0002_initial"), ("assessments", "0002_initial"), ("reports", "0001_initial")]
        executor.migrate(old)
        try:
            model = executor.loader.project_state(old).apps.get_model
            role = model("requisitions", "JobRole").objects.create(name="Legacy")
            tpl = model("evaluations", "EvaluationTemplate").objects.create(name="Technical", job_role=role)
            version = model("evaluations", "EvaluationTemplateVersion").objects.create(
                template=tpl, version=1, status="PUBLISHED")
            comp = model("evaluations", "Competency").objects.create(name="Architecture")
            version.competencies.create(competency=comp)
            customer = model("customers", "Customer").objects.create(name="Legacy")
            req = model("requisitions", "JobRequisition").objects.create(customer=customer, title="Old",
                                                                          job_role=role, evaluation_template=tpl)
            rnd = req.rounds.create(sequence=1, name="First")
            req.rounds.create(sequence=2, name="Next")
            person = model("candidates", "Candidate").objects.create(reference="OLD", email="old@test.example")
            other = model("candidates", "Candidate").objects.create(reference="NEW", email="new@test.example")
            app = req.applications.create(candidate=person, reference="1", status="REPORT_GENERATED")
            fresh = req.applications.create(candidate=other, reference="2", status="REGISTERED")
            user = model("accounts", "User").objects.create(email="user@test.example", password="saved")
            task = app.assignments.create(round=rnd, interviewer=user, feedback_due_at=timezone.now())
            fb = model("evaluations", "InterviewFeedback").objects.create(assignment=task, template_version=version,
                    interviewer=user, status="SUBMITTED", key_strengths="Preserved")
            assessment = app.assessments.create(status="APPROVED", approved_snapshot={"existing": True})
            report = app.reports.create(assessment=assessment, report_type="CUSTOMER", file="reports/old.pdf")
            conflict = model("requisitions", "JobRequisition").objects.create(customer=customer, code="duplicate",
                                        title="Conflict", job_role=role, evaluation_template=tpl)
            conflict.rounds.create(sequence=1, name="A")
            conflict.rounds.create(sequence=1, name="B")
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(latest)
        models = executor.loader.project_state(latest).apps.get_model
        historical = models("candidates", "CandidateApplication").objects.get(pk=app.pk)
        self.assertEqual(historical.interview_status, "REVIEW")
        self.assertEqual(historical.status, "REPORT_GENERATED")
        self.assertEqual(historical.assessments.get().approved_snapshot, {"existing": True})
        self.assertEqual(historical.reports.get(pk=report.pk).file.name, "reports/old.pdf")
        self.assertEqual(models("evaluations", "InterviewFeedback").objects.get(pk=fb.pk).key_strengths, "Preserved")
        self.assertEqual(models("accounts", "User").objects.get(pk=user.pk).password, "saved")
        self.assertEqual(models("interviews", "InterviewRound").objects.filter(legacy_conflict=True).count(), 2)
        self.assertEqual(models("interviews", "RoundDecision").objects.count(), 0)
        stages = models("interviews", "CandidateRound").objects.filter(application_id=fresh.pk)
        self.assertEqual(list(stages.values_list("status", flat=True)), ["READY", "LOCKED"])
