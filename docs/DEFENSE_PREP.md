# Defense Preparation — OJT Manager

## 1. Rubric map (where to point for each point)
| Criterion (pts) | Evidence to show |
|---|---|
| **Backend & Database (30)** | `docs/ERD.md` (3NF, constraints, indexes); `app/models.py`; ORM-only queries; RBAC middleware (`app/middleware.py`); `.env` isolation; passing test suite |
| **Frontend UI/UX (25)** | Bootstrap 5 responsive layout (resize the browser / phone view); validation messages, toasts, progress bar, status badges, empty states, accessible labels |
| **JavaScript async (20)** | 7 `fetch()` features, no page reloads: clock in/out, progress summary, chart data, log create/edit, report upload/replace, trainee filter/search, review actions. Two Chart.js charts fed by JSON endpoints |
| **Security & Git (15)** | `docs/SECURITY_CHECKLIST.md`; live demos (CSRF, XSS, hashes); commit history; `.gitignore` + `.env.example` |
| **Extra credit (up to +10)** | Two features: **CSV reports** (advisor trainee-hours export + student own-hours export) and **rate limiting with audit logging** (Section 6) |
| **Documentation & defense (10)** | `README.md`, `docs/API.md`, `docs/ERD.md`, this file; clear answers in the Q&A |

## 2. Five-minute demo script
1. **(30 s) Intro:** "OJT Manager tracks internship hours, daily logs and weekly reports for students and advisors."
2. **(60 s) Student:** log in `student1` → dashboard (progress bar, chart) → **Clock in** (timer runs) → **Clock out** → Daily Logs: add a log, show a validation error for a duplicate date.
3. **(45 s) Upload validation:** Weekly Reports → upload a text file renamed `.pdf` → rejected; upload a real PDF → accepted.
4. **(60 s) Advisor:** log in `advisor1` → dashboard: stat cards, doughnut chart, filter *At risk*, search a name (no reload) → Reviews: approve one log, **request revision** with a comment, download a report PDF.
5. **(30 s) Round trip:** back as `student1` → yellow banner → *Edit & resubmit* → advisor sees it pending again.
6. **(60 s) Security:** as a student open `/advisor/dashboard/` → 403; run the `curl` CSRF demo; show a `<script>` log rendered as text; show a hashed password in the shell.
7. **(15 s) Close:** run `python manage.py test app` → all tests OK.

Practice it twice with the timer. Keep the server running and both accounts' passwords handy (see README).

## 3. Likely questions and short answers
**Why a 3NF schema?** Each fact is stored once: company details live in `Company`, and hours/progress are *computed* from clock-in/out rows, so they can never disagree with the data.

**Why compute risk status instead of storing it?** A stored value goes stale every day. We compute it from hours rendered vs. hours expected so far (≥90% on track, 60–90% behind, <60% at risk).

**How does RBAC work?** A middleware checks every request before the view runs: anonymous → login, wrong role → 403. Views also use `@role_required` (defence in depth), and every query is scoped to the user's own records.

**Authentication vs. authorization?** Authentication = who you are (login, hashed password, session). Authorization = what you may do (role rules and object-level checks).

**What if a user changes the ID in the URL?** That's an IDOR attempt. Queries filter by the owner (`placement__advisor=request.user`), so someone else's record returns 404.

**How does CSRF protection work?** Django issues a secret token per session; every POST/PUT must send it (form field or `X-CSRFToken` header). A forged cross-site request has no token, so it gets 403.

**How do you stop XSS?** Templates escape output by default, and our JavaScript only writes user text with `textContent`, never `innerHTML`.

**How are passwords stored?** PBKDF2-SHA256 with a per-user salt and hundreds of thousands of iterations. We never store or log the plain password.

**Someone renames `virus.exe` to `virus.pdf` — what happens?** We check the extension, the 5 MB limit and the real `%PDF-` file signature, then store it under a random UUID name outside the public static folder. Limitation: it isn't an antivirus scan.

**Why `select_for_update` / atomic updates?** To prevent race conditions such as a double-clicked Clock-in creating two sessions or two reviews overwriting each other.

