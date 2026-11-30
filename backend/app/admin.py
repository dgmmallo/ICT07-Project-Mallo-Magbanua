from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Company, DailyLog, Evaluation, Placement, TimeEntry, User, WeeklyReport


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Role", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Role", {"fields": ("role", "email")}),)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "contact_email")
    search_fields = ("name", "contact_person")


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ("student", "company", "advisor", "status", "required_hours", "start_date", "end_date")
    list_filter = ("status", "company", "advisor")
    search_fields = ("student__username", "student__last_name", "company__name")


@admin.register(DailyLog)
class DailyLogAdmin(admin.ModelAdmin):
    list_display = ("placement", "log_date", "status", "reviewed_by")
    list_filter = ("status",)
    date_hierarchy = "log_date"


@admin.register(TimeEntry)
class TimeEntryAdmin(admin.ModelAdmin):
    list_display = ("placement", "clock_in", "clock_out", "hours")


@admin.register(WeeklyReport)
class WeeklyReportAdmin(admin.ModelAdmin):
    list_display = ("placement", "week_start", "status", "uploaded_at")
    list_filter = ("status",)


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ("placement", "kind", "score", "evaluator")
    list_filter = ("kind",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: nobody can add, edit or delete audit entries through the admin."""

    list_display = ("created_at", "action", "username", "actor", "ip_address", "detail")
    list_filter = ("action", "created_at")
    search_fields = ("username", "ip_address", "detail")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
