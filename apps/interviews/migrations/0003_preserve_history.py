"""Only map unambiguous first-round work. No inferred decisions or lifecycle changes."""
from django.db import migrations


def backfill(apps, schema_editor):
    Req = apps.get_model("requisitions", "JobRequisition")
    Stage = apps.get_model("interviews", "CandidateRound")
    Version = apps.get_model("evaluations", "EvaluationTemplateVersion")
    for req in Req.objects.iterator():
        rounds = list(req.rounds.filter(is_active=True).order_by("sequence"))
        version = Version.objects.filter(template_id=req.evaluation_template_id, status="PUBLISHED").order_by("-version").first()
        valid = bool(version and version.competencies.exists() and rounds)
        for i, rnd in enumerate(rounds, 1):
            valid = valid and rnd.sequence == i and not rnd.legacy_conflict
            rnd.template_version = version
            rnd.save(update_fields=["template_version"])
        for app in req.applications.iterator():
            if app.status in ("INVITED", "REGISTRATION_PENDING", "INVITATION_EXPIRED", "INVITATION_REVOKED"):
                continue
            tasks = list(app.assignments.filter(is_active=True).select_related("feedback", "schedule"))
            safe = (valid and app.status in ("REGISTERED", "INTERVIEW_ASSIGNED", "INTERVIEW_SCHEDULED",
                                              "EVALUATION_IN_PROGRESS", "INTERVIEW_CANCELLED")
                    and not app.assessments.filter(status="APPROVED").exists()
                    and not app.schedules.exclude(round=rounds[0]).exists()
                    and bool(tasks) == (app.status != "REGISTERED"))
            state = "READY"
            if safe and tasks:
                fbs = [getattr(a, "feedback", None) for a in tasks]
                safe = all(a.round_id == rounds[0].pk and
                           (not a.schedule_id or (a.schedule.round_id == a.round_id and a.schedule.application_id == app.pk))
                           and (not fb or (fb.template_version_id == version.pk and fb.interviewer_id == a.interviewer_id))
                           for a, fb in zip(tasks, fbs))
                if all(f and f.status == "SUBMITTED" for f in fbs):
                    safe = False
                if app.status == "INTERVIEW_CANCELLED":
                    state = "CANCELLED"
                elif any(fbs):
                    state = "FEEDBACK_PENDING" if any(f and f.status == "SUBMITTED" for f in fbs) else "IN_PROGRESS"
                else:
                    state = "SCHEDULED" if any(a.schedule_id for a in tasks) else "ASSIGNED"
            app.interview_status = "ACTIVE" if safe else "REVIEW"
            app.save(update_fields=["interview_status"])
            if safe:
                Stage.objects.bulk_create([
                    Stage(application=app, round=rnd, status=state if i == 0 else "LOCKED",
                          opened_at=(app.registered_at or app.created_at) if i == 0 else None)
                    for i, rnd in enumerate(rounds)])


class Migration(migrations.Migration):
    dependencies = [("interviews", "0002_sequential_rounds"), ("assessments", "0002_initial")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
