#!/usr/bin/env python3
"""
Database management for the AEGIS backend

  python manage.py migrate        Create or update the tables
  python manage.py migrate:down   Undo the last migration
  python manage.py seed           Load the demo data
  python manage.py import-pdf     Load the test bank statement (testpdf.pdf)
  python manage.py create-admin   Create an admin account (for installs without demo data)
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


if __name__ == "__main__":
    if sys.argv[1:] == ["create-admin"]:
        sys.exit(create_admin())
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(subprocess.call([sys.executable, *COMMANDS[sys.argv[1]]], cwd=HERE))
