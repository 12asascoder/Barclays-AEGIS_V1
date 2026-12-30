#!/bin/bash
# Installs AEGIS on this computer as background services that start when you sign in and restart if they stop.
#
#   ./install.sh                Install, or update an earlier install (its data is kept)
#   ./install.sh --no-demo      Install without demo data; asks for your admin account
#   ./install.sh --sanctions    Also download the UN, US and UK sanctions lists without asking
#   ./install.sh --remove       Stop AEGIS and remove the services. Your data stays in ~/AEGIS
set -e
SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${AEGIS_HOME:-$HOME/AEGIS}"
PARTS="api pipeline web"

DEMO=yes; SANCTIONS=ask; REMOVE=no
for a in "$@"; do case "$a" in
    --no-demo) DEMO=no ;; --sanctions) SANCTIONS=yes ;; --remove) REMOVE=yes ;;
    *) sed -n '2,7p' "$0"; exit 1 ;;
esac; done

case "$(uname)" in
    Darwin) UNITS="${AEGIS_UNITS:-$HOME/Library/LaunchAgents}" ;;
    Linux)  UNITS="${AEGIS_UNITS:-$HOME/.config/systemd/user}"; command -v systemctl >/dev/null || { echo "This Linux has no systemd. See DEPLOYMENT.md."; exit 1; } ;;
    *) echo "The installer supports macOS and Linux."; exit 1 ;;
esac

stop_services() {
    for p in $PARTS; do
        if [ "$(uname)" = Darwin ]; then
            launchctl bootout "gui/$(id -u)/com.aegis.$p" 2>/dev/null || true
            # bootout returns before the program has ended
            for _ in $(seq 40); do launchctl print "gui/$(id -u)/com.aegis.$p" >/dev/null 2>&1 || break; sleep 0.5; done
        else
            systemctl --user disable --now "aegis-$p" 2>/dev/null || true
        fi
    done
}

if [ $REMOVE = yes ]; then
    stop_services
    for p in $PARTS; do rm -f "$UNITS/com.aegis.$p.plist" "$UNITS/aegis-$p.service"; done
    echo "AEGIS no longer runs on this computer. Its data is still in $HOME_DIR; delete that folder if you don't need it."
    exit 0
fi

stop_services
for port in 3000 3002; do
    if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
        echo "Port $port is in use. If that is ./start.sh, run ./stop.sh; otherwise close that program."; exit 1
    fi
done

echo "Copying AEGIS to $HOME_DIR..."
mkdir -p "$HOME_DIR/backend" "$HOME_DIR/logs" "$UNITS"
if [ "$SOURCE" != "$(cd "$HOME_DIR" && pwd)" ]; then
    rsync -a --delete --exclude /.git --exclude /.env --exclude /inbox --exclude /logs --exclude /backups --exclude /.run --exclude /backend/venv \
        --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude node_modules --exclude .next --exclude out --exclude .pages "$SOURCE/" "$HOME_DIR/"
    # A first install carries over the settings and data you already have here
    if [ $DEMO = yes ] && [ ! -f "$HOME_DIR/.env" ]; then
        [ -f "$SOURCE/.env" ] && install -m 600 "$SOURCE/.env" "$HOME_DIR/.env"
        [ -f "$SOURCE/backend/aegis.db" ] && [ ! -f "$HOME_DIR/backend/aegis.db" ] &&
            python3 -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' "$SOURCE/backend/aegis.db" "$HOME_DIR/backend/aegis.db"
    fi
fi
cd "$HOME_DIR"

FIRST=yes
if [ -f backend/aegis.db ]; then
    FIRST=no
    mkdir -p backups
    python3 -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' backend/aegis.db "backups/aegis-$(date +%Y%m%d-%H%M%S).db"
fi
AEGIS_DEMO=$([ $FIRST$DEMO = yesyes ] && echo yes || echo no) ./setup.sh
chmod 600 backend/*.db 2>/dev/null || true
[ $FIRST$DEMO = yesno ] && { echo "Create your admin account:"; backend/venv/bin/python backend/manage.py create-admin; }

echo "Building the website..."
(cd frontend && node node_modules/next/dist/bin/next build > ../logs/build.log 2>&1) || { echo "The website could not be built. See $HOME_DIR/logs/build.log"; exit 1; }

if [ $SANCTIONS = ask ] && [ -t 0 ]; then
    read -r -p "Download the UN, US and UK sanctions lists (about 60 MB) and update them daily? [Y/n] " answer
    case "$answer" in [Nn]*) ;; *) SANCTIONS=yes ;; esac
fi
[ $SANCTIONS = yes ] && { backend/venv/bin/python backend/manage.py update-sanctions || echo "Some lists are missing. AEGIS tries again every hour."; }

echo "Starting the services..."
backend/venv/bin/python - "$HOME_DIR" "$UNITS" "$(command -v node)" <<'PY'
import plistlib, sys
from pathlib import Path

home, units, node = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
python = str(home / "backend/venv/bin/python")
parts = {
    "api": ("backend", [python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "3002"]),
    "pipeline": ("backend", [python, "manage.py", "work"]),
    "web": ("frontend", [node, "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3000"]),
}
for name, (folder, command) in parts.items():
    log = str(home / "logs" / f"{name}.log")
    if sys.platform == "darwin":
        (units / f"com.aegis.{name}.plist").write_bytes(plistlib.dumps({
            "Label": f"com.aegis.{name}", "ProgramArguments": command, "WorkingDirectory": str(home / folder), "RunAtLoad": True, "KeepAlive": True,
            "ThrottleInterval": 10, "StandardOutPath": log, "StandardErrorPath": log, "EnvironmentVariables": {"DESKTOP_REMINDERS": "true", "PYTHONUNBUFFERED": "1"}}))
    else:
        quoted = " ".join('"' + c.replace("%", "%%") + '"' for c in command)
        (units / f"aegis-{name}.service").write_text(
            f"[Unit]\nDescription=AEGIS {name}\n\n[Service]\nWorkingDirectory={home / folder}\nExecStart={quoted}\nEnvironment=DESKTOP_REMINDERS=true PYTHONUNBUFFERED=1\n"
            f"Restart=always\nRestartSec=10\nStandardOutput=append:{log}\nStandardError=append:{log}\n\n[Install]\nWantedBy=default.target\n")
PY
if [ "$(uname)" = Darwin ]; then
    for p in $PARTS; do launchctl bootstrap "gui/$(id -u)" "$UNITS/com.aegis.$p.plist"; done
else
    systemctl --user daemon-reload
    for p in $PARTS; do systemctl --user enable --now "aegis-$p"; done
fi

for _ in $(seq 60); do
    curl -sf http://127.0.0.1:3002/healthz >/dev/null && curl -sf http://127.0.0.1:3000/login >/dev/null && ready=yes && break
    sleep 1
done
[ "${ready:-}" = yes ] || { echo "AEGIS was installed but isn't answering yet. Look in $HOME_DIR/logs"; exit 1; }
mkdir -p inbox
echo
echo "AEGIS is installed and running. It starts by itself when you sign in."
echo "Open it          http://localhost:3000"
echo "Add transactions drop CSV files into $HOME_DIR/inbox"
echo "Remove it        ./install.sh --remove"
