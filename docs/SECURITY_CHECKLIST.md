# Security Checklist — OJT Manager

Use this for the defense audit. Each row says **where it is in the code**, **how to demonstrate it live**, and **which test proves it**.

| # | Control / threat | Where it lives | Live demo | Automated test |
|---|---|---|---|---|
| 1 | **CSRF** | `CsrfViewMiddleware` (settings); `{% csrf_token %}` in forms; `<meta name="csrf-token">` + `X-CSRFToken` header in `static/js/api.js` | In a terminal: `curl -X POST http://127.0.0.1:8000/accounts/login/ -d "username=a&password=b"` → **403 CSRF verification failed** | `AuthTests.test_csrf_enforced_on_login` |
| 2 | **XSS** | Django templates auto-escape. All JS output uses `textContent` through the `el()` helper; no `innerHTML` with user data | Submit a daily log whose activity is `<script>alert(1)</script>` → it appears as plain text, no popup | (manual) |
| 3 | **Password hashing** | `AUTH_USER_MODEL`, `PASSWORD_HASHERS` → PBKDF2-SHA256 with per-user salt and 600k+ iterations; validators enforce length/common/numeric rules | `python manage.py shell` → `from app.models import User; User.objects.get(username="student1").password[:45]` shows `pbkdf2_sha256$...` | `test_register_forces_student_role_and_hashes_password` |
| 4 | **SQL injection** | Django ORM only; no raw SQL anywhere; filters/search are parameterized | Type `' OR 1=1 --` in the trainee search → no results, no error | (by design) |
| 5 | **Authentication required** | `RoleBasedAccessMiddleware` redirects anonymous users to login (401 JSON for `/api/`) | Open `/student/dashboard/` while logged out → login page | `test_anonymous_redirected_to_login`, `test_anonymous_api_gets_401` |
| 6 | **Role-based access control (RBAC)** | `app/middleware.py` + `settings.RBAC_RULES`; second layer `@role_required` in `app/decorators.py` | Logged in as a student, open `/advisor/dashboard/` → **403** page; `/api/advisor/summary/` → 403 JSON | `test_student_cannot_open_advisor_pages`, `test_advisor_blocked_from_student_api` |
| 7 | **IDOR (object-level access)** | Every advisor query filters `placement__advisor=request.user`; every student query uses the student's own placement; foreign IDs return **404** | As `advisor1` request a report ID that belongs to another advisor → 404 | `test_cannot_review_other_advisors_items`, `test_cannot_download_other_advisors_report`, `test_cannot_edit_another_students_log` |
| 8 | **Privilege escalation at sign-up** | `StudentRegistrationForm.save()` forces `role = STUDENT`; advisors are created only in admin | Tamper the register form to send `role=ADVISOR` → still a student | `test_register_forces_student_role_and_hashes_password` |
| 9 | **Secrets management** | `.env` read by `python-dotenv`; `.env` is git-ignored, `.env.example` is committed; app refuses to start without `DJANGO_SECRET_KEY` when `DEBUG=False` | `git ls-files` shows `.env.example` but not `.env` | (manual) |
| 10 | **Session security** | `SESSION_COOKIE_HTTPONLY`, `SameSite=Lax`; `Secure`, HTTPS redirect and HSTS switch on when `DEBUG=False` | Browser dev tools → Application → Cookies shows `HttpOnly` | (config) |
| 11 | **Clickjacking / sniffing / referrer** | `X_FRAME_OPTIONS = "DENY"`, `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY` | Response headers in dev tools | (config) |
| 12 | **File upload safety** | `app/validators.py`: `.pdf` extension, ≤ 5 MB, real `%PDF-` header; server-generated UUID file names; files stored outside static; downloads only through an authorized view as `attachment` | Rename `virus.exe` to `virus.pdf` and upload → rejected ("not a valid PDF") | `PdfValidatorTests`, `test_upload_rejects_fake_pdf_and_non_monday_and_duplicates` |
| 13 | **Open redirect** | `LoginView.get_redirect_url()` only accepts same-site URLs; plus a role check | Visit `/accounts/login/?next=https://evil.example/` and log in → lands on your dashboard | `test_external_next_is_ignored` |
| 14 | **Logout CSRF** | Logout is POST-only with CSRF token | Open `/accounts/logout/` in the address bar → 405 | `test_logout_requires_post` |
| 15 | **Dual-layer input validation** | Browser (HTML5 + JS) **and** server (Django forms/validators, model constraints) | Disable JS or send a raw request → server still returns 400 with field errors | `test_duplicate_log_rejected`, `test_future_and_blank_log_rejected`, `test_bad_json_rejected` |
| 16 | **Race conditions / double submit** | Clock uses `select_for_update` in a transaction; reviews use one atomic `UPDATE ... WHERE status=SUBMITTED`; DB unique constraints | Double-click Approve → second request says "already reviewed" | `test_cannot_review_twice`, `test_clock_toggle` |
| 17 | **Data integrity at DB level** | CHECK constraints (clock-out after clock-in, end date ≥ start date); UNIQUE (log per day, report per week); `PROTECT` on foreign keys | Try inserting a clock-out before clock-in in the admin → rejected | `test_clock_out_must_be_after_clock_in`, `test_one_log_per_day` |
| 18 | **Error pages** | Custom 403/404 templates; `DEBUG` defaults to **False** unless `.env` sets it | Visit a bad URL | `test_pages_render` |
| 19 | **Brute-force protection (rate limiting)** | `app/ratelimit.py` + `RoleLoginView.post`: 5 failures per username+IP, 20 per IP, within 15 min → **HTTP 429**; correct password refused while locked; counter resets after a successful login; limits are configurable in `.env` | Enter a wrong password 5 times, then the correct one → "Too many failed login attempts" | `LoginRateLimitTests` (10 tests) |
| 20 | **Audit trail** | `AuditLog` model; `app/signals.py` + `app/audit.py` record logins, failures, lockouts, logouts, registrations, reviews, PDF downloads, CSV exports with user, IP, time. Passwords are never stored. Read-only in admin | Admin → Audit logs → filter by action; show a LOGIN_FAILED row and a LOGIN_LOCKED row | `AuditTrailTests`, `test_failures_are_logged_without_passwords` |
| 21 | **Spoofed client IP** | `X-Forwarded-For` is ignored unless `TRUST_PROXY_HEADERS=True` (only for use behind your own proxy); IPs are validated | Send a fake header with `curl -H "X-Forwarded-For: 1.2.3.4"` → audit row still shows your real IP | `test_forwarded_header_ignored_by_default` |
| 22 | **CSV / formula injection** | `_csv_safe()` in `views_advisor.py` prefixes cells starting with `= + - @` with a quote; exports are scoped to the advisor's own trainees and audited | Register a student named `=1+1`, export the CSV → cell shows as text, not a formula | `test_formula_injection_is_neutralised` |

