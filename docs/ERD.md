# Database Design — OJT Manager

## Entity-Relationship Diagram
(Renders automatically on GitHub/GitLab. Or paste the block into https://mermaid.live to export an image for your defense.)

```mermaid
erDiagram
    USER ||--o| PLACEMENT : "student has one"
    USER ||--o{ PLACEMENT : "advisor supervises"
    COMPANY ||--o{ PLACEMENT : hosts
    PLACEMENT ||--o{ DAILY_LOG : has
    PLACEMENT ||--o{ TIME_ENTRY : has
    PLACEMENT ||--o{ WEEKLY_REPORT : has
    PLACEMENT ||--o{ EVALUATION : has
    USER ||--o{ DAILY_LOG : "reviews"
    USER ||--o{ WEEKLY_REPORT : "reviews"
    USER ||--o{ EVALUATION : "gives"
    USER ||--o{ AUDIT_LOG : "performs"

    USER { bigint id PK
           string username UK
           string email UK
           string password_hash
           string role "STUDENT|ADVISOR" }
    COMPANY { bigint id PK
              string name UK
              string address
              string contact_person
              string contact_email }
    PLACEMENT { bigint id PK
                bigint student_id FK,UK
                bigint advisor_id FK
                bigint company_id FK
                int required_hours
                date start_date
                date end_date
                string status }
    DAILY_LOG { bigint id PK
                bigint placement_id FK
                date log_date "UK with placement"
                text activities
                string status
                bigint reviewed_by_id FK }
    TIME_ENTRY { bigint id PK
                 bigint placement_id FK
                 datetime clock_in
                 datetime clock_out "NULL while clocked in" }
    WEEKLY_REPORT { bigint id PK
                    bigint placement_id FK
                    date week_start "UK with placement"
                    string pdf_file
                    string status
                    bigint reviewed_by_id FK }
    EVALUATION { bigint id PK
                 bigint placement_id FK
                 bigint evaluator_id FK
                 string kind "MIDTERM|FINAL"
                 decimal score }
    AUDIT_LOG { bigint id PK
                datetime created_at
                bigint actor_id FK "nullable"
                string username "as typed"
                string action
                string ip_address
                string detail }
```

## Why this is 3NF
- **Exception on purpose:** `audit_log` copies the typed `username` and `ip_address` instead of only linking to `user`. A log must survive deleted users and record attempts for names that don't exist, so this is intentional denormalisation.
- Every table has a single-column primary key and only atomic values (1NF).
- No non-key column depends on part of a key (2NF); no non-key column depends on another non-key column (3NF).
- Company details live in `company`, not repeated per student.
- **Hours rendered and progress % are computed** from `time_entry` rows, never stored, so they can't go out of sync.
- A time entry has no separate "date" or "hours" column: both derive from `clock_in` / `clock_out`.

## Integrity rules enforced by the database
| Rule | Mechanism |
|---|---|
| One placement per student | `OneToOne` (unique FK) |
| One log per student per day | unique(`placement`, `log_date`) |
| One report per week | unique(`placement`, `week_start`) |
| One midterm and one final evaluation | unique(`placement`, `kind`) |
| clock-out after clock-in | CHECK constraint |
| End date ≥ start date | CHECK constraint |
| Can't delete a user/company that is in use | `PROTECT` on FKs |

## Indexes
`audit_log(action, created_at)`, `audit_log(action, ip_address, created_at)` (used by rate limiting), `user.role`, `placement.status`, `daily_log.status`, `daily_log(placement, status)`, `time_entry(placement, clock_in)`, plus all FKs and unique constraints (automatic).
