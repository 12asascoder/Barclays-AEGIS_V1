# File guide

```
install.sh                    Installs AEGIS as background services
setup.sh, start.sh, stop.sh   Set up, run and stop AEGIS without installing
testpdf.pdf                   Test bank statement
docs/readme/                  README animations; render/ holds the 3D scenes and records them
inbox/                        Drop transaction CSVs here (created on first run)
.github/workflows/pages.yml   Publishes the product page

backend/
  manage.py                   migrate, seed, import-pdf, update-sanctions, create-admin, reset-two-step, work
  seed_demo_data.py           Demo users, customers, cases and reports
  import_all_pdf_transactions.py   Bank statement import
  ml/                         Trains and tests the detection model
  alembic/                    Database migrations
  app/main.py                 API entry point
  app/api/                    Routes: auth, cases, sar, approvals, risk, dashboard, audit, admin
  app/core/                   Settings, passwords and tokens, access rules
  app/middleware/             Audit log
  app/services/               Pipeline, risk checks, model, drafting, scoring, review, intelligence
  tests/                      pytest suite

frontend/
  app/page.tsx                Product page
  build-pages.sh              Builds the product page alone for GitHub Pages
  app/login, dashboard, approvals, cases, sar, intelligence, audit, admin
  components/ProductPage.tsx  Product page content and styles (.module.css)
  components/Scene3D.tsx      Puts a 3D scene on the page
  lib/scenes.ts               The three.js scenes
  lib/review.ts               Grading rules for the product page demo
  lib/api.ts                  API client
```

If you change the rules in `backend/app/services/regulatory_simulation_service.py`, change `frontend/lib/review.ts` to match.
