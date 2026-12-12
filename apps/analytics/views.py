"""Analytics dashboard (46) – real database data rendered with Chart.js."""
from collections import Counter

from django.db.models import Count, Q
from django.shortcuts import render

from apps.candidates.models import CandidateApplication
from apps.core.permissions import hr_required
from apps.evaluations.models import CompetencyRating, InterviewFeedback
from apps.interviews.models import InterviewAssignment
from apps.interviews.services import workload_queryset
from apps.reports.models import ReportDelivery


@hr_required
def analytics(request):
    from apps.interviews.models import CandidateRound
    from django.db.models import Avg, F
    reached = CandidateRound.objects.filter(opened_at__isnull=False)
    funnel = reached.values("round__sequence").annotate(
        reached=Count("pk"), current=Count("pk", filter=Q(finished_at__isnull=True)),
        approved=Count("pk", filter=Q(status="APPROVED")), rejected=Count("pk", filter=Q(status="REJECTED")),
        pending=Count("pk", filter=Q(status="AWAITING_APPROVAL")),
        elapsed=Avg(F("finished_at") - F("opened_at"), filter=Q(status__in=["APPROVED", "REJECTED"]))
    ).order_by("round__sequence")
    for row in funnel:
        row["hours"] = round(row["elapsed"].total_seconds()/3600, 1) if row["elapsed"] else None
        row["resolved"] = row["approved"] + row["rejected"]
    pipeline_order = [s for s, _ in CandidateApplication.Status.choices]
    counts = dict(CandidateApplication.objects.values_list("status").annotate(n=Count("id")))
    pipeline = [{"label": CandidateApplication.Status(s).label, "value": counts.get(s, 0)} for s in pipeline_order
                if counts.get(s, 0)]

    total_assign = InterviewAssignment.objects.filter(is_active=True).count()
    submitted = InterviewAssignment.objects.filter(is_active=True, feedback__status="SUBMITTED").count()
    completion_rate = round(100 * submitted / total_assign) if total_assign else 0

    turnaround_hours = []
    for fb in InterviewFeedback.objects.filter(status="SUBMITTED").select_related("assignment__schedule"):
        start = fb.assignment.schedule.end_at if fb.assignment.schedule_id else fb.assignment.created_at
        if fb.submitted_at and fb.submitted_at > start:
            turnaround_hours.append((fb.submitted_at - start).total_seconds() / 3600)
    avg_turnaround = round(sum(turnaround_hours) / len(turnaround_hours), 1) if turnaround_hours else None

    workload = [{"label": str(u), "active": u.active_count, "completed": u.completed_count}
                for u in workload_queryset().filter(is_active=True).order_by("-active_count")[:12]]

    coverage = (CompetencyRating.objects.filter(feedback__status="SUBMITTED")
                .values("template_competency__competency__name")
                .annotate(assessed=Count("id", filter=Q(rating__isnull=False)), na=Count("id", filter=Q(rating__isnull=True)))
                .order_by("template_competency__competency__name"))
    coverage = [{"label": c["template_competency__competency__name"], "assessed": c["assessed"], "na": c["na"]}
                for c in coverage]

    delivery = Counter(ReportDelivery.objects.values_list("status", flat=True))
    pending_approvals = reached.filter(status="AWAITING_APPROVAL").count()
    charts = {"pipeline": pipeline, "workload": workload, "coverage": coverage,
              "delivery": [{"label": k.title(), "value": v} for k, v in delivery.items()],
              "completion": {"submitted": submitted, "pending": total_assign - submitted}}
    return render(request, "hr/analytics.html", {
        "funnel": funnel, "charts": charts, "completion_rate": completion_rate, "avg_turnaround": avg_turnaround,
        "pending_approvals": pending_approvals, "total_assign": total_assign, "submitted": submitted,
        "breadcrumbs": [("Analytics", None)]})
