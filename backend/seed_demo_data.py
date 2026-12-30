"""
AEGIS Demo Data Seed Script
Populates the database with realistic AML/SAR demo data so the
Intelligence, Dashboard, and other pages have data to display.
Run from the backend/ directory:
  python3 seed_demo_data.py
"""
import os
import sys
from datetime import datetime, timedelta
import random

from app.models import (
    User, Customer, Account, Transaction, Case, SARReport,
    TypologyDetection, RoleEnum, CaseStatus
)
from app.core.security import hash_password

from app.db.session import get_session
from app.services.ai_service import generate_sar

random.seed(42)  # same demo data every time
db = get_session()

print("🌱 Seeding AEGIS demo data...")

# ── 1. Users ──────────────────────────────────────────────────────────────────
def seed_users():
    users_data = [
        {"username": "admin",    "email": "admin@aegis.io",    "full_name": "System Administrator", "password": "admin123",   "role": RoleEnum.admin},
        {"username": "analyst1", "email": "analyst1@aegis.io", "full_name": "Sarah Mitchell",       "password": "analyst123", "role": RoleEnum.analyst},
        {"username": "analyst2", "email": "analyst2@aegis.io", "full_name": "James Okafor",         "password": "analyst123", "role": RoleEnum.analyst},
        {"username": "auditor1", "email": "auditor1@aegis.io", "full_name": "Priya Sharma",         "password": "auditor123", "role": RoleEnum.auditor},
    ]
    users = {}
    for ud in users_data:
        existing = db.query(User).filter(User.username == ud["username"]).first()
        if not existing:
            u = User(
                username=ud["username"], email=ud["email"],
                full_name=ud["full_name"], hashed_password=hash_password(ud["password"]),
                role=ud["role"], is_active=True
            )
            db.add(u)
            db.flush()
            users[ud["username"]] = u
            print(f"  ✓ User: {ud['username']} ({ud['role']})")
        else:
            users[ud["username"]] = existing
    db.commit()
    return users

# ── 2. Customers ──────────────────────────────────────────────────────────────
def seed_customers():
    customers_data = [
        {"customer_id": "CUST-001", "name": "Nexus Trading LLC",         "risk_rating": 5},
        {"customer_id": "CUST-002", "name": "Alvarez Import & Export",   "risk_rating": 4},
        {"customer_id": "CUST-003", "name": "Meridian Holdings Group",   "risk_rating": 5},
        {"customer_id": "CUST-004", "name": "GreenField Ventures",       "risk_rating": 3},
        {"customer_id": "CUST-005", "name": "Petrov & Associates",       "risk_rating": 5},
        {"customer_id": "CUST-006", "name": "BlueSky Payments Ltd",      "risk_rating": 4},
        {"customer_id": "CUST-007", "name": "Shanghai Bridge Capital",   "risk_rating": 5, "expected_monthly_volume": 30000},
        {"customer_id": "CUST-008", "name": "Atlantic Resources Corp",   "risk_rating": 2},
    ]
    customers = {}
    for cd in customers_data:
        existing = db.query(Customer).filter(Customer.customer_id == cd["customer_id"]).first()
        if not existing:
            c = Customer(**cd)
            db.add(c)
            db.flush()
            customers[cd["customer_id"]] = c
            print(f"  ✓ Customer: {cd['name']}")
        else:
            customers[cd["customer_id"]] = existing
    db.commit()
    return customers

PAYROLL, RENT, SHOPS = "Northway Payroll", "Kestrel Lettings", ("Corner Grocer", "City Power", "Rail Tickets", "Harbour Cafe")


def demo_transactions(cid, now):
    """(amount, type, time, direction, counterparty, country). Every company here is invented."""
    at = lambda days, hours=0: now - timedelta(days=days) + timedelta(hours=hours)
    # Ordinary background activity for everyone
    txns = [(random.uniform(40, 900), "card", at(random.uniform(8, 88)), "out", random.choice(SHOPS), "United Kingdom") for _ in range(12)]
    txns += [(random.uniform(3000, 4200), "ach", at(d), "in", PAYROLL, "United Kingdom") for d in (85, 55, 27)]
    if cid == "CUST-001":    # deposits kept just under the limit
        txns += [(random.uniform(9000, 9800), "cash_deposit", at(6, 7 * j), "in", f"Branch deposit {j % 4 + 1}", "United Kingdom") for j in range(14)]
    elif cid == "CUST-002":  # money straight in and out again
        txns += [(random.uniform(90000, 140000), "wire_transfer", at(5, 3 * j), "in", f"Orvane Shipping {j + 1}", "Panama") for j in range(4)]
        total = sum(t[0] for t in txns[-4:])
        txns += [(total * share, "wire_transfer", at(5, 20 + 4 * j), "out", who, country) for j, (share, who, country) in enumerate(((0.5, "Calder Reef Ltd", "British Virgin Islands"), (0.47, "Tamsin Marine", "Vietnam")))]
    elif cid == "CUST-003":  # collects from many, pays one
        txns += [(random.uniform(1800, 2600), "ach", at(6, 6 * j), "in", f"Private payer {j + 1}", "United Kingdom") for j in range(14)]
        txns.append((sum(t[0] for t in txns[-14:]) * 0.96, "wire_transfer", at(6, 90), "out", "Calder Reef Ltd", "British Virgin Islands"))
    elif cid == "CUST-005":  # payments to a country under a FATF call for action
        txns += [(random.uniform(15000, 40000), "wire_transfer", at(12, 30 * j), "out", "Irrawaddy Timber", "Myanmar") for j in range(4)]
    elif cid == "CUST-006":  # a burst of small payments
        txns += [(random.uniform(300, 460), "ach", at(3, 0.09 * j), "out", f"Payee {j % 60 + 1}", "United Kingdom") for j in range(247)]
    elif cid == "CUST-007":  # far more than the customer said to expect
        txns += [(random.uniform(60000, 95000), "wire_transfer", at(20 - 3 * j), "in", f"Lantern Trade {j + 1}", "Hong Kong") for j in range(5)]
    elif cid == "CUST-008":  # money sent and returned
        txns += [(48000, "wire_transfer", at(16), "in", "Orvane Shipping 2", "Panama"), (46500, "wire_transfer", at(9), "out", "Orvane Shipping 2", "Panama")]
    return txns


