"""Run the demo hands-free against the running app, pressing the same buttons a person would, and print a timeline.
Uses real agent runs when the app is in live mode (costs H credits).

  auto  (default)  "Work on your own": the whole demo, about 13 minutes. Every step that changes a system or reaches
                   a customer shows a countdown and goes ahead when it ends. The script presses Stop on one of them
                   (the emailed order), corrects it and says yes, to show a person stepping in.
  ask              "Ask me every time": a short run, about 5 minutes. One yes, one no, one customer told.

It presses the buttons itself, so it is for rehearsal and regression only: in a real demo a person watches.

Usage:  .venv/bin/python scripts/demo_run.py [auto|ask]      (the app must be running on this computer)
"""
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import db  # noqa: E402

BASE = f"http://127.0.0.1:{config.PORT}"
MODE = sys.argv[1] if len(sys.argv) > 1 else "auto"
WEB = ("NV-70418", "NV-70419", "NV-70420")
T0 = time.time()


def press(path, **form):
    data = urllib.parse.urlencode(form).encode() if form else b""
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, method="POST"), timeout=30) as r:
        return r.status


def note(text):
    print(f"{time.time() - T0:6.0f}s  {text}", flush=True)


def idle():
    return not db.q("SELECT id FROM jobs WHERE status IN ('queued','running','awaiting_approval')") and \
        not db.q("SELECT id FROM timers WHERE state='counting'")


def wait(what, test, limit=480):
    start = time.time()
    while time.time() - start < limit:
        if test():
            note(what)
            return True
        time.sleep(1)
    note(f"GAVE UP WAITING: {what}")
    return False


def state(ref):
    o = db.one("SELECT state, confirm, tms_ref, data_json, meta_json FROM orders WHERE portal_ref=?", (ref,))
    return o or {"state": None, "confirm": None}


def typed(refs):
    marks = ",".join("?" for _ in refs)
    return len(db.q(f"SELECT ref FROM tms_orders WHERE customer_ref IN ({marks})", tuple(refs)))


def stop_when_counting(key):
    """A person watching: press Stop on one countdown as soon as it shows."""
    def run():
        for _ in range(1500):
            if db.one("SELECT 1 AS x FROM timers WHERE key=? AND state='counting'", (key,)):
                press(f"/act/stop/{key}")
                note(f"STOP pressed on the countdown for {key}: it now waits for a yes")
                return
            time.sleep(0.4)
    threading.Thread(target=run, daemon=True).start()


def told(ref):
    return state(ref)["confirm"] in ("told", "checked")


press("/demo/reset")
press("/act/setall", all="auto" if MODE == "auto" else "ask")
note(f"Start again pressed. Switch set to: {'Work on your own' if MODE == 'auto' else 'Ask me every time'}")

if MODE == "ask":
    press("/act/process")
    note("Big button pressed: Checker looks (two page readers and a mailbox reader)")
    wait("FIRST THING THE PERSON MEETS: the three website orders, each waiting for a yes",
         lambda: all(state(r)["state"] == "suggested" for r in WEB) and idle())
    lost = [c["title"] for c in db.q("SELECT title FROM cards WHERE source_sent LIKE 'reading_lost:%' AND deleted=0")]
    note(f"the emailed order HT-4471: {state('HT-4471')['state'] or 'not on the board'}"
         + (f"; a card asks a person: {lost}" if lost else ""))
    note(f"orders typed in before any yes: {typed(WEB + ('HT-4471',))} (must be 0)")
    press("/act/yes/NV-70418")
    press("/act/no/NV-70419")
    note("Yes to NV-70418, no to NV-70419")
    wait("NV-70418 typed in and passed by Reviewer; it waits for a yes to tell the customer",
         lambda: state("NV-70418")["confirm"] == "waiting" and idle())
    press("/act/tellyes/NV-70418")
    note("Yes, tell the customer")
    wait("Responder told the customer", lambda: told("NV-70418") and idle())
    note(f"NV-70419 after the no: {state('NV-70419')['state']}, typed in: {typed(('NV-70419',))} (must be 0)")
