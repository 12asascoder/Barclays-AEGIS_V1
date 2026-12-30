"""SAR drafting: gather the case facts and write the narrative from them. Nothing leaves this machine."""
import re
from datetime import datetime

from .. import models
from .risk_analysis_service import analyze_transactions

MAX_CITED = 12


def _label(name: str) -> str:
    return name.replace("_", " ")


def gather_facts(case, since=None) -> dict:
    customer = case.customer
    txs = sorted((t for a in customer.accounts for t in a.transactions if since is None or t.timestamp >= since),
                 key=lambda t: t.timestamp) if customer else []
    risk = analyze_transactions(customer, txs) if customer else {}
    cited = sorted(sorted(txs, key=lambda t: t.amount, reverse=True)[:MAX_CITED], key=lambda t: t.timestamp)
    return {"customer": customer, "txs": txs, "cited": cited, "detections": risk.get("detections", []), "model": risk.get("model")}


def compose_narrative(case, facts: dict) -> str:
    """Factual narrative built only from stored data. Amounts are in the account's own currency."""
    customer, txs, cited, detections = (facts[k] for k in ("customer", "txs", "cited", "detections"))
    parts = []

    if customer:
        accounts = ", ".join(a.account_id for a in customer.accounts) or "none on record"
        subject = (f"The subject of this report is the customer {customer.name} (customer reference {customer.customer_id}), "
                   f"account holder of: {accounts}. Internal risk rating: {customer.risk_rating} of 5.")
        if customer.kyc:
            subject += f" KYC notes: {customer.kyc}"
    else:
        subject = "No customer is linked to this case, so the subject has not been identified."
    parts.append("SUBJECT\n" + subject)

    parts.append(f"SUMMARY OF ACTIVITY\nCase {case.case_ref}, \"{case.title}\". {case.description or 'No case description was recorded.'}")

    if txs:
        total = sum(t.amount for t in txs)
        first, last = txs[0].timestamp, txs[-1].timestamp
        parts.append(f"TIMELINE\nThe period reviewed runs between {first:%d %B %Y} and {last:%d %B %Y}. {len(txs)} transactions "
                     f"occurred in that period, with a combined amount of {total:,.2f}.")
        lines = "\n".join(f"- {t.timestamp:%d %b %Y}  {t.txn_id}  {_label(t.txn_type)}  {t.amount:,.2f}" for t in cited)
        parts.append(f"TRANSACTION EVIDENCE\nThe {len(cited)} largest recorded transactions, in date order:\n{lines}")
    else:
        parts.append("TRANSACTION EVIDENCE\nNo transactions are recorded for this case.")

    if detections:
        lines = "\n".join(f"- {_label(d['type']).capitalize()} indicator, {d['severity'].lower()} severity, score {d['score']:.2f}: {d['evidence']}." for d in detections)
        parts.append("BASIS FOR SUSPICION\nThe observed pattern matches these red flag indicators:\n" + lines +
                     "\nTaken together, the activity indicates a reasonable basis to consider it suspicious.")
        parts.append("RECOMMENDATION\n" + " ".join(d["recommendation"] + "." for d in detections))
    else:
        parts.append("BASIS FOR SUSPICION\nAutomated checks found no typology above threshold. An analyst must set out the grounds for suspicion before filing.")
    return "\n\n".join(parts)


def check_facts(narrative: str, facts: dict) -> list[str]:
    """Compare every transaction line and the totals in a narrative with the records. Returns what's wrong."""
    known = {t.txn_id: t for t in facts["txs"]}
    problems = []
    for day, txn_id, amount in re.findall(r"^- (\d\d \w{3} \d{4})  (\S+)  .+?  (-?[\d,]+\.\d\d)$", narrative, re.M):
        t = known.get(txn_id)
        if not t:
            problems.append(f"{txn_id} is not one of this customer's transactions")
        elif (f"{t.timestamp:%d %b %Y}", f"{t.amount:,.2f}") != (day, amount):
            problems.append(f"{txn_id} doesn't match its record")
    problems += [f"{t.txn_id} should be cited but isn't" for t in facts["cited"] if t.txn_id not in narrative]
    if facts["txs"]:
        total = f"{len(facts['txs'])} transactions occurred in that period, with a combined amount of {sum(t.amount for t in facts['txs']):,.2f}."
        if total not in narrative:
            problems.append("the transaction count or total is wrong")
    return problems


def generate_sar(db, case_id: int, user_id: int, since=None):
    """Draft, fact-check, score and store a report. `since` limits it to recent transactions."""
    from .cqi_service import calculate_cqi
    from .typology_service import detect_typologies

    case = db.get(models.Case, case_id)
    if not case:
        raise ValueError("Case not found")

    facts = gather_facts(case, since)
    narrative = compose_narrative(case, facts)
    problems = check_facts(narrative, facts)
    if problems:
        raise RuntimeError(f"The draft for {case.case_ref} failed its fact check: {'; '.join(problems)}")

    now = datetime.utcnow()
    sar = models.SARReport(sar_ref=f"SAR-{case.case_ref}-{now:%Y%m%d%H%M%S%f}"[:150], case_id=case.id, created_by=user_id,
                           narrative=narrative, created_at=now)
    db.add(sar)
    db.flush()
    db.add(models.AuditLog(user_id=user_id, action="SAR_DRAFTED", entity_type="SARReport", entity_id=str(sar.id),
                           meta_data=f"writer=built-in, detection_model={(facts['model'] or {}).get('version')}, fact_check=passed"))
    calculate_cqi(db, sar.id)
    detect_typologies(db, sar.id, facts["detections"])
    db.refresh(sar)
    return sar
