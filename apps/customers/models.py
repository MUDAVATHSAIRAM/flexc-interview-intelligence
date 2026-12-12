from django.db import models

from apps.core.models import AuditedModel, TimeStampedModel


class Customer(AuditedModel):
    name = models.CharField(max_length=160, unique=True)
    industry = models.CharField(max_length=120, blank=True)
    contact_person = models.CharField("Authorized contact person", max_length=120)
    email = models.EmailField("Customer email")
    phone = models.CharField(max_length=30, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class CustomerContact(TimeStampedModel):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=120)
    email = models.EmailField()
    designation = models.CharField(max_length=120, blank=True)
    is_authorized_recipient = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["customer", "email"], name="uniq_customer_contact_email")]

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"
