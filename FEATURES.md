# Features

## Risk checks

`GET /api/risk/analyze/{case_id}` reads the linked customer's transactions.

| Check | Looks for |
|---|---|
| Structuring | Three or more transactions between 8,000 and 9,500, close together in time |
| Layering | A high share of wire transfers |
| Velocity | Many transactions per day; above 15 a day scores highest |
| Income mismatch | High total volume compared with the customer's risk rating |
| Geographic risk | Mentions of high-risk places |
| Counterparty risk | A high share of transactions above 50,000 |
| Learned pattern | AEGIS's own model ranks the last five days against ordinary accounts |

The first six are fixed rules in `backend/app/services/risk_analysis_service.py`. The last is a trained model; its test results are in `backend/ml/report.json`. It needs at least five transactions in five days, and works better when the data names counterparties.

## Report drafting

`POST /api/sar/generate` writes a narrative with the subject, activity, timeline, cited transactions and reasoning. It is built directly from the case data, and each cited figure is checked against the records before the report is saved.

## Approvals and reminders

Admins see waiting reports, dismissals to check, and whether the pipeline is running. They approve a report, send it back or reject it; the last two need a reason. Every decision, reminder and automatic step is in the audit trail. An approved report has a filing package: the narrative, the transactions, the decision and checksums.

## Regulatory review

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

60% comes from evidence, completeness, confidence and traceability. 40% comes from the regulatory review.

## Cross-case intelligence

`GET /api/risk/intelligence/cross-case` (auditors and admins) groups similar reports with TF-IDF and k-means, compares the last 30 days with the 30 before, flags emerging terms and lists customers with several reports.

## Access control

| | Analyst | Auditor | Admin |
|---|---|---|---|
| Open cases and draft reports | Yes | | Yes |
| Run the review | Yes | Yes | Yes |
| See every case and report | | Yes | Yes |
| Cross-case intelligence and audit trail | | Yes | Yes |
| Approve, send back or reject a colleague's report | | | Yes |
| Manage accounts | | | Yes |

Analysts see their own and unassigned cases. Nobody can approve a report they wrote. Deactivating an account ends its access at once. The API enforces all of this; the site only hides what a role can't use.

## Product page

The home page has two three.js scenes: a shield that opens into its layers as you scroll, and a case network you can drag. Its grading demo uses the same rules as the API. It has light and dark modes and respects reduced motion.
