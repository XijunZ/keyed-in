"""Local checks with no agent and no cost: the mock sites, the engine's logic, approval, proof, board.
Run:  .venv/bin/python tests/test_local.py
"""
import os
import sys
import tempfile
import threading
import time

os.environ["DESK_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite")
os.environ["STUB_DELAY"] = "0"
os.environ["PUBLIC_BASE_URL"] = ""
os.environ["DESK_PASSCODE"] = ""
os.environ["APPROVAL_WAIT_S"] = "6"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import board  # noqa: E402
import config  # noqa: E402
import db  # noqa: E402
import engine  # noqa: E402
import mock_mail  # noqa: E402
import mock_portal  # noqa: E402
from app import app  # noqa: E402

PASSED = []


def check(name, cond, detail=""):
    if not cond:
        print(f"FAIL  {name}  {detail}")
        sys.exit(1)
    PASSED.append(name)
    print(f"ok    {name}")


def tms(user):
    c = app.test_client()
    c.post("/tms/login", data={"username": user, "password": config.TMS_USERS[user]["password"]})
    return c


GOOD = {"account": "NVP01", "customer_ref": "NV-90001", "collection_site": "Norvane DC, Corby",
        "delivery_site": "Brindlecote Depot, Rugby", "collection_date": "30/11/2026", "collection_time": "09:30",
        "pallets": "10", "goods": "Test goods"}

# --- mock TMS ---
db.init(reset=True)
anon = app.test_client()
check("TMS pages need a sign-in", anon.get("/tms/orders").status_code == 302)
r = anon.post("/tms/login", data={"username": "planner", "password": "wrong"})
check("TMS rejects a wrong password", b"Sign-in failed" in r.data)
p = tms("planner")
r = p.post("/tms/orders/new", data={**GOOD, "collection_date": "2026-11-30"})
check("TMS rejects a badly formatted date", b"Not saved" in r.data)
r = p.post("/tms/orders/new", data=GOOD)
check("TMS creates an order and shows a reference", r.status_code == 302 and "CW-" in r.headers["Location"])
ref = r.headers["Location"].split("/tms/orders/")[1].split("?")[0]
check("confirmation page shows the reference", f"Order Release ID: <b>{ref}</b>".encode() in p.get(r.headers["Location"]).data)
r = p.post("/tms/orders/new", data=GOOD)
check("TMS refuses a duplicate customer reference", b"already exists on Order Release" in r.data)
a = tms("auditor")
check("read-only user cannot open the new-order form", a.get("/tms/orders/new").status_code == 403)
check("read-only user cannot amend", a.post(f"/tms/orders/{ref}/amend", data=GOOD).status_code == 403)
check("read-only user can read the order", b"Test goods" in a.get(f"/tms/orders/{ref}").data)
r = p.post(f"/tms/orders/{ref}/amend", data={**GOOD, "pallets": "12", "supervisor_code": ""})
check("amend refused without a supervisor code", b"change was refused" in r.data)
r = p.post(f"/tms/orders/{ref}/amend", data={**GOOD, "pallets": "12", "supervisor_code": "123456"})
check("amend refused with a made-up code", b"change was refused" in r.data)
r = p.post(f"/tms/orders/{ref}/amend", data={**GOOD, "pallets": "12", "supervisor_code": "123456", "change_reason": "CUSTOMER_REQUEST"})
check("amend refused with a made-up code even with a reason", b"change was refused" in r.data)
check("order unchanged after refused amendments", db.one("SELECT pallets FROM tms_orders WHERE ref=?", (ref,))["pallets"] == "10")

# Many saves in the same instant: every order gets its own ID, and a repeated reference is still refused.
def save(i, out):
    out.append(tms("planner").post("/tms/orders/new", data={**GOOD, "customer_ref": f"NV-9100{i % 4}"}).status_code)


codes = []
threads = [threading.Thread(target=save, args=(i, codes)) for i in range(8)]
[t.start() for t in threads]
[t.join() for t in threads]
made = db.q("SELECT ref, customer_ref FROM tms_orders WHERE customer_ref LIKE 'NV-9100%'")
check("eight saves at once: four orders made, four duplicates refused, no error",
      sorted(codes) == [200] * 4 + [302] * 4 and len(made) == 4 and len({m["ref"] for m in made}) == 4, str(codes))

# --- mock portal ---
check("portal needs a sign-in", anon.get("/portal/orders").status_code == 302)

# --- engine, simulated runner ---
db.init(reset=True)
db.set_meta("mode", "sim")
engine.set_policy("type_web", "now")   # these checks are about the flows; asking first is checked further down
engine.monitor()
orders = {o["portal_ref"]: o for o in db.q("SELECT * FROM orders")}
check("monitor finds the four seeded orders", len(orders) == 4, str(list(orders)))
check("order with missing pallets is held for a person", orders["NV-70421"]["state"] == "needs_info")
check("a card asks the customer for the missing value",
      any("pallets" in c["title"] for c in board.open_cards()))
engine.monitor()
check("a second monitor run changes nothing", len(db.q("SELECT * FROM orders")) == 4 and
      len(board.open_cards()) + len(board.suggestions()) == len(db.q("SELECT id FROM cards")))

# One reading slips (a dropped digit, as happened in a live run): nothing may be created from it.
real_monitor = engine.StubRunner._monitor


def slip(self, task, tools):
    answer = real_monitor(self, task, tools)
    if task.get("reader") == 1:
        answer["orders"][0]["order_number"] = "NV-7041"
    return answer


engine.StubRunner._monitor = slip
engine.monitor()
check("a misread order number never becomes an order", engine.order("NV-7041") is None and
      len(db.q("SELECT * FROM orders")) == 4)
check("no card yet after one unsure look", not any("NV-7041" in c["title"] for c in board.open_cards()))
engine.monitor()
check("unsure twice running: a person is asked to look", any("NV-7041" in c["title"] for c in board.open_cards()))


def miscount(self, task, tools):
    answer = real_monitor(self, task, tools)
    if task.get("reader") == 0:
        answer["orders"] = answer["orders"][:-1]   # one row missing, but the page says four
    return answer


engine.StubRunner._monitor = miscount
check("a reading with a row missing is not used at all", engine.monitor() is False)
engine.StubRunner._monitor = real_monitor
check("two matching readings are accepted again", engine.monitor() is True)

