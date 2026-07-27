"""
Milc Group - The Dairy Connection Check
Server for Render. Serves the single page app, captures leads,
optionally emails the lead via Resend, and exposes an admin export.

Built for Milc Group by Navvai.
"""

import csv
import io
import json
import os
import time
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, request, send_from_directory

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(APP_DIR, "data"))
LEADS_PATH = os.path.join(DATA_DIR, "leads.json")

ADMIN_KEY = os.environ.get("ADMIN_KEY", "")
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
LEAD_FROM = os.environ.get("LEAD_FROM", "")          # e.g. "Milc Group <check@milcgroup.com>"
LEAD_NOTIFY_TO = os.environ.get("LEAD_NOTIFY_TO", "")  # e.g. "info@milcgroup.com"
BOOKING_URL = os.environ.get("BOOKING_URL", "https://www.milcgroup.com/")

os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__, static_folder=None)

# ---------------------------------------------------------------- rate limit
_HITS = {}
LIMIT_N = int(os.environ.get("RATE_LIMIT_N", "20"))
LIMIT_WINDOW = int(os.environ.get("RATE_LIMIT_WINDOW", "3600"))


def rate_limited(key):
    now = time.time()
    hits = [t for t in _HITS.get(key, []) if now - t < LIMIT_WINDOW]
    if len(hits) >= LIMIT_N:
        _HITS[key] = hits
        return True
    hits.append(now)
    _HITS[key] = hits
    return False


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return fwd.split(",")[0].strip() if fwd else (request.remote_addr or "unknown")