# ── 3. Accounts & Transactions ────────────────────────────────────────────────
def seed_accounts(customers):
    for i, (cid, cust) in enumerate(customers.items()):
        if not cust.accounts:
            db.add(Account(account_id=f"ACC-{1000 + i}", customer_id=cust.id, account_type="business", balance=round(random.uniform(5000, 500000), 2)))
    db.commit()
    print("  ✓ Accounts")


def add_activity(customer, cid, when):
    """The customer's payments up to `when`, already screened: these cases were opened by hand"""
    acc, start = customer.accounts[0], len(customer.accounts[0].transactions)
    for j, (amount, kind, at, direction, who, country) in enumerate(demo_transactions(cid, when), start):
        db.add(Transaction(txn_id=f"TXN-{acc.account_id}-{j:03d}", amount=round(amount, 2), txn_type=kind, account_id=acc.id, timestamp=at,
                           direction=direction, counterparty=who, country=country, screened_at=when))
    db.commit()
    db.refresh(acc)


# ── 4. Cases, oldest first, each with its activity and a report written by the app ──
CASES = [  # reference, title, customer, days ago, final state
    ("CASE-2026-001", "Repeated cash deposits under the limit - Nexus Trading", "CUST-001", 54, "approved"),
    ("CASE-2026-002", "Large sums straight in and out - Alvarez Import & Export", "CUST-002", 47, "approved"),
    ("CASE-2026-003", "Burst of small payments - BlueSky Payments", "CUST-006", 38, "approved"),
    ("CASE-2026-004", "Payments to Myanmar - Petrov & Associates", "CUST-005", 29, "approved"),
    ("CASE-2026-005", "Many small payments in, one large payment out - Meridian Holdings", "CUST-003", 21, "approved"),
    ("CASE-2026-006", "Income above the declared level - Shanghai Bridge Capital", "CUST-007", 12, "waiting"),
    ("CASE-2026-007", "Money sent and returned - Atlantic Resources", "CUST-008", 6, "waiting"),
    ("CASE-2026-008", "New cash deposits after an earlier report - Nexus Trading", "CUST-001", 3, "waiting"),
    ("CASE-2026-009", "More large sums in and out - Alvarez Import & Export", "CUST-002", 2, "open"),
    ("CASE-2026-010", "Customer asked for a review - GreenField Ventures", "CUST-004", 1, "open"),
]


def seed_cases(customers, users):
    analyst, admin = users["analyst1"], users["admin"]
    for ref, title, cid, days, state in CASES:
        if db.query(Case).filter(Case.case_ref == ref).first():
            continue
        customer, opened = customers[cid], datetime.utcnow() - timedelta(days=days)
        add_activity(customer, cid, opened)
        case = Case(case_ref=ref, title=title, customer_id=customer.id, created_at=opened, status=CaseStatus.open,
                    description="Demo case. The people, companies and payments are invented.")
        db.add(case)
        db.commit()
        if state != "open":  # open ones are left for you to take and draft
            case.assigned_to = analyst.id
            sar = generate_sar(db, case.id, analyst.id, since=opened - timedelta(days=90 if days > 20 else 30))
            written = opened + timedelta(hours=5)
            sar.created_at = written
            for t in sar.typologies:
                t.created_at = written
            if state == "approved":
                sar.approved, sar.decision, sar.decided_by, sar.decided_at = True, "approved", admin.id, written + timedelta(hours=20)
                case.status = CaseStatus.closed
            db.commit()
        print(f"  ✓ Case: {ref}")

# ── Run ───────────────────────────────────────────────────────────────────────
try:
    users = seed_users()
    customers = seed_customers()
    seed_accounts(customers)
    seed_cases(customers, users)

    print("\n✅ Demo data seeded successfully!")
    print(f"   Users: {db.query(User).count()}")
    print(f"   Customers: {db.query(Customer).count()}")
    print(f"   Cases: {db.query(Case).count()}")
    print(f"   SARs: {db.query(SARReport).count()}")
    print(f"   Typology Detections: {db.query(TypologyDetection).count()}")
    print("\n🔑 Login credentials:")
    print("   admin / admin123")
    print("   analyst1 / analyst123")
    print("   auditor1 / auditor123")

except Exception as e:
    db.rollback()
    print(f"\n❌ Error: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)
finally:
    db.close()
