"""Mock customer order portal: the shipper's website where the haulier sees its jobs. Fictional."""
import time
from datetime import datetime, timedelta

from flask import Blueprint, abort, redirect, render_template_string, request, session, url_for

import config
import db

bp = Blueprint("portal", __name__, url_prefix="/portal")

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{{ title }} - {{ portal }}</title>
<style>
body{font-family:Georgia,'Times New Roman',serif;font-size:15px;background:#f4efe6;margin:0;color:#2b2116}
#top{background:#6b3f1d;color:#fff;padding:12px 18px;font-size:19px}
#top small{font-size:13px;color:#ecd9c3;margin-left:10px}
#nav{background:#8a5a34;padding:6px 18px}#nav a{color:#fff;margin-right:18px}
#main{background:#fff;margin:16px;padding:18px;border:1px solid #c9b69d}
table.grid{border-collapse:collapse;width:100%}table.grid th,table.grid td{border:1px solid #c9b69d;padding:6px 8px;text-align:left}
table.grid th{background:#f1e6d6}
input[type=text],input[type=password]{font-size:15px;padding:5px;width:280px;border:1px solid #777}
.btn{font-size:15px;padding:6px 16px;background:#f1e6d6;border:1px solid #6b3f1d;cursor:pointer}
.err{background:#fde3e3;border:1px solid #b00;color:#900;padding:8px;margin-bottom:12px}
.okmsg{background:#d5efd0;border:1px solid #2a7a2a;color:#1c5a1c;padding:8px;margin-bottom:12px}
.NEW{background:#ffe9a8;font-weight:bold}.CHANGED{background:#ffc9b3;font-weight:bold}.CONFIRMED{background:#d5efd0}
#foot{margin:16px;color:#6a5a48;font-size:12px}
</style></head><body>
<div id="top">{{ portal }}{% if user %}<small>Carrier: {{ haulier }} &middot; signed in as {{ user }}</small>{% endif %}</div>
{% if user %}<div id="nav"><a href="{{ url_for('portal.orders') }}">Transport orders</a><a href="{{ url_for('portal.logout') }}">Sign out</a></div>{% endif %}
<div id="main">{{ body|safe }}</div>
<div id="foot">Fictional demo portal with invented data.</div></body></html>"""


def page(title, body_tpl, **ctx):
    user = session.get("portal_user")
    body = render_template_string(body_tpl, user=user, **ctx)
    return render_template_string(BASE, title=title, body=body, user=user, portal=config.PORTAL_NAME,
                                  haulier=config.HAULIER_NAME)


@bp.before_request
def need_login():
    if request.endpoint == "portal.login":
        return None
    if session.get("portal_user") not in config.PORTAL_USERS:
        return redirect(url_for("portal.login"))
    return None


@bp.route("/")
def home():
    return redirect(url_for("portal.orders"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        user = request.form.get("username", "").strip().lower()
        acct = config.PORTAL_USERS.get(user)
        if acct and request.form.get("password", "") == acct["password"]:
            session["portal_user"] = user
            target = request.values.get("next", "")
            ok = target.startswith("/portal/") and "//" not in target[1:]
            return redirect(target if ok else url_for("portal.orders"))
        error = "Sign-in failed. Check the carrier login and password."
    return page("Carrier sign in", """
<h2>Carrier sign in</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><input type="hidden" name="next" value="{{ next }}"><p><label for="username">Carrier login</label><br><input type="text" id="username" name="username" autofocus></p>
<p><label for="password">Password</label><br><input type="password" id="password" name="password"></p>
<p><button class="btn" type="submit">Sign in</button></p></form>""", error=error, next=request.values.get("next", ""))


@bp.route("/logout")
def logout():
    session.pop("portal_user", None)
    return redirect(url_for("portal.login"))


@bp.route("/orders")
def orders():
    rows = db.q("SELECT * FROM portal_orders ORDER BY ref")
    return page("Transport orders", """
{% if done %}<div class="okmsg">Order {{ done }} confirmed. Thank you.</div>{% endif %}
<h2>Transport orders for {{ haulier }}</h2>
<p>{{ rows|length }} orders. Status NEW = not yet confirmed by the carrier. CHANGED = we changed the order after booking. CONFIRMED = the carrier has confirmed it.</p>
<table class="grid"><tr><th>Order number</th><th>Status</th><th>Collection site</th><th>Delivery site</th><th>Collection date</th>
<th>Collection time</th><th>Pallets</th><th>Goods</th><th>Change note</th><th>Carrier reference</th><th>Action</th></tr>
{% for o in rows %}<tr><td>{{ o.ref }}</td><td class="{{ o.status }}">{{ o.status }}</td><td>{{ o.collection_site }}</td>
<td>{{ o.delivery_site }}</td><td>{{ o.collection_date }}</td><td>{{ o.collection_time }}</td>
<td>{{ o.pallets or 'TBC' }}</td><td>{{ o.goods }}</td><td>{{ o.change_note }}</td><td>{{ o.carrier_ref }}</td>
<td>{% if o.status != 'CONFIRMED' %}<a href="{{ url_for('portal.confirm', ref=o.ref) }}">Confirm</a>{% endif %}</td></tr>{% endfor %}
</table>""", rows=rows, haulier=config.HAULIER_NAME, done=request.args.get("confirmed", ""))


@bp.route("/orders/<ref>/confirm", methods=["GET", "POST"])
def confirm(ref):
    """The carrier tells the customer 'we have your order', with the carrier's own job reference."""
    o = db.one("SELECT * FROM portal_orders WHERE ref=?", (ref,))
    if not o:
        abort(404)
    error = ""
    if request.method == "POST":
        carrier_ref = " ".join(request.form.get("carrier_ref", "").split())
        if not carrier_ref:
            error = "Enter your carrier reference to confirm this order."
        else:
            db.run("UPDATE portal_orders SET status='CONFIRMED', carrier_ref=?, updated=? WHERE ref=?",
                   (carrier_ref, time.time(), ref))
            return redirect(url_for("portal.orders", confirmed=ref))
    return page(f"Confirm {ref}", """
<h2>Confirm order {{ o.ref }}</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<table class="grid" style="width:auto"><tr><th>Collection</th><td>{{ o.collection_site }}, {{ o.collection_date }} {{ o.collection_time }}</td></tr>
<tr><th>Delivery</th><td>{{ o.delivery_site }}</td></tr><tr><th>Pallets</th><td>{{ o.pallets or 'TBC' }}</td></tr>
<tr><th>Goods</th><td>{{ o.goods }}</td></tr><tr><th>Status now</th><td>{{ o.status }}</td></tr></table>
<form method="post"><p><label for="carrier_ref">Carrier reference (your own job number)</label><br>
<input type="text" id="carrier_ref" name="carrier_ref" value=""></p>
<p><button class="btn" type="submit">Confirm order</button> <a href="{{ url_for('portal.orders') }}">Cancel</a></p></form>""",
                o=o, error=error)


# --- "The customer does something" (used by the desk's demo controls, not by the agent) ---

NEW_POOL = [
    ("Norvane DC, Corby", "Tolverne Cash and Carry, Coventry", "11:30", "18", "Ambient grocery, part load"),
    ("Norvane Bakery, Daventry", "Marlstone Wholesale, Northampton", "06:45", "14", "Bread crates on pallets"),
    ("Norvane DC, Corby", "Brindlecote Depot, Rugby", "15:00", "22", "Soft drinks, shrink-wrapped"),
    ("Norvane Bakery, Daventry", "Ashcombe Retail Park, Leicester", "08:20", "9", "Chilled dough"),
]


def customer_books_new():
    row = db.one("SELECT MAX(CAST(SUBSTR(ref,4) AS INTEGER)) AS n FROM portal_orders")
    n = (row["n"] or 70417) + 1
    a, b, t, p, g = NEW_POOL[n % len(NEW_POOL)]
    day = (datetime.now() + timedelta(days=1 + n % 2)).strftime("%d/%m/%Y")
    now = time.time()
    db.run("INSERT INTO portal_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
           (f"NV-{n}", a, b, day, t, p, g, "NEW", "", "", now, now))
    return f"NV-{n}"


def customer_changes(ref, field, value):
    o = db.one("SELECT * FROM portal_orders WHERE ref=?", (ref,))
    if not o or field not in ("collection_time", "pallets", "collection_date", "goods"):
        return False
    label = field.replace("_", " ").capitalize()
    note = f"{label} changed from {o[field] or 'TBC'} to {value}"
    db.run(f"UPDATE portal_orders SET {field}=?, status='CHANGED', change_note=?, updated=? WHERE ref=?",
           (value, note, time.time(), ref))
    return True
