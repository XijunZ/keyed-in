"""Mock customer order portal: the shipper's website where the haulier sees its jobs. Fictional."""
import time
from datetime import datetime, timedelta

from flask import Blueprint, abort, redirect, render_template_string, request, session, url_for

import config
import db

bp = Blueprint("portal", __name__, url_prefix="/portal")

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{{ title }} - {{ portal }}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="{{ url_for('static', filename='mock-portal.css') }}"></head><body class="{{ 'in' if user else 'anon' }}">
<div id="top"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><rect width="30" height="30" rx="8" fill="#e08a1e"/><path d="M8 22V8l14 14V8" fill="none" stroke="#3d1f47" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg><span>{{ portal }}</span>{% if user %}<small>Carrier: {{ haulier }} &middot; signed in as {{ user }}</small><span class="decor acct" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9"/><path d="M10 20a2 2 0 0 0 4 0"/></svg><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9.5"/><path d="M9.3 9.2a2.8 2.8 0 1 1 3.9 2.6c-.8.4-1.2 1-1.2 2"/><path d="M12 17.2v.1"/></svg><b>{{ user[:2]|upper }}</b></span>{% endif %}</div>
{% if user %}<div id="nav"><a href="{{ url_for('portal.orders') }}">Transport orders</a><a href="{{ url_for('portal.logout') }}">Sign out</a></div><div class="decor band" aria-hidden="true"></div>{% endif %}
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
{% for o in rows %}<tr><td>{{ o.ref }}</td><td class="{{ o.status }}"><span class="chip">{{ o.status }}</span><span class="decor steps" aria-hidden="true"><i></i><i></i><i></i></span></td><td>{{ o.collection_site }}</td>
<td>{{ o.delivery_site }}</td><td>{{ o.collection_date }}</td><td>{{ o.collection_time }}</td>
<td>{{ o.pallets or 'TBC' }}</td><td>{{ o.goods }}</td><td>{{ o.change_note }}</td><td>{{ o.carrier_ref }}</td>
<td>{% if o.status != 'CONFIRMED' %}<a class="btn-sm" href="{{ url_for('portal.confirm', ref=o.ref) }}">Confirm</a>{% endif %}</td></tr>{% endfor %}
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
<div class="summary {{ o.status }}"><span class="decor steps big" aria-hidden="true"><i></i><i></i><i></i></span>
<table class="grid detail"><tr><th>Collection</th><td>{{ o.collection_site }}, {{ o.collection_date }} {{ o.collection_time }}</td></tr>
<tr><th>Delivery</th><td>{{ o.delivery_site }}</td></tr><tr><th>Pallets</th><td>{{ o.pallets or 'TBC' }}</td></tr>
<tr><th>Goods</th><td>{{ o.goods }}</td></tr><tr><th>Status now</th><td>{{ o.status }}</td></tr></table></div>
<form method="post"><p><label for="carrier_ref">Carrier reference (your own job number)</label><br>
<input type="text" id="carrier_ref" name="carrier_ref" value=""></p>
<p><button class="btn" type="submit">Confirm order</button> <a class="cancel" href="{{ url_for('portal.orders') }}">Cancel</a></p></form>""",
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
