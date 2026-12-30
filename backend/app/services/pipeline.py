"""The automatic pipeline: import, screen, draft, remind. A person makes every filing decision.

Run it with `python manage.py work` (start.sh does). Run one copy only.
"""
# ponytail: a single polling worker; add a queue if one machine can't keep up
import csv
import json
import logging
import math
import random
import secrets
import shutil
import smtplib
import ssl
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from .. import models
from ..core.config import settings
from ..core.security import hash_password
from . import sanctions
from .ai_service import generate_sar
from .risk_analysis_service import analyze_transactions

log = logging.getLogger("aegis.pipeline")
REVIEW_DAYS = 30
REQUIRED = ("txn_id", "account_id", "amount", "type", "timestamp")
MAX_FILE_BYTES = 50_000_000


def system_user(db):
    """The author of automatic reports. The account is inactive, so nobody can sign in as it."""
    user = db.query(models.User).filter_by(username="aegis-pipeline").first()
    if not user:
        user = models.User(username="aegis-pipeline", full_name="AEGIS automatic pipeline", email="pipeline@aegis.invalid",
                           hashed_password=hash_password(secrets.token_urlsafe(32)), role=models.RoleEnum.analyst, is_active=False)
        db.add(user)
        db.commit()
    return user


def _audit(db, action, kind=None, id=None, detail=""):
    db.add(models.AuditLog(user_id=system_user(db).id, action=action, entity_type=kind, entity_id=str(id) if id else None, meta_data=detail))


# 1. Import

def read_transactions(text: str) -> list[dict]:
    """Check the whole file before anything is saved. Raises ValueError listing the bad lines."""
    reader = csv.DictReader(text.splitlines())
    missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    rows, problems, seen = [], [], set()
    for line, raw in enumerate(reader, 2):
        row = {k: (v or "").strip() for k, v in raw.items() if isinstance(k, str) and not isinstance(v, list)}
        try:
            blank = [c for c in REQUIRED if not row.get(c)]
            if blank:
                raise ValueError(f"{', '.join(blank)} is empty")
            row["amount"] = float(row["amount"])
            if not math.isfinite(row["amount"]) or row["amount"] <= 0:
                raise ValueError("amount must be above zero; use the direction column for money out")
            when = datetime.fromisoformat(row["timestamp"])
            row["timestamp"] = when.astimezone(timezone.utc).replace(tzinfo=None) if when.tzinfo else when
            if row["timestamp"] > datetime.utcnow() + timedelta(days=1):
                raise ValueError("timestamp is in the future")
            if row.get("direction", "") not in ("", "in", "out"):
                raise ValueError("direction must be in, out or empty")
            expected = row.get("expected_monthly_volume")
            row["expected_monthly_volume"] = float(expected) if expected else None
            if expected and not 0 < row["expected_monthly_volume"] < math.inf:
                raise ValueError("expected_monthly_volume must be above zero")
            if row["txn_id"] in seen:
                raise ValueError(f"{row['txn_id']} appears twice")
            seen.add(row["txn_id"])
            rows.append(row)
        except ValueError as e:
            problems.append(f"Line {line}: {e}")
    if problems:
        raise ValueError("\n".join(problems[:50]))
    return rows


def import_transactions(db, text: str) -> int:
    """Save new transactions. Ones already stored are skipped, so a file can safely be sent twice."""
    rows = read_transactions(text)
    accounts = {a.account_id: a for a in db.query(models.Account)}
    customers = {c.customer_id: c for c in db.query(models.Customer)}
    known = {r[0] for r in db.query(models.Transaction.txn_id)}
    unknown, added = set(), 0
    for r in rows:
        account = accounts.get(r["account_id"])
        if not account:
            ref, name = r.get("customer_id"), r.get("customer_name")
            if not ref or not (name or ref in customers):
                unknown.add(r["account_id"])
                continue
            if ref not in customers:
                customers[ref] = models.Customer(customer_id=ref, name=name, expected_monthly_volume=r["expected_monthly_volume"])
                db.add(customers[ref])
                db.flush()
            account = accounts[r["account_id"]] = models.Account(account_id=r["account_id"], customer_id=customers[ref].id)
            db.add(account)
            db.flush()
        if r["txn_id"] in known:
            continue
        db.add(models.Transaction(txn_id=r["txn_id"], account_id=account.id, amount=r["amount"], txn_type=r["type"], timestamp=r["timestamp"],
                                  direction=r.get("direction") or None, counterparty=r.get("counterparty") or None, country=r.get("country") or None))
        added += 1
    if unknown:
        db.rollback()
        raise ValueError(f"Unknown accounts: {', '.join(sorted(unknown)[:20])}. Add customer_id and customer_name columns to create them.")
    _audit(db, "TRANSACTIONS_IMPORTED", detail=f"new={added}, already_stored={len(rows) - added}")
    db.commit()
    return added


