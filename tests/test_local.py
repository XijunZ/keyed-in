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
db.set_meta("ask_typing", "never")     # these checks are about the flows; asking first is checked further down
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
check("an answer for an empty mailbox or call log without its empty list still counts as 'nothing new'",
      engine.MailAnswer.model_validate({"unread_count": 0}).messages == [] and
      engine.CallsAnswer.model_validate({"new_count": 0}).calls == [])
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
check("by default the board asks before typing any order in", engine.ask_mode() == "every")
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
db.init(reset=True)
db.set_meta("mode", "sim")
app.test_client().post("/act/askmode", data={"mode": "unusual"})
engine.monitor()
states = {o["portal_ref"]: o["state"] for o in db.q("SELECT portal_ref, state FROM orders")}
usual = [r for r in ("NV-70418", "NV-70419", "NV-70420") if not engine.unusual(engine.order(r)["data"])]
check("with 'only when unusual', ordinary orders are not asked about and unusual ones are",
      all(states[r] == "new" for r in usual) and
      all(states[r] == "suggested" for r in ("NV-70418", "NV-70419", "NV-70420") if r not in usual), str(states))

# --- desk pages ---
db.init(reset=True)
db.set_meta("ask_typing", "never")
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
