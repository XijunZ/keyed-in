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
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="{{ url_for('static', filename='mock-calls.css') }}"></head><body class="{{ 'in' if user else 'anon' }}">
<div id="top"><span class="mark"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z"/></svg></span>Phone calls <small>{{ haulier }} &middot; call log with written records{% if user %} &middot; signed in as {{ user }}{% endif %}</small>{% if user %}<span class="decor avatar me" aria-hidden="true">{{ user[:1]|upper }}</span>{% endif %}</div>
{% if user %}<div id="nav"><a href="{{ url_for('calls.log') }}"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z"/></svg>Call log</a><span class="decor railitem" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="6" cy="12" r="4"/><circle cx="18" cy="12" r="4"/><path d="M6 16h12"/></svg></span><span class="decor railitem" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg></span><a href="{{ url_for('calls.logout') }}">Sign out</a></div>{% endif %}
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
<div class="card signin"><h2>Sign in to the phone system</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><p><label for="username">User name</label><br><input type="text" id="username" name="username" autofocus></p>
<p><label for="password">Password</label><br><input type="password" id="password" name="password"></p>
<p><button class="btn" type="submit">Sign in</button></p></form></div>""", error=error)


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
<div class="card list"><table class="grid"><tr><th></th><th>Caller</th><th>Number</th><th>When</th><th>Length</th><th></th></tr>
{% for c in rows %}<tr class="{{ 'new' if not c.heard }}"><td><span class="tag {{ 'heard' if c.heard }}">{{ 'heard' if c.heard else 'NEW' }}</span></td>
<td><span class="decor dir" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6L7 17"/><path d="M7 8v9h9"/></svg></span><span class="decor avatar" aria-hidden="true">{{ c.caller_name[:1] }}</span>{{ c.caller_name }}</td><td>{{ c.caller_number }}</td><td>{{ c.when }}</td><td>{{ c.seconds }} seconds</td>
<td><a href="{{ url_for('calls.call', cid=c.id) }}">Open {{ c.id }}</a></td></tr>
{% else %}<tr><td colspan="6">No calls yet.</td></tr>{% endfor %}</table></div>""", rows=rows, fresh=fresh)


@bp.route("/call/<cid>")
def call(cid):
    c = db.one("SELECT * FROM calls WHERE id=?", (cid,))
    if not c:
        abort(404)
    db.run("UPDATE calls SET heard=1 WHERE id=?", (cid,))   # opening a call marks it as heard
    return page(f"Call {cid}", """
<p><a class="btn" href="{{ url_for('calls.log') }}">Back to call log</a></p>
<div class="card details"><span class="decor avatar big" aria-hidden="true">{{ c.caller_name[:1] }}</span><table class="grid" style="width:auto"><tr><th>Call ID</th><td>{{ c.id }}</td></tr><tr><th>Caller</th><td>{{ c.caller_name }}</td></tr>
<tr><th>Number</th><td>{{ c.caller_number }}</td></tr><tr><th>When</th><td>{{ when }}</td></tr><tr><th>Length</th><td>{{ c.seconds }} seconds</td></tr></table></div>
{% if has_audio %}<div class="card player"><h3><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 10v4M7 6v12M11 3v18M15 8v8M19 5v14M23 10v4"/></svg>Recording</h3><svg class="decor wave" aria-hidden="true" width="720" height="44" viewBox="0 0 720 44" preserveAspectRatio="none">{% for i in range(72) %}{% set h = [8,20,32,16,40,24,10,28,42,18,34,12,26,38,14,30][(i * 7) % 16] %}<rect x="{{ i * 10 + 2 }}" y="{{ 22 - h / 2 }}" width="5" height="{{ h }}" rx="2.5"/>{% endfor %}</svg><audio controls preload="none" src="{{ url_for('static', filename='calls/' ~ c.audio) }}"></audio>
<div class="how">This is a made-up call, spoken by a computer voice (a standard ElevenLabs voice). No real person or company.</div></div>{% endif %}
<div class="card transcript"><h3><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 3h10l4 4v14H5z"/><path d="M9 11h6M9 15h6"/></svg>What was said</h3><div class="turn"><span class="decor avatar" aria-hidden="true">{{ c.caller_name[:1] }}</span><div class="say">{{ c.transcript }}</div></div>
{% if c.source == 'elevenlabs' %}<div class="how">Turned into text by ElevenLabs speech-to-text, from the recording above.</div>
{% else %}<div class="how standin">Stand-in written record: no speech-to-text key is set, so this text was not made from a recording.</div>{% endif %}</div>""",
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
