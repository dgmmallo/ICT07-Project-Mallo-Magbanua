"""Helpers for writing the audit trail. Never stores passwords."""
import ipaddress
import logging

from django.conf import settings

log = logging.getLogger(__name__)


def client_ip(request):
    """REMOTE_ADDR by default. X-Forwarded-For is only trusted when TRUST_PROXY_HEADERS=True
    (i.e. behind your own reverse proxy), because clients can fake that header."""
    if request is None:
        return None
    value = request.META.get("REMOTE_ADDR", "")
    if getattr(settings, "TRUST_PROXY_HEADERS", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            value = forwarded.split(",")[0].strip()
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def record(request, action, *, actor=None, username="", detail=""):
    from .models import AuditLog

    try:
        user = getattr(request, "user", None)
        if actor is None and user is not None and user.is_authenticated:
            actor = user
        if not username and actor is not None:
            username = actor.username
        AuditLog.objects.create(
            actor=actor, username=(username or "")[:150], action=action,
            ip_address=client_ip(request), detail=(detail or "")[:255],
        )
    except Exception:  # an audit problem must never break the user's request
        log.exception("Could not write audit log entry")
