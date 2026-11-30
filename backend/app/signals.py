"""Django auth signals -> audit trail (login success/failure, logout)."""
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from . import audit
from .models import AuditLog


@receiver(user_logged_in)
def log_login_success(sender, request, user, **kwargs):
    audit.record(request, AuditLog.Action.LOGIN_SUCCESS, actor=user, username=user.username)


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    audit.record(request, AuditLog.Action.LOGIN_FAILED, username=str(credentials.get("username", "")))


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if user is not None:
        audit.record(request, AuditLog.Action.LOGOUT, actor=user, username=user.username)
