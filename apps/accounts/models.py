"""Custom user model (email login) and employee profile data."""
from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, role=User.Role.ADMIN,
                     can_approve_assessments=True, can_manage_templates=True)
        return self._create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "System Administrator"
        HR = "HR", "HR / Recruitment Administrator"
        PANEL_LEAD = "PANEL_LEAD", "Panel Lead"
        INTERVIEWER = "INTERVIEWER", "Interviewer"

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.INTERVIEWER, db_index=True)
    can_approve_assessments = models.BooleanField(
        default=False, help_text="Allowed to approve final assessments (HR / panel lead).")
    can_manage_templates = models.BooleanField(default=False, help_text="Allowed to configure evaluation templates.")
    can_authorize_delivery = models.BooleanField(default=False, help_text="Allowed to deliver customer reports.")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text="Can access the Django administration site.")
    date_joined = models.DateTimeField(default=timezone.now)
    last_activity = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        ordering = ["first_name", "last_name", "email"]
        indexes = [models.Index(fields=["role", "is_active"])]

    def __str__(self) -> str:
        return self.get_full_name() or self.email

    def get_full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self) -> str:
        return self.first_name or self.email

    @property
    def initials(self) -> str:
        name = self.get_full_name() or self.email
        parts = name.replace("@", " ").split()
        return "".join(p[0] for p in parts[:2]).upper()

    @property
    def is_hr(self) -> bool:
        return self.role in (self.Role.HR, self.Role.ADMIN) or self.is_superuser

    @property
    def is_interviewer_role(self) -> bool:
        return self.role in (self.Role.INTERVIEWER, self.Role.PANEL_LEAD)

    def save(self, *args, **kwargs):
        self.email = (self.email or "").lower().strip()
        super().save(*args, **kwargs)


class EmployeeProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    designation = models.CharField(max_length=120, blank=True)
    department = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    bio = models.TextField(blank=True)
    max_weekly_interviews = models.PositiveIntegerField(default=8)

    def __str__(self) -> str:
        return f"Profile of {self.user}"


class InterviewerExpertise(TimeStampedModel):
    class Level(models.TextChoices):
        INTERMEDIATE = "INTERMEDIATE", "Intermediate"
        ADVANCED = "ADVANCED", "Advanced"
        EXPERT = "EXPERT", "Expert"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="expertise")
    skill = models.CharField(max_length=80)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.ADVANCED)

    class Meta:
        ordering = ["skill"]
        constraints = [models.UniqueConstraint(fields=["user", "skill"], name="uniq_user_skill")]
        indexes = [models.Index(fields=["skill"])]

    def __str__(self) -> str:
        return f"{self.skill} ({self.get_level_display()})"


def get_or_create_profile(user: User) -> EmployeeProfile:
    profile, _ = EmployeeProfile.objects.get_or_create(user=user)
    return profile
