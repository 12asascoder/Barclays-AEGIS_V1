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
  <a href="#run-it">Run it</a> &nbsp;&nbsp;
  <a href="FEATURES.md">Features</a> &nbsp;&nbsp;
  <a href="ARCHITECTURE.md">Architecture</a> &nbsp;&nbsp;
  <a href="DEPLOYMENT.md">Deployment</a>
</p>

## From case to report

<p align="center"><img src="docs/readme/pipeline.svg" width="900" alt="A case becomes a report in six steps: case, detect, draft, score, review, approve"></p>

1. **Case.** An analyst opens a case and links the customer.
2. **Detect.** Six checks read the customer's transactions for structuring, layering, unusual speed, mismatched income, risky places and risky counterparties.
3. **Draft.** AEGIS writes the narrative from the case data and cites the transactions it used.
4. **Score.** The Compliance Quality Index measures evidence, completeness, confidence and traceability.
5. **Review.** Six weighted checks, modelled on a regulatory review, grade the draft from A+ to F and list the gaps.
6. **Approve.** An admin who didn't write the report signs it off.

## Run it

You need Python 3.11 or newer and Node.js 18 or newer. There are no containers or database servers to install.

```bash
./setup.sh
```

```bash
./start.sh
```

Open <http://localhost:3000>. The API documentation is at <http://localhost:3002/docs>. Press Ctrl+C or run `./stop.sh` to stop.

Setup loads demo cases and the test bank statement (567 transactions), and creates these accounts:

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

AEGIS groups reports that read alike, flags patterns that are rising, and points out customers who keep coming back.

## Optional: OpenAI drafts

AEGIS works without an AI account. To have a model write a fuller narrative, set `OPENAI_API_KEY` in `.env` and restart. Case facts, including the customer's name, transaction IDs, dates and amounts, are then sent to OpenAI.

## What it can't tell you

The review looks for the wording and evidence a report needs. It doesn't judge whether the suspicion is right, and a high grade doesn't mean a regulator will accept the report. A person still reads and decides.

## Built with

Next.js 14, React, three.js and Tailwind on the front. FastAPI, SQLAlchemy and scikit-learn on the back. SQLite by default, Postgres if you want it.

## Work on it

```bash
cd backend && venv/bin/python -m pytest
```

```bash
cd frontend && npx tsc --noEmit
```

The [file guide](FILE_STRUCTURE.md) shows where things live.
