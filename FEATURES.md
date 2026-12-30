# Features

## Risk checks

`GET /api/risk/analyze/{case_id}` reads the linked customer's transactions.

| Check | Fires when |
|---|---|
| Structuring | Three or more transactions within five days sit just under the reporting limit (80% to 100% of it) |
| Layering | Money comes in and 80% or more leaves again within 48 hours |
| Round trip | A counterparty sends money and gets about the same amount back |
| Funnel account | Eight or more parties pay in and the money goes to one or two, or the reverse, within five days |
| Velocity | 20 or more transactions in 24 hours, at least five times the customer's own daily average |
| Income mismatch, unusual volume | Three times the monthly volume the customer declared, or four times their own past |
| Geographic risk | A payment names a country on a FATF list |
| Learned pattern | AEGIS's own model ranks the last five days in the top 5% |

Each finding states the figures it measured and names the transactions behind it. A check stays silent when the data it needs is missing, such as the direction of a payment.

The limit is `REPORTING_LIMIT` in `.env`, 10,000 by default. Set it to your country's limit in your currency. The country lists are in `backend/app/services/country_risk.py`, dated 30 October 2026. FATF changes them three times a year, so someone has to update that file. Being on the increased-monitoring list is a risk factor, not proof.

The model's test results are in `backend/ml/report.json`. It needs at least three transactions in five days, and works better when the data says which way the money moved. It doesn't use counterparty names; the rules do.

## Sanctions checks

Customer names and counterparties are compared with the UN, US (OFAC SDN) and UK lists, when a name is new and again whenever a list changes. The comparison ignores accents, word order, titles and company endings, allows for common spellings, and counts rare words more than common ones. Ships, aircraft and aliases the lists call low quality are left out, and a one-word name has to match exactly.

A match is only a question. An admin answers it under **Approvals**: yes opens a case and drafts a report, no is remembered. If a list can't be downloaded, the previous one stays in use and Approvals says so.

**Not included:** lists of politically exposed people, dates of birth (AEGIS doesn't hold your customers'), names written in other alphabets, and freezing or reporting funds. Follow your own sanctions procedure for those.

## Signing in

Anyone can turn on two-step sign-in under **Your account**, which asks for a code from an authenticator app as well as the password. It gives ten backup codes. Each code works once, and repeated wrong codes lock the account for 15 minutes. An admin can reset it for someone who has lost both. `REQUIRE_TWO_STEP=true` makes everyone set it up first.

## Report drafting

`POST /api/sar/generate` writes a narrative with the subject, activity, timeline, cited transactions and reasoning. It is built directly from the case data, and each cited figure is checked against the records before the report is saved.

`POST /api/sar/{id}/revise` saves an edited version. The earlier one stays on record, the editor becomes the author, and changed citations are checked again.

## Approvals and reminders

Admins see waiting reports, dismissals to check, and whether the pipeline is running. They approve a report, send it back or reject it; the last two need a reason. Every decision, reminder and automatic step is in the audit trail. An approved report has a filing package: the narrative, the transactions, the decision and checksums.

## Coverage review

`POST /api/risk/sar/{sar_id}/simulate` grades a report on six requirements:

| Requirement | Weight |
|---|---|
| Suspicious activity description | 25% |
| Subject identification | 20% |
| Transaction details | 20% |
| Timeline | 15% |
| Evidence citations | 10% |
| Regulatory reasoning | 10% |

It counts the terms a complete report uses. It can't judge whether the reasoning is right. `GET /api/risk/sar/{sar_id}/readiness` returns a short version.

## Compliance Quality Index

60% is the average of four measures, and 40% comes from the coverage review.

| Measure | Share of |
|---|---|
| Evidence | Five citations (or every transaction, if fewer) present |
| Traceability | Citations that match the records |
| Completeness | Customer, reference, account, dates, amounts and grounds present |
| Finding strength | The strongest check's score |

AEGIS's own drafts score high because they are built from the records. The score drops when an edit removes evidence. It never says whether the suspicion is right.

## Cross-case intelligence

`GET /api/risk/intelligence/cross-case` (auditors and admins) lists counterparties that appear in the suspicious transactions of several customers, customers with several cases, and reports with the same patterns. It compares the last 30 days with the 30 before once a pattern has five reports.

## Access control

| | Analyst | Auditor | Admin |
|---|---|---|---|
| Open and take cases, draft and edit reports | Yes | | Yes |
| Run the review | Yes | Yes | Yes |
| See every case and report | | Yes | Yes |
| Cross-case intelligence and audit trail | | Yes | Yes |
| Approve, send back or reject a colleague's report | | | Yes |
| Manage accounts | | | Yes |

Analysts see their own and unassigned cases. Nobody can approve a report they wrote. Deactivating an account or changing its password ends its sessions at once. Five wrong passwords lock that name out for 15 minutes from that address. The API enforces all of this; the site only hides what a role can't use.

## Product page

The home page has two three.js scenes: a shield that opens into its layers as you scroll, and a case network you can drag. Its grading demo uses the same rules as the API. It has light and dark modes and respects reduced motion.
