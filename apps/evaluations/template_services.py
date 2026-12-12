"""Template management: versioning, duplication, publishing and the initial role templates."""
from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_action

from .models import Competency, EvaluationTemplate, EvaluationTemplateVersion, TemplateCompetency


@transaction.atomic
def copy_version(source: EvaluationTemplateVersion, template: EvaluationTemplate) -> EvaluationTemplateVersion:
    next_no = (template.versions.order_by("-version").values_list("version", flat=True).first() or 0) + 1
    new = EvaluationTemplateVersion.objects.create(template=template, version=next_no, rating_scale=source.rating_scale,
                                                   notes=f"Copied from {source}")
    for tc in source.competencies.all():
        TemplateCompetency.objects.create(version=new, competency=tc.competency, description=tc.description,
                                          guidance=tc.guidance, weight=tc.weight, is_mandatory=tc.is_mandatory,
                                          display_order=tc.display_order)
    return new


@transaction.atomic
def new_draft(template: EvaluationTemplate, user=None) -> EvaluationTemplateVersion:
    if template.draft_version:
        return template.draft_version
    base = template.published_version or template.latest_version
    if base is None:
        version = EvaluationTemplateVersion.objects.create(template=template, version=1)
    else:
        version = copy_version(base, template)
    log_action(user, "template.draft_created", obj=version)
    return version


@transaction.atomic
def publish(version: EvaluationTemplateVersion, user=None) -> None:
    if version.status != EvaluationTemplateVersion.Status.DRAFT:
        raise ValidationError("Only draft versions can be published.")
    if not version.competencies.exists():
        raise ValidationError("Add at least one competency before publishing.")
    if version.total_weight <= 0:
        raise ValidationError("Total competency weight must be greater than zero.")
    version.template.versions.filter(status=EvaluationTemplateVersion.Status.PUBLISHED).update(
        status=EvaluationTemplateVersion.Status.ARCHIVED)
    version.status = EvaluationTemplateVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = user
    version.save()
    log_action(user, "template.published", obj=version)


@transaction.atomic
def duplicate(template: EvaluationTemplate, new_name: str, user=None) -> EvaluationTemplate:
    if EvaluationTemplate.objects.filter(name__iexact=new_name).exists():
        raise ValidationError("A template with this name already exists.")
    copy = EvaluationTemplate.objects.create(name=new_name, job_role=template.job_role, description=template.description,
                                             is_official=False, created_by=user, updated_by=user)
    base = template.published_version or template.latest_version
    if base:
        v = copy_version(base, copy)
        v.version = 1
        v.save()
    else:
        EvaluationTemplateVersion.objects.create(template=copy, version=1)
    log_action(user, "template.duplicated", obj=copy, detail={"source": template.name})
    return copy


@transaction.atomic
def save_competency_rows(version: EvaluationTemplateVersion, rows: list[dict], user=None) -> None:
    if not version.is_editable:
        raise ValidationError("Published versions are read-only. Create a new draft version to make changes.")
    version.competencies.all().delete()
    for idx, row in enumerate(rows, start=1):
        comp, _ = Competency.objects.get_or_create(name=row["name"].strip(),
                                                   defaults={"description": row.get("description", "")})
        TemplateCompetency.objects.create(version=version, competency=comp, description=row.get("description", ""),
                                          guidance=row.get("guidance", ""), weight=row.get("weight") or Decimal("1"),
                                          is_mandatory=row.get("is_mandatory", False),
                                          display_order=row.get("display_order") or idx)
    log_action(user, "template.version_saved", obj=version, detail={"competencies": len(rows)})


# --------------------------------------------------------------------------- initial templates
GUIDANCE_TBC = "Evaluation guidance to be confirmed by FlexC."

