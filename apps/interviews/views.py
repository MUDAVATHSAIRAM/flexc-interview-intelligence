"""Assignment (19), scheduling (20), calendar (21), feedback tracking (22) and interviewer portal (33–34)."""
import calendar as pycal
from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.candidates.models import CandidateApplication
from apps.core.files import private_file_response
from apps.core.permissions import can_approve, review_required, hr_required, interviewer_required, require
from apps.core.utils import paginate, querystring_without_page

from . import services, progression as flow
from .forms import DecisionForm, ReviewFilter, AssignForm, CancelForm, ReassignForm, ScheduleForm
from .models import InterviewAssignment, InterviewSchedule


def _app(pk):
    return get_object_or_404(CandidateApplication.objects.select_related(
        "candidate", "requisition__customer", "requisition__job_role", "requisition__evaluation_template"), pk=pk)


@hr_required
def assign(request, pk):
    app = _app(pk)
    stage = flow.current(app)
    if not stage or stage.status not in flow.ASSIGNABLE:
        messages.error(request, "Only a ready or partially assigned round accepts new assignments.")
        return redirect("candidates:detail", pk=pk)
    form = AssignForm(request.POST or None, application=app)
    if request.method == "POST" and form.is_valid():
        try:
            created = services.create_assignments(
                app, round_obj=form.cleaned_data["round"], interviewers=form.cleaned_data["interviewers"],
                due_at=form.cleaned_data["feedback_due_at"], competencies=form.cleaned_data["competencies"],
                user=request.user)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            if not created:
                messages.info(request, "These interviewers are already assigned.")
            else:
                messages.success(request, f"{len(created)} interviewer assignment(s) saved.")
            if flow.panel(stage).count() < stage.round.required_interviewers:
                messages.info(request, f"This round needs at least {stage.round.required_interviewers} interviewers.")
                return redirect("interviews:assign", pk=pk)
            return redirect("interviews:schedule", pk=app.pk)
    workload = {u.pk: u for u in services.workload_queryset().prefetch_related("expertise")}
    return render(request, "hr/assign_interviewers.html", {
        "application": app, "form": form, "workload": workload,
        "recommendations": services.recommend_interviewers(app),
        "assignments": flow.panel(stage),
        "breadcrumbs": [("Candidates", "candidates:list"), (app.candidate.display_name, ("candidates:detail", app.pk)),
                        ("Assign interviewers", None)]})


@hr_required
def schedule(request, pk):
    app = _app(pk)
    stage = flow.current(app)
    if not stage or stage.status not in flow.SCHEDULABLE or not flow.can_book(stage, flow.panel(stage)):
        messages.error(request, "Scheduling requires an unlocked round with its mandatory interviewers assigned.")
        return redirect("candidates:detail", pk=pk)
    initial = {"time_zone": "Asia/Kolkata", "notify_candidate": True, "notify_interviewers": True,
               "interview_date": (timezone.localdate() + timedelta(days=2)).isoformat()}
    if request.GET.get("round"):
        initial["round"] = request.GET["round"]
    form = ScheduleForm(request.POST or None, application=app, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            sched = services.schedule_interview(app, round_obj=form.cleaned_data["round"], data=form.schedule_data(),
                                                user=request.user)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, f"Interview scheduled for {sched.interview_date:%d %b %Y}.")
            return redirect("candidates:detail", pk=app.pk)
    return render(request, "hr/schedule_interview.html", {
        "application": app, "form": form,
        "schedules": app.schedules.select_related("round").prefetch_related("assignments__interviewer"),
        "assignments": flow.panel(stage),
        "breadcrumbs": [("Candidates", "candidates:list"), (app.candidate.display_name, ("candidates:detail", app.pk)),
                        ("Schedule interview", None)]})