else:
    stop_when_counting("HT-4471")
    press("/act/process")
    note("Big button pressed: Checker looks (two page readers and a mailbox reader)")
    wait("FIRST THING THE PERSON MEETS: countdown cards for the website orders, each with a Stop button",
         lambda: len(db.q("SELECT id FROM timers WHERE kind='type_web'")) == 3)
    note(f"orders typed in while the countdown runs: {typed(WEB)} (must be 0)")
    wait("nobody stopped them: the three website countdowns ended and Logger started",
         lambda: len(db.q("SELECT id FROM timers WHERE kind='type_web' AND state='fired'")) == 3, limit=60)
    email = wait("the emailed order's countdown was stopped by the person; it waits for a yes",
                 lambda: db.one("SELECT 1 AS x FROM timers WHERE key='HT-4471' AND state='stopped'"), limit=150)
    if email:
        press("/act/yes/HT-4471", collection_site="Harbwick Tiles Yard 2, Kettering")
        note("Yes to the emailed order, with the pick-up place corrected (this becomes a lesson)")
    else:
        note("THE EMAILED ORDER DID NOT ARRIVE (mailbox reading): carrying on without it")
    wait("three website orders typed in, passed by Reviewer, and the customer told after a second countdown each",
         lambda: all(told(r) for r in WEB), limit=600)
    if email:
        wait("the emailed order is typed in, checked, and its confirmation email sent after its own countdown",
             lambda: told("HT-4471") and idle(), limit=600)
        press("/demo/email")
        press("/act/monitor")
    press("/demo/call")
    note("A customer phones in an order" + (" and another emails one" if email else "")
         + "; Checker reads the call" + (" and the mailbox" if email else ""))
    wait("the phoned order is in, typed after its countdown, checked, and the customer told by email",
         lambda: told("HT-4491") and idle(), limit=600)
    if email:
        wait("the second emailed order too", lambda: told("HT-4482") and idle(), limit=300)
    o = state("HT-4482")
    if o["state"]:
        note(f"HT-4482 pick-up place: {json.loads(o['data_json'])['collection_site']}; learned: "
             f"{json.loads(o['meta_json']).get('learned')}")
    o = state("HT-4491")
    if o["state"]:
        note(f"HT-4491 from the call: {o['data_json']}; made by: {db.one('SELECT source FROM calls')['source']}")

    press("/demo/change")
    press("/act/process")
    note("Customer changes a finished job; big button pressed")
    wait("Logger asked to change it: the countdown for the change is running",
         lambda: db.one("SELECT 1 AS x FROM timers WHERE kind='change'"), limit=300)
    changed = db.one("SELECT portal_ref, tms_ref FROM approvals ORDER BY id DESC")
    wait("change made after its countdown, checked by Reviewer, customer told again",
         lambda: db.one("SELECT 1 AS x FROM timers WHERE kind='change' AND state='fired'") and idle(), limit=480)

print("\nCountdowns (held by the program itself; 'held' = seconds from the card appearing to the step starting):")
for t in db.q("SELECT * FROM timers ORDER BY id"):
    began = None
    if t["state"] == "fired" and t["kind"].startswith("type_"):
        began = db.one("SELECT MIN(started) AS s FROM jobs WHERE portal_ref=? AND kind IN ('check','enter') AND "
                       "started>=?", (t["key"], t["created"]))["s"]
    elif t["state"] == "fired" and t["kind"] == "change":
        began = db.one("SELECT decided AS s FROM approvals WHERE token=?", (t["key"],))["s"]
    elif t["state"] == "fired":
        r = db.one("SELECT portal_ref FROM replies WHERE token=?", (t["key"],))
        began = db.one("SELECT MIN(started) AS s FROM jobs WHERE portal_ref=? AND kind IN ('confirm','reply') AND "
                       "started>=?", (r["portal_ref"], t["created"]))["s"]
    held = f"held {began - t['created']:.1f} s" if began else ""
    print(f"  {t['kind']:10} {t['state']:8} {t['label']:62} {held}")
print("\nIn the technical log:")
for start in ("WORKING ON ITS OWN", "AUTO-APPROVED AFTER", "STOPPED BY A PERSON", "HUMAN APPROVAL ASKED",
              "HUMAN APPROVAL GIVEN", "HUMAN APPROVAL REFUSED"):
    n = db.one("SELECT COUNT(*) AS n FROM agent_log WHERE text LIKE ?", (start + "%",))["n"]
    print(f"  {n:3} x {start}")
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
