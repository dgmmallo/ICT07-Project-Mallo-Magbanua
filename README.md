# OJT Manager — Internship & On-the-Job Training Tracking System
ICT 07 Senior Project · Option C · Django 4.2+ · Bootstrap 5 · Vanilla JS (Fetch API) · Chart.js · MySQL

Students log daily activities, clock in/out, and upload weekly PDF reports. Advisors review and approve (or send back)
submissions, and monitor each trainee's progress and risk status.

## Features
**Student trainee:** time clock with live timer · progress bar (hours rendered vs required) · 14-day hours chart ·
daily logs · weekly PDF reports · edit & resubmit anything sent back for revision.
**Faculty advisor:** dashboard with stats and status chart · trainee table with live filter/search · review queues for
logs and reports (approve / request revision with comment) · secure PDF download.
**Extra credit:** CSV exports (advisor trainee hours, student own hours) · login rate limiting (HTTP 429 lockout) with a
read-only audit log of logins, reviews, downloads and exports.
**Security:** custom RBAC middleware (401/403), CSRF, XSS-safe rendering, PBKDF2 password hashing, ORM-only queries,
validated uploads, brute-force protection, audit trail, `.env` secrets. See [`docs/SECURITY_CHECKLIST.md`](docs/SECURITY_CHECKLIST.md).

## Documentation
| File | Contents |
|---|---|
| [`docs/ERD.md`](docs/ERD.md) | Entity-relationship diagram, 3NF notes, constraints |
| [`docs/API.md`](docs/API.md) | All routes and JSON endpoints |
| [`docs/SECURITY_CHECKLIST.md`](docs/SECURITY_CHECKLIST.md) | Controls, live demos, tests, known limitations |
| [`docs/DEFENSE_PREP.md`](docs/DEFENSE_PREP.md) | Rubric map, demo script, Q&A, screenshot list |

## Setup (Windows + XAMPP MySQL)
Run these in the project root (`ojt-manager/`) unless noted.
```bash
python -m venv venv
venv\Scripts\activate                 # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                # macOS/Linux: cp .env.example .env
```
1. Generate a secret key and paste it into `.env` as `DJANGO_SECRET_KEY`:
   `python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"`
2. Start **MySQL** in the XAMPP Control Panel, open http://localhost/phpmyadmin and create an empty database named
   `ojt_manager_db` (collation `utf8mb4_unicode_ci`). Set `DB_PASSWORD` in `.env` if your MySQL root has one.
   (No MySQL? Set `DB_ENGINE=sqlite` in `.env` for quick testing.)
3. Create the tables and demo data:
```bash
cd backend
python manage.py migrate
python manage.py loaddata ../database_seed.json
python manage.py runserver
```
Open http://127.0.0.1:8000/

> If `backend/app/migrations/` has no `0001_...py` file (fresh checkout without migrations), run
> `python manage.py makemigrations app` before `migrate`.

## Demo accounts (from `database_seed.json`)
| Role | Username | Password |
|---|---|---|
| Faculty Advisor | `advisor1` | `Advisor#2026` |
| Student Trainee | `student1`, `student2`, `student3` | `Student#2026` |

Create an admin: `python manage.py createsuperuser` → http://127.0.0.1:8000/admin/
(Advisors, companies and placements are managed there; public sign-up creates students only.)

## Tests
```bash
cd backend
python manage.py test app
```
Covers RBAC, IDOR protection, CSRF, password hashing, upload validation, schema constraints, risk logic, the
student/advisor review round trip, CSV export safety, rate limiting and the audit trail.

## Project structure
```
ojt-manager/
├── backend/
│   ├── manage.py
│   ├── config/            settings.py (reads .env), urls.py, wsgi/asgi
│   └── app/
│       ├── models.py      User, Company, Placement, DailyLog, TimeEntry, WeeklyReport, Evaluation, AuditLog
│       ├── ratelimit.py  audit.py  signals.py    login lockout + audit trail
│       ├── middleware.py  RoleBasedAccessMiddleware (RBAC)
│       ├── decorators.py  @role_required (second layer)
│       ├── views.py  views_student.py  views_advisor.py
│       ├── forms.py  validators.py  risk.py  urls.py  admin.py
│       └── tests*.py
├── static/css, static/js  api.js (fetch + CSRF), student.js, advisor.js
├── templates/             base, accounts/, student/, advisor/, errors/
├── docs/                  ERD, API, security checklist, defense prep
├── .env.example  .gitignore  database_seed.json  requirements.txt
```

## Security summary
| Control | Implementation |
|---|---|
| RBAC | `RoleBasedAccessMiddleware` + `@role_required`; object-level scoping (404 for foreign records) |
| CSRF | Django middleware; `X-CSRFToken` header on every `fetch()` |
| XSS | Template auto-escaping; JS uses `textContent` only |
| Passwords | PBKDF2-SHA256, per-user salt |
| SQL injection | ORM only, no raw SQL |
| Uploads | extension + 5 MB + `%PDF-` signature check, random server-side file names, authorized download view |
| Brute force | 5 failed logins per username+IP (20 per IP) in 15 min → HTTP 429 lockout; configurable in `.env` |
| Audit trail | `AuditLog` records logins, failures, lockouts, reviews, downloads, CSV exports (never passwords); read-only in admin |
| CSV safety | formula-injection prefixing; exports scoped to the user's own data |
| Secrets | `.env` (git-ignored), `.env.example` committed |

## Roadmap / future work
Content-Security-Policy · email verification and password reset · virus scanning of uploads · real-time notifications
(SSE/WebSockets) · distributed rate limiting (Redis).
