# Deployment

To run AEGIS on your own computer, use `./install.sh` and skip this page. This is for a server that other people reach.

AEGIS is three processes, an API, a pipeline worker and a website, with the first and last behind one HTTPS proxy. These steps are for a Linux server with Python 3.11+, Node.js 20.9+ and nginx. They haven't been run on a live server yet, so try them on a staging machine first.

## Before you start

- **Don't run `setup.sh` or `manage.py seed` on a public server.** They create accounts with public passwords.
- `testpdf.pdf` is test data. Leave it off the server.

## 1. Settings

Create `.env` in the project root, readable only by the account that runs AEGIS:

```
JWT_SECRET=<output of: openssl rand -hex 32>
DATABASE_URL=postgresql://user:password@host:5432/aegis
BACKEND_CORS_ORIGINS=["https://aegis.example.com"]
ACCESS_TOKEN_EXPIRE_MINUTES=480
REQUIRE_TWO_STEP=true
```

SQLite is fine for one small server. Use Postgres for more than one API process or machine.

## 2. API

```bash
python3 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt
backend/venv/bin/python backend/manage.py migrate
backend/venv/bin/python backend/manage.py create-admin
backend/venv/bin/python backend/manage.py update-sanctions
```

The last command downloads the sanctions lists; the pipeline then updates them daily. If the only admin is locked out, run `manage.py reset-two-step USERNAME`.

Create the other accounts from the Users page. Run the API with systemd:

```ini
[Service]
User=aegis
WorkingDirectory=/opt/aegis/backend
ExecStart=/opt/aegis/backend/venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 3002
Restart=always

[Install]
WantedBy=multi-user.target
```

Add a second service for the automatic pipeline, the same except for this line. Run only one:

```ini
ExecStart=/opt/aegis/backend/venv/bin/python manage.py work
```

Limit who can write to the inbox folder (`INBOX_DIR`), because AEGIS imports whatever lands there. For email reminders, set the `SMTP_` values listed in [Architecture](ARCHITECTURE.md#settings).

## 3. Website

The API address is fixed when the site is built. A variable set in the shell overrides `frontend/.env.local`.

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=https://aegis.example.com/api npm run build
npx next start -H 127.0.0.1 -p 3000
```

Run the last command as another systemd service.

## 4. HTTPS

```nginx
server {
    listen 443 ssl;
    server_name aegis.example.com;
    ssl_certificate     /etc/letsencrypt/live/aegis.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/aegis.example.com/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000" always;

    location /api/ {
        proxy_pass http://127.0.0.1:3002;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $remote_addr;  # sign-in limits count failures per address
    }
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
    }
}
```

## Product page on GitHub Pages

`.github/workflows/pages.yml` publishes the product page alone on each push to `main` that changes `frontend/`. Turn it on once: **Settings > Pages > Source > GitHub Actions**. The signed-in app isn't published there.

## Look after it

- **Health:** `curl http://127.0.0.1:3002/healthz` on the server returns `{"status":"ok"}`.
- **Backup:** `pg_dump "$DATABASE_URL" > aegis.sql`, or `sqlite3 backend/aegis.db ".backup aegis-backup.db"`.
- **Update:** back up, pull the new version, repeat the install, migrate and build commands, then restart all three services.
- **Country lists:** update `backend/app/services/country_risk.py` after each FATF meeting in February, June and October.
- **Still missing:** single sign-on, an outside security test, and a limit on ordinary requests. Failed sign-ins are limited.