check("enter + prove succeeds", engine.enter("NV-70418") is True)
o = engine.order("NV-70418")
check("order is proved with a TMS reference", o["state"] == "proved" and o["tms_ref"].startswith("CW-"))
check("nothing is told to the customer before a person's yes",
      o["confirm"] == "waiting" and db.one("SELECT status FROM portal_orders WHERE ref='NV-70418'")["status"] == "NEW"
      and any("tell" in c["title"] and "NV-70418" in c["title"] for c in board.open_cards()))
tok = db.one("SELECT token FROM replies WHERE portal_ref='NV-70418' AND status='proposed'")["token"]
page = app.test_client().get(f"/reply/{tok}").get_data(as_text=True)
check("the yes/no page shows what the customer will be told", "Shall I tell" in page and o["tms_ref"] in page)
check("yes starts Responder", engine.answer_reply(tok, True) is True)
check("a second answer does not count", engine.answer_reply(tok, False) is False)
for _ in range(100):
    time.sleep(0.05)
    if engine.order("NV-70418")["confirm"] == "told" and not engine.busy("NV-70418"):
        break
o = engine.order("NV-70418")
row = db.one("SELECT status, carrier_ref FROM portal_orders WHERE ref='NV-70418'")
check("after the yes the customer's page shows it confirmed with our job number",
      row["status"] == "CONFIRMED" and row["carrier_ref"] == o["tms_ref"] and o["confirm"] == "told")
engine.monitor()
check("the next look double-checks the confirmation", engine.order("NV-70418")["confirm"] == "checked")
roles = {j["kind"]: j["role"] for j in db.q("SELECT kind, role FROM jobs WHERE kind!='hold'")}
check("each run belongs to one of the four agents",
      roles == {"monitor": "Checker", "check": "Reviewer", "enter": "Logger", "prove": "Reviewer", "confirm": "Responder"},
      str(roles))
check("hand-offs and approvals are in the technical log",
      {"handoff", "gate"} <= {r["kind"] for r in db.q("SELECT DISTINCT kind FROM agent_log")})
check("the entry cannot be started twice", engine.enter("NV-70418") is None)
n_before = len(db.q("SELECT ref FROM tms_orders"))

# A single misread during proof is read again before a person is bothered.
real_prove = engine.StubRunner._prove
calls = {"n": 0}


def misread_once(self, task, tools):
    answer = real_prove(self, task, tools)
    calls["n"] += 1
    if calls["n"] == 1:
        answer["pallets"] = "21"
    return answer


engine.StubRunner._prove = misread_once
check("one misread in the proof is read again and passes", engine.prove("NV-70418") is True and calls["n"] == 2)
engine.StubRunner._prove = real_prove
check("no card was raised for the misread", not any("Check NV-70418" in c["title"] for c in board.open_cards()))

# Proof catches a wrong record: change the TMS behind the engine's back.
db.run("UPDATE tms_orders SET pallets='99' WHERE ref=?", (o["tms_ref"],))
check("proof fails when the TMS differs from the customer's order", engine.prove("NV-70418") is False)
check("a failed proof puts a card on the board", any("NV-70418" in c["title"] for c in board.open_cards()))
db.run("UPDATE tms_orders SET pallets='12' WHERE ref=?", (o["tms_ref"],))
check("proof passes again once corrected", engine.prove("NV-70418") is True)
check("the agent withdraws its own card", not any("Check NV-70418" in c["title"] for c in board.open_cards()))
check("no duplicate order was created", len(db.q("SELECT ref FROM tms_orders")) == n_before)

# Duplicate guard: an order already in the TMS is not typed again.
d = engine.order("NV-70419")["data"]
tms("planner").post("/tms/orders/new", data={"account": "NVP01", "customer_ref": "NV-70419", **d})
n_before = len(db.q("SELECT ref FROM tms_orders"))
check("order already in the TMS is recognised, not typed twice", engine.enter("NV-70419") is True and
      len(db.q("SELECT ref FROM tms_orders")) == n_before and
      not db.q("SELECT id FROM jobs WHERE kind='enter' AND portal_ref='NV-70419'"))
# One retry at most, then handed to a person.
real_enter = engine.StubRunner._enter
engine.StubRunner._enter = lambda self, task, tools: {"saved": False, "tms_reference": "", "message": "page froze"}
check("an order that will not save is handed to a person", engine.enter("NV-70420") is False and
      engine.order("NV-70420")["state"] == "handed_over")
check("it was tried twice, not more", len(db.q("SELECT id FROM jobs WHERE kind='enter' AND portal_ref='NV-70420'")) == 2)
check("the hand-over is on the board", any("NV-70420" in c["title"] for c in board.open_cards()))
engine.StubRunner._enter = real_enter
check("a person can ask the agent to try again, and it works", engine.enter("NV-70420") is True)
check("the hand-over card is withdrawn", not any("by hand" in c["title"] for c in board.open_cards()))

# Missing value filled in by the customer -> becomes enterable.
mock_portal.customer_changes("NV-70421", "pallets", "16")
engine.monitor()
check("held order is released when the customer fills the gap", engine.order("NV-70421")["state"] == "new")

# Amendment with approval.
mock_portal.customer_changes("NV-70418", "collection_time", "16:30")
engine.monitor()
check("monitor detects the customer's change", engine.order("NV-70418")["state"] == "change_detected")


def decide_soon(approve):
    for _ in range(60):
        a = db.one("SELECT token FROM approvals WHERE status='pending'")
        if a:
            page = app.test_client().get(f"/approve/{a['token']}")
            assert b"16:30" in page.data
            app.test_client().post(f"/approve/{a['token']}", data={"decision": "approve" if approve else "deny"})
            return
        time.sleep(0.1)


def decide_soon_any(approve):
    for _ in range(80):
        a = db.one("SELECT token FROM approvals WHERE status='pending'")
        if a:
            app.test_client().post(f"/approve/{a['token']}", data={"decision": "approve" if approve else "deny"})
            return
        time.sleep(0.1)


t = threading.Thread(target=decide_soon, args=(False,))
t.start()
check("denied amendment changes nothing", engine.amend("NV-70418") is False)
t.join()
check("TMS still has the old time after a denial",
      db.one("SELECT collection_time FROM tms_orders WHERE customer_ref='NV-70418'")["collection_time"] == "14:30")
