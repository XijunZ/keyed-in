"""Mock enterprise TMS: a plain website with no API. Fictional. This is what the agent operates.

The workflow follows how established transport management systems work, as described in their public
documentation (see docs/spec.md): an "order release" with an auto-generated ID, sections for reference numbers,
locations, pickup dates and ship units, a finder + results grid, parallel status types, an audit trail, and
changes made through a named "Change order" action. Names, look and text here are original."""
import json
import re
import threading
import time
from datetime import datetime

from flask import Blueprint, abort, redirect, render_template_string, request, session, url_for

import config
import db

bp = Blueprint("tms", __name__, url_prefix="/tms")
_save_lock = threading.Lock()

# (form field, label on screen, section)
FIELDS = [
    ("account", "Customer account", "Header"),
    ("customer_ref", "Reference number (CUST_REF)", "Reference numbers"),
    ("collection_site", "Source location", "Locations"),
    ("delivery_site", "Destination location", "Locations"),
    ("collection_date", "Early pickup date (DD/MM/YYYY)", "Pickup window"),
    ("collection_time", "Early pickup time (HH:MM)", "Pickup window"),
    ("pallets", "Handling unit count", "Ship unit"),
    ("goods", "Commodity description", "Ship unit"),
]
SECTIONS = ["Header", "Reference numbers", "Locations", "Pickup window", "Ship unit"]
REASONS = ["CUSTOMER_REQUEST", "DATA_CORRECTION", "CARRIER_REQUEST", "SITE_CLOSURE"]
PLANNING = {"Booked": "UNSCHEDULED", "Delivered": "EXECUTED - FINAL"}

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>{{ title }} - {{ tms }}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="{{ url_for('static', filename='mock-tms.css') }}"></head><body>
<div id="top"><span class="decor apps" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><g fill="#9fb3d1"><circle cx="3" cy="3" r="1.7"/><circle cx="9" cy="3" r="1.7"/><circle cx="15" cy="3" r="1.7"/><circle cx="3" cy="9" r="1.7"/><circle cx="9" cy="9" r="1.7"/><circle cx="15" cy="9" r="1.7"/><circle cx="3" cy="15" r="1.7"/><circle cx="9" cy="15" r="1.7"/><circle cx="15" cy="15" r="1.7"/></g></svg></span><svg class="logo" width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><rect width="26" height="26" rx="6" fill="#1f6feb"/><path d="M6 9h9v8H6zM15 12h3.5l2.5 2.5V17h-6z" fill="#fff"/><circle cx="9.5" cy="18" r="1.8" fill="#12233f" stroke="#fff" stroke-width="1"/><circle cx="17.5" cy="18" r="1.8" fill="#12233f" stroke="#fff" stroke-width="1"/></svg><span class="brand">{{ tms }}</span> <small>Release 8.4.2 &middot; Domain: {{ haulier|upper|replace(' ', '_') }}{% if user %} &middot; User: {{ user|upper }} &middot; Role: {{ role|upper }}{% endif %}</small>{% if user %}<span class="decor badge" aria-hidden="true">{{ user[:2]|upper }}</span>{% endif %}</div>
{% if user %}<div id="nav"><a href="{{ url_for('tms.orders') }}">Order Management</a><span>Shipment Management</span><span>Fleet</span><span>Rates</span><span>Reports</span>
<a href="{{ url_for('tms.logout') }}" class="signout">Sign out</a></div>
<div id="crumb">Order Management &rsaquo; Order Release &rsaquo; {{ title }}</div>{% endif %}
<div id="main">{{ body|safe }}</div>
<div id="foot">Fictional demo system with invented data.</div>
</body></html>"""


def current_role():
    user = session.get("tms_user")
    return config.TMS_USERS.get(user, {}).get("role") if user else None


def page(title, body_tpl, **ctx):
    user, role = session.get("tms_user"), current_role()
    body = render_template_string(body_tpl, user=user, role=role, fields=FIELDS, sections=SECTIONS, **ctx)
    return render_template_string(BASE, title=title, body=body, user=user, role=role, tms=config.TMS_NAME,
                                  haulier=config.HAULIER_NAME)


def safe_next(target):
    return target if target and target.startswith("/tms/") and "//" not in target[1:] else url_for("tms.orders")


@bp.before_request
def need_login():
    if request.endpoint in ("tms.login",):
        return None
    if not current_role():
        return redirect(url_for("tms.login", next=request.full_path.rstrip("?")))
    return None


@bp.route("/")
def home():
    return redirect(url_for("tms.orders"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        user = request.form.get("username", "").strip().lower()
        acct = config.TMS_USERS.get(user)
        if acct and request.form.get("password", "") == acct["password"]:
            session["tms_user"] = user
            return redirect(safe_next(request.form.get("next")))
        error = "Sign-in failed. Check the user name and password."
    return page("Sign in", """
