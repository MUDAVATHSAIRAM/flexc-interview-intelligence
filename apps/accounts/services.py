"""Account services shared by several apps."""
from __future__ import annotations

from django.db import transaction

from .models import InterviewerExpertise, User, get_or_create_profile


def parse_skills(raw: str) -> list[str]:
    seen, result = set(), []
    for item in (raw or "").replace(";", ",").split(","):
        item = item.strip()[:80]
        if item and item.lower() not in seen:
            seen.add(item.lower())
            result.append(item)
    return result


@transaction.atomic
def set_expertise(user: User, raw: str) -> None:
    skills = parse_skills(raw)
    user.expertise.exclude(skill__in=skills).delete()
    for skill in skills:
        InterviewerExpertise.objects.get_or_create(user=user, skill=skill)


def expertise_text(user: User) -> str:
    return ", ".join(user.expertise.values_list("skill", flat=True))


def update_profile(user: User, *, first_name=None, last_name=None, designation=None, phone=None,
                   expertise=None) -> None:
    if first_name is not None:
        user.first_name = first_name
    if last_name is not None:
        user.last_name = last_name
    user.save()
    profile = get_or_create_profile(user)
    if designation is not None:
        profile.designation = designation
    if phone is not None:
        profile.phone = phone
    profile.save()
    if expertise is not None:
        set_expertise(user, expertise)
