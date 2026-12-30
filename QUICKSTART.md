# Quick start

To install AEGIS so it runs by itself, use `./install.sh` ([details](README.md#install-it)). The steps below only try it out.

You need Python 3.11+ and Node.js 20.9+.

```bash
./setup.sh
```

```bash
./start.sh
```

Open <http://localhost:3000> and sign in as `analyst1` / `analyst123`.

## Try the whole flow

1. Open **Cases** and choose **New case**. Link a customer.
2. Open the case and choose **Generate report**.
3. On the report, choose **Check coverage** to see the grade and the gaps. **Edit** saves a new version.
4. Sign out, then sign in as `admin` / `admin123`. Open **Approvals**, read the report and approve it.
5. Open **Audit trail** to see each step recorded.

To see AEGIS do this by itself, drop a CSV into `inbox/`. The [README](README.md#let-it-run-by-itself) shows the format.

## If something goes wrong

| Message | What to do |
|---|---|
| Python 3.11+ is required | Run `PYTHON=/path/to/python3.12 ./setup.sh` |
| Port 3000 or 3002 is already in use | Run `./stop.sh`. If it's another program, close that program |
| Run ./setup.sh first | Setup hasn't finished in this folder yet |
| JWT_SECRET must be a private value | Delete the `JWT_SECRET` line from `.env`, or set a random value of 16 or more characters |

## Set up by hand

```bash
python3 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt
backend/venv/bin/python backend/manage.py migrate
backend/venv/bin/python backend/manage.py seed
backend/venv/bin/python backend/manage.py import-pdf
npm --prefix frontend ci
```
