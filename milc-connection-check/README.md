# The Dairy Connection Check

A free lead magnet web app for Milc Group. Two lanes (dairy producers and the advisers who serve them), a ten question check, an email gate, and a six part report where every score comes from a tapped answer and every dollar figure is computed from the reader's own numbers.

Built for Milc Group by Navvai.

---

## What is in this repo

| File | What it is |
| --- | --- |
| `index.html` | The entire app. HTML, CSS, JS and every SVG in one file, no build step, no dependencies. Open it locally and it works. |
| `server.py` | Flask server. Serves the app, captures leads, optionally emails the report, exposes an admin export. |
| `requirements.txt` | Two packages. Flask and gunicorn. |
| `render.yaml` | Render Blueprint. Point Render at the repo and it configures itself. |
| `.gitignore` | Keeps `data/` and local junk out of the repo. |

Everything sits at the repo root deliberately, so there is no Root Directory setting to remember in Render.

---

## Two ways to deploy. Pick one.

### Option A: static site. Five minutes, no lead capture.

Use this if you want a live URL today to send to Michel, and you are happy that the check runs but nothing is stored.

1. Push this repo to GitHub.
2. In Render: **New → Static Site**, connect the repo.
3. Build command: leave empty. Publish directory: `.`
4. Deploy.

The app detects that there is no server behind it and says so on screen: nothing is sent, nothing is stored, use Download or Email me this report to keep a copy. It never claims a feature it does not have.

### Option B: web service. The real one, with lead capture and email.

1. Push this repo to GitHub.
2. In Render: **New → Blueprint**, point it at the repo. Render reads `render.yaml` and creates the service.
3. Set the environment variables below.
4. Deploy.

If you would rather not use the Blueprint, create a **Web Service** by hand with:

- Runtime: **Python 3**
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn server:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60`
- Health check path: `/healthz`

---

## Environment variables

| Variable | Required | What it does |
| --- | --- | --- |
| `ADMIN_KEY` | For the export | Protects `/api/leads` and `/api/leads.csv`. Render generates one if you use the Blueprint. |
| `DATA_DIR` | With a disk | Where `leads.json` is written. Set to `/var/data` if you attach a disk. Defaults to `./data`. |
| `RESEND_API_KEY` | For email | From resend.com. Leave unset and lead capture still works. |
| `LEAD_FROM` | For email | The sender, e.g. `Milc Group <check@milcgroup.com>`. The domain must be verified in Resend. |
| `LEAD_NOTIFY_TO` | For email | Where the internal copy of each lead goes, e.g. `info@milcgroup.com`. |
| `BOOKING_URL` | Optional | Where the button in the emailed report points. Defaults to milcgroup.com. |
| `RATE_LIMIT_N` | Optional | Submissions per IP per window. Default 20. |
| `RATE_LIMIT_WINDOW` | Optional | The window in seconds. Default 3600. |

**Email setup, in order:** create a Resend account, add and verify `milcgroup.com` (DKIM and SPF records at your DNS provider), create an API key, then set `RESEND_API_KEY`, `LEAD_FROM` and `LEAD_NOTIFY_TO` in Render and redeploy. Until all three are set the app tells the reader plainly that email is not switched on, rather than pretending it sent something.

---

## One thing to know about storage on Render

Render's filesystem is wiped on every deploy unless a disk is attached, and **disks need a paid plan**.

- **Paid plan:** keep the `disk` block in `render.yaml` and `DATA_DIR=/var/data`. `leads.json` survives deploys.
- **Free plan:** delete the `disk` block and the `DATA_DIR` variable. `leads.json` will be wiped on each deploy.

Either way every lead is also printed to stdout, so it is in the Render logs permanently, and if email is configured a copy lands in `LEAD_NOTIFY_TO`. The email is the record that actually matters. Treat the JSON file as a convenience.

---

## Getting the leads out

```
https://YOUR-APP.onrender.com/api/leads.csv?key=YOUR_ADMIN_KEY   # spreadsheet
https://YOUR-APP.onrender.com/api/leads?key=YOUR_ADMIN_KEY       # raw JSON
https://YOUR-APP.onrender.com/healthz                            # is email configured, how many leads
```

CSV columns: date, first, last, company, email, lane, role, verdict, weakestScore, weakest, connection, gaps, costLow, costHigh, costMid, firstMove, goal.

`/healthz` is the fastest way to confirm a deploy is healthy and to check whether email is actually switched on.

---

## Running it locally

```bash
pip install -r requirements.txt
ADMIN_KEY=local python3 server.py
# http://localhost:8000
```

Or just double click `index.html`. Without a server it runs the check in full and tells the reader nothing was stored.

---

## Custom domain

In Render: **Settings → Custom Domains**, add something like `check.milcgroup.com`, then add the CNAME Render gives you at your DNS provider. TLS is issued automatically.

---

## Making changes

Everything is in `index.html`. The parts you will want most often:

- **Question wording, options and scores:** the `PRODUCER` and `ADVISER` objects near the top. Each scored option carries its own `score`; each grid column carries a `score` and a `colour`.
- **What each gap means:** the `hurts` and `good` strings on every grid row and every scored question.
- **Modules and their descriptions:** the `MODULES` object.
- **Verdict bands and what they mean:** the `bands` array in each lane.
- **The 20 minute walkthrough:** the `STOPS` array.

There is no build step. Edit the file, commit, push. Render redeploys on push because `autoDeploy` is on.

---

## Before sending the link to anyone

- Click through both lanes end to end on a phone as well as a laptop.
- Check `/healthz` shows `email_configured: true` if you expect email to work.
- Submit one test lead and confirm it appears in `/api/leads.csv`.
- Read one report cold, as if it had been forwarded to you with no context.