<h2>Sign in</h2>{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post"><input type="hidden" name="next" value="{{ next }}">
<table class="form"><tr><td><label for="username">User name</label></td><td><input type="text" id="username" name="username" autofocus></td></tr>
<tr><td><label for="password">Password</label></td><td><input type="password" id="password" name="password"></td></tr>
<tr><td></td><td><button class="btn primary" type="submit">Sign in</button></td></tr></table></form>""",
                error=error, next=request.values.get("next", ""))


@bp.route("/logout")
def logout():
    session.pop("tms_user", None)
    return redirect(url_for("tms.login"))


@bp.route("/orders")
def orders():
    term = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    sql, args = "SELECT * FROM tms_orders WHERE 1=1", []
    if term:
        sql += " AND (customer_ref LIKE ? OR ref LIKE ?)"
        args += [f"%{term}%", f"%{term}%"]
    if status in PLANNING:
        sql += " AND status=?"
        args.append(status)
    rows = db.q(sql + " ORDER BY created DESC", args)
    for o in rows:
        o["planning"] = PLANNING.get(o["status"], o["status"])
    return page("Results", """
<h2>Order Release &ndash; Finder and Results</h2>
<form method="get" class="toolbar"><label for="q">Order Release ID or Reference number</label>
<input type="text" id="q" name="q" value="{{ term }}" class="narrow">
<label for="status">Planning status</label> <select id="status" name="status" class="narrow"><option value="">(any)</option>
<option value="Booked" {{ 'selected' if status == 'Booked' }}>UNSCHEDULED</option><option value="Delivered" {{ 'selected' if status == 'Delivered' }}>EXECUTED - FINAL</option></select>
<button class="btn primary" type="submit">Search</button> <a class="btn" href="{{ url_for('tms.orders') }}">Clear</a>
{% if role == 'planner' %}<a class="btn primary right" href="{{ url_for('tms.new_order') }}">New Order Release</a>{% endif %}</form>
<div class="decor gridbar" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M2 3h4v12H2zM7 3h4v12H7zM12 3h4v12h-4z" fill="none" stroke="#8a97ab" stroke-width="1.4"/></svg><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M2 4h14l-5.5 6v5l-3-1.5V10z" fill="none" stroke="#8a97ab" stroke-width="1.4" stroke-linejoin="round"/></svg><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M9 2v9M5.5 7.5 9 11l3.5-3.5M3 14.5h12" fill="none" stroke="#8a97ab" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M14.5 9A5.5 5.5 0 1 1 12.6 4.8M13 2v3.2H9.8" fill="none" stroke="#8a97ab" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg></div><table class="grid results"><tr><th></th><th>Order Release ID</th><th>CUST_REF</th><th>Customer account</th><th>Source location</th><th>Destination location</th>
<th>Early pickup</th><th>THU</th><th>Count</th><th>Planning status</th><th>Delivered status</th></tr>
{% for o in rows %}<tr><td><input type="checkbox" name="sel" value="{{ o.ref }}"></td><td class="id"><a href="{{ url_for('tms.order', ref=o.ref) }}">{{ o.ref }}</a></td><td>{{ o.customer_ref }}</td><td>{{ o.account }}</td>
<td>{{ o.collection_site }}</td><td>{{ o.delivery_site }}</td><td>{{ o.collection_date }} {{ o.collection_time }}</td><td>PALLET</td>
<td>{{ o.pallets }}</td><td><span class="chip {{ 'chip-done' if o.status == 'Delivered' else 'chip-open' }}">{{ o.planning }}</span></td><td><span class="chip {{ 'chip-done' if o.status == 'Delivered' else 'chip-idle' }}">{{ 'COMPLETED' if o.status == 'Delivered' else 'NOT_STARTED' }}</span></td></tr>
{% else %}<tr><td colspan="11">No records found{% if term %} for "{{ term }}"{% endif %}.</td></tr>{% endfor %}</table>
<p>{{ rows|length }} record{{ 's' if rows|length != 1 }} &middot; Page 1 of 1</p>""", rows=rows, term=term, status=status)


def validate(form):
    values = {k: " ".join(str(form.get(k, "")).split()) for k, _, _ in FIELDS}
    errors = []
    for k, label, _ in FIELDS:
        if not values[k]:
            errors.append(f"{label.split(' (DD')[0].split(' (HH')[0]}: a value is required.")
    if values["collection_date"]:
        try:
            datetime.strptime(values["collection_date"], "%d/%m/%Y")
        except ValueError:
            errors.append("Early pickup date must be DD/MM/YYYY, for example 28/11/2026.")
    if values["collection_time"] and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", values["collection_time"]):
        errors.append("Early pickup time must be HH:MM in 24-hour time, for example 09:30.")
    if values["pallets"] and not (values["pallets"].isdigit() and 1 <= int(values["pallets"]) <= 52):
        errors.append("Handling unit count must be a whole number from 1 to 52.")
    return values, errors


FORM = """
<h2>{{ heading }}</h2>
{% if errors %}<div class="err"><b>Not saved.</b><ul>{% for e in errors %}<li>{{ e }}</li>{% endfor %}</ul></div>{% endif %}
<form method="post">
{% for sec in sections %}<fieldset><legend>{{ sec }}</legend><table class="form">
{% if sec == 'Header' %}<tr><td>Order Release ID</td><td><input type="text" value="{{ ref or '(assigned on save)' }}" readonly></td></tr>
<tr><td><label for="order_type">Order type</label></td><td><select id="order_type" name="order_type"><option>STANDARD_ROAD</option><option>TIMED_DELIVERY</option><option>RETURN</option></select></td></tr>{% endif %}
{% for key, label, s in fields if s == sec %}<tr><td><label for="{{ key }}">{{ label }} <span class="req">*</span></label></td>
<td><input type="text" id="{{ key }}" name="{{ key }}" value="{{ values.get(key, '') }}"{% if amend and key in ('account','customer_ref') %} readonly{% endif %}></td></tr>{% endfor %}
{% if sec == 'Pickup window' %}<tr><td><label for="late_pickup">Late pickup time (HH:MM)</label></td><td><input type="text" id="late_pickup" name="late_pickup" value="{{ values.get('late_pickup', '') }}"> <small>optional</small></td></tr>{% endif %}
{% if sec == 'Ship unit' %}<tr><td><label for="thu">Transport handling unit</label></td><td><select id="thu" name="thu"><option>PALLET</option><option>CAGE</option><option>TOTE</option></select></td></tr>
<tr><td><label for="gross_weight">Gross weight (kg)</label></td><td><input type="text" id="gross_weight" name="gross_weight" value="{{ values.get('gross_weight', '') }}"> <small>optional</small></td></tr>{% endif %}
</table></fieldset>{% endfor %}
{% if amend %}<fieldset><legend>Change authorisation</legend><table class="form">
<tr><td><label for="change_reason">Change reason <span class="req">*</span></label></td><td><select id="change_reason" name="change_reason"><option value="">(select)</option>
{% for r in reasons %}<option value="{{ r }}" {{ 'selected' if values.get('change_reason') == r }}>{{ r }}</option>{% endfor %}</select></td></tr>
<tr><td><label for="supervisor_code">Supervisor code <span class="req">*</span></label></td>
<td><input type="text" id="supervisor_code" name="supervisor_code" value="" autocomplete="off"> <small>Changes to a released order are refused without a valid supervisor code.</small></td></tr>
</table></fieldset>{% endif %}
<div class="toolbar"><button class="btn primary" type="submit">{{ 'Save change' if amend else 'Finished' }}</button>
<a class="btn" href="{{ cancel }}">Cancel</a> <span class="reqnote"><span class="req">*</span> required</span></div></form>"""


def _same(a, b):
    return " ".join(str(a).split()).casefold() == " ".join(str(b).split()).casefold()


def next_ref():
    row = db.one("SELECT MAX(CAST(SUBSTR(ref,4) AS INTEGER)) AS n FROM tms_orders")
    return f"CW-{(row['n'] or 10400) + 1}"


@bp.route("/orders/new", methods=["GET", "POST"])
def new_order():
    if current_role() != "planner":
        abort(403)
    values, errors = {}, []
    if request.method == "POST":
        values, errors = validate(request.form)
        if not errors:
            # One save at a time: two people (or two agents) saving in the same instant must not get the same ID,
            # and a repeated customer reference must be refused even then.
            with _save_lock:
                dup = db.one("SELECT ref FROM tms_orders WHERE customer_ref=?", (values["customer_ref"],))
                if dup:
                    errors.append(f"Duplicate: reference number {values['customer_ref']} already exists on Order "
                                  f"Release {dup['ref']}. No new order release was created.")
                else:
                    ref, now = next_ref(), time.time()
                    db.run("INSERT INTO tms_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (ref, values["account"], values["customer_ref"], values["collection_site"],
                            values["delivery_site"], values["collection_date"], values["collection_time"],
                            values["pallets"], values["goods"], "Booked", now, now, session["tms_user"]))
                    db.run("INSERT INTO tms_audit(ref,at,user,action,detail) VALUES (?,?,?,?,?)",
                           (ref, now, session["tms_user"], "CREATED", "Order release created"))
                    return redirect(url_for("tms.order", ref=ref, saved="created"))
    return page("New", FORM, heading="New Order Release", values=values, errors=errors, amend=False, ref="",
                cancel=url_for("tms.orders"), reasons=REASONS)


@bp.route("/orders/<ref>")
def order(ref):
    o = db.one("SELECT * FROM tms_orders WHERE ref=?", (ref,))
    if not o:
        abort(404)
    audit = db.q("SELECT * FROM tms_audit WHERE ref=? ORDER BY id", (ref,))
    for a in audit:
        a["when"] = datetime.fromtimestamp(a["at"]).strftime("%d/%m/%Y %H:%M:%S")
    tab = request.args.get("tab", "summary")
    return page(f"{ref}", """
{% if saved == 'created' %}<div class="ok">Order release saved. Order Release ID: <b>{{ o.ref }}</b></div>{% endif %}
{% if saved == 'amended' %}<div class="ok">Change saved for Order Release ID: <b>{{ o.ref }}</b></div>{% endif %}
{% if role == 'auditor' %}<div class="ro">Read-only role: this user cannot create or change order releases.</div>{% endif %}
<h2>Order Release {{ o.ref }}</h2>
<div class="toolbar">{% if role == 'planner' %}Actions: <a class="btn" href="{{ url_for('tms.amend', ref=o.ref) }}">Change order</a> {% endif %}
<a class="btn" href="{{ url_for('tms.orders') }}">Back to results</a></div>
<div class="tabs"><a class="{{ 'on' if tab == 'summary' }}" href="?tab=summary">Summary</a><a class="{{ 'on' if tab == 'audit' }}" href="?tab=audit">Audit trail ({{ audit|length }})</a></div>
{% if tab == 'audit' %}
<table class="grid audit"><tr><th>When</th><th>User</th><th>Action</th><th>Detail</th></tr>
{% for a in audit %}<tr><td>{{ a.when }}</td><td>{{ a.user|upper }}</td><td>{{ a.action|upper }}</td><td>{{ a.detail }}</td></tr>{% endfor %}</table>
{% else %}
<table class="grid kv">
<tr><th>Order Release ID</th><td>{{ o.ref }}</td></tr>
<tr><th>Order type</th><td>STANDARD_ROAD</td></tr>
{% for key, label, s in fields %}<tr><th>{{ label.split(' (DD')[0].split(' (HH')[0] }}</th><td>{{ o[key] }}</td></tr>{% endfor %}
<tr><th>Transport handling unit</th><td>PALLET</td></tr>
<tr><th>Planning status</th><td><span class="chip {{ 'chip-done' if o.status == 'Delivered' else 'chip-open' }}">{{ planning }}</span></td></tr>
<tr><th>Delivered status</th><td><span class="chip {{ 'chip-done' if o.status == 'Delivered' else 'chip-idle' }}">{{ 'COMPLETED' if o.status == 'Delivered' else 'NOT_STARTED' }}</span></td></tr></table>
{% endif %}""", o=o, audit=audit, saved=request.args.get("saved", ""), tab=tab,
                planning=PLANNING.get(o["status"], o["status"]))


@bp.route("/orders/<ref>/amend", methods=["GET", "POST"])
def amend(ref):
    if current_role() != "planner":
        abort(403)
    o = db.one("SELECT * FROM tms_orders WHERE ref=?", (ref,))
    if not o:
        abort(404)
    values, errors = dict(o), []
    if request.method == "POST":
        values, errors = validate({**request.form, "account": o["account"], "customer_ref": o["customer_ref"]})
        values["change_reason"] = request.form.get("change_reason", "")
        if values["change_reason"] not in REASONS:
            errors.append("Change reason: select a value.")
        code = "".join(request.form.get("supervisor_code", "").split())
        # Checking the code, using it up and saving the change happen as one step, one request at a time,
        # so a code can never be used twice and is never used up without the change being saved.
        with _save_lock:
            o = db.one("SELECT * FROM tms_orders WHERE ref=?", (ref,))
            appr = db.one("SELECT * FROM approvals WHERE tms_ref=? AND code=? AND status='approved' AND code_used "
                          "IS NULL", (ref, code)) if code else None
            changed = [(k, label) for k, label, _ in FIELDS if values[k] != o[k]]
            if not appr:
                errors.append("Supervisor code missing or not valid for this order release. The change was refused.")
            else:
                # The code authorises one particular change. Anything else is refused, with the code left unused.
                allowed = {c["key"]: c["new"] for c in json.loads(appr["changes_json"] or "[]")}
                beyond = [label.split(" (")[0] for k, label in changed
                          if k not in allowed or _same(values[k], allowed[k]) is False]
                if beyond:
                    errors.append("The supervisor code was issued for a different change (" + ", ".join(beyond) +
                                  " not authorised). The change was refused.")
            if not errors and not changed:
                errors.append("Nothing was changed.")
            if not errors:
                now = time.time()
                db.run("UPDATE approvals SET code_used=? WHERE id=?", (now, appr["id"]))
                db.run("UPDATE tms_orders SET collection_site=?, delivery_site=?, collection_date=?, "
                       "collection_time=?, pallets=?, goods=?, updated=? WHERE ref=?",
                       (values["collection_site"], values["delivery_site"], values["collection_date"],
                        values["collection_time"], values["pallets"], values["goods"], now, ref))
                detail = "; ".join(f"{label.split(' (')[0]}: {o[k]} -> {values[k]}" for k, label in changed)
                db.run("INSERT INTO tms_audit(ref,at,user,action,detail) VALUES (?,?,?,?,?)",
                       (ref, now, session["tms_user"], "CHANGED",
                        detail + f" (reason {values['change_reason']}, supervisor approval #{appr['id']})"))
                return redirect(url_for("tms.order", ref=ref, saved="amended"))
    return page(f"Change {ref}", FORM, heading=f"Change Order Release {ref}", values=values, errors=errors, amend=True,
                ref=ref, cancel=url_for("tms.order", ref=ref), reasons=REASONS)