**Why SQL injection can't happen here?** We only use the ORM, which sends parameterized queries. There is no string-built SQL.

**Where are secrets kept?** In `.env` (git-ignored). The repo has `.env.example` with placeholders only.

**What would you do next?** CSP headers, email verification and password reset, virus scanning of uploads, and stronger distributed rate limiting (e.g. `django-axes` with Redis).

**How would you deploy it?** `DEBUG=False`, real secret key and allowed hosts, gunicorn behind nginx with HTTPS, a limited-privilege DB user, and backups.

## 4. Screenshot checklist (for the documentation / appendix)
Take each at a normal browser width; crop out the taskbar.
1. Login page
2. Registration page, with a validation error showing
3. Student dashboard: progress bar, clock card, 14-day chart
4. Student clocked in (timer running)
5. Daily Logs: form + list showing Approved / Submitted / Needs-revision badges
6. Weekly Reports: a rejected non-PDF upload (error message)
7. Student dashboard with the yellow "sent back for revision" banner
8. Inline *Edit & resubmit* form on a log
9. Advisor dashboard: stat cards, doughnut chart, table filtered to *At risk*
10. Advisor Reviews page, with the comment box and Approve / Request revision buttons
11. 403 page (student opening an advisor URL)
12. Django admin list of Placements
13. phpMyAdmin showing the tables (and the Designer view for relationships)
14. Terminal: `python manage.py test app` ending in **OK**
15. Browser dev tools → Network tab showing a `fetch` call with the `X-CSRFToken` header
16. GitHub: commit history and the file list (showing `.env.example`, no `.env`)

## 5. Final checklist before submission
- [ ] `git status` clean; `.env` and `venv/` are **not** tracked (`git ls-files | findstr /i "\.env venv"` shows only `.env.example`)
- [ ] `backend/app/migrations/` files are committed (`git ls-files backend/app/migrations`)
- [ ] Repo has `README.md`, `.env.example`, `.gitignore`, `database_seed.json`, `docs/` (ERD, API, security checklist)
- [ ] Commit history shows steady progress (small, meaningful messages)
- [ ] **Fresh-clone test:** clone the repo into a new folder, follow the README from scratch, confirm login works
- [ ] `python manage.py test app` passes
- [ ] Repo link submitted before the Sprint 4 deadline
- [ ] Demo accounts and the demo script rehearsed; MySQL is started before the defense

## 6. Extra credit (two features)
**A. CSV reports** — Advisor dashboard → *Export CSV* (respects the current filter and search) and Student dashboard → *Download my hours (CSV)*.
Talking points: scoped to the user's own data; UTF-8 BOM so Excel shows names correctly; **formula-injection protection**; every export is audited.

**B. Rate limiting + audit log**
1. Log out. Enter a wrong password for `student1` five times.
2. Enter the **correct** password → "Too many failed login attempts. Please try again in 15 minute(s)." (HTTP 429).
3. Log in as admin → `/admin/` → **Audit logs** → show the LOGIN_FAILED ×5 and LOGIN_LOCKED rows with IP and time. Point out it is read-only.
4. To reset for your next rehearsal: in the admin, or run `python manage.py shell` → `from app.models import AuditLog; AuditLog.objects.filter(action__in=["LOGIN_FAILED","LOGIN_LOCKED"]).delete()` (the admin screen can't delete; the shell can).

Questions you may get:
- **Why lock by username *and* IP?** Locking by username alone lets an attacker lock out any victim; adding the IP makes that harder, and a separate per-IP limit still catches one machine trying many usernames.
- **Why refuse the correct password while locked?** Otherwise an attacker can keep guessing and just watch for the one that works.
- **Why ignore `X-Forwarded-For`?** Clients can fake it, which would let attackers dodge the limit. It is trusted only when you set `TRUST_PROXY_HEADERS=True` behind your own proxy.
- **Is the audit log tamper-proof?** It is append-only in the app and read-only in the admin, but someone with direct database access could still change it; production would also ship logs to a separate system.
- **Do you store passwords in the log?** Never. Only the typed username, IP, time and action.
