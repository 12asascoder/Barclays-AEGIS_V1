#!/bin/bash
# One-time AEGIS setup. Needs Python 3.11+ and Node.js 20.9+; nothing else.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || { echo "Python 3.11+ is required: https://www.python.org"; exit 1; }
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11+ is required; found $("$PYTHON" -V). Set PYTHON=/path/to/python3.12"; exit 1; }
node -e 'const [a, b] = process.versions.node.split("."); process.exit(a > 20 || (a == 20 && b >= 9) ? 0 : 1)' 2>/dev/null || { echo "Node.js 20.9+ is required: https://nodejs.org"; exit 1; }

if [ ! -f .env ]; then
    secret="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(32))')"
    sed "s|^JWT_SECRET=.*|JWT_SECRET=$secret|" .env.example > .env
    chmod 600 .env
    echo "Created .env with a private JWT secret"
fi

echo "Installing backend packages..."
[ -d backend/venv ] || "$PYTHON" -m venv backend/venv
backend/venv/bin/python -m pip install --quiet --disable-pip-version-check -r backend/requirements.txt

echo "Preparing the database..."
backend/venv/bin/python backend/manage.py migrate
if [ "${AEGIS_DEMO:-yes}" = yes ]; then
    backend/venv/bin/python backend/manage.py seed
    if backend/venv/bin/python backend/manage.py import-pdf > /dev/null; then echo "Imported the test bank statement"; fi
fi

echo "Installing frontend packages..."
npm --prefix frontend ci --no-audit --no-fund --loglevel=error

echo
[ -n "${AEGIS_DEMO:-}" ] || echo "Setup complete. Start AEGIS with ./start.sh"
