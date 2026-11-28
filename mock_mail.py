"""Mock shared orders mailbox (webmail): where customers email their orders. Fictional. The agent reads it on
screen, the way a person would: sign in, open each unread message, read it."""
import json
import time
from datetime import datetime, timedelta

from flask import Blueprint, abort, redirect, render_template_string, request, session, url_for

import config
import db

bp = Blueprint("mail", __name__, url_prefix="/mail")

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{{ title }} - Orders mailbox</title>
<style>
body{font-family:Arial,Helvetica,sans-serif;font-size:14px;background:#eef1f4;margin:0;color:#1d2733}
#top{background:#3b3f8f;color:#fff;padding:10px 16px;font-size:17px}#top small{font-size:12px;color:#cfd2f5;margin-left:10px}
#nav{background:#fff;border-bottom:1px solid #c9ced6;padding:7px 16px}#nav a{margin-right:16px;color:#3b3f8f}
#main{background:#fff;margin:14px;padding:16px;border:1px solid #c9ced6}
table.grid{border-collapse:collapse;width:100%}table.grid th,table.grid td{border-bottom:1px solid #dde1e7;padding:8px;text-align:left}
table.grid th{background:#f3f4f8;font-size:12px}tr.unread td{font-weight:bold;background:#fbfbff}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:#3b3f8f;color:#fff}
.tag.read{background:#c9ced6;color:#444}
.msg{white-space:pre-wrap;border:1px solid #dde1e7;background:#fcfcfd;padding:14px;margin-top:10px;font-size:15px;line-height:1.5}
input[type=text],input[type=password]{font-size:14px;padding:5px;width:260px;border:1px solid #777}
.btn{font-size:14px;padding:6px 14px;background:#f3f4f8;border:1px solid #3b3f8f;cursor:pointer;color:#1d2733;text-decoration:none}
.err{background:#fde3e3;border:1px solid #b00;color:#900;padding:8px;margin-bottom:12px}
.okmsg{background:#d5efd0;border:1px solid #2a7a2a;color:#1c5a1c;padding:8px;margin-bottom:12px}
textarea{font:inherit;font-size:14px;padding:6px;width:640px;height:150px;border:1px solid #777}input.wide{width:640px}
#foot{margin:14px;color:#667;font-size:12px}
</style></head><body>
<div id="top">Orders mailbox <small>{{ haulier }} &middot; webmail{% if user %} &middot; signed in as {{ user }}{% endif %}</small></div>
{% if user %}<div id="nav"><a href="{{ url_for('mail.inbox') }}">Inbox</a><a href="{{ url_for('mail.sent') }}">Sent</a>{% if can_send %}<a href="{{ url_for('mail.compose') }}">New message</a>{% endif %}<a href="{{ url_for('mail.logout') }}">Sign out</a></div>{% endif %}
<div id="main">{{ body|safe }}</div>
<div id="foot">Fictional demo mailbox with invented messages.</div></body></html>"""


def page(title, body_tpl, **ctx):
    user = session.get("mail_user")
    can_send = config.MAIL_USERS.get(user, {}).get("role") == "send"
    body = render_template_string(body_tpl, user=user, can_send=can_send, **ctx)
    return render_template_string(BASE, title=title, body=body, user=user, can_send=can_send,
                                  haulier=config.HAULIER_NAME)


@bp.before_request
def need_login():
    if request.endpoint == "mail.login":
        return None
    if session.get("mail_user") not in config.MAIL_USERS:
        return redirect(url_for("mail.login"))
    return None


@bp.route("/")
def home():
    return redirect(url_for("mail.inbox"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        user = request.form.get("username", "").strip().lower()
        acct = config.MAIL_USERS.get(user)
        if acct and request.form.get("password", "") == acct["password"]:
            session["mail_user"] = user
            target = request.values.get("next", "")
            ok = target.startswith("/mail/") and "//" not in target[1:]
            return redirect(target if ok else url_for("mail.inbox"))
        error = "Sign-in failed. Check the mailbox name and password."
    return page("Sign in", """
<h2>Sign in to the orders mailbox</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><input type="hidden" name="next" value="{{ next }}"><p><label for="username">Mailbox name</label><br><input type="text" id="username" name="username" autofocus></p>
<p><label for="password">Password</label><br><input type="password" id="password" name="password"></p>
<p><button class="btn" type="submit">Sign in</button></p></form>""", error=error, next=request.values.get("next", ""))


@bp.route("/logout")
def logout():
    session.pop("mail_user", None)
    return redirect(url_for("mail.login"))


def _when(ts):
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


@bp.route("/inbox")
def inbox():
    rows = db.q("SELECT * FROM mail_messages ORDER BY received DESC")
    for m in rows:
        m["when"] = _when(m["received"])
    unread = len([m for m in rows if m["unread"]])
    return page("Inbox", """
<h2>Inbox</h2><p>{{ rows|length }} messages, {{ unread }} unread.</p>
<table class="grid"><tr><th></th><th>From</th><th>Subject</th><th>Received</th><th></th></tr>
{% for m in rows %}<tr class="{{ 'unread' if m.unread }}"><td><span class="tag {{ '' if m.unread else 'read' }}">{{ 'UNREAD' if m.unread else 'read' }}</span></td>
<td>{{ m.sender_name }}</td><td>{{ m.subject }}</td><td>{{ m.when }}</td>
<td><a href="{{ url_for('mail.message', mid=m.id) }}">Open {{ m.id }}</a></td></tr>
{% else %}<tr><td colspan="5">No messages.</td></tr>{% endfor %}</table>""", rows=rows, unread=unread)


@bp.route("/message/<mid>")
def message(mid):
    m = db.one("SELECT * FROM mail_messages WHERE id=?", (mid,))
    if not m:
        abort(404)
    db.run("UPDATE mail_messages SET unread=0 WHERE id=?", (mid,))   # opening a message marks it as read
    return page(m["subject"], """
<p><a class="btn" href="{{ url_for('mail.inbox') }}">Back to inbox</a></p>
<table class="grid" style="width:auto"><tr><th>Message ID</th><td>{{ m.id }}</td></tr><tr><th>From</th><td>{{ m.sender_name }} &lt;{{ m.sender_addr }}&gt;</td></tr>
<tr><th>Subject</th><td>{{ m.subject }}</td></tr><tr><th>Received</th><td>{{ when }}</td></tr></table>
<div class="msg">{{ m.body }}</div>""", m=m, when=_when(m["received"]))


def _squash(text):
    return " ".join(str(text or "").split()).casefold()


@bp.route("/compose", methods=["GET", "POST"])
def compose():
    """Write and send a message. This outbox only sends a message that a person has approved on the dispatch
    board, word for word: anything else is refused. (That is how 'nothing goes to a customer without a yes' is
    enforced by the tool itself, not by the agent's good behaviour.)"""
    if config.MAIL_USERS.get(session.get("mail_user"), {}).get("role") != "send":
        abort(403)
    error, values = "", {"to": "", "subject": "", "body": ""}
    if request.method == "POST":
        values = {k: request.form.get(k, "") for k in values}
        if not all(_squash(v) for v in values.values()):
            error = "Fill in To, Subject and Message."
        else:
            approved = [r for r in db.q("SELECT * FROM replies WHERE kind='email' AND status IN ('approved','sending')")
                        if _squash(r["to_addr"]) == _squash(values["to"]) and _squash(r["subject"]) == _squash(values["subject"])
                        and _squash(r["body"]) == _squash(values["body"])]
            if not approved:
                error = ("Not sent. This outbox only sends messages approved on the dispatch board, and this one "
                         "does not match an approved message word for word.")
            else:
                n = db.one("SELECT COUNT(*) AS n FROM mail_sent")["n"]
                sid = f"S-{2001 + n}"
                db.run("INSERT INTO mail_sent VALUES (?,?,?,?,?,?)", (sid, " ".join(values["to"].split()),
                                                                     " ".join(values["subject"].split()),
                                                                     " ".join(values["body"].split()), time.time(),
                                                                     session["mail_user"]))
                return redirect(url_for("mail.sent", done=sid))
    return page("New message", """
<h2>New message</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><p><label for="to">To</label><br><input class="wide" type="text" id="to" name="to" value="{{ values.to }}"></p>
<p><label for="subject">Subject</label><br><input class="wide" type="text" id="subject" name="subject" value="{{ values.subject }}"></p>
<p><label for="body">Message</label><br><textarea id="body" name="body">{{ values.body }}</textarea></p>
<p><button class="btn" type="submit">Send message</button> <a href="{{ url_for('mail.inbox') }}">Cancel</a></p></form>""",
                error=error, values=values)


@bp.route("/sent")
def sent():
    rows = db.q("SELECT * FROM mail_sent ORDER BY sent DESC")
    for m in rows:
        m["when"] = _when(m["sent"])
    return page("Sent", """
{% if done %}<div class="okmsg">Message {{ done }} sent.</div>{% endif %}
<h2>Sent</h2><p>{{ rows|length }} messages sent.</p>
<table class="grid"><tr><th>Message ID</th><th>To</th><th>Subject</th><th>Sent</th><th></th></tr>
{% for m in rows %}<tr><td>{{ m.id }}</td><td>{{ m.to_addr }}</td><td>{{ m.subject }}</td><td>{{ m.when }}</td>
<td><a href="{{ url_for('mail.sent_message', sid=m.id) }}">Open {{ m.id }}</a></td></tr>
{% else %}<tr><td colspan="5">Nothing sent yet.</td></tr>{% endfor %}</table>""", rows=rows, done=request.args.get("done", ""))


@bp.route("/sent/<sid>")
def sent_message(sid):
    m = db.one("SELECT * FROM mail_sent WHERE id=?", (sid,))
    if not m:
        abort(404)
    return page(m["subject"], """
<p><a class="btn" href="{{ url_for('mail.sent') }}">Back to sent</a></p>
<table class="grid" style="width:auto"><tr><th>Message ID</th><td>{{ m.id }}</td></tr><tr><th>To</th><td>{{ m.to_addr }}</td></tr>
<tr><th>Subject</th><td>{{ m.subject }}</td></tr><tr><th>Sent</th><td>{{ when }}</td></tr></table>
<div class="msg">{{ m.body }}</div>""", m=m, when=_when(m["sent"]))


# --- Invented messages. `truth` is used ONLY by the practice runner (a script standing in for the agent):
# --- the live agent never sees it and has to read the free text like a person.

def _day(offset):
    return (datetime.now() + timedelta(days=offset)).strftime("%d/%m/%Y")


def seed_messages():
    return [
        ("M-1001", "Harbwick Tiles", "despatch@harbwick-tiles.example", "Collection please, our PO HT-4471",
         f"Hello Brindlecote,\n\nPlease can you collect 6 pallets of floor tiles from our yard at Harbwick Tiles, "
         f"Kettering on {_day(2)} at 08:30.\nThey need to go to Dunmore Builders Merchants, Bedford.\n"
         f"Our purchase order number is HT-4471.\n\nMany thanks,\nDespatch desk, Harbwick Tiles",
         {"is_order": True, "customer_reference": "HT-4471", "collection_site": "Harbwick Tiles, Kettering",
          "delivery_site": "Dunmore Builders Merchants, Bedford", "collection_date": _day(2),
          "collection_time": "08:30", "pallets": "6", "goods": "Floor tiles"}),
        ("M-1002", "Quillmoor Print", "accounts@quillmoor-print.example", "Your statement for November",
         "Good morning,\n\nYour statement for November is ready. There is nothing to pay this month.\n\n"
         "Kind regards,\nAccounts, Quillmoor Print", {"is_order": False}),
    ]


EXTRA = [
    ("Harbwick Tiles", "despatch@harbwick-tiles.example", "Collection tomorrow please, PO HT-4482",
     "Hello,\n\nWe need 9 pallets of wall tiles collected from our yard at Harbwick Tiles, Kettering on {day} at "
     "13:15 and taken to Orlestone Bathrooms, Milton Keynes.\nOur PO is HT-4482.\n\nThank you,\n"
     "Despatch desk, Harbwick Tiles",
     {"is_order": True, "customer_reference": "HT-4482", "collection_site": "Harbwick Tiles, Kettering",
      "delivery_site": "Orlestone Bathrooms, Milton Keynes", "collection_date": "{day}", "collection_time": "13:15",
      "pallets": "9", "goods": "Wall tiles"}),
    ("Harbwick Tiles", "despatch@harbwick-tiles.example", "One more for you, PO HT-4485",
     "Hi Brindlecote,\n\nPlease collect 5 pallets of tile adhesive from our yard at Harbwick Tiles, Kettering on "
     "{day} at 10:45 and deliver to Fenmoor Kitchens, Peterborough.\nPurchase order HT-4485.\n\nThanks,\n"
     "Despatch desk, Harbwick Tiles",
     {"is_order": True, "customer_reference": "HT-4485", "collection_site": "Harbwick Tiles, Kettering",
      "delivery_site": "Fenmoor Kitchens, Peterborough", "collection_date": "{day}", "collection_time": "10:45",
      "pallets": "5", "goods": "Tile adhesive"}),
    ("Harbwick Tiles", "despatch@harbwick-tiles.example", "Another one for next week, PO HT-4480",
     "Hi,\n\nCan you take 4 pallets of grout and adhesive from Harbwick Tiles, Kettering to Sele Road Trade Centre, "
     "Luton on {day}? I do not have a time from the site yet, I will let you know.\nPO number HT-4480.\n\nThanks,\n"
     "Despatch desk, Harbwick Tiles",
     {"is_order": True, "customer_reference": "HT-4480", "collection_site": "Harbwick Tiles, Kettering",
      "delivery_site": "Sele Road Trade Centre, Luton", "collection_date": "{day}", "collection_time": "",
      "pallets": "4", "goods": "Grout and adhesive"}),
]


def insert(c, mid, name, addr, subject, body, truth, received):
    c.execute("INSERT INTO mail_messages VALUES (?,?,?,?,?,?,?,?)",
              (mid, name, addr, subject, body, received, 1, json.dumps(truth)))


def customer_emails_order():
    """Demo control: a customer sends another order by email."""
    n = db.one("SELECT COUNT(*) AS n FROM mail_messages")["n"]
    name, addr, subject, body, truth = EXTRA[(n - len(seed_messages())) % len(EXTRA)]
    day = _day(3 if not truth["collection_time"] else 1)
    truth = {k: (v.replace("{day}", day) if isinstance(v, str) else v) for k, v in truth.items()}
    mid = f"M-{1001 + n}"
    with db.conn() as c:
        insert(c, mid, name, addr, subject, body.replace("{day}", day), truth, time.time())
    return mid
