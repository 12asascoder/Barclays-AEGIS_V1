# Architecture

```mermaid
flowchart LR
  B[Browser] --> W["Next.js, port 3000"]
  B -->|JWT| A["FastAPI, port 3002"]
  A --> S[Services]
  S --> D[("SQLite or Postgres")]
  I[inbox folder] --> P[Pipeline worker]
  P --> S
  P -->|reminders| M[Email, optional]
```

## Pieces

- **Web app** (`frontend/`): Next.js 16 App Router. Pages call the API from the browser with a token kept in localStorage.
- **API** (`backend/app/api/`): FastAPI routes. `core/deps.py` holds every access rule: `get_current_user`, `require_role`, `visible_cases` and `visible_sars`.
- **Services** (`backend/app/services/`): risk checks, drafting, scoring, review and cross-case analysis.
- **Pipeline** (`services/pipeline.py`): `manage.py work` imports, screens, drafts and reminds every 30 seconds. Run one copy only.
- **Sanctions** (`services/sanctions.py`): reads the three official lists into the database and compares names with them.
- **Installer** (`install.sh`): copies AEGIS to `~/AEGIS` and registers the API, pipeline and website with launchd or systemd.
- **Detection model** (`services/detection_model.py`): gradient-boosted trees in a plain `.npz` file, trained by `backend/ml/train_detection.py`.
- **Database**: SQLite in `backend/aegis.db`, or Postgres through `DATABASE_URL`. Alembic owns the tables.
- **Audit log**: middleware records API requests with the user and the result.

## Generating a report

1. Check that the user may see the case.
2. Load the customer, accounts and transactions, and run the risk checks.
3. Write the narrative from that data.
4. Check every cited transaction and the totals against the records. If anything differs, stop and save nothing.
5. Store the report, its quality score and its detected patterns.

## The automatic pipeline

1. Read each CSV in the inbox. A file is saved whole or not at all.
2. Check each customer who has new transactions, looking back 30 days. The model scores the latest five.
3. One high-severity finding, or two of any kind, opens a case and drafts a report. New activity replaces a draft nobody has edited or decided on.
4. Everything else is dismissed and recorded. Dismissals with a finding, and a random 5% of the rest, go to a person to check.
5. Compare new names with the sanctions lists. Matches wait for a person.
6. Remind the admins at once and then every 24 hours. After three reminders, also email `ESCALATION_EMAIL`. Emails never name the customer.

## API

| Method and path | Who |
|---|---|
| `POST /api/auth/login` | Anyone |
| `POST /api/auth/password` | Anyone signed in, for themselves |
| `GET /api/auth/two-step`, `POST .../setup`, `.../on`, `.../off` | Anyone signed in, for themselves |
| `POST /api/auth/register` | Admin |
| `GET /api/cases/`, `GET /api/cases/{id}` | All roles, within what they may see |
| `POST /api/cases/{id}/take` | Analyst, admin |
| `GET /api/cases/customers`, `POST /api/cases/` | Analyst, admin |
| `POST /api/sar/generate`, `POST /api/sar/{id}/revise` | Analyst, admin |
| `GET /api/sar/`, `GET /api/sar/{id}` | All roles, within what they may see |
| `POST /api/sar/{id}/decision`, `POST /api/sar/{id}/approve` | Admin who didn't write it |
| `GET /api/sar/{id}/package` | Admin, once approved |
| `GET /api/approvals/`, `POST /api/approvals/spot-checks/{id}`, `POST /api/approvals/sanctions`, `POST /api/approvals/clear-error` | Admin |
| `GET /api/risk/analyze/{case_id}` | All roles, within what they may see |
| `POST /api/risk/sar/{id}/simulate`, `GET /api/risk/sar/{id}/readiness` | All roles, within what they may see |
| `GET /api/risk/intelligence/cross-case` | Auditor, admin |
| `GET /api/dashboard/metrics`, `GET /api/risk/dashboard/risk-summary` | All roles |
| `GET /api/audit/` | Auditor, admin |
| `GET /api/admin/users`, `POST /api/admin/users/{id}/activate`, `.../deactivate`, `.../password`, `.../two-step-reset` | Admin |

## Settings

Read from `.env` in the project root.

| Name | Default |
|---|---|
| `JWT_SECRET` | Created by `setup.sh`. Without it, sign-ins end when the API restarts. It also protects two-step keys, so changing it means resetting two-step sign-in |
| `REQUIRE_TWO_STEP` | false. Set to true to make everyone use it |
| `PDF_PASSWORD` | None. Opens the test bank statement |
| `SANCTIONS_UPDATE_HOURS` | 24. 0 stops the downloads |
| `DESKTOP_REMINDERS` | false; `install.sh` turns it on |
| `DATABASE_URL` | `backend/aegis.db` |
| `REPORTING_LIMIT` | 10000 |
| `INBOX_DIR` | `inbox/` in the project root |
| `REMIND_EVERY_HOURS`, `ESCALATE_AFTER_REMINDERS` | 24, 3 |
| `SPOT_CHECK_RATE` | 0.05 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | No email; port 587 |
| `ESCALATION_EMAIL` | None |
| `APP_URL` | `http://localhost:3000`, used for links in emails |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 1440 |
| `BACKEND_CORS_ORIGINS` | `["http://localhost:3000", "http://127.0.0.1:3000"]` |