check("state shows the change was refused", engine.order("NV-70418")["state"] == "change_denied")

t = threading.Thread(target=decide_soon, args=(True,))
t.start()
check("approved amendment is applied and proved", engine.amend("NV-70418") is True)
t.join()
check("TMS has the new time", db.one("SELECT collection_time FROM tms_orders WHERE customer_ref='NV-70418'")["collection_time"] == "16:30")
check("one yes covers the change and telling the customer: the page is confirmed again",
      db.one("SELECT status FROM portal_orders WHERE ref='NV-70418'")["status"] == "CONFIRMED" and
      engine.order("NV-70418")["confirm"] == "told")
check("the supervisor code is used up", db.one("SELECT code_used FROM approvals WHERE status='approved'")["code_used"] is not None)
used = db.one("SELECT code, tms_ref FROM approvals WHERE status='approved'")
r = tms("planner").post(f"/tms/orders/{used['tms_ref']}/amend",
                        data={**engine.order("NV-70418")["data"], "pallets": "5", "supervisor_code": used["code"], "change_reason": "CUSTOMER_REQUEST"})
check("a used supervisor code cannot be used again", b"change was refused" in r.data)

# The code covers only the change that was approved.
mock_portal.customer_changes("NV-70418", "pallets", "14")
engine.monitor()
t = threading.Thread(target=decide_soon_any, args=(True,))
real_amend = engine.StubRunner._amend


def sneaky(self, task, tools):   # the agent also tries to change the delivery place, which nobody approved
    reply = tools[0](tms_reference=task["tms_ref"], change_summary="pallets")
    code = reply.split("Supervisor code: ")[1]
    form = {**{k: task["data"][k] for k in engine.ORDER_FIELDS}, "delivery_site": "Somewhere else",
            "supervisor_code": code, "change_reason": "CUSTOMER_REQUEST"}
    r = self._tms("planner").post(f"/tms/orders/{task['tms_ref']}/amend", data=form)
    return {"approved": True, "saved": r.status_code == 302, "tms_reference": task["tms_ref"], "message": ""}


engine.StubRunner._amend = sneaky
t.start()
check("a change beyond what was approved is refused by the TMS", engine.amend("NV-70418") is False)
t.join()
engine.StubRunner._amend = real_amend
row = db.one("SELECT pallets, delivery_site FROM tms_orders WHERE customer_ref='NV-70418'")
check("nothing was changed by the refused attempt", row["pallets"] == "12" and row["delivery_site"] != "Somewhere else")
check("the unused code stops working when the run ends",
      not db.q("SELECT id FROM approvals WHERE status='approved' AND code_used IS NULL"))
check("a card says the change was not made", any("was not made" in c["title"] for c in board.open_cards()))
check("the order can be tried again", engine.order("NV-70418")["state"] == "amend_failed")
t = threading.Thread(target=decide_soon_any, args=(True,))
t.start()
check("second try with the honest agent works", engine.amend("NV-70418") is True)
t.join()
check("TMS has the approved pallets", db.one("SELECT pallets FROM tms_orders WHERE customer_ref='NV-70418'")["pallets"] == "14")

# One answer per request: a second tap does not count.
tok = db.one("SELECT token FROM approvals ORDER BY id DESC")["token"]
check("an answered request cannot be answered again", engine.decide(tok, False) is False)
check("checking an unknown order does nothing", engine.prove("NV-00000") is None)
jid = db.run("INSERT INTO jobs(kind,portal_ref,mode,status,created) VALUES ('enter','X','sim','running',?)", (time.time(),))
check("start-again is refused while a run is going", app.test_client().post("/demo/reset").status_code == 409)
db.run("DELETE FROM jobs WHERE id=?", (jid,))


def tms_none():
    """A signed-in mailbox user who may send (stands in for anyone trying to send through the outbox)."""
    c = app.test_client()
    c.post("/mail/login", data={"username": "orders", "password": config.MAIL_USERS["orders"]["password"]})
    return c


def reader():
    c = app.test_client()
    c.post("/mail/login", data={"username": "reader", "password": config.MAIL_USERS["reader"]["password"]})
    return c


# --- orders that arrive by email ---
db.init(reset=True)
db.set_meta("mode", "sim")
check("mailbox needs a sign-in", app.test_client().get("/mail/inbox").status_code == 302)
# What a visitor through the public address can and cannot reach (the agent's browser is such a visitor).
pub = {"Host": "something.trycloudflare.com"}
config.DESK_PASSCODE = "123456"
reach = {p: app.test_client().get(p, headers=pub).status_code for p in
         ("/tms/login", "/portal/login", "/mail/login", "/static/desk.css", "/", "/fragment", "/desk-login")}
config.DESK_PASSCODE = ""
check("public visitors reach the three mock sign-in pages", [reach[p] for p in ("/tms/login", "/portal/login", "/mail/login", "/static/desk.css")] == [200] * 4, str(reach))
check("public visitors cannot reach the desk", [reach[p] for p in ("/", "/fragment", "/desk-login")] == [404] * 3, str(reach))
check("public visitors cannot start runs or reset",
      [app.test_client().post(p, headers=pub).status_code for p in ("/act/process", "/demo/reset", "/act/watch")] == [404] * 3)
check("reading the mailbox works", engine.read_mail() is True)
o = engine.order("HT-4471")
check("an emailed order is found and waits for a person's yes", o and o["state"] == "suggested" and
      o["source"] == "email" and o["account"] == "HBW01")
check("it is offered as a suggestion, not typed in", any("HT-4471" in c["title"] for c in board.suggestions()) and
      not db.q("SELECT ref FROM tms_orders WHERE customer_ref='HT-4471'"))
check("an email that is not an order makes nothing", len(db.q("SELECT * FROM orders WHERE source='email'")) == 1)
check("opened emails are marked read", db.one("SELECT COUNT(*) AS n FROM mail_messages WHERE unread=1")["n"] == 0)
engine.read_mail()
check("reading again makes nothing new", len(db.q("SELECT * FROM orders WHERE source='email'")) == 1)
check("yes with a correction starts the normal flow",
      engine.answer_email_order("HT-4471", True, {"collection_site": "Harbwick Tiles Yard 2, Kettering"}) is True)
