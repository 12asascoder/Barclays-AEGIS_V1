#!/bin/bash
# Runs the AEGIS API and web app together. Ctrl+C or ./stop.sh ends both.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

[ -x backend/venv/bin/python ] && [ -d frontend/node_modules ] || { echo "Run ./setup.sh first."; exit 1; }
for port in 3000 3002; do
    if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
        echo "Port $port is already in use. If that is AEGIS, run ./stop.sh; otherwise close that program."
        exit 1
    fi
done

backend/venv/bin/python backend/manage.py migrate || exit 1

mkdir -p .run
trap 'kill $(cat .run/*.pid) 2>/dev/null; rm -f .run/*.pid' EXIT
trap 'exit 0' INT TERM

(cd backend && exec venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 3002) & echo $! > .run/backend.pid
(cd backend && exec venv/bin/python manage.py work) & echo $! > .run/pipeline.pid
(cd frontend && exec node node_modules/next/dist/bin/next dev -p 3000) & echo $! > .run/frontend.pid

echo
echo "AEGIS      http://localhost:3000"
echo "API docs   http://localhost:3002/docs"
echo "Sign in    admin / admin123, analyst1 / analyst123, auditor1 / auditor123"
echo
wait
