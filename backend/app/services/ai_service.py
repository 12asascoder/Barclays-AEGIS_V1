"""SAR generation: gather the case facts, then draft with the LLM or, with no API key, from the facts alone."""
from datetime import datetime

from .. import models
from ..core.config import settings
from . import llm_service
from .risk_analysis_service import analyze_transaction_risk
from .template_store import query_templates

MAX_CITED = 12


def _label(name: str) -> str:
    return name.replace("_", " ")


def gather_facts(db, case) -> dict:
    customer = case.customer
    txs = sorted((t for a in customer.accounts for t in a.transactions), key=lambda t: t.timestamp) if customer else []
    risk = analyze_transaction_risk(db, case.id) if customer else {}
    cited = sorted(sorted(txs, key=lambda t: t.amount, reverse=True)[:MAX_CITED], key=lambda t: t.timestamp)
    return {"customer": customer, "txs": txs, "cited": cited, "detections": risk.get("detections", []), "risk_level": risk.get("risk_level")}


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


def build_prompt(case, facts: dict) -> str:
    guidance = "\n".join(f"- {t}" for t in query_templates(f"{case.title} {case.description or ''}"))
    return f"Write the SAR narrative from these facts.\n\n{compose_narrative(case, facts)}\n\nDrafting guidance:\n{guidance}"


def generate_sar(db, case_id: int, user_id: int):
    case = db.get(models.Case, case_id)
    if not case:
        raise ValueError("Case not found")

    facts = gather_facts(db, case)
    prompt = build_prompt(case, facts)
    if settings.OPENAI_API_KEY:
        reply = llm_service.generate(prompt)
    else:
        reply = {"text": compose_narrative(case, facts), "model": "built-in", "tokens": 0}

    now = datetime.utcnow()
    sar = models.SARReport(sar_ref=f"SAR-{case.case_ref}-{now:%Y%m%d%H%M%S%f}"[:150], case_id=case.id, created_by=user_id,
                           narrative=reply["text"], approved=False, created_at=now)
    db.add(sar)
    db.flush()
    invocation = models.AIInvocation(user_id=user_id, sar_id=sar.id, prompt=prompt, response=reply["text"],
                                     model=reply["model"], tokens=reply["tokens"])
    db.add(invocation)
    db.flush()
    db.add(models.AuditLog(user_id=user_id, action="AI_INVOCATION", entity_type="AIInvocation", entity_id=str(invocation.id),
                           meta_data=f"sar_id={sar.id}, model={reply['model']}, tokens={reply['tokens']}"))
    db.commit()
    db.refresh(sar)
    return sar
