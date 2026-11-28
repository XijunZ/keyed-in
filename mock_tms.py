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
<style>
body{font-family:Tahoma,Verdana,Arial,sans-serif;font-size:13px;background:#cfd6de;margin:0;color:#111}
#top{background:#243b53;color:#fff;padding:6px 12px;font-weight:bold;font-size:15px}
#top small{font-weight:normal;color:#c5d2e2;margin-left:10px;font-size:12px}
#nav{background:#3e5c7e;padding:0 12px;font-size:13px}#nav a,#nav span{color:#fff;display:inline-block;padding:6px 12px;text-decoration:none;border-right:1px solid #5d7a9b}
#nav span{color:#aebfd2}#crumb{background:#e9edf2;border-bottom:1px solid #9aa5b1;padding:4px 12px;font-size:12px;color:#444}
#main{background:#fff;margin:10px;padding:12px;border:1px solid #8a97a6}
h2{font-size:16px;margin:0 0 10px;color:#243b53}
table.grid{border-collapse:collapse;width:100%;font-size:12px}table.grid th,table.grid td{border:1px solid #9aa5b1;padding:4px 6px;text-align:left;white-space:nowrap}
table.grid th{background:#dfe6ee}table.grid tr:nth-child(even) td{background:#f5f7fa}
fieldset{border:1px solid #9aa5b1;margin:0 0 10px;padding:8px 10px}legend{font-weight:bold;color:#243b53;padding:0 6px}
table.form td{padding:3px 8px;vertical-align:middle}table.form td:first-child{width:250px;text-align:right;color:#333}
input[type=text],input[type=password],select{font-size:13px;padding:3px;width:300px;border:1px solid #666;font-family:inherit}
input[readonly]{background:#e8e8e8;color:#555}
.btn{font-size:13px;padding:4px 14px;background:#dfe6ee;border:1px solid #555;cursor:pointer;text-decoration:none;color:#111;display:inline-block}
.req{color:#b00}.err{background:#fde3e3;border:1px solid #b00;color:#900;padding:8px;margin-bottom:10px}
.ok{background:#e2f6e2;border:1px solid #2a7a2a;color:#1c5a1c;padding:8px;margin-bottom:10px;font-size:15px}
.ro{background:#fff6d6;border:1px solid #b99400;padding:6px;margin-bottom:10px}
.tabs{border-bottom:1px solid #8a97a6;margin:10px 0}.tabs a{display:inline-block;padding:5px 12px;border:1px solid #8a97a6;border-bottom:0;background:#dfe6ee;color:#111;text-decoration:none;margin-right:2px}
.tabs a.on{background:#fff;font-weight:bold;position:relative;top:1px}
.toolbar{background:#e9edf2;border:1px solid #9aa5b1;padding:5px 8px;margin-bottom:8px}
#foot{margin:10px;color:#555;font-size:11px}
</style></head><body>
<div id="top">{{ tms }} <small>Release 8.4.2 &middot; Domain: {{ haulier|upper|replace(' ', '_') }}{% if user %} &middot; User: {{ user|upper }} &middot; Role: {{ role|upper }}{% endif %}</small></div>
{% if user %}<div id="nav"><a href="{{ url_for('tms.orders') }}">Order Management</a><span>Shipment Management</span><span>Fleet</span><span>Rates</span><span>Reports</span>
<a href="{{ url_for('tms.logout') }}" style="float:right;border:0">Sign out</a></div>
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
<tr><td></td><td><button class="btn" type="submit">Sign in</button></td></tr></table></form>""",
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
<input type="text" id="q" name="q" value="{{ term }}" style="width:170px">
<label for="status">Planning status</label> <select id="status" name="status" style="width:170px"><option value="">(any)</option>
<option value="Booked" {{ 'selected' if status == 'Booked' }}>UNSCHEDULED</option><option value="Delivered" {{ 'selected' if status == 'Delivered' }}>EXECUTED - FINAL</option></select>
<button class="btn" type="submit">Search</button> <a class="btn" href="{{ url_for('tms.orders') }}">Clear</a>
{% if role == 'planner' %}<a class="btn" href="{{ url_for('tms.new_order') }}" style="float:right">New Order Release</a>{% endif %}</form>
<table class="grid"><tr><th></th><th>Order Release ID</th><th>CUST_REF</th><th>Customer account</th><th>Source location</th><th>Destination location</th>
<th>Early pickup</th><th>THU</th><th>Count</th><th>Planning status</th><th>Delivered status</th></tr>
{% for o in rows %}<tr><td><input type="checkbox" name="sel" value="{{ o.ref }}"></td><td><a href="{{ url_for('tms.order', ref=o.ref) }}">{{ o.ref }}</a></td><td>{{ o.customer_ref }}</td><td>{{ o.account }}</td>
<td>{{ o.collection_site }}</td><td>{{ o.delivery_site }}</td><td>{{ o.collection_date }} {{ o.collection_time }}</td><td>PALLET</td>
<td>{{ o.pallets }}</td><td>{{ o.planning }}</td><td>{{ 'COMPLETED' if o.status == 'Delivered' else 'NOT_STARTED' }}</td></tr>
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
<div class="toolbar"><button class="btn" type="submit">{{ 'Save change' if amend else 'Finished' }}</button>
<a class="btn" href="{{ cancel }}">Cancel</a> <span class="req">*</span> required</div></form>"""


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
<table class="grid" style="width:auto"><tr><th>When</th><th>User</th><th>Action</th><th>Detail</th></tr>
{% for a in audit %}<tr><td>{{ a.when }}</td><td>{{ a.user|upper }}</td><td>{{ a.action|upper }}</td><td>{{ a.detail }}</td></tr>{% endfor %}</table>
{% else %}
<table class="grid" style="width:auto">
<tr><th>Order Release ID</th><td>{{ o.ref }}</td></tr>
<tr><th>Order type</th><td>STANDARD_ROAD</td></tr>
{% for key, label, s in fields %}<tr><th>{{ label.split(' (DD')[0].split(' (HH')[0] }}</th><td>{{ o[key] }}</td></tr>{% endfor %}
<tr><th>Transport handling unit</th><td>PALLET</td></tr>
<tr><th>Planning status</th><td>{{ planning }}</td></tr>
<tr><th>Delivered status</th><td>{{ 'COMPLETED' if o.status == 'Delivered' else 'NOT_STARTED' }}</td></tr></table>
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
