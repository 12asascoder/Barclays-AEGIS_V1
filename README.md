<h1 align="center">AEGIS</h1>

<p align="center"><b>Suspicious activity reports that hold up.</b><br>
AEGIS runs on your computer, checks every transaction and drafts the reports. You make the decision.</p>

<p align="center"><img src="docs/readme/laptop.webp" width="900" alt="A 3D laptop shows the AEGIS approvals page. Transaction files fly in, a report comes out, a reminder appears and the report is approved"></p>

<p align="center">
  <a href="#install-it">Install it</a> &nbsp;&nbsp;
  <a href="FEATURES.md">Features</a> &nbsp;&nbsp;
  <a href="ARCHITECTURE.md">Architecture</a> &nbsp;&nbsp;
  <a href="DEPLOYMENT.md">Deployment</a>
</p>

AEGIS is anti-money-laundering software. It finds suspicious patterns with fixed rules and its own detection model, compares names with the UN, US and UK sanctions lists, and writes a report that cites the transactions behind it. No outside AI service is involved, and case data stays on your machine.

## Install it

You need macOS or Linux, Python 3.11 or newer and Node.js 20.9 or newer.

```bash
./install.sh
```

This puts AEGIS in `~/AEGIS` and starts it. From then on it starts when you sign in, restarts if it stops, watches `~/AEGIS/inbox`, checks every new transaction and drafts the reports. It shows a notification when something needs your decision. Open <http://localhost:3000> to answer.

Add `--no-demo` for an install with no demo data, which asks for your own admin account. Run `./install.sh` again to update; your data is kept and backed up first. `./install.sh --remove` takes the services off and leaves your data.

## From transactions to a report

<p align="center"><img src="docs/readme/pipeline.svg" width="900" alt="Transactions become a report in six steps: import, detect, draft, score, review, approve"></p>

1. **Import.** AEGIS picks up new transaction files from the `inbox/` folder.
2. **Detect.** AEGIS's own model and seven fixed rules read each customer's recent transactions. Anything suspicious opens a case.
3. **Draft.** AEGIS writes the narrative from the case data, cites the transactions it used, and checks every cited figure against the records.
4. **Score.** The Compliance Quality Index measures how well the records back the report: evidence, traceability, completeness and the strength of the findings.
5. **Review.** Six weighted checks on wording and detail grade the draft from A+ to F and list the gaps.
6. **Approve.** AEGIS reminds the admins until one of them approves the report, sends it back or rejects it. Analysts can edit a draft first; each edit is a new version, checked against the records.

Steps 1 to 5 run by themselves. Step 6 is always a person.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/layers-dark.webp">
    <img src="docs/readme/layers-light.webp" width="900" alt="A 3D shield opens into five layers: transactions, detection, narrative, quality and review">
  </picture>
</p>

## You decide

<p align="center"><img src="docs/readme/approvals.webp" width="900" alt="The Approvals page with demo data: three reports waiting for a decision and one possible sanctions match"></p>

Everything that needs a person waits under **Approvals**: reports to decide, possible sanctions matches, and a sample of the customers AEGIS dismissed. Once installed, AEGIS shows reminders as desktop notifications. Add your mail server to `.env` to get them by email too. Emails never name the customer.

An approved report comes with a filing package to download. AEGIS never sends anything to a regulator.

## Add transactions

Drop a CSV into the inbox folder and AEGIS imports it within about 30 seconds. That is `~/AEGIS/inbox` once installed, or `inbox/` here when you use `./start.sh`.

```csv
txn_id,account_id,amount,type,timestamp,direction,counterparty,country,customer_id,customer_name
T-1001,ACC-77,9400,cash_deposit,2026-12-01T10:30:00,in,J Smith,United Kingdom,CUST-77,Harbour Lane Trading Ltd
```

The first five columns are required. A new account also needs `customer_id` and `customer_name`. Two optional columns improve the checks: `country`, and `expected_monthly_volume`, which is what a new customer said to expect. Files that can't be read go to `inbox/failed/` with the reason beside them.

## Sanctions lists

<p align="center"><img src="docs/readme/gates.webp" width="900" alt="Name cards pass through three 3D gates marked UN, US and UK. One turns blue and is lifted out with a question mark"></p>

AEGIS compares customers, and the people they pay or are paid by, with the UN, US (OFAC) and UK lists: about 57,700 names in December 2026. The installer offers to download them. To do it by hand:

```bash
backend/venv/bin/python backend/manage.py update-sanctions
```

After that they update daily from the official sites. Nothing about your customers is sent.

A match is only a question. You say whether it is the same party, and AEGIS remembers the answer. We tested it with 150 altered versions of real listed names for each kind of change:

| Name written with | Found, out of 150 |
|---|---|
| Surname first | 150 |
| One typing error | 146 |
| No spaces | 131 |
| Middle names left out | 119 |

False matches fall unevenly. Of 100 ordinary made-up names in each group, it questioned 47 Arabic and South Asian Muslim names and 26 Russian ones, but 5 English and 4 Indian, because the lists hold many names like those. Never treat a match alone as evidence.

## See across cases

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/network-dark.webp">
    <img src="docs/readme/network-light.webp" width="900" alt="A turning 3D network of customers and transactions, with three repeat customers linked in blue">
  </picture>
</p>

AEGIS finds counterparties that turn up in several customers' suspicious transactions, customers with more than one case, and patterns that are rising.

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

## Accounts and records

- **Three roles.** Analysts work on cases, auditors read everything, and admins approve. Nobody can approve a report they wrote.
- **Two-step sign-in.** Turn it on under **Your account** to need a code from an authenticator app as well as the password. `REQUIRE_TWO_STEP=true` in `.env` makes everyone use it.
- **Limits on guessing.** Repeated wrong passwords or codes are blocked for 15 minutes.
- **Audit trail.** Sign-ins, decisions, edits and automatic steps are recorded.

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

## What it can't tell you

The review looks for the wording and evidence a report needs. It doesn't judge whether the suspicion is right, and a high grade doesn't mean a regulator will accept the report. A person still reads and decides.

AEGIS hasn't had an outside security test. The installer is tested on macOS; the Linux version hasn't been tried yet. Windows isn't supported.

## Built with

Next.js 16, React, three.js and Tailwind on the front. FastAPI, SQLAlchemy and scikit-learn on the back. SQLite by default, Postgres if you want it.

## Work on it

```bash
cd backend && venv/bin/python -m pytest
```

```bash
cd frontend && npx tsc --noEmit
```

The two scenes made for this page, the laptop and the gates, are three.js. Their source and the script that records them are in [docs/readme/render](docs/readme/render/).

The [file guide](FILE_STRUCTURE.md) shows where things live.