AGENTIC_AI_ENGINEER = [
    # Competency names exactly as supplied in the FlexC requirements.
    ("Google ADK", "Hands-on use of the Google Agent Development Kit to build agents and tools."),
    ("Vertex AI / Gemini", "Use of Vertex AI services and Gemini models, prompting and model configuration."),
    ("Google Cloud Platform", "Working knowledge of relevant GCP services, IAM and networking."),
    ("Agentic AI concepts", "Planning, tool use, memory, multi-agent orchestration and guardrails."),
    ("RAG & Vector Search", "Retrieval-augmented generation, embeddings, chunking and vector search."),
    ("Google deployment", "Deploying agents/services on Google Cloud (e.g. Cloud Run, Agent Engine)."),
    ("Production readiness", "Observability, reliability, security and cost awareness in production."),
    ("Evaluation & testing", "Testing and evaluating LLM/agent behaviour and quality."),
    ("Integration", "Integrating agents with APIs, enterprise systems and data sources."),
    ("Communication", "Clarity in explaining design decisions and trade-offs."),
]

AI_ARCHITECT_DRAFT = [
    ("Solution architecture & system design", ""),
    ("Google Cloud architecture", ""),
    ("Vertex AI / Gemini platform", ""),
    ("Agentic & multi-agent architecture", ""),
    ("RAG & data architecture", ""),
    ("Security, governance & responsible AI", ""),
    ("Scalability, reliability & cost optimisation", ""),
    ("LLMOps & evaluation strategy", ""),
    ("Enterprise integration", ""),
    ("Stakeholder communication & leadership", ""),
]

AGENTIC_AI_FDE_DRAFT = [
    ("Google ADK", ""),
    ("Vertex AI / Gemini", ""),
    ("Customer discovery & requirements", ""),
    ("Rapid prototyping & delivery", ""),
    ("Agentic AI concepts", ""),
    ("RAG & Vector Search", ""),
    ("Customer system integration", ""),
    ("Google deployment", ""),
    ("Debugging & production support", ""),
    ("Customer-facing communication", ""),
]

INITIAL_TEMPLATES = [
    ("Agentic AI Engineer", "Agentic AI Engineer – Technical Evaluation", AGENTIC_AI_ENGINEER, True,
     "Competency list from the FlexC requirements document. Descriptions, guidance and weights are proposed "
     "defaults requiring FlexC approval."),
    ("AI Architect", "AI Architect – Technical Evaluation (DRAFT)", AI_ARCHITECT_DRAFT, False,
     "DRAFT – configurable placeholder. The original AI Architect competency matrix was not supplied; "
     "replace with the official FlexC matrix and obtain HR approval before use."),
    ("Agentic AI FDE", "Agentic AI FDE – Technical Evaluation (DRAFT)", AGENTIC_AI_FDE_DRAFT, False,
     "DRAFT – configurable placeholder. The original Agentic AI FDE competency matrix was not supplied; "
     "replace with the official FlexC matrix and obtain HR approval before use."),
]


@transaction.atomic
def load_initial_templates() -> int:
    """Idempotently create the three initial job roles and their published templates."""
    from apps.requisitions.models import JobRole

    created = 0
    for role_name, tpl_name, rows, official, description in INITIAL_TEMPLATES:
        role, _ = JobRole.objects.get_or_create(name=role_name)
        tpl, was_created = EvaluationTemplate.objects.get_or_create(
            name=tpl_name, defaults={"job_role": role, "description": description, "is_official": official})
        if not was_created:
            continue
        created += 1
        version = EvaluationTemplateVersion.objects.create(template=tpl, version=1, notes="Initial version")
        for order, (name, desc) in enumerate(rows, start=1):
            comp, _ = Competency.objects.get_or_create(name=name, defaults={"description": desc})
            TemplateCompetency.objects.create(
                version=version, competency=comp, description=desc, guidance=GUIDANCE_TBC,
                weight=Decimal("0.5") if name in ("Communication", "Customer-facing communication",
                                                  "Stakeholder communication & leadership") else Decimal("1"),
                is_mandatory=name in ("Google ADK", "Vertex AI / Gemini", "Agentic AI concepts",
                                      "Solution architecture & system design", "Communication"),
                display_order=order)
        publish(version)
    return created