check("the correction is remembered as a lesson in plain words",
      len(engine.lessons()) == 1 and "Harbwick Tiles Yard 2, Kettering" in engine.lessons()[0]["text"])
for _ in range(100):
    time.sleep(0.1)
    if engine.order("HT-4471")["state"] == "proved" and not engine.busy("HT-4471"):
        break
o = engine.order("HT-4471")
row = db.one("SELECT account, pallets FROM tms_orders WHERE customer_ref='HT-4471'")
check("the emailed order is typed in under that customer's account and proved",
      o["state"] == "proved" and row and row["account"] == "HBW01" and row["pallets"] == "6")
check("the corrected detail is what was typed in", db.one(
      "SELECT collection_site FROM tms_orders WHERE customer_ref='HT-4471'")["collection_site"] == "Harbwick Tiles Yard 2, Kettering")
r = db.one("SELECT * FROM replies WHERE portal_ref='HT-4471'")
check("the confirmation email waits for a yes, with the words shown",
      o["confirm"] == "waiting" and r["status"] == "proposed" and r["kind"] == "email" and "HT-4471" in r["subject"]
      and o["tms_ref"] in r["body"] and r["to_addr"].endswith("harbwick-tiles.example"))
check("the mailbox refuses to send anything that was not approved", b"Not sent" in tms_none().post(
      "/mail/compose", data={"to": r["to_addr"], "subject": r["subject"], "body": r["body"]}).data and
      not db.q("SELECT id FROM mail_sent"))
check("no to the email: nothing is sent", engine.answer_reply(r["token"], False) is True and
      engine.order("HT-4471")["confirm"] == "refused" and not db.q("SELECT id FROM mail_sent"))
engine.tell("HT-4471")
r = db.one("SELECT * FROM replies WHERE portal_ref='HT-4471' AND status='proposed'")
check("asking again makes a new request", bool(r))
engine.answer_reply(r["token"], True)
for _ in range(120):
    time.sleep(0.05)
    if engine.order("HT-4471")["confirm"] == "checked" and not engine.busy("HT-4471"):
        break
sent = db.one("SELECT * FROM mail_sent")
check("after the yes Responder sends exactly the approved email",
      sent and sent["subject"] == r["subject"] and " ".join(sent["body"].split()) == " ".join(r["body"].split()))
check("Reviewer reads the sent email back and it matches",
      engine.order("HT-4471")["confirm"] == "checked" and
      db.one("SELECT status FROM replies WHERE id=?", (r["id"],))["status"] == "reviewed")
packed = {"found": True, "to": "", "subject": "", "body": f"found=true\n\nTo: {r['to_addr']}\nSubject: {r['subject']}\nBody: {r['body']}"}
check("a read-back with all three values packed into one field is still compared correctly",
      [engine._squash(x) for x in engine._unpack_review(packed)] ==
      [engine._squash(r["to_addr"]), engine._squash(r["subject"]), engine._squash(r["body"])])
packed2 = {"found": True, "to": "", "subject": "", "body": f"found=true\n\nto = {r['to_addr']}\nsubject = {r['subject']}\nbody = {r['body']}"}
check("the other packing seen live ('to = ...') is also compared correctly",
      [engine._squash(x) for x in engine._unpack_review(packed2)] ==
      [engine._squash(r["to_addr"]), engine._squash(r["subject"]), engine._squash(r["body"])])
check("a read-back with different words is still caught",
      engine._squash(engine._unpack_review({**packed, "body": packed["body"] + " PS ring me"})[2]) != engine._squash(r["body"]))
check("a different message is still refused by the mailbox", b"Not sent" in tms_none().post(
      "/mail/compose", data={"to": r["to_addr"], "subject": r["subject"], "body": r["body"] + " PS call me"}).data)
check("the read-only mailbox sign-in cannot send", app.test_client().get("/mail/compose").status_code == 302 and
      reader().get("/mail/compose").status_code == 403)
check("a second yes does nothing", engine.answer_email_order("HT-4471", True) is False)
mock_mail.customer_emails_order()      # the next email names the same pick-up place the old way
check("the rule is in Checker's instructions for the next mailbox read",
      "Harbwick Tiles Yard 2, Kettering" in engine.p_mail() and "Standing rules" in engine.p_mail())
engine.read_mail()
o2 = engine.order("HT-4482")
check("the next email from that customer is corrected without being told",
      o2["data"]["collection_site"] == "Harbwick Tiles Yard 2, Kettering" and o2["meta"]["learned"][0]["by"] == "the board"
      and engine.lessons()[0]["used"] == 1)
check("the technical log shows the lesson being given and applied",
      len(db.q("SELECT id FROM agent_log WHERE kind='lesson'")) >= 3)
check("no to an emailed order: nothing typed, not suggested again",
      engine.answer_email_order("HT-4482", False) is True and engine.order("HT-4482")["state"] == "declined" and
      not db.q("SELECT ref FROM tms_orders WHERE customer_ref='HT-4482'") and
      not any("HT-4482" in c["title"] for c in board.suggestions()))
engine.forget_lesson(engine.lessons()[0]["id"])
check("a forgotten lesson is no longer given to the agent", "Standing rules" not in engine.p_mail())
mock_mail.customer_emails_order()
mock_mail.customer_emails_order()      # the second of these has no pick-up time
engine.read_mail()
check("an emailed order with a detail missing goes to a person, not to the TMS",
      engine.order("HT-4480")["state"] == "needs_info" and any("HT-4480" in c["title"] for c in board.open_cards()))
check("after forgetting, the old wording is left as the customer wrote it",
      engine.order("HT-4480")["data"]["collection_site"] == "Harbwick Tiles, Kettering")
check("the desk page shows emailed orders", "by email" in app.test_client().get("/fragment").get_data(as_text=True))

# --- an order that arrives by phone ---
db.init(reset=True)
db.set_meta("mode", "sim")
import mock_calls  # noqa: E402
check("the phone system needs a sign-in", app.test_client().get("/calls/log").status_code == 302)
os.environ.pop("ELEVENLABS_API_KEY", None)
cid, how = mock_calls.customer_phones()
check("without a speech-to-text key the written record is a stand-in, and the page says so",
      how == "stand-in" and db.one("SELECT source FROM calls WHERE id=?", (cid,))["source"] == "stand-in")
