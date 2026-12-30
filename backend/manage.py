#!/usr/bin/env python3
"""
Database management for the AEGIS backend

  python manage.py migrate        Create or update the tables
  python manage.py migrate:down   Undo the last migration
  python manage.py seed           Load the demo data
  python manage.py import-pdf     Load the test bank statement (testpdf.pdf)
  python manage.py work           Run the automatic pipeline until stopped (add --once for one pass)
  python manage.py update-sanctions [FOLDER]   Download the UN, US and UK sanctions lists, or read them from a folder
  python manage.py create-admin   Create an admin account (for installs without demo data)
  python manage.py reset-two-step USERNAME   Turn off two-step sign-in for someone locked out
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMANDS = {
    "migrate": ["-m", "alembic", "upgrade", "head"],
    "migrate:down": ["-m", "alembic", "downgrade", "-1"],
    "seed": ["seed_demo_data.py"],
    "import-pdf": ["import_all_pdf_transactions.py"],
}


def create_admin():
    from getpass import getpass
    from app import models
    from app.core.security import hash_password
    from app.db.session import get_session
    from app.schemas import UserCreate

    username, email = input("Username: "), input("Email: ")
    password = getpass("Password (8 or more characters): ")
    if password != getpass("Repeat password: "):
        sys.exit("The passwords don't match.")
    user = UserCreate(username=username, email=email, password=password, role="admin")
    with get_session() as db:
        if db.query(models.User).filter((models.User.username == user.username) | (models.User.email == user.email)).first():
            sys.exit("That username or email is already in use.")
        db.add(models.User(username=user.username, email=user.email, hashed_password=hash_password(password), role=user.role))
        db.commit()
    print(f"Created admin {user.username}")


def reset_two_step(username: str):
    from app import models
    from app.core.security import turn_off_two_step
    from app.db.session import get_session

    with get_session() as db:
        user = db.query(models.User).filter_by(username=username).first()
        if not user:
            sys.exit("No such user.")
        turn_off_two_step(user)
        db.add(models.AuditLog(action="TWO_STEP_RESET", entity_type="User", entity_id=str(user.id), meta_data=f"username={username}, from the command line"))
        db.commit()
    print(f"Two-step sign-in is off for {username}")


def update_sanctions(folder):
    from app import models
    from app.db.session import get_session
    from app.services.sanctions import update_lists

    with get_session() as db:
        problems = update_lists(db, folder)
        for s in db.query(models.SanctionsList).order_by(models.SanctionsList.source):
            print(f"{s.source}: {s.names:,} names, loaded {s.fetched_at:%Y-%m-%d %H:%M} UTC")
    print(*problems, sep="\n", file=sys.stderr)
    return bool(problems)


def work(once: bool):
    import logging
    import time
    from app.db.session import get_session
    from app.services.pipeline import run_once

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    while True:
        with get_session() as db:
            problems = run_once(db)
        for p in problems:
            print("Pipeline:", p, file=sys.stderr, flush=True)
        if once:
            return bool(problems)
        time.sleep(30)


if __name__ == "__main__":
    if sys.argv[1:2] == ["work"] and sys.argv[2:] in ([], ["--once"]):
        try:
            sys.exit(work("--once" in sys.argv))
        except KeyboardInterrupt:
            sys.exit(0)
    if sys.argv[1:] == ["create-admin"]:
        sys.exit(create_admin())
    if sys.argv[1:2] == ["update-sanctions"] and len(sys.argv) <= 3:
        sys.exit(update_sanctions(sys.argv[2] if len(sys.argv) == 3 else None))
    if sys.argv[1:2] == ["reset-two-step"] and len(sys.argv) == 3:
        sys.exit(reset_two_step(sys.argv[2]))
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(subprocess.call([sys.executable, *COMMANDS[sys.argv[1]]], cwd=HERE))
