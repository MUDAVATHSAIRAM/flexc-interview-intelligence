from datetime import timedelta
from unittest import mock
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from apps.notifications import reminders
from apps.notifications.models import EmailDeliveryLog, EmailQueue, Notification
from apps.notifications.services import process_queue, queue_email, recover_stale_jobs

from .helpers import FlexCTestCase


class NotificationTests(FlexCTestCase):
    def test_queue_processing_sends_and_logs(self):
        job = queue_email("test_email", "a@test.example", {"user": "Tester"}, send_now=False)
        self.assertEqual(job.status, "PENDING")
        result = process_queue()
        job.refresh_from_db()
        self.assertEqual(result["sent"], 1)
        self.assertEqual(job.status, "SENT")
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(EmailDeliveryLog.objects.filter(job=job, status="SENT").exists())

    def test_duplicate_notification_prevention(self):
        j1 = queue_email("test_email", "a@test.example", {}, dedupe_key="k1", send_now=False)
        j2 = queue_email("test_email", "a@test.example", {}, dedupe_key="k1", send_now=False)
        self.assertIsNotNone(j1)
        self.assertIsNone(j2)
        self.assertEqual(EmailQueue.objects.filter(dedupe_key="k1").count(), 1)

    def test_retry_then_fail_with_scrubbed_error(self):
        job = queue_email("test_email", "a@test.example", {}, send_now=False)
        job.max_retries = 1
        job.save()
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("password=hunter2 refused")):
            process_queue()
            job.refresh_from_db()
            self.assertEqual(job.status, "PENDING")
            self.assertEqual(job.retry_count, 1)
            EmailQueue.objects.filter(pk=job.pk).update(scheduled_at=timezone.now())
            process_queue()
        job.refresh_from_db()
        self.assertEqual(job.status, "FAILED")
        self.assertNotIn("hunter2", job.last_error)
        self.assertTrue(Notification.objects.filter(category="EMAIL_FAILURE").exists())

    def test_stale_processing_jobs_recovered(self):
        job = queue_email("test_email", "a@test.example", {}, send_now=False)
        EmailQueue.objects.filter(pk=job.pk).update(status="PROCESSING", locked_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(recover_stale_jobs(), 1)
        job.refresh_from_db()
        self.assertEqual(job.status, "PENDING")

    def test_feedback_reminders_idempotent(self):
        app = self.register()
        self.assign(app, [self.int1], due=timezone.now() + timedelta(minutes=1))
        app.assignments.update(feedback_due_at=timezone.now() - timedelta(hours=2))
        self.assertEqual(reminders.feedback_reminders(), 1)
        self.assertEqual(reminders.feedback_reminders(), 0)
        self.assertEqual(EmailQueue.objects.filter(template_key="feedback_reminder").count(), 1)

    def test_interview_reminder(self):
        app = self.register()
        self.assign(app)
        sched = self.schedule(app, days=1)
        from datetime import time as t
        start = (timezone.localtime() + timedelta(hours=2))
        sched.interview_date = start.date()
        sched.start_time = t(start.hour, start.minute)
        sched.end_time = t(23, 59)
        sched.time_zone = timezone.get_current_timezone_name()
        sched.save()
        first = reminders.interview_reminders()
        self.assertGreaterEqual(first, 1)
        self.assertEqual(reminders.interview_reminders(), 0)

    def test_registration_reminder_rotates_link(self):
        from apps.invitations import services
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="rem@cand.example", hours=10, user=self.hr)
        self.assertEqual(reminders.registration_reminders(), 1)
        inv.refresh_from_db()
        self.assertEqual(inv.reminder_count, 1)
        self.assertIsNone(services.get_candidate_invitation(raw))

    def test_management_commands_run(self):
        for cmd in ["process_email_queue", "check_expired_invitations", "generate_reminders", "cleanup_tokens",
                    "run_automation"]:
            call_command(cmd, stdout=StringIO())

    def test_hr_notified_on_feedback_submission(self):
        app = self.register()
        self.assign(app)
        self.submit_all(app)
        self.assertTrue(Notification.objects.filter(recipient=self.hr, category="FEEDBACK").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.hr, category="APPROVAL").exists())
