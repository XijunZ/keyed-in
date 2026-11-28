"""Mock phone-calls page: the haulier's call log with a written record (transcript) of each call. Fictional.

How a transcript gets here:
  - With an ElevenLabs key in .env (ELEVENLABS_API_KEY) and a recorded call in static/calls/, the recording is sent
    to ElevenLabs speech-to-text and the text that comes back is stored. That is the one real outside service in
    this project besides the H agents.
  - Without a key, a stand-in transcript is stored and the page says so plainly. Nothing pretends to be speech-to-text.
Either way the agent then reads the page on screen, like a person would."""
import json
import os
import time
from datetime import datetime
from pathlib import Path

from flask import Blueprint, abort, redirect, render_template_string, request, session, url_for

import config
import db

bp = Blueprint("calls", __name__, url_prefix="/calls")
AUDIO_DIR = Path(__file__).parent / "static" / "calls"

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{{ title }} - Phone calls</title>
<style>
body{font-family:'Segoe UI',Helvetica,Arial,sans-serif;font-size:14px;background:#f1f5f2;margin:0;color:#17251d}
#top{background:#1d5c45;color:#fff;padding:10px 16px;font-size:17px}#top small{font-size:12px;color:#c8e6d9;margin-left:10px}
#nav{background:#fff;border-bottom:1px solid #c5d3cb;padding:7px 16px}#nav a{margin-right:16px;color:#1d5c45}
#main{background:#fff;margin:14px;padding:16px;border:1px solid #c5d3cb}
table.grid{border-collapse:collapse;width:100%}table.grid th,table.grid td{border-bottom:1px solid #dbe5df;padding:8px;text-align:left}
table.grid th{background:#eef4f0;font-size:12px}tr.new td{font-weight:bold;background:#f8fffb}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:#1d5c45;color:#fff}.tag.heard{background:#c5d3cb;color:#444}
.say{white-space:pre-wrap;border:1px solid #dbe5df;background:#fbfdfc;padding:14px;margin-top:10px;font-size:15px;line-height:1.55}
.how{margin-top:10px;font-size:12px;color:#4d6457;border-left:3px solid #1d5c45;padding-left:8px}.how.standin{border-color:#b46b00;color:#7a4a00}
input[type=text],input[type=password]{font-size:14px;padding:5px;width:260px;border:1px solid #777}
.btn{font-size:14px;padding:6px 14px;background:#eef4f0;border:1px solid #1d5c45;cursor:pointer;color:#17251d;text-decoration:none}
.err{background:#fde3e3;border:1px solid #b00;color:#900;padding:8px;margin-bottom:12px}#foot{margin:14px;color:#667;font-size:12px}
</style></head><body>
<div id="top">Phone calls <small>{{ haulier }} &middot; call log with written records{% if user %} &middot; signed in as {{ user }}{% endif %}</small></div>
{% if user %}<div id="nav"><a href="{{ url_for('calls.log') }}">Call log</a><a href="{{ url_for('calls.logout') }}">Sign out</a></div>{% endif %}
<div id="main">{{ body|safe }}</div>
<div id="foot">Fictional demo phone system with invented calls.</div></body></html>"""


def page(title, body_tpl, **ctx):
    user = session.get("calls_user")
    body = render_template_string(body_tpl, user=user, **ctx)
    return render_template_string(BASE, title=title, body=body, user=user, haulier=config.HAULIER_NAME)


@bp.before_request
def need_login():
    if request.endpoint == "calls.login":
        return None
    if session.get("calls_user") not in config.CALLS_USERS:
        return redirect(url_for("calls.login"))
    return None


@bp.route("/")
def home():
    return redirect(url_for("calls.log"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        user = request.form.get("username", "").strip().lower()
        acct = config.CALLS_USERS.get(user)
        if acct and request.form.get("password", "") == acct["password"]:
            session["calls_user"] = user
            return redirect(url_for("calls.log"))
        error = "Sign-in failed. Check the user name and password."
    return page("Sign in", """
<h2>Sign in to the phone system</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><p><label for="username">User name</label><br><input type="text" id="username" name="username" autofocus></p>
<p><label for="password">Password</label><br><input type="password" id="password" name="password"></p>
<p><button class="btn" type="submit">Sign in</button></p></form>""", error=error)


@bp.route("/logout")
def logout():
    session.pop("calls_user", None)
    return redirect(url_for("calls.login"))


def _when(ts):
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


@bp.route("/log")
def log():
    rows = db.q("SELECT * FROM calls ORDER BY received DESC")
    for c in rows:
        c["when"] = _when(c["received"])
    fresh = len([c for c in rows if not c["heard"]])
    return page("Call log", """
<h2>Call log</h2><p>{{ rows|length }} calls, {{ fresh }} new.</p>
<table class="grid"><tr><th></th><th>Caller</th><th>Number</th><th>When</th><th>Length</th><th></th></tr>
{% for c in rows %}<tr class="{{ 'new' if not c.heard }}"><td><span class="tag {{ 'heard' if c.heard }}">{{ 'heard' if c.heard else 'NEW' }}</span></td>
<td>{{ c.caller_name }}</td><td>{{ c.caller_number }}</td><td>{{ c.when }}</td><td>{{ c.seconds }} seconds</td>
<td><a href="{{ url_for('calls.call', cid=c.id) }}">Open {{ c.id }}</a></td></tr>
{% else %}<tr><td colspan="6">No calls yet.</td></tr>{% endfor %}</table>""", rows=rows, fresh=fresh)


@bp.route("/call/<cid>")
def call(cid):
    c = db.one("SELECT * FROM calls WHERE id=?", (cid,))
    if not c:
        abort(404)
    db.run("UPDATE calls SET heard=1 WHERE id=?", (cid,))   # opening a call marks it as heard
    return page(f"Call {cid}", """
<p><a class="btn" href="{{ url_for('calls.log') }}">Back to call log</a></p>
<table class="grid" style="width:auto"><tr><th>Call ID</th><td>{{ c.id }}</td></tr><tr><th>Caller</th><td>{{ c.caller_name }}</td></tr>
<tr><th>Number</th><td>{{ c.caller_number }}</td></tr><tr><th>When</th><td>{{ when }}</td></tr><tr><th>Length</th><td>{{ c.seconds }} seconds</td></tr></table>
{% if has_audio %}<h3>Recording</h3><audio controls preload="none" src="{{ url_for('static', filename='calls/' ~ c.audio) }}"></audio>
<div class="how">This is a made-up call, spoken by a computer voice (a standard ElevenLabs voice). No real person or company.</div>{% endif %}
<h3>What was said</h3><div class="say">{{ c.transcript }}</div>
{% if c.source == 'elevenlabs' %}<div class="how">Turned into text by ElevenLabs speech-to-text, from the recording above.</div>
{% else %}<div class="how standin">Stand-in written record: no speech-to-text key is set, so this text was not made from a recording.</div>{% endif %}""",
                c=c, when=_when(c["received"]), has_audio=bool(c["audio"]) and (AUDIO_DIR / c["audio"]).exists())


# --- Invented calls. `truth` is used ONLY by the practice runner (a script standing in for the agent). ---

CALLS = [
    {"caller_name": "Harbwick Tiles", "caller_number": "01632 960417", "seconds": 24, "audio": "call-harbwick-1.mp3",
     # A made-up call with the small mess real calls have: a greeting, a correction, a spelled-out reference.
     "script": ("Hi there, it's the despatch desk at Harbwick Tiles. Can I book a collection, please? It's seven "
                "pallets, sorry, eight pallets of bathroom tiles, from our yard at Harbwick Tiles in Kettering, on "
                "Monday the thirtieth of November at half past two in the afternoon. They're going to Lindrick "
                "Tile Studio in Stamford. Our order number is H T, four four nine one. Thanks, bye."),
     "truth": {"is_order": True, "customer_reference": "HT-4491", "collection_site": "Harbwick Tiles, Kettering",
               "delivery_site": "Lindrick Tile Studio, Stamford", "collection_date": "30/11/2026",
               "collection_time": "14:30", "pallets": "8", "goods": "Bathroom tiles"}},
]


def transcribe(audio_path):
    """Send a recorded call to ElevenLabs speech-to-text and return the text, or None if that is not possible.
    Only used when ELEVENLABS_API_KEY is set and the recording exists."""
    key = os.getenv("ELEVENLABS_API_KEY", "")
    if not key or not Path(audio_path).exists():
        return None
    try:
        import httpx
        with open(audio_path, "rb") as f:
            r = httpx.post(config.ELEVENLABS_STT_URL, headers={"xi-api-key": key},
                           data={"model_id": config.ELEVENLABS_STT_MODEL},
                           files={"file": (Path(audio_path).name, f, "audio/mpeg")}, timeout=60)
        if r.status_code != 200:
            return None
        return " ".join(str(r.json().get("text", "")).split()) or None
    except Exception:
        return None


def customer_phones():
    """Demo control: a customer rings with an order. Returns (call id, how the written record was made)."""
    n = db.one("SELECT COUNT(*) AS n FROM calls")["n"]
    c = CALLS[n % len(CALLS)]
    text = transcribe(AUDIO_DIR / c["audio"])
    source = "elevenlabs" if text else "stand-in"
    cid = f"C-{3001 + n}"
    db.run("INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?)",
           (cid, c["caller_name"], c["caller_number"], time.time(), c["seconds"], text or c["script"], source,
            c["audio"], 0, json.dumps(c["truth"])))
    return cid, source
