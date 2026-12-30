<h1 align="center">AEGIS</h1>

<p align="center"><b>Suspicious activity reports that hold up.</b><br>
AEGIS drafts a report from the case evidence, scores it, and tests it the way a reviewer would, before you file.</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/layers-dark.webp">
    <img src="docs/readme/layers-light.webp" width="900" alt="A 3D shield opens into five layers: transactions, detection, narrative, quality and review">
  </picture>
</p>

<p align="center">
  <a href="#install-it">Install it</a> &nbsp;&nbsp;
  <a href="FEATURES.md">Features</a> &nbsp;&nbsp;
  <a href="ARCHITECTURE.md">Architecture</a> &nbsp;&nbsp;
  <a href="DEPLOYMENT.md">Deployment</a>
</p>

## From case to report

<p align="center"><img src="docs/readme/pipeline.svg" width="900" alt="Transactions become a report in six steps: import, detect, draft, score, review, approve"></p>

1. **Import.** AEGIS picks up new transaction files from the `inbox/` folder.
2. **Detect.** AEGIS's own model and seven fixed rules read each customer's recent transactions. Anything suspicious opens a case.
3. **Draft.** AEGIS writes the narrative from the case data, cites the transactions it used, and checks every figure against the records.
4. **Score.** The Compliance Quality Index measures how well the records back the report: evidence, traceability, completeness and the strength of the findings.
5. **Review.** Six weighted checks on wording and detail grade the draft from A+ to F and list the gaps.
6. **Approve.** AEGIS reminds the admins until one of them approves the report, sends it back or rejects it. Analysts can edit a draft first; each edit is a new version, checked against the records.

Steps 1 to 5 run by themselves. Step 6 is always a person. Analysts can still open a case and draft a report by hand.

## Install it

You need macOS or Linux, Python 3.11 or newer and Node.js 20.9 or newer.

```bash
./install.sh
```

This puts AEGIS in `~/AEGIS` and starts it. From then on it starts when you sign in, restarts if it stops, watches `~/AEGIS/inbox`, checks every new transaction and drafts the reports. It shows a notification when something needs your decision. Open <http://localhost:3000> to answer.

Add `--no-demo` for an install with no demo data, which asks for your own admin account. Run `./install.sh` again to update; your data is kept and backed up first. `./install.sh --remove` takes the services off and leaves your data.

## Try it without installing

```bash
./setup.sh
```

```bash
./start.sh
```

Open <http://localhost:3000>. The API documentation is at <http://localhost:3002/docs>. Press Ctrl+C or run `./stop.sh` to stop.

Setup loads demo cases and the test bank statement (567 transactions, if `PDF_PASSWORD` is in `.env`), and creates these accounts:

| Role | Username | Password | Can do |
|---|---|---|---|
| Analyst | `analyst1` | `analyst123` | Work on their own and unassigned cases, draft reports |
| Auditor | `auditor1` | `auditor123` | Read every case and report, the audit trail and cross-case patterns |
| Admin | `admin` | `admin123` | Everything above, approve colleagues' reports, manage accounts |

These passwords are public. Don't use the demo data on a server other people can reach.

## See across cases

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/network-dark.webp">
    <img src="docs/readme/network-light.webp" width="900" alt="A turning 3D network of customers and transactions, with three repeat customers linked in blue">
  </picture>
</p>

AEGIS finds counterparties that turn up in several customers' suspicious transactions, customers with more than one case, and patterns that are rising.

## Let it run by itself

The installed AEGIS and `./start.sh` both run the automatic pipeline. Drop a CSV into `inbox/` and AEGIS imports it within about 30 seconds:

```csv
txn_id,account_id,amount,type,timestamp,direction,counterparty,country,customer_id,customer_name
T-1001,ACC-77,9400,cash_deposit,2026-12-01T10:30:00,in,J Smith,United Kingdom,CUST-77,Harbour Lane Trading Ltd
```

The first five columns are required. A new account also needs `customer_id` and `customer_name`. Two optional columns improve the checks: `country`, and `expected_monthly_volume`, which is what a new customer said to expect. Files that can't be read go to `inbox/failed/` with the reason beside them.

Reports wait under **Approvals**. AEGIS also asks a person to check some of the customers it dismissed. Reminders appear in the app, and as notifications once installed; add your mail server to `.env` to get them by email too. Approved reports come with a filing package to download. AEGIS never sends anything to a regulator.

## Sanctions lists

AEGIS compares customers, and the people they pay or are paid by, with the UN, US (OFAC) and UK sanctions lists. The installer offers to download them. To do it by hand:

```bash
backend/venv/bin/python backend/manage.py update-sanctions
```

After that it updates them daily from the official sites. Nothing about your customers is sent. Close spellings and swapped name order still match, so many matches will be a different person with a similar name. You decide each one on the Approvals page, and AEGIS remembers the answer.

## Its own model

The detection model is trained from scratch on IBM's synthetic laundering data and runs on your machine. No case data goes to an outside AI service.

It was tested on accounts and days it had never seen:

| Same number of alerts (4,925) | Laundering found, out of 555 |
|---|---|
| Fixed rules | 91 |
| AEGIS's model | 171 |

The model finds nearly twice as much, but about 97 in 100 of those alerts are still false. In daily use it alerts far less often:

| Setting | Alerts | Laundering found | Alerts that were right |
|---|---|---|---|
| Drafts a report (top 1% of accounts) | 597 | 44 (8%) | 7 in 100 |
| Also sends a person a check (top 5%) | 3,659 | 140 (25%) | 4 in 100 |

So it misses most of the laundering in this data. The rules run beside it and also use countries and expected income, which this data doesn't have.

An earlier version also used counterparty names and scored higher on this data. On the real bank statement it flagged ordinary spending on 100 of 176 days, because the training data has no shops in it. Without names it flags 15, and only 3 as alerts, so names are left to the rules. The model needs at least three transactions in five days; about a fifth of the laundering fell below that. These numbers come from synthetic data, so test it on your own before relying on it. [How to train it](backend/ml/README.md).

## What it can't tell you

The review looks for the wording and evidence a report needs. It doesn't judge whether the suspicion is right, and a high grade doesn't mean a regulator will accept the report. A person still reads and decides.

## Built with

Next.js 16, React, three.js and Tailwind on the front. FastAPI, SQLAlchemy and scikit-learn on the back. SQLite by default, Postgres if you want it.

## Work on it

```bash
cd backend && venv/bin/python -m pytest
```

```bash
cd frontend && npx tsc --noEmit
```

The [file guide](FILE_STRUCTURE.md) shows where things live.
