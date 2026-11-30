# API & Route Reference — OJT Manager

All JSON endpoints require a logged-in session. Unsafe methods (POST/PUT) require the CSRF token in the
`X-CSRFToken` header (sent automatically by `apiFetch()` in `static/js/api.js`).

**Common responses:** `401` not logged in (API paths) · `403` wrong role · `400` validation error
(`{"error": "...", "errors": {"field": ["message"]}}`) · `404` not found **or not yours** (existence is not leaked).

## Public / authentication
| Method | URL | Purpose |
|---|---|---|
| GET, POST | `/accounts/login/` | Log in. `?next=` is followed only if the user's role may open it and it is same-site. After 5 failed attempts (same username + IP) or 20 from one IP in 15 minutes it returns **429** and refuses even the correct password until the lock expires. |
| GET, POST | `/accounts/register/` | Student trainee sign-up (role is forced to STUDENT on the server). |
| POST | `/accounts/logout/` | Log out (POST-only, CSRF-protected). |
| GET | `/` | Redirects to the dashboard for the user's role. |
| GET | `/api/me/` | Current user `{username, full_name, role}` (any role). |

## Student (role: STUDENT)
| Method | URL | Purpose | Notes |
|---|---|---|---|
| GET | `/student/dashboard/` | Dashboard page | progress bar, time clock, chart |
| GET | `/student/logs/` | Daily logs page | |
| GET | `/student/reports/` | Weekly reports page | |
| GET | `/student/export/hours.csv` | Download my completed sessions + total as CSV | audited |
| GET | `/api/student/summary/` | Hours rendered/required, progress %, open clock-in, revision counts | |
| POST | `/api/student/clock/` | Toggle clock in / clock out | row-locked to prevent double sessions |
| GET | `/api/student/hours-by-day/` | Last 14 days `{labels[], hours[]}` | feeds Chart.js bar chart |
| GET | `/api/student/logs/` | List my daily logs | |
| POST | `/api/student/logs/` | Create log `{log_date, activities, learnings}` | rejects future/duplicate/pre-start dates → `400` |
| PUT | `/api/student/logs/<id>/` | Edit + resubmit `{activities, learnings}` | only while status = REVISION |
| GET | `/api/student/reports/` | List my weekly reports | |
| POST | `/api/student/reports/` | Upload report (multipart: `week_start`, `pdf_file`) | Monday only, PDF ≤ 5 MB, content checked |
| POST | `/api/student/reports/<id>/resubmit/` | Replace PDF (multipart: `pdf_file`) | only while status = REVISION |

## Advisor (role: ADVISOR) — every query is limited to the advisor's own trainees
| Method | URL | Purpose | Notes |
|---|---|---|---|
| GET | `/advisor/dashboard/` | Dashboard page | |
| GET | `/advisor/reviews/` | Review queues page | |
| GET | `/advisor/export/hours.csv?risk=&q=` | Trainee hours as CSV (same filters as the table) | formula-injection safe, UTF-8 BOM for Excel, audited |
| GET | `/advisor/reports/<id>/download/` | Download a report PDF | attachment; `404` if not yours |
| GET | `/api/advisor/summary/` | Trainee count, pending counts, risk breakdown | feeds doughnut chart |
| GET | `/api/advisor/trainees/?risk=&q=` | Trainee table | `risk` = ALL, ON_TRACK, BEHIND, AT_RISK, COMPLETED, INACTIVE; `q` = name/username/company |
| GET | `/api/advisor/logs/?status=` | Log review queue | `status` = SUBMITTED (default), APPROVED, REVISION, ALL |
| POST | `/api/advisor/logs/<id>/review/` | Review `{decision, comment}` | decision = APPROVED / REVISION; comment required for REVISION; only SUBMITTED items |
| GET | `/api/advisor/reports/?status=` | Report review queue | same filter as logs |
| POST | `/api/advisor/reports/<id>/review/` | Review a report | same rules as logs |

## Admin
| URL | Purpose |
|---|---|
| `/admin/` | Django admin (superuser): create advisors, companies, placements; browse all data. |

## Example payloads
`POST /api/student/clock/` →
```json
{"rendered_hours": 120.0, "required_hours": 300, "progress_percent": 40.0,
 "open_entry": null, "revisions": {"logs": 0, "reports": 0}, "action": "clocked_out"}
```
`POST /api/student/logs/` with a future date → `400`
```json
{"error": "Please fix the highlighted fields.", "errors": {"log_date": ["Log date cannot be in the future."]}}
```
`GET /api/advisor/trainees/?risk=AT_RISK` →
```json
{"trainees": [{"name": "Carlo Reyes", "username": "student3", "company": "Mindanao Tech Solutions Inc.",
  "rendered_hours": 8.0, "required_hours": 300, "progress_percent": 2.7,
  "risk": "AT_RISK", "risk_display": "At risk", "pending_logs": 1, "pending_reports": 0}]}
```
