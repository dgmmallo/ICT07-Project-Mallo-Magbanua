from django.urls import path

from . import views, views_advisor, views_student

urlpatterns = [
    path("", views.home, name="home"),
    path("accounts/login/", views.RoleLoginView.as_view(), name="login"),
    path("accounts/logout/", views.SafeLogoutView.as_view(), name="logout"),
    path("accounts/register/", views.register, name="register"),
    path("api/me/", views.api_me, name="api_me"),

    # Student pages
    path("student/dashboard/", views.student_dashboard, name="student_dashboard"),
    path("student/logs/", views_student.logs_page, name="student_logs"),
    path("student/reports/", views_student.reports_page, name="student_reports"),
    path("student/export/hours.csv", views_student.export_hours_csv, name="student_export_hours"),

    # Student JSON API
    path("api/student/summary/", views_student.api_summary, name="api_student_summary"),
    path("api/student/clock/", views_student.api_clock, name="api_student_clock"),
    path("api/student/hours-by-day/", views_student.api_hours_by_day, name="api_student_hours"),
    path("api/student/logs/", views_student.api_logs, name="api_student_logs"),
    path("api/student/reports/", views_student.api_reports, name="api_student_reports"),
    path("api/student/logs/<int:pk>/", views_student.api_log_detail, name="api_student_log_detail"),
    path("api/student/reports/<int:pk>/resubmit/", views_student.api_report_resubmit, name="api_student_report_resubmit"),

    # Advisor pages
    path("advisor/dashboard/", views.advisor_dashboard, name="advisor_dashboard"),
    path("advisor/reviews/", views_advisor.reviews_page, name="advisor_reviews"),
    path("advisor/export/hours.csv", views_advisor.export_hours_csv, name="advisor_export_hours"),
    path("advisor/reports/<int:pk>/download/", views_advisor.report_download, name="advisor_report_download"),

    # Advisor JSON API
    path("api/advisor/summary/", views_advisor.api_summary, name="api_advisor_summary"),
    path("api/advisor/trainees/", views_advisor.api_trainees, name="api_advisor_trainees"),
    path("api/advisor/logs/", views_advisor.api_logs, name="api_advisor_logs"),
    path("api/advisor/logs/<int:pk>/review/", views_advisor.api_review_log, name="api_advisor_review_log"),
    path("api/advisor/reports/", views_advisor.api_reports, name="api_advisor_reports"),
    path("api/advisor/reports/<int:pk>/review/", views_advisor.api_review_report, name="api_advisor_review_report"),
]
