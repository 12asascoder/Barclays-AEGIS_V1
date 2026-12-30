# File guide

```
setup.sh, start.sh, stop.sh   Set up, run and stop AEGIS
testpdf.pdf                   Test bank statement
docs/readme/                  README animations

backend/
  manage.py                   migrate, seed, import-pdf, create-admin
  seed_demo_data.py           Demo users, customers, cases and reports
  import_all_pdf_transactions.py   Bank statement import
  alembic/                    Database migrations
  app/main.py                 API entry point
  app/api/                    Routes: auth, cases, sar, risk, dashboard, audit, admin
  app/core/                   Settings, passwords and tokens, access rules
  app/middleware/             Audit log
  app/services/               Risk checks, drafting, scoring, review, intelligence
  tests/                      pytest suite

frontend/
  app/page.tsx                Product page
  app/login, dashboard, cases, sar, intelligence, audit, admin
  components/ProductPage.tsx  Product page content and styles (.module.css)
  components/Scene3D.tsx      Puts a 3D scene on the page
  lib/scenes.ts               The three.js scenes
  lib/review.ts               Grading rules for the product page demo
  lib/api.ts                  API client
```

If you change the rules in `backend/app/services/regulatory_simulation_service.py`, change `frontend/lib/review.ts` to match.