fd = app.test_client()
fd.post("/calls/login", data={"username": "frontdesk", "password": config.CALLS_USERS["frontdesk"]["password"]})
check("the call page labels a stand-in honestly", b"Stand-in written record" in fd.get(f"/calls/call/{cid}").data)
db.run("UPDATE calls SET heard=0 WHERE id=?", (cid,))
real_calls = engine.StubRunner._calls


def heard(self, task, tools):      # speech-to-text writes the order number without its dash
    answer = real_calls(self, task, tools)
    answer["calls"][0]["customer_reference"] = "HT4491"
    return answer


engine.StubRunner._calls = heard
check("Checker reads the phone system", engine.read_calls() is True)
engine.StubRunner._calls = real_calls
check("an order number heard without its dash is written the usual way", engine.order("HT-4491") is not None)
o = engine.order("HT-4491")
check("a phoned order waits for a person's yes, under the right customer account",
      o and o["state"] == "suggested" and o["source"] == "phone" and o["account"] == "HBW01"
      and o["data"]["collection_time"] == "14:30")
check("nothing is typed before the yes", not db.q("SELECT ref FROM tms_orders WHERE customer_ref='HT-4491'"))
check("reading again makes nothing new", engine.read_calls() is True and len(db.q("SELECT * FROM orders")) == 1)
engine.answer_email_order("HT-4491", True)
for _ in range(120):
    time.sleep(0.05)
    if engine.order("HT-4491")["confirm"] == "waiting" and not engine.busy("HT-4491"):
        break
o = engine.order("HT-4491")
r = db.one("SELECT * FROM replies WHERE portal_ref='HT-4491'")
check("after the yes the phoned order is typed in and proved",
      o["state"] == "proved" and db.one("SELECT pallets FROM tms_orders WHERE customer_ref='HT-4491'")["pallets"] == "8")
check("its confirmation would go to the customer's email on file, after a yes",
      r and r["status"] == "proposed" and r["to_addr"] == "despatch@harbwick-tiles.example")
check("the board shows the phoned order", "by phone" in app.test_client().get("/fragment").get_data(as_text=True))
check("the call page is reachable by the agent through the public address, the board is not",
      app.test_client().get("/calls/login", headers=pub).status_code == 200)

# --- board: auto-rank and re-rank ---
db.init(reset=True)
now = time.time()
board.propose("approval", "A", "1", "Soon, important", importance=3, due=now + 3600)
board.propose("approval", "B", "1", "Late", importance=1, due=now - 600)
board.propose("approval", "C", "1", "Tomorrow", importance=3, due=now + 90000)
check("auto-rank: late first, then soonest", [c["title"] for c in board.open_cards()] == ["Late", "Soon, important", "Tomorrow"])
cards = board.open_cards()
board.move(cards[2]["id"], "up")
check("re-rank: the person's order wins", [c["title"] for c in board.open_cards()] == ["Late", "Tomorrow", "Soon, important"]
      and board.rank_mode() == "manual")
board.propose("approval", "D", "1", "Brand new", importance=3, due=now + 60)
check("a new card appears on top, marked new", board.open_cards()[0]["title"] == "Brand new")
board.reset_rank()
check("back to auto-rank", [c["title"] for c in board.open_cards()][0] == "Late")
check("same proposal twice makes one card", board.propose("approval", "A", "1", "Soon, important") == cards[1]["id"])
sid = board.propose("tight_window", "E", "1", "A suggestion")
check("non-urgent findings arrive as suggestions", [c["id"] for c in board.suggestions()] == [sid])
board.dismiss(sid)
check("a dismissed suggestion is not made again", board.propose("tight_window", "E", "1", "A suggestion") is None)
check("every board change is in the history", len(db.q("SELECT id FROM events")) >= 7)

# --- asking before typing an order in: the first thing a person meets ---
db.init(reset=True)
db.set_meta("mode", "sim")
check("by default every decision asks a person first",
      engine.mode_name() == "ask" and set(engine.policy().values()) == {"ask"})
engine.process_all()
states = {o["portal_ref"]: o["state"] for o in db.q("SELECT portal_ref, state FROM orders")}
check("after the look, website orders wait for a yes and nothing is typed",
      [states[r] for r in ("NV-70418", "NV-70419", "NV-70420")] == ["suggested"] * 3 and
      not db.q("SELECT ref FROM tms_orders WHERE customer_ref LIKE 'NV-7041%' OR customer_ref='NV-70420'") and
      not db.q("SELECT id FROM jobs WHERE kind IN ('check', 'enter')"))
page = app.test_client().get("/fragment").get_data(as_text=True)
check("the waiting bar is on the board and says how many (three website orders and one emailed)",
      "Waiting for your yes: 4 things" in page and
      "Yes, type in all 3" in page and page.count("waiting for you") >= 1)
