#!/usr/bin/env python3
"""
Database management for the AEGIS backend

  python manage.py migrate        Create or update the tables
  python manage.py migrate:down   Undo the last migration
  python manage.py seed           Load the demo data
  python manage.py import-pdf     Load the test bank statement (testpdf.pdf)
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

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(subprocess.call([sys.executable, *COMMANDS[sys.argv[1]]], cwd=HERE))
