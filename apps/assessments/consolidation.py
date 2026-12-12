"""Assessment consolidation service.

Proposed default aggregation rules (require FlexC approval; configurable in Automation Settings):
* Only SUBMITTED feedback is consolidated. Drafts are reported separately as pending.
* N/A ratings are excluded – never treated as zero.
* Competency average = mean of valid ratings; the number of assessors is shown.
* Weighted overall = Σ(weight × average) / Σ(weight) over ASSESSED competencies only
  (weights are normalised across assessed competencies). If the assessed share of total
  weight is below `min_weight_coverage`, the weighted rating is withheld and flagged
  as insufficient coverage. Division by zero is impossible because empty weight returns None.
* Disagreement = (max − min) of valid ratings ≥ `disagreement_threshold`. Disagreements are
  flagged, never resolved automatically.
* The system never decides hire/reject – a human approver records the final recommendation.
"""
from __future__ import annotations

from collections import Counter, OrderedDict
from decimal import Decimal

from apps.core.models import ApplicationSettings


def _avg(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def round_score(stage):
    data = _score(stage.application, [stage])
    data["pending_count"] = max(stage.round.required_interviewers, data["total_assignments"]) - data["submitted_count"]
    return data


def consolidate(application):
    from apps.interviews.progression import eligible, CLOSED, R
    application.refresh_from_db(fields=["interview_status"])
    stages = list(application.stages.select_related("round__template_version").prefetch_related("decisions__reviewer"))
    included = [s for s in stages if s.status in CLOSED or
                (not application.report_eligible and s.opened_at and s.status != R.CANCELLED)]
    data = _score(application, included)
    data["is_complete"] = data["is_complete"] and eligible(application)
    data["rounds"] = []
    data["conducted"] = sum(s.status in CLOSED for s in stages)
    data["approved"] = sum(s.status == R.APPROVED for s in stages)
    for stage in stages:
        item = {"name": str(stage.round), "status": stage.get_status_display()}
        if stage.status in CLOSED:
            score = round_score(stage)
            decisions = list(stage.decisions.all())
            item.update(score=score["weighted_overall"], customer_summary=decisions[0].customer_summary if decisions else "",
                        competencies=[{"name": c["name"], "average": c["average"]} for c in score["competencies"]],
                        history=[{"status": d.get_status_display(), "by": str(d.reviewer),
                                  "when": d.created_at.isoformat(), "reason": d.justification} for d in decisions])
        if stage.status == R.REJECTED:
            data["rejection_stage"] = item["name"]
        data["rounds"].append(item)
    return data


def _score(application, stages):
    cfg = ApplicationSettings.load()
    threshold = float(cfg.disagreement_threshold)
    min_cov = float(cfg.min_weight_coverage)

    assignments = list(application.assignments.filter(is_active=True, round_id__in=[s.round_id for s in stages])
                       .select_related("interviewer", "round", "schedule", "feedback").order_by("round__sequence", "id"))

    competencies: "OrderedDict[tuple[int, int], dict]" = OrderedDict()

    def ensure(tc, rnd):
        key = (rnd.pk, tc.competency_id)
        entry = competencies.get(key)
        if entry is None:
            entry = competencies[key] = {
                "competency_id": tc.competency_id, "name": tc.competency.name if len(stages) == 1 else f"R{rnd.sequence} · {tc.competency.name}", "weight": float(tc.weight),
                "mandatory": tc.is_mandatory, "order": tc.display_order, "ratings": []}
        return entry

    for stage in stages:
        for tc in stage.round.template_version.competencies.select_related("competency"):
            ensure(tc, stage.round)

    interviewers, submitted_count, draft_count = [], 0, 0
    rec_counter: Counter = Counter()
    overall_fields = ["overall_technical", "hands_on", "communication", "role_suitability"]
    overall_values = {f: [] for f in overall_fields}
    for a in assignments:
        fb = a.feedback_obj
        status = a.feedback_status
        row = {"assignment_id": a.pk, "interviewer": str(a.interviewer), "interviewer_id": a.interviewer_id,
               "round": a.round.name, "status": status, "feedback_id": fb.pk if fb else None,
               "submitted_at": fb.submitted_at.isoformat() if fb and fb.submitted_at else None,
               "interview_date": a.schedule.interview_date.isoformat() if a.schedule_id else None}
        if fb is not None and fb.status == "SUBMITTED":
            submitted_count += 1
            rec_counter[fb.recommendation] += 1
            row.update({
                "recommendation": fb.recommendation, "recommendation_label": fb.get_recommendation_display(),
                "overall": {f: getattr(fb, f) for f in overall_fields},
                "key_strengths": fb.key_strengths, "technical_gaps": fb.technical_gaps,
                "practical_observations": fb.practical_observations,
                "communication_assessment": fb.communication_assessment,
                "supporting_evidence": fb.supporting_evidence, "questions_asked": fb.questions_asked,
                "decision_reason": fb.decision_reason, "customer_recommendation": fb.customer_recommendation,
                "recommendation_justification": fb.recommendation_justification,
                "internal_comments": fb.internal_comments, "version": fb.version,
                "revisions": [{"version": rev.version, "reason": rev.reason,
                               "by": str(rev.created_by), "when": rev.created_at.isoformat(),
                               "schedule": rev.snapshot.get("schedule_id")} for rev in fb.revisions.select_related("created_by")],
            })
            for f in overall_fields:
                overall_values[f].append(getattr(fb, f))
            for r in fb.ratings.select_related("template_competency__competency"):
                entry = ensure(r.template_competency, a.round)
                entry["ratings"].append({"assignment_id": a.pk, "interviewer": str(a.interviewer), "round": a.round.name,
                                         "rating": r.rating, "remarks": r.remarks})
        elif fb is not None:
            draft_count += 1
        interviewers.append(row)

    total_weight = assessed_weight = weighted_sum = 0.0
    unassessed, disagreements = [], []
    comp_list = []
    for entry in competencies.values():
        valid = [r["rating"] for r in entry["ratings"] if r["rating"] is not None]
        entry["count"] = len(valid)
        entry["na_count"] = len(entry["ratings"]) - len(valid)
        entry["average"] = _avg(valid)
        entry["spread"] = (max(valid) - min(valid)) if len(valid) >= 2 else 0
        entry["disagreement"] = len(valid) >= 2 and entry["spread"] >= threshold
        entry["assessed"] = bool(valid)
        total_weight += entry["weight"]
        if valid:
            assessed_weight += entry["weight"]
            weighted_sum += entry["weight"] * entry["average"]
        else:
            unassessed.append(entry["name"])
        if entry["disagreement"]:
            disagreements.append(entry["name"])
        comp_list.append(entry)

    weighted_raw = round(weighted_sum / assessed_weight, 2) if assessed_weight > 0 else None
    coverage = round(assessed_weight / total_weight, 2) if total_weight > 0 else 0.0
    insufficient = weighted_raw is None or coverage < min_cov
    total = len(assignments)
    return {
        "competencies": comp_list,
        "interviewers": interviewers,
        "total_assignments": total,
        "submitted_count": submitted_count,
        "draft_count": draft_count,
        "pending_count": total - submitted_count,
        "is_complete": total > 0 and submitted_count == total,
        "unassessed": unassessed,
        "disagreements": disagreements,
        "weighted_overall": None if insufficient else weighted_raw,
        "weighted_overall_raw": weighted_raw,
        "coverage": coverage,
        "insufficient_coverage": insufficient,
        "min_weight_coverage": min_cov,
        "disagreement_threshold": threshold,
        "overall_averages": {f: _avg(v) for f, v in overall_values.items()},
        "recommendation_counts": dict(rec_counter),
        "simple_average": _avg([c["average"] for c in comp_list if c["average"] is not None]),
    }


def suggested_final_values(data: dict) -> dict:
    """Pre-fill numeric values for the approver; the human may change every value."""
    def d(value):
        return Decimal(str(round(value, 1))) if value is not None else None
    ov = data.get("overall_averages", {})
    strengths = "\n".join(f"- {i['key_strengths']}" for i in data.get("interviewers", []) if i.get("key_strengths"))
    gaps = "\n".join(f"- {i['technical_gaps']}" for i in data.get("interviewers", []) if i.get("technical_gaps"))
    return {"overall_technical": d(ov.get("overall_technical")), "hands_on": d(ov.get("hands_on")),
            "communication": d(ov.get("communication")), "role_suitability": d(ov.get("role_suitability")),
            "approved_strengths": strengths, "approved_improvements": gaps}
