from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from urllib.parse import urlparse
from django.views.decorators.http import require_GET, require_http_methods

from .decorators import role_required
from .forms import LoginForm, StudentRegistrationForm
from .middleware import is_path_allowed
from . import audit, ratelimit
from .models import AuditLog, User


def _dashboard_name_for(user):
    return "advisor_dashboard" if user.role == User.Role.ADVISOR else "student_dashboard"


@require_GET
def home(request):
    """Send each logged-in user to the dashboard for their role."""
    return redirect(_dashboard_name_for(request.user))


class RoleLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "").strip()[:150]
        remaining = ratelimit.lockout_seconds(username, audit.client_ip(request))
        if remaining:
            audit.record(request, AuditLog.Action.LOGIN_LOCKED, username=username, detail="attempt while locked out")
            form = self.get_form_class()(request=request)       # fresh form: don't even check the password
            minutes = -(-remaining // 60)
            message = f"Too many failed login attempts. Please try again in {minutes} minute(s)."
            return self.render_to_response(self.get_context_data(form=form, lockout_message=message), status=429)
        return super().post(request, *args, **kwargs)

    def get_success_url(self):
        # Follow ?next= only if this user's role may open it; otherwise go to their own dashboard.
        url = self.get_redirect_url()          # already checked to be a safe, same-site URL
        if url and is_path_allowed(self.request.user, urlparse(url).path):
            return url
        return reverse("home")


class SafeLogoutView(LogoutView):
    """Django 5 LogoutView is POST-only; this keeps the same behaviour on 4.2 (no GET logout)."""
    http_method_names = ["post", "options"]


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = StudentRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        audit.record(request, AuditLog.Action.REGISTER, actor=user, detail="student self-registration")
        login(request, user)
        messages.success(request, "Account created. Welcome!")
        return redirect("home")
    return render(request, "accounts/register.html", {"form": form})


@role_required(User.Role.STUDENT)
def student_dashboard(request):
    return render(request, "student/dashboard.html")


@role_required(User.Role.ADVISOR)
def advisor_dashboard(request):
    return render(request, "advisor/dashboard.html")


@require_GET
def api_me(request):
    """Tiny JSON endpoint used to demo fetch() + CSRF + sessions."""
    u = request.user
    return JsonResponse({"username": u.username, "full_name": u.get_full_name(), "role": u.role})


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)
