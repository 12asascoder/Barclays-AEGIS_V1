# Architecture

```mermaid
flowchart LR
  B[Browser] --> W["Next.js, port 3000"]
  B -->|JWT| A["FastAPI, port 3002"]
  A --> S[Services]
  S --> D[("SQLite or Postgres")]
  S -.->|only with a key| O[OpenAI]
```

## Pieces

- **Web app** (`frontend/`): Next.js 14 App Router. Pages call the API from the browser with a token kept in localStorage.
- **API** (`backend/app/api/`): FastAPI routes. `core/deps.py` holds every access rule: `get_current_user`, `require_role`, `visible_cases` and `visible_sars`.
- **Services** (`backend/app/services/`): risk checks, drafting, scoring, review and cross-case analysis.
- **Template search** (`template_store.py`): TF-IDF over the built-in writing guides, in the API's own process. No vector database is needed.
- **Database**: SQLite in `backend/aegis.db`, or Postgres through `DATABASE_URL`. Alembic owns the tables.
- **Audit log**: middleware records API requests with the user and the result.

## Generating a report

1. Check that the user may see the case.
2. Load the customer, accounts and transactions, and run the risk checks.
3. Pick the closest writing guides.
4. Write the narrative, with OpenAI if a key is set, otherwise from the data.
5. Store the report, its quality score and its detected patterns.

## API

| Method and path | Who |
|---|---|
| `POST /api/auth/login` | Anyone |
| `POST /api/auth/register` | Admin |
| `GET /api/cases/`, `GET /api/cases/{id}` | All roles, within what they may see |
| `GET /api/cases/customers`, `POST /api/cases/` | Analyst, admin |
| `POST /api/sar/generate` | Analyst, admin |
| `GET /api/sar/`, `GET /api/sar/{id}` | All roles, within what they may see |
| `POST /api/sar/{id}/approve` | Admin who didn't write it |
| `GET /api/risk/analyze/{case_id}` | All roles, within what they may see |
| `POST /api/risk/sar/{id}/simulate`, `GET /api/risk/sar/{id}/readiness` | All roles, within what they may see |
| `GET /api/risk/intelligence/cross-case` | Auditor, admin |
| `GET /api/dashboard/metrics`, `GET /api/risk/dashboard/risk-summary` | All roles |
| `GET /api/audit/` | Auditor, admin |
| `GET /api/admin/users`, `POST /api/admin/users/{id}/activate`, `.../deactivate` | Admin |

## Settings

Read from `.env` in the project root.

| Name | Default |
|---|---|
| `JWT_SECRET` | Created by `setup.sh`. Without it, sign-ins end when the API restarts |
| `DATABASE_URL` | `backend/aegis.db` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | No key; `gpt-4o-mini` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 1440 |
| `BACKEND_CORS_ORIGINS` | `["http://localhost:3000", "http://127.0.0.1:3000"]` |
