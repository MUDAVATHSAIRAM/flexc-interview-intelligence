from django.contrib import admin

from .models import Customer, CustomerContact


class ContactInline(admin.TabularInline):
    model = CustomerContact
    extra = 0


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "contact_person", "email", "is_active"]
    search_fields = ["name", "email"]
    inlines = [ContactInline]