@hr_required
def edit_schedule(request, schedule_pk):
    sched = get_object_or_404(InterviewSchedule.objects.select_related("application__candidate", "round"), pk=schedule_pk)
    app = sched.application
    stage = flow.current(app)
    if not stage or stage.round_id != sched.round_id or sched.status != "SCHEDULED" or stage.status not in flow.SCHEDULABLE:
        messages.error(request, "This interview cannot be changed.")
        return redirect("interviews:calendar")
    initial = {f: getattr(sched, f) for f in ["round", "interview_date", "start_time", "end_time", "time_zone", "mode",
                                              "meeting_link", "location", "notify_candidate", "notify_interviewers"]}
    form = ScheduleForm(request.POST or None, application=app, initial=initial)
    cancel_form = CancelForm()
    if request.method == "POST" and form.is_valid():
        try:
            services.reschedule(sched, form.schedule_data(), request.user)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, "Interview schedule saved.")
            return redirect("interviews:calendar")
    return render(request, "hr/edit_schedule.html", {
        "schedule": sched, "application": app, "form": form, "cancel_form": cancel_form,
        "breadcrumbs": [("Interview calendar", "interviews:calendar"), ("Reschedule", None)]})


@hr_required
@require_POST
def cancel_schedule(request, schedule_pk):
    sched = get_object_or_404(InterviewSchedule, pk=schedule_pk)
    form = CancelForm(request.POST)
    if form.is_valid():
        try:
            services.cancel(sched, form.cleaned_data["reason"], request.user)
            messages.success(request, "Interview cancelled.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    else:
        messages.error(request, "Please give a cancellation reason.")
    return redirect("interviews:calendar")


@hr_required
@require_POST
def complete_schedule(request, schedule_pk):
    sched = get_object_or_404(InterviewSchedule, pk=schedule_pk)
    try:
        services.mark_completed(sched, request.user)
        messages.success(request, "Interview marked as completed.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("interviews:edit_schedule", schedule_pk=sched.pk)
    return redirect("interviews:calendar")


@interviewer_required
def calendar_view(request):
    today = timezone.localdate()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
        first = date(year, month, 1)
    except ValueError:
        first = date(today.year, today.month, 1)
    qs = InterviewSchedule.objects.select_related("application__candidate", "round")
    if request.user.role in ("INTERVIEWER", "PANEL_LEAD") and not request.user.is_hr:
        qs = flow.visible_to_interviewer(qs).filter(assignments__interviewer=request.user,
                                                   assignments__is_active=True).distinct()
    status = request.GET.get("status")
    if status:
        qs = qs.filter(status=status)
    cal = pycal.Calendar(firstweekday=0)
    weeks = []
    month_qs = qs.filter(interview_date__year=first.year, interview_date__month=first.month)
    by_day = {}
    for s in month_qs:
        by_day.setdefault(s.interview_date, []).append(s)
    for week in cal.monthdatescalendar(first.year, first.month):
        weeks.append([{"date": d, "in_month": d.month == first.month, "today": d == today,
                       "events": by_day.get(d, [])} for d in week])
    prev_month = (first - timedelta(days=1)).replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    upcoming = qs.filter(interview_date__gte=today, status="SCHEDULED").order_by("interview_date", "start_time")[:10]
    return render(request, "hr/calendar.html", {
        "weeks": weeks, "month": first, "prev": prev_month, "next": next_month, "upcoming": upcoming, "status": status,
        "counts": {s: qs.filter(status=s).count() for s in ["SCHEDULED", "COMPLETED", "CANCELLED"]},
        "breadcrumbs": [("Interview calendar", None)]})


@hr_required
def feedback_tracking(request):
    qs = InterviewAssignment.objects.filter(is_active=True).select_related(
        "application__candidate", "application__requisition", "round", "interviewer", "feedback")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(application__candidate__full_name__icontains=q) | Q(interviewer__email__icontains=q) |
                       Q(interviewer__first_name__icontains=q))
    status = request.GET.get("status")
    now = timezone.now()
    if request.GET.get("round"):
        qs = qs.filter(round__name__icontains=request.GET["round"])
    if request.GET.get("stage"):
        from django.db.models import F
        qs = qs.filter(round__stages__application_id=F("application_id"), round__stages__status=request.GET["stage"])
    if status == "SUBMITTED":
        qs = qs.filter(feedback__status="SUBMITTED")
    elif status == "DRAFT":
        qs = qs.filter(feedback__status__in=["DRAFT", "REOPENED"])
    elif status == "PENDING":
        qs = flow.actionable(qs).exclude(feedback__status="SUBMITTED")
    elif status == "OVERDUE":
        qs = flow.actionable(qs).filter(feedback_due_at__lt=now).exclude(feedback__status="SUBMITTED")
    page = paginate(request, qs.order_by("feedback_due_at", "id"), 20)
    for a in page:
        stage = a.application.stages.filter(round=a.round).first()
        if stage:
            tasks = list(flow.panel(stage))
            a.stage = stage
            a.required = max(len(tasks), a.round.required_interviewers)
            a.done = sum(t.feedback_status == "SUBMITTED" for t in tasks)
            a.pending = a.required - a.done
            a.overdue = sum(t.feedback_due_at < now and t.feedback_status != "SUBMITTED" for t in tasks)
            a.recommendations = [t.feedback.get_recommendation_display() for t in tasks if t.feedback_status == "SUBMITTED"]
            a.decision = stage.decisions.first()
            a.live = flow.current(a.application) == stage and stage.status in flow.EVALUABLE + (flow.R.ASSIGNED,)
    return render(request, "hr/feedback_tracking.html", {
        "stages": flow.R.choices, "page": page, "q": q, "status": status,
        "qs": querystring_without_page(request), "reassign_form": ReassignForm(),
        "breadcrumbs": [("Feedback tracking", None)]})


@hr_required
@require_POST
def send_reminder(request, assignment_pk):
    a = get_object_or_404(InterviewAssignment, pk=assignment_pk, is_active=True)
    if services.send_feedback_reminder(a, request.user):
        messages.success(request, f"Reminder sent to {a.interviewer}.")
    else:
        messages.info(request, "No reminder sent. Feedback is complete, inactive or recently reminded.")
    return redirect("interviews:feedback_tracking")


@hr_required
@require_POST
def reassign(request, assignment_pk):
    a = get_object_or_404(InterviewAssignment, pk=assignment_pk, is_active=True)
    form = ReassignForm(request.POST)
    if form.is_valid():
        try:
            services.reassign(a, form.cleaned_data["interviewer"], request.user, form.cleaned_data["reason"])
            messages.success(request, "Interview reassigned.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    else:
        messages.error(request, "Select an active interviewer and give a reason for replacement.")
    return redirect("interviews:feedback_tracking")


# ------------------------------------------------------------------ interviewer portal
@interviewer_required
def my_assignments(request):
    qs = flow.visible_to_interviewer(InterviewAssignment.objects.filter(interviewer=request.user, is_active=True)).select_related(
        "application__candidate", "application__requisition__job_role", "round", "schedule", "feedback")
    status = request.GET.get("status")
    now = timezone.now()
    if status == "pending":
        qs = flow.actionable(qs).exclude(feedback__status="SUBMITTED")
    elif status == "submitted":
        qs = qs.filter(feedback__status="SUBMITTED")
    elif status == "overdue":
        qs = flow.actionable(qs).filter(feedback_due_at__lt=now).exclude(feedback__status="SUBMITTED")
    elif status == "draft":
        qs = qs.filter(feedback__status__in=["DRAFT", "REOPENED"])
    return render(request, "interviewer/assigned_list.html", {
        "page": paginate(request, qs.order_by("feedback_due_at")), "status": status,
        "breadcrumbs": [("My assigned candidates", None)]})


def _my_assignment(request, pk):
    a = get_object_or_404(InterviewAssignment.objects.select_related(
        "application__candidate", "application__requisition__job_role", "round", "schedule"), pk=pk)
    require(a.interviewer_id == request.user.pk and a.is_active and
            flow.visible_to_interviewer(InterviewAssignment.objects.filter(pk=a.pk)).exists())
    return a


@interviewer_required
def assigned_detail(request, pk):
    a = _my_assignment(request, pk)
    return render(request, "interviewer/assigned_profile.html", {
        "assignment": a, "application": a.application, "candidate": a.application.candidate,
        "resume": a.application.current_resume, "focus": a.competencies.select_related("competency"),
        "breadcrumbs": [("My assigned candidates", "interviews:my_assignments"), (a.application.candidate.display_name, None)]})


@interviewer_required
def assigned_resume(request, pk):
    a = _my_assignment(request, pk)
    resume = a.application.current_resume
    if resume is None:
        messages.error(request, "No resume on file.")
        return redirect("interviews:assigned_detail", pk=pk)
    from apps.audit.services import log_action
    log_action(request.user, "candidate.resume_viewed", obj=a.application)
    return private_file_response(resume.file, resume.original_filename, inline=True)


@review_required
def approvals(request):
    from django.db.models import Exists, OuterRef
    from apps.assessments.consolidation import round_score
    require(can_approve(request.user))
    role = "HR" if request.user.is_hr else "PANEL_LEAD"
    qs = flow.CandidateRound.objects.select_related("application__candidate", "round",
        "application__requisition__job_role").filter(round__approval_role__in=["EITHER", role],
                                                    opened_at__isnull=False)
    if not request.user.is_hr:
        qs = qs.filter(application__panel_lead=request.user)
    tasks = InterviewAssignment.objects.filter(application_id=OuterRef("application_id"), round_id=OuterRef("round_id"))
    qs = qs.filter(~Exists(tasks.filter(interviewer=request.user)))
    form = ReviewFilter(request.GET)
    if form.is_valid():
        d = form.cleaned_data
        for key, path in (("customer", "application__requisition__customer__name"),
                          ("role", "application__requisition__job_role__name"),
                          ("candidate", "application__candidate__full_name")):
            if d[key]:
                qs = qs.filter(**{path + "__icontains": d[key]})
        if d["requisition"]:
            qs = qs.filter(Q(application__requisition__title__icontains=d["requisition"]) |
                           Q(application__requisition__code__icontains=d["requisition"]))
        name = d["interviewer"]
        if name:
            qs = qs.filter(Exists(tasks.filter(Q(interviewer__first_name__icontains=name) |
                              Q(interviewer__last_name__icontains=name) | Q(interviewer__email__icontains=name))))
        rnd = d["interview_round"]
        if rnd:
            qs = qs.filter(round__sequence=int(rnd)) if rnd.isdecimal() else qs.filter(round__name__icontains=rnd)
        for key, path in (("start", "updated_at__date__gte"), ("end", "updated_at__date__lte")):
            if d[key]:
                qs = qs.filter(**{path: d[key]})
    cards = [(s.label, qs.filter(status=s).count(), s.value) for s in
             (flow.R.AWAITING_APPROVAL, flow.R.APPROVED, flow.R.REJECTED, flow.R.ON_HOLD,
              flow.R.CLARIFICATION, flow.R.REASSESSMENT)]
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    page = paginate(request, qs.order_by("-updated_at", "-id"))
    for stage in page:
        stage.summary = round_score(stage)
    return render(request, "hr/round_approvals.html", {"form": form, "cards": cards, "page": page,
                  "qs": querystring_without_page(request)})


@review_required
def review(request, pk):
    from apps.assessments.consolidation import round_score
    stage = get_object_or_404(flow.CandidateRound.objects.select_related("application", "round"), pk=pk)
    require(stage.opened_at and flow.can_decide(request.user, stage))
    app = stage.application
    form = DecisionForm(request.POST or None, stage=stage)
    if request.method == "POST" and stage.status not in flow.REVIEWABLE:
        messages.error(request, "This round is no longer awaiting a decision.")
        return redirect("candidates:detail", pk=app.pk)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            flow.decide(stage, request.user, **{**data, "target": getattr(data["target"], "pk", None)})
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, "Round decision recorded.")
            return redirect("candidates:detail", pk=app.pk)
    context = flow.timeline(app, request.user)
    for item in context["stages"]:
        if item.status in flow.CLOSED or item.pk == stage.pk:
            item.summary = round_score(item)
    return render(request, "hr/round_review.html", {**context, "application": app, "candidate": app.candidate,
                  "stage": stage, "summary": round_score(stage), "form": form,
                  "reviewable": stage.status in flow.REVIEWABLE and context["active_stage"] == stage})