# ---------------------------------------------------------------- storage
def read_leads():
    try:
        with open(LEADS_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


def append_lead(record):
    leads = read_leads()
    leads.append(record)
    tmp = LEADS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(leads, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, LEADS_PATH)


# ---------------------------------------------------------------- email
def money(n):
    try:
        return "$" + format(int(round(float(n))), ",d")
    except Exception:
        return str(n)


def lead_email_html(d):
    return f"""<!doctype html><html><body style="margin:0;background:#F4F4F1;font-family:Roboto,Helvetica,Arial,sans-serif;color:#2B2B2B">
<div style="max-width:600px;margin:0 auto;background:#fff">
  <div style="background:#2B2B2B;color:#fff;padding:26px 28px">
    <div style="font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#C9DCB5">{d.get('reportName','Connection check')}</div>
    <div style="font-size:34px;font-weight:900;line-height:1.05;margin-top:10px">{d.get('verdict','')}</div>
    <div style="font-size:14px;color:#D6E3C8;margin-top:8px">Weakest area: {d.get('weakest','')} at {d.get('weakestScore','')} of 10</div>
  </div>
  <div style="padding:26px 28px">
    <p style="font-size:16px;margin:0 0 16px">Hello {d.get('first','')},</p>
    <p style="font-size:15px;line-height:1.6;margin:0 0 18px">Here is the short version of your connection check. Every figure below is computed from numbers you gave us, and the arithmetic is printed in the full report.</p>
    <table style="width:100%;border-collapse:collapse;font-size:15px">
      <tr><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;color:#77776F">Verdict</td><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;text-align:right;font-weight:700">{d.get('verdict','')}</td></tr>
      <tr><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;color:#77776F">Connection score</td><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;text-align:right;font-weight:700">{d.get('connection','')}%</td></tr>
      <tr><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;color:#77776F">Gaps found</td><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;text-align:right;font-weight:700">{d.get('gaps','')}</td></tr>
      <tr><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;color:#77776F">Cost of standing still</td><td style="padding:9px 0;border-bottom:1px solid #E2E2DC;text-align:right;font-weight:700">{money(d.get('costLow',0))} to {money(d.get('costHigh',0))} a year</td></tr>
      <tr><td style="padding:9px 0;color:#77776F">Your first move</td><td style="padding:9px 0;text-align:right;font-weight:700">{d.get('firstMove','')}</td></tr>
    </table>
    <p style="font-size:14px;line-height:1.6;color:#4A4A46;margin:20px 0 0">Built around the goal you gave us: <b>{d.get('goal','')}</b></p>
    <div style="margin:26px 0 6px"><a href="{BOOKING_URL}" style="display:inline-block;background:#57892A;color:#fff;text-decoration:none;font-weight:700;padding:15px 28px;border-radius:999px">Book the working session</a></div>
    <p style="font-size:13px;line-height:1.6;color:#77776F;margin:18px 0 0">Honest by design, even where it costs the sale. Every dollar figure is computed from numbers you supplied, scores come only from tapped answers, and no prices for Milc Group work appear anywhere.</p>
  </div>
  <div style="padding:18px 28px;background:#F4F4F1;font-size:12px;color:#77776F">Milc Group &middot; Software for every dairy</div>
</div></body></html>"""


def send_via_resend(to_addr, subject, html):
    if not (RESEND_API_KEY and LEAD_FROM):
        return False
    try:
        import urllib.request

        payload = json.dumps({"from": LEAD_FROM, "to": [to_addr], "subject": subject, "html": html}).encode()
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={"Authorization": "Bearer " + RESEND_API_KEY, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:  # never let email failure break the lead capture
        print("[resend] send failed:", exc, flush=True)
        return False


# ---------------------------------------------------------------- routes
@app.post("/api/lead")
def api_lead():
    if rate_limited(client_ip()):
        return jsonify({"ok": False, "error": "rate limited"}), 429

    d = request.get_json(silent=True) or {}
    email = str(d.get("email", "")).strip()
    if "@" not in email:
        return jsonify({"ok": False, "error": "email required"}), 400

    record = {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "first": str(d.get("first", ""))[:80],
        "last": str(d.get("last", ""))[:80],
        "company": str(d.get("company", ""))[:120],
        "email": email[:160],
        "lane": str(d.get("lane", ""))[:40],
        "role": str(d.get("role", ""))[:120],
        "verdict": str(d.get("verdict", ""))[:60],
        "weakest": str(d.get("weakest", ""))[:80],
        "weakestScore": d.get("weakestScore"),
        "connection": d.get("connection"),
        "gaps": d.get("gaps"),
        "costLow": d.get("costLow"),
        "costHigh": d.get("costHigh"),
        "costMid": d.get("costMid"),
        "goal": str(d.get("goal", ""))[:300],
        "firstMove": str(d.get("firstMove", ""))[:160],
        "ip": client_ip(),
    }

    # Render captures stdout, so the log is a durable second copy of every lead.
    print("[lead] " + json.dumps(record, ensure_ascii=False), flush=True)

    try:
        append_lead(record)
    except Exception as exc:
        print("[lead] store failed:", exc, flush=True)

    emailed = False
    if RESEND_API_KEY and LEAD_FROM:
        subject = f"Your {record['lane'] or 'connection'} check - {record['verdict']}"
        emailed = send_via_resend(email, subject, lead_email_html(d))
        if LEAD_NOTIFY_TO:
            body = (
                f"<p><b>New connection check completed.</b></p><pre style='font-family:monospace;font-size:13px'>"
                + json.dumps(record, ensure_ascii=False, indent=2)
                + "</pre>"
            )
            send_via_resend(LEAD_NOTIFY_TO, f"New lead: {record['first']} {record['last']} at {record['company']}", body)

    return jsonify({"ok": True, "emailed": emailed})


@app.post("/api/event")
def api_event():
    d = request.get_json(silent=True) or {}
    print("[event] " + json.dumps({"t": datetime.now(timezone.utc).isoformat(timespec="seconds"), **d}, ensure_ascii=False), flush=True)
    return jsonify({"ok": True})


def check_key():
    return ADMIN_KEY and request.args.get("key") == ADMIN_KEY


@app.get("/api/leads")
def api_leads():
    if not check_key():
        return jsonify({"ok": False, "error": "unauthorised"}), 401
    return jsonify({"ok": True, "count": len(read_leads()), "leads": read_leads()})


@app.get("/api/leads.csv")
def api_leads_csv():
    if not check_key():
        return Response("unauthorised", status=401, mimetype="text/plain")
    cols = [
        "date", "first", "last", "company", "email", "lane", "role",
        "verdict", "weakestScore", "weakest", "connection", "gaps",
        "costLow", "costHigh", "costMid", "firstMove", "goal",
    ]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for row in read_leads():
        w.writerow(row)
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=milc-connection-check-leads.csv"},
    )


@app.get("/healthz")
def healthz():
    return jsonify({
        "ok": True,
        "leads": len(read_leads()),
        "email_configured": bool(RESEND_API_KEY and LEAD_FROM),
        "admin_key_set": bool(ADMIN_KEY),
        "data_dir": DATA_DIR,
    })


@app.get("/")
def index():
    return send_from_directory(APP_DIR, "index.html")


@app.get("/<path:path>")
def static_files(path):
    full = os.path.join(APP_DIR, path)
    if os.path.isfile(full) and not path.startswith(("server.py", "data/", ".")):
        return send_from_directory(APP_DIR, path)
    return send_from_directory(APP_DIR, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), debug=False)