def import_inbox(db) -> list[str]:
    """Import every CSV in the inbox folder. Bad files go to failed/ with the reason beside them."""
    inbox, problems = Path(settings.INBOX_DIR), []
    for folder in (inbox / "done", inbox / "failed"):
        folder.mkdir(parents=True, exist_ok=True)
    quiet_since = datetime.now().timestamp() - 2  # leave files that are still being copied
    for path in sorted(inbox.glob("*.csv")):
        if path.is_symlink() or path.stat().st_mtime > quiet_since:
            continue
        target = f"{datetime.now():%Y%m%d-%H%M%S-%f}-{path.name}"
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ValueError("The file is over 50 MB. Split it.")
            import_transactions(db, path.read_text("utf-8-sig"))
            shutil.move(path, inbox / "done" / target)
        except ValueError as e:  # includes files that aren't text
            db.rollback()
            shutil.move(path, inbox / "failed" / target)
            (inbox / "failed" / f"{target}.reason.txt").write_text(str(e) + "\n")
            problems.append(f"{path.name} was not imported. {str(e).splitlines()[0]}")
    return problems


# 2. Screen, then 3. open a case and draft

def screen_customer(db, customer):
    new = [t for a in customer.accounts for t in a.transactions if t.screened_at is None]
    since = min(max(t.timestamp for t in new) - timedelta(days=REVIEW_DAYS), min(t.timestamp for t in new))
    period = [t for a in customer.accounts for t in a.transactions if t.timestamp >= since]
    risk = analyze_transactions(customer, period, [t for a in customer.accounts for t in a.transactions])
    found, model = risk["detections"], risk["model"]
    suspicious = len(found) >= 2 or any(d["severity"] == "HIGH" for d in found)

    result = models.Screening(customer_id=customer.id, transactions=len(new), model_score=model and model["rank"],
                              model_version=model and model["version"], findings=json.dumps(found),
                              # Anything with a finding, plus a random share, is checked by a person
                              spot_check=not suspicious and (bool(found) or random.random() < settings.SPOT_CHECK_RATE))
    db.add(result)
    now = datetime.utcnow()
    for t in new:
        t.screened_at = now
    if suspicious:
        result.case_id = open_case(db, customer, found, since).id
    db.commit()
    return result


def open_case(db, customer, found, since):
    """One case per customer at a time. New findings replace a draft nobody has decided on yet."""
    author = system_user(db)
    reasons = "; ".join(f"{d['type'].replace('_', ' ')} ({d['evidence']})" for d in found) or "a person disagreed with the automatic dismissal"
    case = (db.query(models.Case).filter(models.Case.customer_id == customer.id, models.Case.case_ref.like("AUTO-%"),
                                         models.Case.status == models.CaseStatus.in_review).first())
    # A draft someone has edited is theirs; new activity then gets a case of its own
    if case and all(s.created_by == author.id for s in case.sars if s.decision == "pending"):
        since = min([since] + [s.created_at - timedelta(days=REVIEW_DAYS) for s in case.sars if s.decision == "pending"])
    else:
        case = models.Case(case_ref=f"AUTO-{datetime.utcnow():%Y%m%d}-{secrets.token_hex(3).upper()}", customer_id=customer.id,
                           title=f"Automatic alert: {customer.name}"[:300], status=models.CaseStatus.in_review)
        db.add(case)
    case.description = f"Opened automatically because of: {reasons}."
    db.flush()
    _audit(db, "CASE_OPENED_AUTOMATICALLY", "Case", case.id, f"case_ref={case.case_ref}, findings={len(found)}")
    generate_sar(db, case.id, author.id, since)
    return case