## Known limitations (say these first — it shows you understand the risks)
- **Rate limiting is database-based and per username+IP.** It stops password guessing, but it has no CAPTCHA, no alert emails on repeated lockouts, and it needs `TRUST_PROXY_HEADERS` set correctly behind a proxy. A distributed attack from many IPs would need a stronger layer (e.g. a WAF or `django-axes` with Redis).
- **No Content-Security-Policy header.** Bootstrap and Chart.js load from a CDN; a CSP plus Subresource Integrity hashes would tighten this.
- **PDF check is a signature check, not a full parse or antivirus scan.** Good against renamed files; not against a malicious but valid PDF. Production would add virus scanning.
- **No email verification or password reset flow.** Accounts are trusted on sign-up.
- **Local development runs on HTTP.** Secure cookies, HTTPS redirect and HSTS are enabled only when `DJANGO_DEBUG=False` behind HTTPS.

## Production hardening before real deployment
1. `DJANGO_DEBUG=False`, a long random `DJANGO_SECRET_KEY`, real `DJANGO_ALLOWED_HOSTS`.
2. Serve with gunicorn/uvicorn behind nginx + HTTPS; run `collectstatic`.
3. Use a dedicated DB user with limited privileges instead of `root`.
4. Back up the database and the `media/` folder.