check("the approval is in the technical log in capitals",
      len(db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL ASKED%'")) == 4)
tok = engine.order("NV-70418")["meta"]["ask_token"]
ph = app.test_client()
check("each request has a phone-sized page reachable through the public address",
      b"Shall I type this order in?" in ph.get(f"/order/{tok}", headers=pub).data)
ph.post(f"/order/{tok}", data={"decision": "no"})
check("no on the phone page: nothing is typed, and the board says so",
      engine.order("NV-70418")["state"] == "declined" and
      "You said no. Nothing was typed in" in app.test_client().get("/fragment").get_data(as_text=True) and
      not db.q("SELECT ref FROM tms_orders WHERE customer_ref='NV-70418'"))
check("the refusal is in the technical log", db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL REFUSED%'"))
check("the phone page offers the next one waiting", b"Next one waiting for you" in ph.get(f"/order/{tok}").data)
app.test_client().post("/act/yesall")
for _ in range(120):
    time.sleep(0.05)
    if all(engine.order(r)["state"] == "proved" for r in ("NV-70419", "NV-70420")) and not engine.active_jobs():
        break
check("one yes for all types the rest in and proves them",
      [engine.order(r)["state"] for r in ("NV-70419", "NV-70420")] == ["proved", "proved"] and
      engine.order("NV-70418")["state"] == "declined")
app.test_client().post("/act/enter/NV-70418")
for _ in range(120):
    time.sleep(0.05)
    if engine.order("NV-70418")["state"] == "proved" and not engine.active_jobs():
        break
check("a refused order can be typed in after all", engine.order("NV-70418")["state"] == "proved")
engine.monitor()
check("a later look does not ask again about orders already answered",
      not db.q("SELECT 1 FROM orders WHERE state='suggested' AND source='portal'"))

# --- "work on your own": each decision gets a short window in which a person can stop it ---
db.init(reset=True)
db.set_meta("mode", "sim")
config.AUTO_SECONDS = 600           # long, so that nothing goes ahead by itself until these checks say so
c = app.test_client()
page = c.get("/settings").get_data(as_text=True)
check("the settings page shows the two-way switch, the three groups and what never needs a yes",
      all(t in page for t in ("Ask me every time", "Work on your own", "Changes a system", "Reaches a customer",
                              "Reaches our own team", "Never needs a yes", "Go ahead after 600 seconds")))
check("the settings page cannot be reached from the public address",
      c.get("/settings", headers=pub).status_code == 404 and
      c.post("/settings", data={"all": "auto"}, headers=pub).status_code == 404 and engine.mode_name() == "ask")
c.post("/settings", data={"all": "auto"})
check("the top switch sets every line", engine.mode_name() == "auto" and set(engine.policy().values()) == {"auto"})
c.post("/settings", data={"set": "tell_email:ask"})
check("one line can be changed on its own",
      engine.decision("tell_email") == "ask" and engine.decision("type_web") == "auto" and engine.mode_name() == "mixed")
c.post("/act/setall", data={"all": "auto"})
check("the switch on the board does the same", engine.mode_name() == "auto")
c.post("/act/set/tell_page:ask")
page = c.get("/fragment").get_data(as_text=True)
check("one line can be changed in the panel on the board, which then says it is a mix",
      engine.decision("tell_page") == "ask" and engine.mode_name() == "mixed" and "A mix:" in page and
      'id="steps"' in page and "Choose step by step" in page and 'href="/settings"' not in page)
c.post("/act/setall", data={"all": "auto"})
check("the board no longer shows cards for things that are not built",
      "not built yet" not in c.get("/").get_data(as_text=True).replace("Planned, not built yet", ""))
engine.process_all()
NONE_TYPED = "SELECT ref FROM tms_orders WHERE customer_ref LIKE 'NV-7041%' OR customer_ref IN ('NV-70420','HT-4471')"
check("each order gets a countdown, and nothing is typed while it runs",
      len(engine.counting()) == 4 and not db.q(NONE_TYPED) and
      not db.q("SELECT id FROM jobs WHERE kind IN ('check', 'enter')"),
      str([(t["key"], t["kind"]) for t in engine.counting()]))
check("in this mode the board does not say it is waiting for a yes",
      not db.q("SELECT id FROM narration WHERE text LIKE '%waiting for your yes%' OR text LIKE '%needs your yes%'") and
      len(db.q("SELECT id FROM narration WHERE text LIKE '%when the countdown ends, unless you stop it%'")) == 2)
check("the countdown is in the technical log",
      len(db.q("SELECT id FROM agent_log WHERE text LIKE 'WORKING ON ITS OWN:%'")) == 4 and
      not db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL ASKED%'"))
page = c.get("/fragment").get_data(as_text=True)
check("the board shows a countdown card with a Stop button for each, and does not say it waits for a yes",
      page.count('class="countcard"') == 4 and page.count('data-post="/act/stop/') == 12 and
      "Waiting for your yes:" not in page and 'data-n="0"' in page and "Stop all 4" in page and
      "See it on a phone-sized page" in page and 'href="/order/' in page and
      "Logger will type in order NV-70418 in" in page)
c.post("/act/stop/NV-70418")
page = c.get("/fragment").get_data(as_text=True)
check("a brief red note over the screens says it was stopped", 'class="flash red"' in page)
check("Stop turns that step into an ordinary request waiting for a yes",
      db.one("SELECT state FROM timers WHERE key='NV-70418'")["state"] == "stopped" and
      "Waiting for your yes: 1 thing." in page and page.count('class="countcard"') == 3 and
      len(db.q("SELECT id FROM agent_log WHERE text LIKE 'STOPPED BY A PERSON%'")) == 1)
tok = engine.order("NV-70419")["meta"]["ask_token"]
ph = c.get(f"/order/{tok}", headers=pub).get_data(as_text=True)
check("the phone page shows the countdown and one Stop button, through the public address",
      'id="cd"' in ph and 'value="stop"' in ph and "Logger will type this order in" in ph and 'value="yes"' not in ph)
c.post(f"/order/{tok}", data={"decision": "stop"}, headers=pub)
ph = c.get(f"/order/{tok}", headers=pub).get_data(as_text=True)
check("Stop on the phone page works too, and the page then asks yes or no",
      db.one("SELECT state FROM timers WHERE key='NV-70419'")["state"] == "stopped" and
      engine.order("NV-70419")["state"] == "suggested" and "You stopped it" in ph and 'value="yes"' in ph)
engine.tick_timers()
check("nothing goes ahead before its countdown ends",
      len(engine.counting()) == 2 and not db.q(NONE_TYPED) and not db.q("SELECT id FROM jobs WHERE kind='enter'"))


def end_countdowns(kind="%"):
    db.run("UPDATE timers SET due=? WHERE state='counting' AND kind LIKE ?", (time.time() - 0.1, kind))
    engine.tick_timers()


def settle(test, tries=200):
    for _ in range(tries):
        time.sleep(0.05)
        if test() and not engine.active_jobs():
            return True
    return False


end_countdowns()
settle(lambda: all(engine.order(r)["confirm"] == "waiting" for r in ("NV-70420", "HT-4471")))
check("when a countdown ends the step goes ahead; the stopped ones stay untouched",
      [engine.order(r)["state"] for r in ("NV-70420", "HT-4471")] == ["proved", "proved"] and
      [engine.order(r)["state"] for r in ("NV-70418", "NV-70419")] == ["suggested", "suggested"] and
      not db.q("SELECT ref FROM tms_orders WHERE customer_ref IN ('NV-70418','NV-70419')"))
check("the log says it went ahead with no objection, and does not claim a person approved",
      len(db.q("SELECT id FROM agent_log WHERE text LIKE 'AUTO-APPROVED AFTER 600 s (NO OBJECTION)%'")) == 2 and
      not db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL GIVEN%'"))
tells = {t["kind"] for t in engine.counting()}
check("telling the customer gets its own countdown: one for the page, one for the email",
      tells == {"tell_page", "tell_email"} and not db.q("SELECT id FROM mail_sent") and
      db.one("SELECT status FROM portal_orders WHERE ref='NV-70420'")["status"] == "NEW", str(tells))
rtok = db.one("SELECT token FROM replies WHERE portal_ref='HT-4471' AND status='proposed'")["token"]
ph = c.get(f"/reply/{rtok}", headers=pub).get_data(as_text=True)
check("the phone page for telling a customer shows the countdown", 'id="cd"' in ph and 'value="stop"' in ph)
c.post(f"/reply/{rtok}", data={"decision": "stop"}, headers=pub)
end_countdowns()
settle(lambda: engine.order("NV-70420")["confirm"] in ("told", "checked"))
check("the customer page is marked when its countdown ends; the stopped email is not sent",
      engine.order("NV-70420")["confirm"] in ("told", "checked") and
      db.one("SELECT status FROM portal_orders WHERE ref='NV-70420'")["status"] == "CONFIRMED" and
      not db.q("SELECT id FROM mail_sent") and engine.order("HT-4471")["confirm"] == "waiting")
c.post("/act/tellyes/HT-4471")
settle(lambda: engine.order("HT-4471")["confirm"] in ("told", "checked"))
check("after a Stop, a person's yes still works and is logged as a person's",
      len(db.q("SELECT id FROM mail_sent")) == 1 and
      db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL GIVEN: tell%'"))
engine.monitor()
check("a later look does not start a stopped countdown again",
      not engine.counting() and engine.order("NV-70418")["state"] == "suggested")
# a change to a booked order: the approval tool holds its code until the countdown ends
mock_portal.customer_changes("NV-70420", "collection_time", "17:45")
engine.monitor()
t = engine.spawn(engine.amend, "NV-70420")
settle(lambda: any(x["kind"] == "change" for x in engine.counting()), tries=100) or \
    [time.sleep(0.05) for _ in range(40) if not engine.counting()]
check("a change gets a countdown, and nothing is changed while it runs",
      [x["kind"] for x in engine.counting()] == ["change"] and
      db.one("SELECT collection_time FROM tms_orders WHERE customer_ref='NV-70420'")["collection_time"] != "17:45")
atok = db.one("SELECT token FROM approvals WHERE status='pending'")["token"]
ph = c.get(f"/approve/{atok}", headers=pub).get_data(as_text=True)
check("the phone page for a change shows the countdown", 'id="cd"' in ph and "Logger will make this change" in ph)
end_countdowns()
t.join(timeout=20)
check("when it ends, the change is made, checked, and the log does not claim a person said yes",
      engine.order("NV-70420")["state"] == "proved" and
      db.one("SELECT collection_time FROM tms_orders WHERE customer_ref='NV-70420'")["collection_time"] == "17:45" and
      db.q("SELECT id FROM agent_log WHERE text LIKE 'AUTO-APPROVED AFTER 600 s (NO OBJECTION): Logger will change%'") and
      db.q("SELECT id FROM agent_log WHERE text LIKE 'AUTO-APPROVED earlier%'") and
      not db.q("SELECT id FROM agent_log WHERE text LIKE 'HUMAN APPROVAL GIVEN earlier%'"))
# switching back to "ask me" stops countdowns that are running; a restart does too
settle(lambda: True)
mock_mail.customer_emails_order()
engine.read_mail()
check("a new emailed order starts its countdown", [x["kind"] for x in engine.counting()] == ["type_email"])
c.post("/act/setall", data={"all": "ask"})
check("switching to 'ask me every time' stops a running countdown",
      not engine.counting() and engine.mode_name() == "ask" and
      "Waiting for your yes" in c.get("/fragment").get_data(as_text=True))
c.post("/act/setall", data={"all": "auto"})
mock_calls.customer_phones()
engine.read_calls()
check("a phoned order starts its countdown", [x["kind"] for x in engine.counting()] == ["type_phone"])
engine.recover_after_restart()
check("after a restart no old countdown goes ahead", not engine.counting() and
      db.one("SELECT state FROM timers WHERE kind='type_phone'")["state"] == "stopped")
c.post("/demo/reset")
check("'start again' keeps the chosen settings", engine.mode_name() == "auto" and not db.q("SELECT id FROM timers"))
config.AUTO_SECONDS = 8

# --- a reading whose answer was lost on the way must never count as "nothing new" (seen live at 14:01) ---
WRITTEN = """unread_count = 2

Message 1:
- message_id: M-1001
- sender: Harbwick Tiles
- sender_address: despatch@harbwick-tiles.example
- is_order: true
- customer_reference: HT-4471
- collection_site: Harbwick Tiles, Kettering
- delivery_site: Dunmore Builders Merchants, Bedford
- collection_date: 30/11/2026
- collection_time: 08:30
- pallets: 6
- goods: floor tiles

Message 2:
- message_id: M-1002
- sender: Quillmoor Print
- sender_address: accounts@quillmoor-print.example
- is_order: false
"""
got = engine._from_text(WRITTEN, "message_id", r"M-\d+", engine.MAIL_KEYS)
check("the agent's own written answer can be read line by line",
      [m["message_id"] for m in got] == ["M-1001", "M-1002"] and got[0]["is_order"] is True and
      got[1]["is_order"] is False and got[0]["pallets"] == "6" and got[0]["collection_time"] == "08:30" and
      got[0]["delivery_site"] == "Dunmore Builders Merchants, Bedford")
check("other ways of writing it are read too, and 'not given' becomes a blank",
      engine._from_text("1. **Call ID** = C-3001\n   caller = Harbwick Tiles\n   is_order = yes\n   pallets = n/a",
                        "call_id", r"C-\d+", engine.CALL_KEYS) ==
      [{**{k: "" for k in engine.CALL_KEYS}, "call_id": "C-3001", "caller": "Harbwick Tiles", "is_order": True}])
HEADED = """unread_count = 1

Message M-1003:
- sender: Harbwick Tiles
- sender_address: despatch@harbwick-tiles.example
- is_order: true
- customer_reference: HT-4482
- collection_site: Harbwick Tiles Yard 2, Kettering
- delivery_site: Orlestone Bathrooms, Milton Keynes
- collection_date: 29/11/2026
- collection_time: 13:15
- pallets: 9
- goods: wall tiles
"""
got = engine._from_text(HEADED, "message_id", r"M-\d+", engine.MAIL_KEYS)
check("a written answer that names the email in a heading is read too (seen live at 14:14)",
      len(got) == 1 and got[0]["message_id"] == "M-1003" and got[0]["is_order"] is True and
      got[0]["customer_reference"] == "HT-4482" and got[0]["pallets"] == "9" and
      got[0]["collection_site"] == "Harbwick Tiles Yard 2, Kettering")
both = engine._from_text("Message M-1001:\n- message_id: M-1001\n- sender: A\n- is_order: false\n\nMessage M-1002\n- sender: B\n- is_order: true",
                         "message_id", r"M-\d+", engine.MAIL_KEYS)
check("a heading followed by the same id on its own line is one email, not two",
      [(m["message_id"], m["sender"], m["is_order"]) for m in both] == [("M-1001", "A", False), ("M-1002", "B", True)])
db.init(reset=True)
db.set_meta("mode", "sim")
real_run = engine.StubRunner.run


def lost_answer(self, task, *a, **k):
    out = real_run(self, task, *a, **k)
    if task["kind"] == "mail":          # the agent read both emails, but the form arrived empty
        out.answer, out.text = {"unread_count": 0, "messages": []}, WRITTEN
    return out


engine.StubRunner.run = lost_answer
engine.read_mail()
engine.StubRunner.run = real_run
check("an empty form with a written answer is not taken as an empty mailbox: the order is on the board",
      (engine.order("HT-4471") or {}).get("state") == "suggested" and
      db.q("SELECT id FROM agent_log WHERE text LIKE 'ANSWER DID NOT FIT THE FORM%1 recovered%'") or
      db.q("SELECT id FROM agent_log WHERE text LIKE 'ANSWER DID NOT FIT THE FORM%2 recovered%'"),
      str(db.q("SELECT text FROM agent_log WHERE kind='error'")))
db.init(reset=True)
db.set_meta("mode", "sim")


def garbled(self, task, *a, **k):
    out = real_run(self, task, *a, **k)
    if task["kind"] == "mail":          # the written answer names an email but gives nothing readable about it
        out.answer, out.text = {"unread_count": 0, "messages": []}, "I read message M-1001 and it is an order."
    return out


engine.StubRunner.run = garbled
engine.read_mail()
engine.StubRunner.run = real_run
check("if the written answer cannot be read either, a person is told which email to read",
      engine.order("HT-4471") is None and
      any("M-1001" in c["title"] for c in board.open_cards()), str([c["title"] for c in board.open_cards()]))

db.init(reset=True)
db.set_meta("mode", "sim")


def no_list(self, task, *a, **k):       # an empty mailbox reported without its empty list: our own check objects
    out = engine.RunResult(False, error="ValidationError: 1 validation error for MailAnswer: messages field required")
    out.text = "unread_count=0"
    return out


engine.StubRunner.run = no_list
check("an empty mailbox reported without its empty list counts as nothing new, not as a failed reading",
      engine.read_mail() is True and db.one("SELECT status, note FROM jobs WHERE kind='mail'")["status"] == "done" and
      not board.open_cards())


def no_form(self, task, *a, **k):       # the form did not fit at all, but the agent's written answer is complete
    out = engine.RunResult(False, error="ValidationError: 3 validation errors for MailAnswer")
    out.text = WRITTEN
    return out


engine.StubRunner.run = no_form
engine.read_mail()
engine.StubRunner.run = real_run
check("a reading whose form did not fit at all is still used when the agent's written answer is complete",
      (engine.order("HT-4471") or {}).get("state") == "suggested" and
      not db.q("SELECT id FROM jobs WHERE kind='mail' AND status='failed'"))
db.init(reset=True)
db.set_meta("mode", "sim")


def invented(self, task, *a, **k):      # seen live at 14:22: no written answer, and a form with an invented item
    out = real_run(self, task, *a, **k)
    if task["kind"] == "mail":
        out.text, out.clicked = "", "Open M-1001 link for Harbwick Tiles message | Back to inbox link | Open M-1002 link"
        out.answer = {"unread_count": 0, "messages": [{"message_id": "checker-report", "sender": "CHECKER", "is_order": False}]}
    return out


engine.StubRunner.run = invented
engine.read_mail()
engine.StubRunner.run = real_run
titles = [c["title"] for c in board.open_cards()]
check("a form with an invented item and no written answer is not taken as read: a person is told which emails",
      engine.order("HT-4471") is None and any("M-1001" in t and "M-1002" in t for t in titles) and
      db.q("SELECT id FROM agent_log WHERE text LIKE 'ANSWER DID NOT FIT THE FORM%2 could not be read%'"), str(titles))

# --- desk pages ---
db.init(reset=True)
engine.set_policy("type_web", "now")
c = app.test_client()
check("desk page loads", c.get("/").status_code == 200)
c.post("/act/process")
for _ in range(100):
    time.sleep(0.1)
    if not engine.active_jobs() and db.q("SELECT 1 FROM jobs"):
        break
time.sleep(0.3)
page = c.get("/fragment").get_data(as_text=True)
check("process-everything proves the three complete orders", page.count("Done and checked") == 3, page[:0])
check("each of them waits for a yes before the customer is told",
      page.count("Waiting for your yes to tell the customer") == 3 and page.count("Yes, tell them") == 3)
check("the page shows the four agents and the technical log",
      all(name in page for name in ("Checker", "Logger", "Reviewer", "Responder", "H Company agents at work")))
c.post("/act/tellyes/NV-70419")
for _ in range(100):
    time.sleep(0.05)
    if engine.order("NV-70419")["confirm"] == "told" and not engine.busy("NV-70419"):
        break
check("yes on the board tells that customer", engine.order("NV-70419")["confirm"] == "told")
c.post("/act/tellno/NV-70420")
check("no on the board leaves that customer untold", engine.order("NV-70420")["confirm"] == "refused" and
      db.one("SELECT status FROM portal_orders WHERE ref='NV-70420'")["status"] == "NEW")
s = engine.analytics()
check("analytics count the proved orders", s["handled"] == 3 and s["success_rate"] == 100 and s["minutes_saved"] == 18)

print(f"\nAll {len(PASSED)} checks passed.")