def screen_new(db) -> list[str]:
    ids = [r[0] for r in db.query(models.Account.customer_id).join(models.Transaction).filter(models.Transaction.screened_at.is_(None)).distinct()]
    problems = []
    for customer_id in ids:
        try:
            screen_customer(db, db.get(models.Customer, customer_id))
        except Exception as e:  # one bad record must not stop the others; it is retried next time
            db.rollback()
            log.exception("Screening customer %s failed", customer_id)
            problems.append(f"Customer {customer_id} could not be screened ({type(e).__name__}: {e})")
    return problems


def screen_sanctions(db) -> list[str]:
    problems = sanctions.refresh(db)
    sanctions.check_new(db)
    return problems


# 4. Remind

def _email(to: list[str], subject: str, body: str):
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.SMTP_FROM, ", ".join(to), subject
    message.set_content(body)
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
        if settings.SMTP_USER:
            server.starttls(context=ssl.create_default_context())  # never send the password in the clear
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
        server.send_message(message)


def _desktop(text: str):
    """A notification on this computer. Failing to show one must not stop the pipeline."""
    command = ["osascript", "-e", f'display notification "{text}" with title "AEGIS"'] if sys.platform == "darwin" else ["notify-send", "AEGIS", text]
    try:
        subprocess.run(command, timeout=10, check=True, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        log.warning("The desktop reminder could not be shown")


def remind(db) -> int:
    """Remind approvers about undecided reports and unanswered checks: at once, then every REMIND_EVERY_HOURS."""
    now = datetime.utcnow()
    due = [s for s in db.query(models.SARReport).filter_by(decision="pending")
           if s.last_reminded_at is None or now - s.last_reminded_at >= timedelta(hours=settings.REMIND_EVERY_HOURS)]
    names = db.query(models.SanctionsMatch).filter_by(decision="pending").count()
    checks = db.query(models.Screening).filter_by(spot_check=True, checked_at=None).count() + names
    last = db.query(models.AuditLog).filter_by(action="CHECKS_REMINDER").order_by(models.AuditLog.id.desc()).first()
    checks_due = checks and (last is None or now - last.timestamp >= timedelta(hours=settings.REMIND_EVERY_HOURS))
    if not due and not checks_due:
        return 0
    late = [s for s in due if s.reminders_sent >= settings.ESCALATE_AFTER_REMINDERS]
    if settings.DESKTOP_REMINDERS:
        _desktop(f"{len(due)} report(s) need your decision and {checks} other item(s) need a check.")
    if settings.SMTP_HOST:
        to = [u.email for u in db.query(models.User).filter_by(role=models.RoleEnum.admin, is_active=True)]
        # Emails carry no names or details: telling the subject about a report can be an offence
        body = "\n".join([f"{len(due)} report(s) need your decision and {checks} other item(s) need a check.", "",
                          f"{settings.APP_URL}/approvals", *(f"{settings.APP_URL}/sar/{s.id}" for s in due), "",
                          "Sign in to read them. Customer details are left out of this email on purpose."])
        if to:
            _email(to, f"AEGIS: {len(due) + checks} waiting for you", body)
        if late and settings.ESCALATION_EMAIL:
            _email([settings.ESCALATION_EMAIL], f"{len(late)} report(s) overdue for approval", body)
    for s in due:
        s.reminders_sent += 1
        s.last_reminded_at = now
        _audit(db, "APPROVAL_REMINDER", "SARReport", s.id, f"reminder={s.reminders_sent}, email={'sent' if settings.SMTP_HOST else 'not set up'}, overdue={s in late}")
    if checks:
        _audit(db, "CHECKS_REMINDER", detail=f"waiting={checks}, email={'sent' if settings.SMTP_HOST else 'not set up'}")
    db.commit()
    return len(due)


def run_once(db) -> list[str]:
    problems = []
    for step in (import_inbox, screen_new, screen_sanctions, remind):
        try:
            result = step(db)
            problems += result if isinstance(result, list) else []
        except Exception as e:
            db.rollback()
            log.exception("Pipeline step %s failed", step.__name__)
            problems.append(f"{ {'import_inbox': 'Import', 'screen_new': 'Screening', 'screen_sanctions': 'Sanctions checks', 'remind': 'Reminders'}[step.__name__]} failed ({type(e).__name__}: {e})")
    state = db.get(models.PipelineState, 1) or models.PipelineState(id=1)
    state.last_run_at = datetime.utcnow()
    if problems:
        state.last_error = f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC\n" + "\n".join(problems[:20])
    db.add(state)
    db.commit()
    return problems
