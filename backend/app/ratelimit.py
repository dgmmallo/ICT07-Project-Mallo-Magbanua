"""Login rate limiting based on the audit trail.

Two rules (limits come from settings / .env):
  * LOGIN_MAX_FAILED failures for the same username from the same IP inside the window -> locked
  * LOGIN_MAX_FAILED_PER_IP failures from one IP (any usernames) inside the window       -> locked
A lock lasts LOGIN_LOCKOUT_MINUTES after the most recent failure. A successful login resets the
username+IP counter. While locked, even the correct password is refused.
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Max
from django.utils import timezone

from .models import AuditLog


def lockout_seconds(username, ip):
    """Seconds left on a lockout for this username/IP, or 0 if not locked."""
    now = timezone.now()
    window = timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
    start = now - window
    failed = AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED, created_at__gte=start)
    until = None

    name = (username or "").strip()
    if name:
        mine = failed.filter(username__iexact=name, ip_address=ip)
        last_ok = AuditLog.objects.filter(
            action=AuditLog.Action.LOGIN_SUCCESS, username__iexact=name, ip_address=ip, created_at__gte=start,
        ).aggregate(m=Max("created_at"))["m"]
        if last_ok:
            mine = mine.filter(created_at__gt=last_ok)
        stats = mine.aggregate(n=Count("id"), last=Max("created_at"))
        if stats["n"] >= settings.LOGIN_MAX_FAILED:
            until = stats["last"] + window

    if ip:
        stats = failed.filter(ip_address=ip).aggregate(n=Count("id"), last=Max("created_at"))
        if stats["n"] >= settings.LOGIN_MAX_FAILED_PER_IP:
            candidate = stats["last"] + window
            until = max(until, candidate) if until else candidate

    if until and until > now:
        return max(1, int((until - now).total_seconds()))
    return 0
