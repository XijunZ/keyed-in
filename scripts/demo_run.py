"""Run the whole demo hands-free against the running app, pressing the same buttons a person would, and print a
timeline. Uses real agent runs when the app is in live mode (costs H credits; about 12 minutes).

It answers the yes/no requests itself, so it is for rehearsal and regression only: in a real demo a person answers.

Usage:  .venv/bin/python scripts/demo_run.py            (the app must be running on this computer)
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import db  # noqa: E402

BASE = f"http://127.0.0.1:{config.PORT}"
T0 = time.time()


def press(path, **form):
    data = urllib.parse.urlencode(form).encode() if form else b""
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, method="POST"), timeout=30) as r:
        return r.status


def note(text):
    print(f"{time.time() - T0:6.0f}s  {text}", flush=True)


def idle():
    return not db.q("SELECT id FROM jobs WHERE status IN ('queued','running','awaiting_approval')")


def wait(what, test, limit=420):
    start = time.time()
    while time.time() - start < limit:
        if test():
            note(what)
            return True
        time.sleep(2)
    note(f"GAVE UP WAITING: {what}")
    return False


def state(ref):
    o = db.one("SELECT state, confirm, tms_ref, data_json, meta_json FROM orders WHERE portal_ref=?", (ref,))
    return o or {"state": None, "confirm": None}


press("/demo/reset")
note("Start again pressed")
press("/act/process")
note("Big button pressed: Checker looks (two page readers and a mailbox reader)")
wait("FIRST THING THE PERSON MEETS: three website orders found, each waiting for a yes before anything is typed",
     lambda: all(state(r)["state"] == "suggested" for r in ("NV-70418", "NV-70419", "NV-70420")) and idle())
typed = db.q("SELECT ref FROM tms_orders WHERE customer_ref IN ('NV-70418','NV-70419','NV-70420')")
note(f"orders typed in before any yes: {len(typed)} (must be 0)")
press("/act/yesall")
note("'Yes, type in all 3' pressed")
wait("three website orders typed in and passed by Reviewer; each waits for a yes to tell the customer",
     lambda: all(state(r)["confirm"] == "waiting" for r in ("NV-70418", "NV-70419", "NV-70420")) and idle())
note(f"emailed order HT-4471 is waiting for a yes: {state('HT-4471')['state']}; "
     f"NV-70421 is held for a missing detail: {state('NV-70421')['state']}")

press("/act/yes/HT-4471", collection_site="Harbwick Tiles Yard 2, Kettering")
note("Yes to the emailed order, with the pick-up place corrected (this becomes a lesson)")
token = db.one("SELECT token FROM replies WHERE portal_ref='NV-70418' AND status='proposed'")["token"]
press(f"/reply/{token}", decision="yes")
press("/act/tellyes/NV-70419")
press("/act/tellno/NV-70420")
note("Tell the customer: yes on the phone page (NV-70418), yes on the board (NV-70419), no on the board (NV-70420)")
wait("Responder told the two customers with a yes; the emailed order is typed in, checked and waits for its email yes",
     lambda: state("NV-70418")["confirm"] in ("told", "checked") and state("NV-70419")["confirm"] in ("told", "checked")
     and state("HT-4471")["confirm"] == "waiting" and idle())
press("/act/tellyes/HT-4471")
note("Yes to the confirmation email")
wait("Responder sent the approved email and Reviewer read it back",
     lambda: state("HT-4471")["confirm"] in ("checked", "told", "failed") and idle())

press("/demo/email")
press("/act/monitor")
note("A customer emails another order; Checker looks again with the lesson in its instructions")
wait("the new emailed order has arrived", lambda: state("HT-4482")["state"] is not None and idle())
o = state("HT-4482")
if o["state"]:
    note(f"HT-4482 pick-up place: {json.loads(o['data_json'])['collection_site']}; learned: "
         f"{json.loads(o['meta_json']).get('learned')}")

press("/demo/call")
note("A customer phones in an order: the recorded call is turned into text, Checker reads the phone page")
wait("the phoned order has arrived and waits for a yes", lambda: state("HT-4491")["state"] == "suggested" and idle())
o = state("HT-4491")
if o["state"]:
    note(f"HT-4491 from the call: {o['data_json']}; made by: {db.one('SELECT source FROM calls')['source']}")

press("/demo/change")
press("/act/process")
note("Customer changes a finished job; big button pressed")
if wait("Logger asks for a yes before the change", lambda: db.one("SELECT 1 AS x FROM approvals WHERE status='pending'")):
    token = db.one("SELECT token FROM approvals WHERE status='pending'")["token"]
    press(f"/approve/{token}", decision="approve")
    note("Yes to the change")
wait("change made, checked by Reviewer, customer told again", idle)

print("\nRuns:")
for j in db.q("SELECT id, role, kind, portal_ref, status, steps, seconds, note, error FROM jobs WHERE kind!='hold' ORDER BY id"):
    print(f"  {j['id']:3} {j['role']:9} {j['kind']:8} {j['portal_ref'] or 'all':9} {j['status']:7} "
          f"{j['steps'] or 0:3} steps {j['seconds'] or 0:5.0f}s  {(j['note'] or '')[:52]} {(j['error'] or '')[:60]}")
bad = db.q("SELECT id FROM jobs WHERE kind!='hold' AND status!='done'")
print("\nOrders:")
for o in db.q("SELECT portal_ref, state, tms_ref, confirm FROM orders ORDER BY portal_ref"):
    print(f"  {o['portal_ref']:9} {o['state']:14} {o['tms_ref'] or '-':9} customer: {o['confirm'] or '-'}")
print("\nCustomer page:", [(r["ref"], r["status"], r["carrier_ref"]) for r in db.q("SELECT ref,status,carrier_ref FROM portal_orders")])
print("Sent emails:", [(m["id"], m["subject"]) for m in db.q("SELECT id, subject FROM mail_sent")])
print("Lessons:", [(l["text"], l["used"]) for l in db.q("SELECT text, used FROM lessons WHERE active=1")])
total = len(db.q("SELECT id FROM jobs WHERE kind!='hold'"))
print(f"\n{total} runs, {len(bad)} not completed, {time.time() - T0:.0f} seconds in all")
