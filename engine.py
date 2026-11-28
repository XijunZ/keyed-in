"""The engine: starts agent runs, checks their work, and keeps the record.

Four kinds of run:
  monitor  read the customer portal and list its orders
  enter    create one order in the TMS
  prove    read the order back with a read-only login; our code compares the fields
  amend    change an order in the TMS; needs a person's approval through a custom tool
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
import traceback
from datetime import datetime
from typing import List

from pydantic import BaseModel, Field

import board
import config
import db

ORDER_FIELDS = ["collection_site", "delivery_site", "collection_date", "collection_time", "pallets", "goods"]
LABELS = {"collection_site": "Collection site", "delivery_site": "Delivery site",
          "collection_date": "Collection date", "collection_time": "Collection time", "pallets": "Pallets",
          "goods": "Goods"}
_slots = threading.Semaphore(config.MAX_PARALLEL_RUNS)
_guard = threading.Lock()


# ---------- answer shapes the agent must return (kept flat) ----------

class PortalRow(BaseModel):
    order_number: str
    status: str
    collection_site: str
    delivery_site: str
    collection_date: str
    collection_time: str
    pallets: str
    goods: str
    change_note: str = ""
    carrier_reference: str = ""


class MonitorAnswer(BaseModel):
    row_count: int          # the number the page itself shows in "N orders."
    orders: List[PortalRow]


class EntryAnswer(BaseModel):
    saved: bool
    tms_reference: str
    message: str = ""


class ProofAnswer(BaseModel):
    found: bool
    tms_reference: str = ""
    account_code: str = ""
    customer_reference: str = ""
    collection_site: str = ""
    delivery_site: str = ""
    collection_date: str = ""
    collection_time: str = ""
    pallets: str = ""
    goods: str = ""


class MailMessage(BaseModel):
    message_id: str
    sender: str
    sender_address: str = ""
    is_order: bool
    customer_reference: str = ""
    collection_site: str = ""
    delivery_site: str = ""
    collection_date: str = ""
    collection_time: str = ""
    pallets: str = ""
    goods: str = ""


class MailAnswer(BaseModel):
    # Seen live today, all after 14:00: the form H makes from the agent's written answer can arrive empty (three
    # times, with the list optional) or filled with an invented item (once, with the list required), although the
    # agent had opened and read the emails. So the form alone is never trusted: _whole_reading compares it with
    # the agent's own written answer and with the emails the agent opened, recovers what it can from the written
    # answer, and puts anything else in front of a person. The list is optional so that an empty mailbox
    # reported without its empty list is simply "nothing new".
    unread_count: int = 0
    messages: List[MailMessage] = []


class CallItem(BaseModel):
    call_id: str
    caller: str
    is_order: bool
    customer_reference: str = ""
    collection_site: str = ""
    delivery_site: str = ""
    collection_date: str = ""
    collection_time: str = ""
    pallets: str = ""
    goods: str = ""


class CallsAnswer(BaseModel):
    new_count: int = 0
    calls: List[CallItem] = []  # optional, for the same reason as the list in MailAnswer


MAIL_KEYS = list(MailMessage.model_fields)
CALL_KEYS = list(CallItem.model_fields)


class ConfirmAnswer(BaseModel):
    confirmed: bool
    message: str = ""


class ReplyAnswer(BaseModel):
    sent: bool
    message: str = ""


class ReviewAnswer(BaseModel):
    found: bool
    to: str = Field("", description="Only the address shown in the To line of the sent message.")
    subject: str = Field("", description="Only the text of the Subject line of the sent message.")
    body: str = Field("", description="Only the message text in the box. Never put the To or Subject here.")


class AmendAnswer(BaseModel):
    approved: bool
    saved: bool
    tms_reference: str = ""
    message: str = ""


# ---------- the four agents ----------
# Each kind of run belongs to one named agent. Every run is its own H Agents API session with that agent's own
# standing instructions in front of the task. The board (this program) passes work from one to the next.
ROLE = {"monitor": "Checker", "mail": "Checker", "calls": "Checker", "check": "Reviewer", "prove": "Reviewer", "review": "Reviewer",
        "enter": "Logger", "amend": "Logger", "confirm": "Responder", "reply": "Responder"}
TEAM = "one of four agents on a haulier's dispatch board (Checker, Logger, Reviewer, Responder)"
ROLE_INTRO = {
    "Checker": f"You are CHECKER, {TEAM}. Your only job is to look at the places work comes in and report exactly "
               f"what you see there. You never change, send or confirm anything.",
    "Logger": f"You are LOGGER, {TEAM}. Your only job is to type one order, or one approved change, into the "
              f"haulier's transport system, exactly as it is given to you. You never decide what should be typed.",
    "Reviewer": f"You are REVIEWER, {TEAM}. Your only job is to look at what is on the screen after another agent "
                f"has worked, and report it exactly. You sign in with a read-only account and never change anything.",
    "Responder": f"You are RESPONDER, {TEAM}. Your only job is to give a customer the one message that a person has "
                 f"already approved, exactly as it is given to you. You never write a message of your own.",
}
ROLE_DOES = {"Checker": "looks for new and changed work", "Logger": "types it into the transport system",
             "Reviewer": "checks it was done correctly", "Responder": "tells the customer, after your yes"}


# ---------- small helpers ----------

def _squash(text):
    return " ".join(str(text or "").split()).casefold()


def norm(value):
    value = " ".join(str(value or "").split()).casefold()
    return "" if value in ("tbc", "-", "n/a") else value


def fingerprint(data):
    return hashlib.sha256("|".join(norm(data.get(k)) for k in ORDER_FIELDS).encode()).hexdigest()[:16]


def missing_fields(data):
    return [LABELS[k] for k in ORDER_FIELDS if not norm(data.get(k))]


def due_ts(data):
    try:
        return datetime.strptime(f"{data['collection_date']} {data['collection_time']}", "%d/%m/%Y %H:%M").timestamp()
    except (ValueError, KeyError):
        return None


def diff(old, new):
    return [{"field": LABELS[k], "key": k, "old": old.get(k, ""), "new": new.get(k, "")}
            for k in ORDER_FIELDS if norm(old.get(k)) != norm(new.get(k))]


def mode():
    m = db.get_meta("mode", "sim")
    return m if (m == "sim" or live_ready()) else "sim"


def live_ready():
    return bool(config.PUBLIC_BASE_URL and os.getenv("HAI_API_KEY") and
                config.SECRET_KEY != "local-dev-only-not-a-secret")


def base_url():
    return config.PUBLIC_BASE_URL if mode() == "live" else f"http://127.0.0.1:{config.PORT}"


# ---------- runners: the live H agent, and a local stand-in for testing ----------

class RunResult:
    def __init__(self, ok, answer=None, session_id="", replay_url="", outcome="", error="", steps=0):
        self.ok, self.answer, self.session_id, self.replay_url = ok, answer or {}, session_id, replay_url
        self.outcome, self.error, self.steps = outcome, error, steps
        self.text = ""      # what the agent itself wrote as its answer, before it was turned into the form asked for
        self.clicked = ""   # the agent's own descriptions of what it clicked ("Open M-1001 link ..."), joined


class LiveRunner:
    """Runs one task on the H Agents API: an AI agent operating a real browser in H's cloud."""

    def run(self, task, prompt, start_url, schema, tools=None, agent=None, max_time_s=None, job_id=None):
        from hai_agents import Client
        client = Client(api_key=os.environ["HAI_API_KEY"])
        max_time_s = max_time_s or config.MAX_TIME_S
        session_id, view_url, events, res, error = "", "", [], None, ""
        try:
            for attempt in range(5):
                try:
                    handle = client.start_session(
                        agent=agent or config.AGENT_ACT, messages=prompt,
                        overrides={"agent.environments[kind=web].start_url": start_url,
                                   "agent.environments[kind=web].mode": config.BROWSER_MODE},
                        answer_schema=schema, tools=tools or None, max_steps=config.MAX_STEPS,
                        max_time_s=max_time_s)
                    break
                except Exception as exc:   # too many sessions at once (H allows three): wait for one to end
                    if getattr(exc, "status_code", None) != 429 or attempt == 4:
                        raise
                    time.sleep(8)
            session_id = handle.id
            try:
                view_url = handle.get().agent_view_url or ""
            except Exception:
                pass
            if job_id:
                db.run("UPDATE jobs SET session_id=?, view_url=? WHERE id=?", (session_id, view_url, job_id))
            # Follow the agent step by step: this also runs our approval tool when the agent calls it.
            # Short polls: with the default 20-second poll, a run that had already finished kept us waiting up to
            # 20 seconds more before we noticed (measured: 57s on our clock for a 39s session).
            log(job_id, "session", f"session {session_id[:8]} created: agent {agent or config.AGENT_ACT}, "
                                   f"start page {start_url.split('//', 1)[-1].split('/', 1)[-1][:60]}")
            for ev in handle.stream(wait_for_seconds=3, timeout_seconds=max_time_s + 90):
                events.append(ev)
                for line in narrate_event(ev):
                    say(job_id, line)
                log_event(job_id, ev)
            res = handle.wait_for_completion(timeout_seconds=30)
        except Exception as exc:  # includes an answer that does not fit the schema, and wait time-outs
            error = f"{type(exc).__name__}: {exc}"[:500]
        def state():
            current = client.sessions.get_session_status(session_id).status
            return str(getattr(current, "value", current))

        status = str(getattr(getattr(res, "status", ""), "value", getattr(res, "status", "")))
        if session_id:
            try:
                # After answering, a session rests at "idle" for about a second before it closes itself as
                # "completed". Let it close: cancelling here made H's own view label finished runs "Interrupted".
                deadline = time.time() + 12
                while res is not None and status == "idle" and time.time() < deadline:
                    time.sleep(0.7)
                    status = state()
                # Only when WE gave up (error or time-out on our side) do we stop a session that is still going,
                # so a stuck browser never keeps one of our three slots.
                if res is None and state() not in ("completed", "failed", "timed_out", "interrupted"):
                    client.sessions.cancel_session(session_id)
            except Exception:
                pass
        replay = ""
        if session_id:  # keep the replay link and the trace for failed runs too: those are the ones to study
            try:  # sharing makes the session's Agent View page (live view and replay) open to anyone with the link
                shared = client.sessions.share_session(session_id).share_url
            except Exception:
                shared = ""
            public = config.H_API_BASE + shared if shared.startswith("/") else shared
            if job_id and public:   # the session's public record: readable by anyone, no H sign-in needed
                db.run("UPDATE jobs SET share_url=? WHERE id=?", (public, job_id))
            replay = view_url or public
            _save_trace(session_id, res, events)
        if res is None:
            out = RunResult(False, error=error, session_id=session_id, replay_url=replay or view_url,
                            steps=_count_steps(events))
            out.text, out.clicked = _answer_text(events), _clicked(events)
            return out
        answer = res.answer
        if hasattr(answer, "model_dump"):
            answer = answer.model_dump()
        ok = status in ("completed", "idle") and isinstance(answer, dict)
        out = RunResult(ok, answer if isinstance(answer, dict) else {"raw": str(answer)[:400]}, res.id, replay,
                        res.outcome or "", (res.error or res.error_code or status) if not ok else "",
                        _count_steps(events))
        out.text, out.clicked = _answer_text(events), _clicked(events)
        return out


def _clicked(events):
    """The agent's own words for each thing it clicked, such as 'Open M-1001 link for Harbwick Tiles message'."""
    seen = []
    for ev in events:
        for req in _reqs(ev):
            name = req.get("tool_name", "") if isinstance(req, dict) else getattr(req, "tool_name", "")
            args = (req.get("args") if isinstance(req, dict) else getattr(req, "args", None)) or {}
            if "click" in (name or "").lower() and isinstance(args, dict) and args.get("element"):
                seen.append(str(args["element"]))
    return " | ".join(seen)


def _answer_text(events):
    """What the agent itself wrote as its final answer. H turns that text into the form we asked for; seen live,
    that step can drop everything and hand back an empty form. Keeping the text lets the board notice."""
    text = ""
    for ev in events:
        for req in _reqs(ev):
            name = req.get("tool_name", "") if isinstance(req, dict) else getattr(req, "tool_name", "")
            args = (req.get("args") if isinstance(req, dict) else getattr(req, "args", None)) or {}
            if (name or "").lower() == "answer" and isinstance(args, dict) and args.get("content"):
                text = str(args["content"])
    return text


NOT_GIVEN = ("", "none", "n/a", "na", "null", "empty", "(empty)", "not given", "(not given)", "empty string", "-")


def _from_text(text, id_key, id_pattern, keys):
    """Read the agent's own written answer line by line ('name: value' or 'name = value'). An id starts a new item,
    whether it is on its own line ('message_id: M-1001') or in a heading ('Message M-1003:', seen live).
    Only items with a well-formed id are kept, and only if the answer says in so many words whether the item is
    an order: a sentence that merely mentions an id is not a reading."""
    items, cur, said = [], None, {}
    for line in str(text or "").splitlines():
        m = re.match(r"^[\s\-\*\u2022\d\.\)]*\**\s*([A-Za-z_ ]+?)\s*\**\s*[:=]\s*(.*)$", line)
        if not m:
            named = re.search(r"\b" + id_pattern + r"\b", line)
            if named and len(line.strip()) < 60:
                cur = {k: "" for k in keys}
                cur[id_key] = named.group(0)
                items.append(cur)
            continue
        key = m.group(1).strip().lower().replace(" ", "_")
        value = m.group(2).strip().strip("*`").strip().strip("\"'").strip()
        if value.lower() in NOT_GIVEN:
            value = ""
        if key == id_key:
            if cur is not None and cur[id_key] == value and not said.get(id(cur)):
                continue                # the heading already started this item
            cur = {k: "" for k in keys}
            cur[id_key] = value
            items.append(cur)
        elif cur is not None and key in keys:
            cur[key] = value
            said.setdefault(id(cur), set()).add(key)
    kept = []
    for item in items:
        if not re.fullmatch(id_pattern, item.get(id_key, "")):
            continue
        if "is_order" in keys:
            if "is_order" not in said.get(id(item), ()):
                continue                # it never said whether this is an order: not a reading we can use
            item["is_order"] = str(item["is_order"]).lower() in ("true", "yes", "y", "1")
        kept.append(item)
    return kept


def _nothing_new(res, id_pattern):
    """A run whose answer did not fit the form only because the empty list was left out: the agent's own written
    answer names no item and says the count is 0. That is "nothing new", not a failed reading."""
    text = res.text or ""
    return "alidation" in (res.error or "") and not re.search(id_pattern, text) and \
        re.search(r"(?i)\b(unread|new)[_ ]count\W{0,4}0\b", text) is not None


def _whole_reading(job_id, res, list_key, id_key, id_pattern, keys, what, link, card=True, expect=()):
    """The items a reading run reported. If the agent's own written answer names items that did not arrive in the
    form (the form came back empty or short), the board reads the written answer itself, says so in the log, and
    puts anything it still cannot read in front of a person. A reading is never quietly taken as 'nothing new'."""
    items = [dict(i) for i in (res.answer.get(list_key) or [])] if isinstance(res.answer, dict) else []
    items = [i for i in items if re.fullmatch(id_pattern, " ".join(str(i.get(id_key, "")).split()))]
    got = {" ".join(str(i.get(id_key, "")).split()) for i in items}
    named = set(re.findall(r"\b" + id_pattern + r"\b", (res.text or "") + " " + (getattr(res, "clicked", "") or "")))
    named |= set(expect)
    res.lost = []
    if not (named - got):
        return items
    back = [i for i in _from_text(res.text, id_key, id_pattern, keys) if i[id_key] not in got]
    items += back
    lost = sorted(named - got - {i[id_key] for i in back})
    log(job_id, "error", f"ANSWER DID NOT FIT THE FORM: the agent opened or wrote about {len(named)} {what}(s) but "
                         f"{len(got)} arrived. The board read the agent's own written answer instead: "
                         f"{len(back)} recovered" + (f", {len(lost)} could not be read" if lost else ""))
    res.lost = lost
    if lost and card:
        board.propose("reading_lost", ",".join(lost), res.session_id or str(job_id),
                      f"Look at {what} {', '.join(lost)} yourself: Checker opened it but did not report what it was",
                      notes="It may not be an order at all. It is now marked as read, so Checker will not open it "
                            "again by itself.",
                      area="Exceptions", importance=2, link=link,
                      why="A reading that did not arrive must never be taken as 'nothing new'.")
    return items


def _reqs(ev):
    data = getattr(ev, "data", None)
    for holder in (data, getattr(data, "data", None), ev):
        reqs = getattr(holder, "tool_reqs", None)
        if reqs:
            return reqs
    return []


SECRETS = [u["password"] for group in (config.TMS_USERS, config.PORTAL_USERS, config.MAIL_USERS, config.CALLS_USERS)
           for u in group.values()]


def narrate_event(ev):
    """Turn one agent step into a short everyday sentence. Never shows passwords or technical names.
    The agent's own tools (seen in live runs) are: write (type into a box), click_web, answer; others are guessed."""
    lines = []
    for req in _reqs(ev):
        name = (getattr(req, "tool_name", "") or "").lower()
        args = getattr(req, "args", None) or {}
        text = next((str(args[k]) for k in ("text", "value", "content", "query") if args.get(k)), "")
        target = next((str(args[k]) for k in ("element", "description", "target", "label", "name")
                       if args.get(k)), "")
        if text in SECRETS:
            text = "the password"
        else:
            text = f"\u201c{text[:60]}\u201d" if text else ""
        target = re.sub(r"\s+", " ", target)[:60].strip().rstrip(".")
        target = re.sub(r"(?i)^the ", "", target)
        if "approval" in name:
            lines.append("I need your yes before I change this order.")
        elif any(w in name for w in ("write", "type", "fill", "input")):
            lines.append(f"I am typing {text or 'in a box'}" + (f" into the {target}." if target else "."))
        elif "click" in name or "press" in name or "select" in name:
            lines.append(f"I am clicking the {target}." if target else "I am clicking a button.")
        elif any(w in name for w in ("goto", "navigate", "open", "visit")):
            lines.append("I am opening a page.")
        elif "scroll" in name:
            lines.append("I am scrolling down the page.")
        elif any(w in name for w in ("answer", "done", "finish")):
            lines.append("I am writing down what I found.")
        elif "wait" in name:
            lines.append("I am waiting for the page.")
        else:
            lines.append("I am looking at the screen.")
    return lines


def say(job_id, text, role=""):
    """One plain line for the 'what I am doing' strip. `role` names the agent speaking; for a line that comes from
    a run it is that run's agent."""
    if job_id and not role:
        role = (db.one("SELECT role FROM jobs WHERE id=?", (job_id,)) or {}).get("role") or ""
    db.run("INSERT INTO narration(job_id,at,text,role) VALUES (?,?,?,?)", (job_id, time.time(), text, role))


def log(job_id, kind, text):
    """One technical line for the right-hand panel ('H Company agents at work'). Real events only."""
    for secret in SECRETS:
        text = text.replace(secret, "***")
    db.run("INSERT INTO agent_log(job_id,at,kind,text) VALUES (?,?,?,?)", (job_id, time.time(), kind, text[:600]))


def _compact(args, limit=170):
    text = json.dumps(args, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit - 1] + "\u2026"


def log_event(job_id, ev):
    """Turn one real session event into technical log lines, and keep the run's step, model and token counts."""
    try:
        d = json.loads(ev.json())
    except Exception:
        return
    typ, data = d.get("type", ""), d.get("data") or {}
    inner = data.get("data") if isinstance(data.get("data"), dict) else data
    if typ == "AgentStartedEvent":
        log(job_id, "session", "agent started; cloud browser is starting")
    elif typ == "MetricsUpdateEvent":
        m = data.get("metrics") or {}
        models = m.get("cost_per_model") or []
        if models and job_id:
            db.run("UPDATE jobs SET steps=?, model=?, tokens_in=?, tokens_out=? WHERE id=?",
                   (m.get("steps"), models[0].get("name", ""), sum(x.get("input_tokens") or 0 for x in models),
                    sum(x.get("output_tokens") or 0 for x in models), job_id))
    elif typ == "ActiveStateChangeEvent":
        for call in data.get("pending_tool_calls") or []:
            log(job_id, "tool", f"custom tool call {call.get('tool_name')}({_compact(call.get('args') or {})}): "
                                f"the session waits for our program to answer")
    elif typ == "AgentCompletionEvent":
        log(job_id, "session", f"session ended: {data.get('reason', 'finished')}")
    elif typ == "AgentErrorEvent":
        log(job_id, "error", str(data.get("error"))[:240])
    elif typ == "AgentEvent" and isinstance(inner.get("image"), dict) and inner["image"].get("source") and job_id:
        # what the agent's browser looks like right now: the board shows it as a small live picture
        db.run("UPDATE jobs SET shot_url=? WHERE id=?", (inner["image"]["source"], job_id))
    elif typ == "AgentEvent" and inner.get("tool_reqs"):
        for r in inner["tool_reqs"]:
            args = {k: v for k, v in (r.get("args") or {}).items() if k not in ("x", "y", "overwrite")}
            if r.get("tool_name") == "answer":
                log(job_id, "answer", "typed answer returned: " + _compact(args, 420))
            else:
                log(job_id, "step", f"{r.get('tool_name')}({_compact(args)})")


def _event_kind(ev):
    data = getattr(ev, "data", None)
    return (getattr(ev, "type", None) or getattr(data, "kind", None) or getattr(data, "type", None)
            or type(data or ev).__name__)


def _count_steps(events):
    """One step = one decision by the agent (one 'policy' event). Falls back to tool results."""
    kinds = [str(_event_kind(e)) for e in events or []]
    steps = len([e for e in events or [] if _reqs(e)])
    return steps or len([k for k in kinds if "tool_result" in k.lower()]) or 0


def _save_trace(session_id, res, events):
    """Keep each live run's events on disk (git-ignored) so step counts and wording can be checked."""
    try:
        folder = config.DB_PATH.parent / "runs"
        folder.mkdir(parents=True, exist_ok=True)
        rows = []
        for e in events or []:
            try:
                rows.append(json.loads(e.json()) if hasattr(e, "json") else str(e)[:800])
            except Exception:
                rows.append(str(e)[:800])
        text = json.dumps({"id": session_id, "status": str(getattr(res, "status", "no result")),
                           "outcome": getattr(res, "outcome", None), "events": rows}, indent=1, default=str)
        for secret in SECRETS:
            text = text.replace(secret, "***")
        (folder / f"{session_id}.json").write_text(text)
    except Exception:
        pass


class StubRunner:
    """Local stand-in for the agent: fills the same web forms through Flask's test client.
    Used for tests and for the 'simulated' mode. Costs nothing. Never counted in the analytics."""

    def __init__(self, app):
        self.app = app

    @staticmethod
    def _rows(html):
        return [[re.sub(r"<[^>]+>", "", cell).strip() for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
                for row in re.findall(r"<tr>(.*?)</tr>", html, re.S)]

    def run(self, task, prompt, start_url, schema, tools=None, agent=None, max_time_s=None, job_id=None):
        say(job_id, "(Practice run, no agent) I am filling in the forms.")
        log(job_id, "session", "practice run: a script fills the forms, no H session")
        time.sleep(float(os.getenv("STUB_DELAY", "0.6")))
        try:
            return RunResult(True, getattr(self, "_" + task["kind"])(task, tools or []), "sim", "", "success", "",
                             task.get("sim_steps", 6))
        except Exception as exc:
            return RunResult(False, error=f"Simulated run failed: {exc}")

    def _tms(self, user):
        c = self.app.test_client()
        c.post("/tms/login", data={"username": user, "password": config.TMS_USERS[user]["password"]})
        return c

    def _monitor(self, task, tools):
        c = self.app.test_client()
        c.post("/portal/login", data={"username": "brindlecote", "password": config.PORTAL_USERS["brindlecote"]["password"]})
        rows = self._rows(c.get("/portal/orders").get_data(as_text=True))
        keys = list(PortalRow.model_fields)
        orders = [dict(zip(keys, r)) for r in rows if len(r) >= 9 and r[0].startswith("NV-")]
        return {"row_count": len(orders), "orders": orders}

    def _enter(self, task, tools):
        d = task["data"]
        form = {"account": task.get("account") or config.ACCOUNT_CODE, "customer_ref": task["portal_ref"],
                **{k: d[k] for k in ORDER_FIELDS}}
        r = self._tms("planner").post("/tms/orders/new", data=form)
        if r.status_code != 302:
            html = r.get_data(as_text=True)
            m = re.search(r"already exists on Order Release\s+(CW-\d+)", html)
            return {"saved": False, "tms_reference": m.group(1) if m else "", "message": "Not saved"}
        return {"saved": True, "tms_reference": re.search(r"CW-\d+", r.headers["Location"]).group(0), "message": ""}

    def _prove(self, task, tools):
        c = self._tms("auditor")
        m = re.search(r"/tms/orders/(CW-\d+)", c.get(f"/tms/orders?q={task['portal_ref']}").get_data(as_text=True))
        if not m:
            return {"found": False}
        table = {r[0]: r[1] for r in self._rows(c.get(m.group(0)).get_data(as_text=True)) if len(r) == 2}
        return {"found": True, "tms_reference": table.get("Order Release ID", ""),
                "account_code": table.get("Customer account", ""),
                "customer_reference": table.get("Reference number (CUST_REF)", ""),
                "collection_site": table.get("Source location", ""),
                "delivery_site": table.get("Destination location", ""),
                "collection_date": table.get("Early pickup date", ""),
                "collection_time": table.get("Early pickup time", ""), "pallets": table.get("Handling unit count", ""),
                "goods": table.get("Commodity description", "")}

    def _mail(self, task, tools):
        c = self.app.test_client()
        u = next(iter(config.MAIL_USERS))
        c.post("/mail/login", data={"username": u, "password": config.MAIL_USERS[u]["password"]})
        c.get("/mail/inbox")
        unread = db.q("SELECT * FROM mail_messages WHERE unread=1 ORDER BY received")
        out = []
        for m in unread:
            c.get(f"/mail/message/{m['id']}")          # opening it marks it read, as for a person
            out.append({"message_id": m["id"], "sender": m["sender_name"], "sender_address": m["sender_addr"],
                        **json.loads(m["truth"] or "{}")})
        return {"unread_count": len(unread), "messages": out}

    def _calls(self, task, tools):
        c = self.app.test_client()
        u = next(iter(config.CALLS_USERS))
        c.post("/calls/login", data={"username": u, "password": config.CALLS_USERS[u]["password"]})
        c.get("/calls/log")
        fresh = db.q("SELECT * FROM calls WHERE heard=0 ORDER BY received")
        out = []
        for call in fresh:
            c.get(f"/calls/call/{call['id']}")        # opening it marks it heard, as for a person
            out.append({"call_id": call["id"], "caller": call["caller_name"], **json.loads(call["truth"] or "{}")})
        return {"new_count": len(fresh), "calls": out}

    def _mailbox(self, user):
        c = self.app.test_client()
        c.post("/mail/login", data={"username": user, "password": config.MAIL_USERS[user]["password"]})
        return c

    def _reply(self, task, tools):
        r = self._mailbox("orders").post("/mail/compose", data={"to": task["to"], "subject": task["subject"],
                                                                "body": task["body"]})
        return {"sent": r.status_code == 302, "message": "" if r.status_code == 302 else "Not sent"}

    def _review(self, task, tools):
        c = self._mailbox("reader")
        row = db.one("SELECT id FROM mail_sent WHERE subject=? ORDER BY sent DESC", (task["subject"],))
        if not row:
            return {"found": False}
        html = c.get(f"/mail/sent/{row['id']}").get_data(as_text=True)
        table = {r[0]: r[1] for r in self._rows(html) if len(r) == 2}
        body = re.search(r'<div class="msg">(.*?)</div>', html, re.S)
        return {"found": True, "to": table.get("To", ""), "subject": table.get("Subject", ""),
                "body": re.sub(r"<[^>]+>", "", body.group(1)).strip() if body else ""}

    def _confirm(self, task, tools):
        c = self.app.test_client()
        u = next(iter(config.PORTAL_USERS))
        c.post("/portal/login", data={"username": u, "password": config.PORTAL_USERS[u]["password"]})
        r = c.post(f"/portal/orders/{task['portal_ref']}/confirm", data={"carrier_ref": task["tms_ref"]})
        return {"confirmed": r.status_code == 302, "message": ""}

    def _amend(self, task, tools):
        reply = tools[0](tms_reference=task["tms_ref"], change_summary="; ".join(
            f"{c['field']} {c['old']} -> {c['new']}" for c in task["changes"]))
        m = re.search(r"Supervisor code: (\d+)", reply)
        if not m:
            return {"approved": False, "saved": False, "tms_reference": task["tms_ref"], "message": reply}
        form = {**{k: task["data"][k] for k in ORDER_FIELDS}, "supervisor_code": m.group(1),
                "change_reason": "CUSTOMER_REQUEST"}
        r = self._tms("planner").post(f"/tms/orders/{task['tms_ref']}/amend", data=form)
        return {"approved": True, "saved": r.status_code == 302, "tms_reference": task["tms_ref"], "message": ""}


_app = None


def bind(app):
    global _app
    _app = app


def runner():
    return LiveRunner() if mode() == "live" else StubRunner(_app)


# ---------- prompts ----------

def _sign_in(box, user, password):
    """Sign-in wording learned from the first live run: the agent pressed Enter after the user name,
    which sent the form with no password and cost three extra steps."""
    return (f"type {user} into the '{box}' box and do NOT press Enter; then type {password} into the 'Password' "
            f"box and do NOT press Enter; then click the 'Sign in' button")


def p_monitor(base):
    u = next(iter(config.PORTAL_USERS))
    return (f"You are checking a customer's transport order website for a haulier. Only read; change nothing.\n"
            f"1. On the sign-in page: {_sign_in('Carrier login', u, config.PORTAL_USERS[u]['password'])}.\n"
            f"2. You land on the 'Transport orders' table. Read EVERY row of the table.\n"
            f"3. Answer with row_count = the number in the sentence 'N orders.' above the table, and one entry "
            f"per row, copying each cell exactly as shown, character by character: order_number, status, "
            f"collection_site, delivery_site, collection_date, collection_time, pallets, goods, change_note, "
            f"carrier_reference. "
            f"If a cell is empty use an empty string. If pallets shows TBC, return TBC.\n"
            f"Do not click anything else. Do not open any other page.")


_WRITE_IT = ("Write your answer out in full, one block per message, each detail on its own line as 'name: value', "
             "the first line of each block being 'message_id: ' and the ID. Report every message you opened, also "
             "the ones that are not orders. If a detail is not given, write nothing after the colon. Never guess.")


def p_mail(only=()):
    """`only`: a second reading of named emails whose first reading did not come back (they are marked read by now)."""
    if only:
        u = next(iter(config.MAIL_USERS))
        return (f"You are reading a haulier's shared orders mailbox (webmail). Only read: never reply, delete or "
                f"change anything.\n"
                f"1. On the sign-in page: {_sign_in('Mailbox name', u, config.MAIL_USERS[u]['password'])}.\n"
                f"2. Open ONLY these messages, one after the other, even though they are marked read: "
                f"{', '.join(only)}. For each: click its 'Open' link, read the whole message, click 'Back to inbox'.\n"
                f"3. Answer with unread_count = {len(only)} and one entry per message you opened: message_id, sender "
                f"(the company name), sender_address (the email address in the From line), is_order (true only if "
                f"the message asks the haulier to collect and deliver goods). For an order also give: "
                f"customer_reference (exactly as written), collection_site as 'Company, Town', delivery_site as "
                f"'Company, Town', collection_date as DD/MM/YYYY, collection_time as HH:MM in 24-hour time, pallets "
                f"as a number, goods as a short description.\n" + _WRITE_IT + _rules_text())
    u = next(iter(config.MAIL_USERS))
    return (f"You are reading a haulier's shared orders mailbox (webmail). Only read: never reply, delete or change "
            f"anything.\n"
            f"1. On the sign-in page: {_sign_in('Mailbox name', u, config.MAIL_USERS[u]['password'])}.\n"
            f"2. The Inbox says 'N messages, M unread'. Remember M. If M is 0, answer unread_count=0 with no "
            f"messages and stop.\n"
            f"3. For EACH message marked UNREAD: click its 'Open' link, read the whole message, then click "
            f"'Back to inbox'. Do not open messages marked read.\n"
            f"4. Answer with unread_count = M and one entry per message you opened: message_id (shown on the "
            f"message page, like M-1001), sender (the company name), sender_address (the email address in the From "
            f"line), is_order (true only if the message asks the "
            f"haulier to collect and deliver goods). For an order also give: customer_reference (the customer's "
            f"own order or PO number, exactly as written), collection_site as 'Company, Town', delivery_site as "
            f"'Company, Town', collection_date as DD/MM/YYYY, collection_time as HH:MM in 24-hour time, pallets as "
            f"a number, goods as a short description of what is carried.\n"
            f"If a detail is not given in the message, use an empty string for it. Never guess a detail.\n"
            + _WRITE_IT + _rules_text())


def p_calls():
    u = next(iter(config.CALLS_USERS))
    return (f"You are reading a haulier's phone system: a call log with a written record of what was said on each "
            f"call. Only read: never change anything.\n"
            f"1. On the sign-in page: {_sign_in('User name', u, config.CALLS_USERS[u]['password'])}.\n"
            f"2. The Call log says 'N calls, M new'. Remember M. If M is 0, answer new_count=0 with no calls and "
            f"stop.\n"
            f"3. For EACH call marked NEW: click its 'Open' link, read 'What was said' to the end, then click "
            f"'Back to call log'. Do not open calls marked heard.\n"
            f"4. Answer with new_count = M and one entry per call you opened: call_id (shown on the call page, like "
            f"C-3001), caller (the company name), is_order (true only if the caller asks the haulier to collect "
            f"and deliver goods). For an order also give: customer_reference (the caller's order or purchase order "
            f"number, written as letters, a dash, then the digits, for example AB-1234), collection_site as "
            f"'Company, Town', delivery_site as 'Company, Town', collection_date as DD/MM/YYYY (the year is "
            f"{datetime.now().year}), collection_time as HH:MM in 24-hour time, pallets as a number, goods as a short "
            f"description of what is carried.\n"
            f"If a detail was not said on the call, use an empty string for it. Never guess a detail."
            + _rules_text())


def p_reply(to_addr, subject, body):
    u = "orders"
    return (f"You are sending one email from a haulier's orders mailbox (webmail). A person has approved this exact "
            f"message; send it word for word.\n"
            f"1. On the sign-in page: {_sign_in('Mailbox name', u, config.MAIL_USERS[u]['password'])}. "
            f"You land on the 'New message' page.\n"
            f"2. Type into the 'To' box (do NOT press Enter): {to_addr}\n"
            f"3. Type into the 'Subject' box (do NOT press Enter): {subject}\n"
            f"4. Type into the 'Message' box, as one paragraph, exactly this text: {body}\n"
            f"5. Click the 'Send message' button once.\n"
            f"6. If a green message says 'Message S-... sent', answer sent=true. If a red message says 'Not sent', "
            f"compare the three boxes with the text above, correct any difference, and click 'Send message' once "
            f"more; if it is refused again, answer sent=false and copy the red message.")


def p_review(subject):
    u = "reader"
    return (f"You are checking one email that was sent from a haulier's orders mailbox (webmail). Only read; change "
            f"nothing.\n"
            f"1. On the sign-in page: {_sign_in('Mailbox name', u, config.MAIL_USERS[u]['password'])}. "
            f"You land on the 'Sent' page.\n"
            f"2. Find the row whose Subject is exactly: {subject}\n"
            f"   If there is no such row, answer found=false and stop. Otherwise click that row's 'Open' link.\n"
            f"3. Answer found=true and fill THREE SEPARATE answer fields, each copied exactly as shown: "
            f"to = only the address in the To line; subject = only the text of the Subject line; "
            f"body = only the message text in the box. Do not put the To or Subject into the body field.")


def p_confirm(portal_ref, tms_ref):
    u = next(iter(config.PORTAL_USERS))
    return (f"You are confirming one transport order on a customer's order website, for a haulier.\n"
            f"1. On the sign-in page: {_sign_in('Carrier login', u, config.PORTAL_USERS[u]['password'])}. "
            f"You land on the page 'Confirm order {portal_ref}'.\n"
            f"2. Type {tms_ref} into the 'Carrier reference' box and do NOT press Enter.\n"
            f"3. Click the 'Confirm order' button once.\n"
            f"4. If a green message says 'Order {portal_ref} confirmed', answer confirmed=true. Otherwise answer "
            f"confirmed=false and copy any message shown.\n"
            f"Do not confirm any other order. Do not open other pages.")


def p_enter(portal_ref, d, account=None):
    account = account or config.ACCOUNT_CODE
    pw = config.TMS_USERS["planner"]["password"]
    return (f"You are entering one transport order into a haulier's transport management system (TMS) website.\n"
            f"1. On the sign-in page: {_sign_in('User name', 'planner', pw)}. "
            f"You land on the 'New Order Release' form.\n"
            f"2. Fill ONLY these eight boxes, with exactly these values. Never press Enter while filling the form "
            f"(Enter would save it too early). Leave every other box and every drop-down list as it is:\n"
            f"   Customer account: {account}\n   Reference number (CUST_REF): {portal_ref}\n"
            f"   Source location: {d['collection_site']}\n   Destination location: {d['delivery_site']}\n"
            f"   Early pickup date (DD/MM/YYYY): {d['collection_date']}\n"
            f"   Early pickup time (HH:MM): {d['collection_time']}\n   Handling unit count: {d['pallets']}\n"
            f"   Commodity description: {d['goods']}\n"
            f"3. Check the eight boxes show exactly those values, then click the 'Finished' button once to save.\n"
            f"4. If a green message says 'Order release saved. Order Release ID: CW-...', answer saved=true with "
            f"tms_reference set to that ID.\n"
            f"   If a red message says 'Duplicate', do NOT try again: answer saved=false, tms_reference set to the "
            f"existing Order Release ID in the message, and copy the message.\n"
            f"   If another red message lists errors, fix those boxes once and click 'Finished' again.\n"
            f"Never create more than one order release. Do not open other pages.")


def p_prove(portal_ref):
    pw = config.TMS_USERS["auditor"]["password"]
    return (f"You are checking whether an order exists in a haulier's transport management system (TMS) website. "
            f"Only read; change nothing.\n"
            f"1. On the sign-in page: {_sign_in('User name', 'auditor', pw)}.\n"
            f"2. You land on the 'Order Release - Finder and Results' page, already searched for {portal_ref}. "
            f"If the table says 'No records found', answer found=false and stop.\n"
            f"3. Otherwise click the Order Release ID link (CW-...) in the row whose CUST_REF is exactly "
            f"{portal_ref}. The order's Summary page opens.\n"
            f"4. Answer found=true and copy each value exactly as shown in the Summary table: "
            f"tms_reference = Order Release ID, account_code = Customer account, customer_reference = Reference "
            f"number (CUST_REF), collection_site = Source location, delivery_site = Destination location, "
            f"collection_date = Early pickup date, collection_time = Early pickup time, pallets = Handling unit "
            f"count, goods = Commodity description.")


TMS_LABEL = {"collection_site": "Source location", "delivery_site": "Destination location",
             "collection_date": "Early pickup date (DD/MM/YYYY)", "collection_time": "Early pickup time (HH:MM)",
             "pallets": "Handling unit count", "goods": "Commodity description"}


def p_amend(tms_ref, portal_ref, changes, new):
    pw = config.TMS_USERS["planner"]["password"]
    lines = "\n".join(f"   {TMS_LABEL[c['key']]}: change from '{c['old']}' to '{c['new']}'" for c in changes)
    return (f"The customer changed order {portal_ref} (Order Release ID {tms_ref}). You must change it in the "
            f"haulier's TMS website, but ONLY with the planner's approval.\n"
            f"1. FIRST, before touching the web page, call the tool request_planner_approval with "
            f"tms_reference='{tms_ref}' and a short change_summary. Wait for its reply. It can take a few minutes.\n"
            f"2. If the reply starts with DENIED or TIMED OUT: stop. Do not touch the form. "
            f"Answer approved=false, saved=false.\n"
            f"3. If the reply starts with APPROVED it contains a supervisor code. Then, on the sign-in page: "
            f"{_sign_in('User name', 'planner', pw)}. You land on the 'Change Order Release {tms_ref}' form.\n"
            f"4. Change only these boxes (replace the old value with the new one; never press Enter):\n{lines}\n"
            f"5. In the 'Change reason' drop-down list choose CUSTOMER_REQUEST.\n"
            f"6. Type the supervisor code into the 'Supervisor code' box, then click 'Save change' once.\n"
            f"7. If a green message says 'Change saved', answer approved=true, saved=true. If a red message "
            f"appears, answer saved=false with the message. Never guess a supervisor code.")


# ---------- job bookkeeping ----------

def _new_job(kind, portal_ref=""):
    return db.run("INSERT INTO jobs(kind,portal_ref,mode,status,created,role,agent) VALUES (?,?,?,?,?,?,?)",
                  (kind, portal_ref, mode(), "queued", time.time(), ROLE.get(kind, ""),
                   "" if kind == "hold" else (config.AGENT_READ if ROLE.get(kind) in ("Checker", "Reviewer")
                                               else config.AGENT_ACT)))


def _finish(job_id, res, started, note="", ended=None):
    db.run("UPDATE jobs SET status=?, session_id=COALESCE(NULLIF(?,''),session_id), replay_url=?, outcome=?, error=?, "
           "answer_json=?, steps=?, seconds=?, finished=?, note=? WHERE id=?",
           ("done" if res.ok else "failed", res.session_id, res.replay_url, res.outcome, res.error,
            json.dumps(res.answer), res.steps, round((ended or time.time()) - started, 1), ended or time.time(),
            note, job_id))


def _run(job_id, task, prompt, start_url, schema, tools=None, agent=None, max_time_s=None):
    with _slots:
        started = time.time()
        db.run("UPDATE jobs SET status='running', started=? WHERE id=?", (started, job_id))
        role = ROLE.get(task.get("kind") if task.get("kind") != "prove" else
                        (db.one("SELECT kind FROM jobs WHERE id=?", (job_id,)) or {}).get("kind", "prove"), "")
        res = runner().run(task, (ROLE_INTRO[role] + "\n\n" if role else "") + prompt, start_url, schema,
                           tools=tools, agent=agent, max_time_s=max_time_s, job_id=job_id)
        return res, started


def busy(portal_ref):
    return bool(db.one("SELECT id FROM jobs WHERE portal_ref=? AND status IN ('queued','running','awaiting_approval')",
                       (portal_ref,)))


def active_jobs():
    return db.q("SELECT * FROM jobs WHERE status IN ('queued','running','awaiting_approval') ORDER BY id")


def spawn(fn, *args):
    """Run one flow in the background. If our own code breaks, only that order is affected: its runs are marked
    failed and it is handed to a person, so nothing stays 'working' for ever."""
    def wrapped():
        try:
            fn(*args)
        except Exception:
            traceback.print_exc()
            ref = args[0] if args else ""
            db.run("UPDATE jobs SET status='failed', error=?, finished=? WHERE status IN ('queued','running',"
                   "'awaiting_approval') AND portal_ref=?",
                   ("Engine error: " + traceback.format_exc()[-300:], time.time(), ref))
            db.run("DELETE FROM jobs WHERE kind='hold' AND portal_ref=?", (ref,))
            if ref and order(ref) and order(ref)["state"] in TRANSIENT:
                _hand_to_person(ref, order(ref)["data"], f"Check {ref}: something went wrong on our side",
                                ["Our own program hit an error while working on this order."])
    t = threading.Thread(target=wrapped, daemon=True)
    t.start()
    return t


TRANSIENT = {"checking": "new", "entering": "new", "proving": "proof_failed", "amending": "change_detected"}


def recover_after_restart():
    """If the program was stopped mid-run, nothing may stay 'working' for ever. Orders go back to a state from
    which they can safely be tried again (the look-first check makes a second try safe)."""
    db.run("UPDATE jobs SET status='failed', error='Stopped: the program was restarted', finished=? "
           "WHERE status IN ('queued','running','awaiting_approval') AND kind!='hold'", (time.time(),))
    db.run("DELETE FROM jobs WHERE kind='hold'")
    db.run("UPDATE approvals SET status='expired', decided=? WHERE status='pending'", (time.time(),))
    db.set_meta("watch", "0")   # never start paid runs by itself after a restart: the person switches it on again
    db.run("UPDATE timers SET state='stopped' WHERE state='counting'")   # nor let an old countdown go ahead
    for state, back in TRANSIENT.items():
        db.run("UPDATE orders SET state=?, updated=? WHERE state=?", (back, time.time(), state))


def _set_order(portal_ref, **fields):
    fields["updated"] = time.time()
    sets = ", ".join(f"{k}=?" for k in fields)
    db.run(f"UPDATE orders SET {sets} WHERE portal_ref=?", (*fields.values(), portal_ref))


def order(portal_ref):
    o = db.one("SELECT * FROM orders WHERE portal_ref=?", (portal_ref,))
    if o:
        o["data"] = json.loads(o["data_json"] or "{}")
        o["pending"] = json.loads(o["pending_json"] or "null")
        o["meta"] = json.loads(o.get("meta_json") or "{}")
        o["account"] = o.get("account") or config.ACCOUNT_CODE
    return o


# ---------- monitor: read the customer page twice; act only on what both readings agree on ----------

def _reading(answer):
    """One agent reading -> ({order number: fields}, usable?). A reading is unusable when the number of rows it
    returned differs from the count the page itself shows."""
    rows = answer.get("orders") or []
    out = {}
    for row in rows:
        ref = " ".join(str(row.get("order_number", "")).split())
        data = {k: " ".join(str(row.get(k, "")).split()) for k in ORDER_FIELDS}
        if norm(data["pallets"]) == "":
            data["pallets"] = ""
        # kept beside the order's details, not part of them: what the page says about confirmation
        data["_status"] = norm(row.get("status"))
        data["_carrier"] = norm(row.get("carrier_reference"))
        out[ref] = data
    try:
        shown = int(answer.get("row_count"))
    except (TypeError, ValueError):
        shown = len(rows)
    return out, (shown == len(rows) == len(out))


def monitor():
    """Two agent runs read the customer's order page at the same time. Our code compares them line by line.
    Why twice: in live testing one reading returned 'NV-7041' for 'NV-70418' (a dropped digit), which looked like
    a brand-new order. One slip must never become a job in the transport system."""
    with _guard:
        if db.one("SELECT id FROM jobs WHERE kind='monitor' AND status IN ('queued','running')"):
            return None
        job_ids = [_new_job("monitor"), _new_job("monitor")]
    say(None, "Checker is reading your customer's order page twice, to be sure it reads it right.", "Checker")
    results = [None, None]

    def read(i):
        results[i] = _run(job_ids[i], {"kind": "monitor", "sim_steps": 3, "reader": i}, p_monitor(base_url()),
                          base_url() + "/portal/login", MonitorAnswer, agent=config.AGENT_READ) + (time.time(),)

    threads = [threading.Thread(target=read, args=(i,), daemon=True) for i in (0, 1)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    readings = []
    for job_id, (res, started, ended) in zip(job_ids, results):
        if res.ok:
            rows, usable = _reading(res.answer)
            _finish(job_id, res, started, f"{len(rows)} rows read" + ("" if usable else ", but the page shows a "
                    "different number of rows: reading not used"), ended)
            if usable:
                readings.append(rows)
        else:
            _finish(job_id, res, started, "Could not read the page", ended)
    if len(readings) < 2:
        say(None, "Checker could not read the page twice this time, so nothing was changed. It will look again.",
            "Checker")
        return False
    first, second = readings
    agreed = {ref: first[ref] for ref in first
              if ref in second and re.fullmatch(config.ORDER_REF_PATTERN, ref)
              and all(norm(first[ref][k]) == norm(second[ref][k]) for k in ORDER_FIELDS)}
    unsure = sorted((set(first) | set(second)) - set(agreed))
    new, changed = apply_monitor({ref: {k: d[k] for k in ORDER_FIELDS} for ref, d in agreed.items()})
    # Double-check earlier confirmations: both readings must show the order as confirmed with our job number.
    for ref, d in agreed.items():
        o = order(ref)
        if o and o["confirm"] == "told" and second[ref]["_status"] == d["_status"] == "confirmed" \
                and second[ref]["_carrier"] == d["_carrier"] == norm(o["tms_ref"]):
            _set_order(ref, confirm="checked")
    counts = json.loads(db.get_meta("unsure_counts", "{}"))
    counts = {ref: counts.get(ref, 0) + 1 for ref in unsure}
    db.set_meta("unsure_counts", json.dumps(counts))
    for ref, times in counts.items():
        if times >= 2:   # unsure twice running: ask a person to look
            board.propose("unsure_read", ref, "page", f"Look at order {ref} on the customer's page yourself",
                          notes="I read the page twice, two times running, and the readings did not match on this "
                                "line. I have not acted on it.", area="Exceptions", importance=2, link="/portal/orders",
                          why="Two readings must agree before the agent acts.")
    found = (f"{new} new order{'s' if new != 1 else ''}" if new else "no new orders") + ", " + \
            (f"{changed} changed" if changed else "no changes")
    if unsure:
        say(None, f"Checker: both readings matched on {len(agreed)} orders: {found}. They did not match for "
                  f"{' / '.join(unsure)}, so that was left alone. It will look again.", "Checker")
    else:
        say(None, f"Checker: both readings match. {found[0].upper() + found[1:]}.", "Checker")
    log(None, "handoff", f"Checker -> board: two readings compared, {len(agreed)} lines agreed, {len(unsure)} unsure; "
                         f"{new} new, {changed} changed")
    asking = db.one("SELECT COUNT(*) AS n FROM orders WHERE state='suggested' AND source='portal'")["n"]
    if new and asking:
        them = "them" if asking != 1 else "it"
        say(None, f"Checker found {asking} new order{'s' if asking != 1 else ''} on the customer's website. " +
            (f"Logger types {them} in when the countdown ends, unless you stop it." if decision("type_web") == "auto"
             else f"Shall I type {them} in? Logger is waiting for your yes."), "Checker")
    return True


def apply_monitor(agreed):
    """Compare the agreed reading with what we have seen before. The agent only reports; this code decides."""
    new = changed = 0
    for ref, data in agreed.items():
        fp, known, now = fingerprint(data), order(ref), time.time()
        if not known:
            new += 1
            db.run("INSERT INTO orders(portal_ref,fingerprint,data_json,state,detected,updated) VALUES (?,?,?,?,?,?)",
                   (ref, fp, json.dumps(data), "new", now, now))
            _review_new(ref, data)
        elif known["fingerprint"] == fp:
            if known["pending"] and known["state"] in ("change_detected", "change_denied", "amend_failed"):
                # the customer put the order back as it was: nothing left to change
                _set_order(ref, pending_json=None, state="proved" if known["proof"] == "pass" else "proof_failed")
                board.withdraw(ref, "change_refused")
        elif not known["pending"] or fingerprint(known["pending"]) != fp:
            changed += 1
            if known["state"] in ("new", "needs_info", "enter_failed"):
                _set_order(ref, fingerprint=fp, data_json=json.dumps(data), state="new")
                _review_new(ref, data)
            else:
                _set_order(ref, pending_json=json.dumps(data), state="change_detected", confirm="")
    return new, changed


# ---------- learning from corrections ----------
# When a person corrects a detail before saying yes, the board remembers it as a short standing rule for that
# customer. On the next mailbox read the rule is added to Checker's instructions, and the board also checks the
# answer and applies the rule itself if the agent did not. This is remembering corrections: no model is retrained.

def lessons(customer=None):
    rows = db.q("SELECT * FROM lessons WHERE active=1 ORDER BY id")
    return [r for r in rows if customer is None or _squash(r["customer"]) == _squash(customer)]


def add_lesson(customer, field, old, new, source):
    if not _squash(old) or _squash(old) == _squash(new):
        return None
    db.run("UPDATE lessons SET active=0 WHERE active=1 AND customer=? AND field=? AND old=?", (customer, field, old))
    text = (f"For {customer}: when the {PLAIN.get(LABELS[field], LABELS[field]).lower()} would be "
            f"\u201c{old}\u201d, write \u201c{new}\u201d.")
    lid = db.run("INSERT INTO lessons(at,customer,agent,field,old,new,text,source) VALUES (?,?,?,?,?,?,?,?)",
                 (time.time(), customer, "Checker", field, old, new, text, source))
    say(None, f"I will remember that. {text}", "Checker")
    log(None, "lesson", f"lesson stored from a human correction: {text}")
    return lid


def forget_lesson(lesson_id):
    db.run("UPDATE lessons SET active=0 WHERE id=?", (lesson_id,))


def _rules_text():
    rules = lessons()
    if not rules:
        return ""
    return ("\nStanding rules from the planner, learned from earlier corrections. Apply them exactly:\n"
            + "\n".join(f"- {r['text']}" for r in rules))


def _apply_lessons(customer, data, job_id=None):
    """Make sure every lesson for this customer is applied to what Checker read. Returns what was applied."""
    applied = []
    for r in lessons(customer):
        got = data.get(r["field"], "")
        if _squash(got) == _squash(r["new"]):
            by = "Checker"                       # the agent followed the rule itself
        elif _squash(got) == _squash(r["old"]):
            data[r["field"]], by = r["new"], "the board"     # the agent missed it: the board applies it
        else:
            continue
        db.run("UPDATE lessons SET used=used+1 WHERE id=?", (r["id"],))
        applied.append({"field": r["field"], "old": r["old"], "new": r["new"], "by": by})
        log(job_id, "lesson", f"lesson applied by {by}: {r['text']}")
    return applied


# ---------- orders that arrive by email: the agent reads, a person says yes before anything is typed ----------

def read_mail():
    """One agent run opens the shared orders mailbox and reads each unread message. Free text can be read wrongly,
    so an emailed order is never typed in on the agent's reading alone: it is shown to a person first."""
    with _guard:
        if db.one("SELECT id FROM jobs WHERE kind='mail' AND status IN ('queued','running')"):
            return None
        job_id = _new_job("mail")
    say(job_id, "Checker is opening the orders mailbox to read the new emails.")
    for r in lessons():
        log(job_id, "lesson", f"lesson given to Checker in its instructions for this run: {r['text']}")
    res, started = _run(job_id, {"kind": "mail", "sim_steps": 8}, p_mail(), base_url() + "/mail/login", MailAnswer,
                        agent=config.AGENT_READ)
    messages = _whole_reading(job_id, res, "messages", "message_id", r"M-\d+", MAIL_KEYS, "email", "/mail/inbox",
                              card=False)
    if res.lost:    # read once more before bothering a person: a second run opens exactly those emails
        again = list(res.lost)
        say(job_id, f"Checker's reading of {', '.join(again)} did not come back. It is reading "
                    f"{'them' if len(again) > 1 else 'it'} once more.")
        job2 = _new_job("mail")
        log(job2, "handoff", f"board -> Checker: read {', '.join(again)} again (the first answer did not arrive)")
        res2, started2 = _run(job2, {"kind": "mail", "sim_steps": 5}, p_mail(only=again),
                              base_url() + "/mail/login", MailAnswer, agent=config.AGENT_READ)
        more = [m for m in _whole_reading(job2, res2, "messages", "message_id", r"M-\d+", MAIL_KEYS, "email",
                                          "/mail/inbox", expect=again) if m.get("message_id") in again]
        messages += more
        res2.ok, res2.error = bool(more) or res2.ok, "" if more else res2.error
        _finish(job2, res2, started2, f"second reading: {len(more)} of {len(again)} emails read")
    if not res.ok and not messages and _nothing_new(res, r"M-\d+"):
        res.ok, res.error = True, ""
    if not res.ok and not messages:
        _finish(job_id, res, started, "Could not read the mailbox")
        say(job_id, "Checker could not read the mailbox this time. It will try again at the next look.")
        return False
    found = skipped = 0
    for m in messages:
        mid = " ".join(str(m.get("message_id", "")).split())
        if not re.fullmatch(r"M-\d+", mid) or db.get_meta(f"mail_seen:{mid}"):
            continue
        db.set_meta(f"mail_seen:{mid}", "1")
        if not m.get("is_order"):
            skipped += 1
            continue
        found += 1
        _email_order(mid, m)
    res.ok, res.error = True, ""
    _finish(job_id, res, started, f"{len(messages)} emails read: {found} orders, {skipped} not orders")
    say(job_id, "Checker: no new emails." if not (found or skipped) else
        f"Checker read the new emails: {found} order{'s' if found != 1 else ''}"
        + (f", {skipped} that {'was' if skipped == 1 else 'were'} not an order" if skipped else "") + ".")
    log(job_id, "handoff", f"Checker -> board: mailbox read, {found} orders, {skipped} not orders")
    return True


def read_calls():
    """One Checker run opens the phone system and reads each new call's written record. It runs when a call
    comes in (the demo control), not at every look, so the other flows are untouched. A call can be misheard,
    so a phoned order is shown to a person before anything is typed, exactly like an emailed one."""
    with _guard:
        if db.one("SELECT id FROM jobs WHERE kind='calls' AND status IN ('queued','running')"):
            return None
        job_id = _new_job("calls")
    say(job_id, "Checker is opening the phone system to read the new call.")
    for r in lessons():
        log(job_id, "lesson", f"lesson given to Checker in its instructions for this run: {r['text']}")
    res, started = _run(job_id, {"kind": "calls", "sim_steps": 6}, p_calls(), base_url() + "/calls/login",
                        CallsAnswer, agent=config.AGENT_READ)
    calls = _whole_reading(job_id, res, "calls", "call_id", r"C-\d+", CALL_KEYS, "call", "/calls/log")
    if not res.ok and not calls and _nothing_new(res, r"C-\d+"):
        res.ok, res.error = True, ""
    if not res.ok and not calls:
        _finish(job_id, res, started, "Could not read the phone system")
        say(job_id, "Checker could not read the phone system this time.")
        return False
    found = 0
    for c in calls:
        cid = " ".join(str(c.get("call_id", "")).split())
        if not re.fullmatch(r"C-\d+", cid) or db.get_meta(f"call_seen:{cid}"):
            continue
        db.set_meta(f"call_seen:{cid}", "1")
        if c.get("is_order"):
            found += 1
            caller = " ".join(str(c.get("caller", "")).split())
            on_file = next((v[2] for word, v in config.EMAIL_ACCOUNTS.items() if word in caller.casefold()), "")
            _email_order(cid, {**c, "sender": caller, "sender_address": on_file}, source="phone")
    res.ok, res.error = True, ""
    _finish(job_id, res, started, f"{len(calls)} calls read: {found} orders")
    say(job_id, f"Checker read the call: {found} order{'s' if found != 1 else ''} in it." if found else
        "Checker read the call: no order in it.")
    log(job_id, "handoff", f"Checker -> board: phone system read, {found} orders")
    return True


def _email_order(mid, m, source="email"):
    sender = " ".join(str(m.get("sender", "")).split()) or "a customer"
    data = {k: " ".join(str(m.get(k, "")).split()) for k in ORDER_FIELDS}
    ref = " ".join(str(m.get("customer_reference", "")).split()).upper()
    spoken = re.fullmatch(r"([A-Z]{2,4})[ -]?(\d{3,6})", ref)      # "HT4491" or "HT 4491" as heard on a call
    if spoken:
        ref = f"{spoken.group(1)}-{spoken.group(2)}"
    if not re.fullmatch(r"[A-Z]{2,4}-\d{3,6}", ref):
        ref = f"{'PH' if source == 'phone' else 'EM'}-{mid[2:]}"   # no usable order number: use the message number
    account = next((v[0] for word, v in config.EMAIL_ACCOUNTS.items() if word in sender.casefold()), "")
    if order(ref):
        return                                     # already known: never make a second order from another email
    learned = _apply_lessons(sender, data)
    now, meta = time.time(), {"message_id": mid, "sender": sender, "learned": learned,
                              "sender_address": " ".join(str(m.get("sender_address", "")).split())}
    gaps = missing_fields(data) + ([] if account else ["Customer account"])
    db.run("INSERT INTO orders(portal_ref,fingerprint,data_json,state,detected,updated,source,account,meta_json) "
           "VALUES (?,?,?,?,?,?,?,?,?)", (ref, fingerprint(data), json.dumps(data),
                                         "needs_info" if gaps else "suggested", now, now, source, account,
                                         json.dumps(meta)))
    link = f"/calls/call/{mid}" if source == "phone" else f"/mail/message/{mid}"
    how = "phoned in" if source == "phone" else "emailed"
    if gaps:
        board.propose("missing_info", ref, fingerprint(data), f"Ask {sender}: {', '.join(gaps).lower()} missing "
                      f"on their {how} order {ref}", notes="I cannot type this order in until this is known.",
                      area="Customer queries", importance=2, due=due_ts(data), link=link,
                      why="The customer did not give every detail the transport system needs.")
    else:
        own = decision("type_phone" if source == "phone" else "type_email") == "auto"
        say(None, f"Checker found an order {sender} {how} ({ref}). "
            + ("Logger types it in when the countdown ends, unless you stop it." if own
               else "Logger needs your yes before typing it in.")
            + (" I used what you taught me." if learned else ""), "Checker")
        _ask_before_typing(ref, data, f"{sender} {how} an order ({ref}). Shall I type it in?", link, mid)


def answer_email_order(portal_ref, yes, changes=None, by="person"):
    """The person's yes or no to typing an order in (from the website, an email or a phone call).
    Yes: it joins the normal flow (look first, type in, prove). No: nothing is typed, and the order stays on the
    board marked as refused. `changes` are details the person corrected before saying yes (emailed and phoned
    orders only): they are used for this order and remembered as lessons for that customer."""
    with _guard:
        o = order(portal_ref)
        if not o or o["state"] != "suggested":
            return False
        data, fixed = dict(o["data"]), []
        if o.get("source") in ("email", "phone"):
            for key, value in (changes or {}).items():
                value = " ".join(str(value).split())
                if yes and key in ORDER_FIELDS and value and _squash(value) != _squash(data.get(key)):
                    fixed.append((key, data.get(key, ""), value))
                    data[key] = value
        if fixed and missing_fields(data):
            return False
        _set_order(portal_ref, state="new" if yes else "declined", data_json=json.dumps(data),
                   fingerprint=fingerprint(data))
    _timer_answered(portal_ref)
    if by == "person":
        log(None, "gate", f"HUMAN APPROVAL {'GIVEN' if yes else 'REFUSED'}: type order {portal_ref} in"
                          + (f", with {len(fixed)} correction{'s' if len(fixed) != 1 else ''}" if fixed else "")
                          + ("" if yes else ". Nothing was typed in."))
    for key, old, new in fixed:
        add_lesson(o["meta"].get("sender", "this customer"), key, old, new, f"corrected on {portal_ref}")
    for c in db.q("SELECT id FROM cards WHERE connector=? AND source_mid=? AND source_sent LIKE 'email_order:%' "
                  "AND deleted=0", (board.CONNECTOR, portal_ref)):
        if yes:
            board.accept(c["id"])
            board.set_status(c["id"], "done")
        else:
            board.dismiss(c["id"], "not to be typed in")
    if yes:
        say(None, (f"You said yes. " if by == "person" else f"Nobody stopped it. ") +
            f"{portal_ref} goes to Reviewer and Logger.", "Logger")
        spawn(enter, portal_ref)
    else:
        say(None, f"You said no. Nothing was typed in for {portal_ref}.", "Logger")
    return True


def answer_all_website_orders():
    """One yes for every website order that is waiting to be typed in."""
    done = 0
    for o in db.q("SELECT portal_ref FROM orders WHERE state='suggested' AND source='portal' ORDER BY portal_ref"):
        done += bool(answer_email_order(o["portal_ref"], True))
    return done


# ---------- who decides: a person, or the agents after a short window in which a person can stop them ----------
# Looking and checking (Checker reading, Reviewer reading back) never needs a yes: it changes nothing.
# Everything that changes a system or reaches a customer is a decision. For each kind the person chooses
# "ask" (wait for my yes) or "auto" (go ahead after AUTO_SECONDS unless I press Stop).
DECISIONS = [
    ("type_web", "Type in a new order from the customer's website", "Changes a system"),
    ("type_email", "Type in an order that came by email", "Changes a system"),
    ("type_phone", "Type in an order that came by phone", "Changes a system"),
    ("change", "Change an order that is already booked", "Changes a system"),
    ("tell_page", "Mark an order confirmed on the customer's page", "Reaches a customer"),
    ("tell_email", "Send an email to a customer", "Reaches a customer"),
]


def policy():
    saved = json.loads(db.get_meta("policy", "{}") or "{}")
    return {kind: saved.get(kind, "ask") for kind, _, _ in DECISIONS}


def decision(kind):
    """'ask', 'auto', or 'now' (tests and scripts only: act at once, the behaviour before approvals came first)."""
    return policy().get(kind, "ask")


def set_policy(kind, value):
    saved = policy()
    if kind in saved and value in ("ask", "auto", "now"):
        saved[kind] = value
        db.set_meta("policy", json.dumps(saved))
        _hold_what_is_now_ask()


def set_all(value):
    if value in ("ask", "auto", "now"):
        db.set_meta("policy", json.dumps({kind: value for kind, _, _ in DECISIONS}))
        _hold_what_is_now_ask()


def mode_name():
    values = set(policy().values())
    return "ask" if values == {"ask"} else "auto" if values == {"auto"} else "mixed"


def start_timer(kind, key, label):
    """In 'go ahead' mode a decision gets a countdown. Our own code holds the step until it ends: the agent run is
    not started (or the approval tool does not hand over its code) before then."""
    if decision(kind) != "auto":
        return False
    earlier = db.one("SELECT state FROM timers WHERE key=?", (key,))
    if earlier:                      # asked before: a countdown that a person stopped is never started again
        return earlier["state"] == "counting"
    db.run("INSERT OR REPLACE INTO timers(kind,key,label,due,state,created) VALUES (?,?,?,?,?,?)",
           (kind, key, label, time.time() + config.AUTO_SECONDS, "counting", time.time()))
    log(None, "gate", f"WORKING ON ITS OWN: {label} in {config.AUTO_SECONDS} s unless a person presses Stop")
    say(None, f"{label} in {config.AUTO_SECONDS} seconds, unless you stop it.", label.split(" ")[0])
    return True


def stop_timer(key):
    """A person pressed Stop: the step does not go ahead by itself. It becomes an ordinary request waiting for a yes."""
    t = db.one("SELECT * FROM timers WHERE key=? AND state='counting'", (key,))
    if not t or db.change("UPDATE timers SET state='stopped' WHERE id=? AND state='counting'", (t["id"],)) != 1:
        return False
    log(None, "gate", f"STOPPED BY A PERSON: {t['label']}. Now waiting for a yes or a no.")
    say(None, "You stopped it. Nothing happens until you say yes or no.", t["label"].split(" ")[0])
    return True


def stop_all():
    return sum(bool(stop_timer(t["key"])) for t in db.q("SELECT key FROM timers WHERE state='counting'"))


def counting():
    """The countdowns running now, soonest first, each with the seconds it has left."""
    now, rows = time.time(), db.q("SELECT * FROM timers WHERE state='counting' ORDER BY due, id")
    for t in rows:
        t["left"] = max(0.0, t["due"] - now)
    return rows


def _hold_what_is_now_ask():
    """A person switched a kind of decision back to 'ask me': countdowns of that kind already running stop."""
    chosen = policy()
    for t in db.q("SELECT key, kind FROM timers WHERE state='counting'"):
        if chosen.get(t["kind"]) != "auto":
            stop_timer(t["key"])


def _timer_answered(key):
    db.run("UPDATE timers SET state='answered' WHERE key=? AND state='counting'", (key,))


def tick_timers():
    """Let every countdown that has ended go ahead, once. Called a few times a second by the app."""
    for t in db.q("SELECT * FROM timers WHERE state='counting' AND due<=?", (time.time(),)):
        if db.change("UPDATE timers SET state='fired' WHERE id=? AND state='counting'", (t["id"],)) != 1:
            continue                                   # stopped or answered in the same instant
        log(None, "gate", f"AUTO-APPROVED AFTER {config.AUTO_SECONDS} s (NO OBJECTION): {t['label']}")
        if t["kind"].startswith("type_"):
            answer_email_order(t["key"], True, by="timer")
        elif t["kind"] == "change":
            decide(t["key"], True, by="timer")
        else:
            answer_reply(t["key"], True, by="timer")


def timer_loop():
    while True:
        time.sleep(0.4)
        try:
            tick_timers()
        except Exception:
            traceback.print_exc()


def unusual(data):
    """Plain reasons an order deserves a second look before it is typed in."""
    reasons = []
    due = due_ts(data)
    if due and 0 < due - time.time() < 6 * 3600:
        reasons.append("the pick-up is less than six hours away")
    if str(data.get("pallets", "")).isdigit() and int(data["pallets"]) > 26:
        reasons.append("it is more than one full load of pallets")
    return reasons


def _ask_before_typing(ref, data, title, link, source_key):
    """Put a 'Shall I type it in?' request in front of the person. Nothing is typed until they say yes."""
    o = order(ref)
    meta = o["meta"]
    meta["ask_token"] = meta.get("ask_token") or secrets.token_urlsafe(9)
    odd = unusual(data)
    meta["unusual"] = odd
    _set_order(ref, state="suggested", meta_json=json.dumps(meta))
    kind = {"email": "type_email", "phone": "type_phone"}.get(o.get("source"), "type_web")
    if not start_timer(kind, ref, f"Logger will type in order {ref}"):
        log(None, "gate", f"HUMAN APPROVAL ASKED: type order {ref} into the transport system?")
    board.propose("email_order", ref, source_key, title,
                  notes=f"{data['pallets']} pallets of {data['goods'].lower()}, {data['collection_site']} to "
                        f"{data['delivery_site']}, pick-up {data['collection_date']} at {data['collection_time']}."
                        + (f" Look closely: {' and '.join(odd)}." if odd else ""), area="Approvals", importance=2,
                  due=due_ts(data), link=f"/order/{meta['ask_token']}",
                  why="An order is typed in only after a person says yes.")


def _review_new(ref, data):
    """Findings that need a person go to the board as proposals from the agent."""
    gaps = missing_fields(data)
    link = "/portal/orders"
    if gaps:
        _set_order(ref, state="needs_info")
        board.propose("missing_info", ref, fingerprint(data), f"Ask {config.SHIPPER_NAME}: {', '.join(gaps).lower()} "
                      f"missing on {ref}", notes="The order cannot be entered until the customer fills this in.",
                      area="Customer queries", importance=2, due=due_ts(data), link=link,
                      why="The portal row has a blank where the TMS needs a value.")
        return
    board.withdraw(ref, "missing_info")
    due = due_ts(data)
    if due and 0 < due - time.time() < 6 * 3600:
        board.propose("tight_window", ref, data["collection_date"] + data["collection_time"],
                      f"Check a vehicle for {ref}: collection {data['collection_time']} today",
                      notes=f"{data['collection_site']} to {data['delivery_site']}, {data['pallets']} pallets.",
                      area="Planning", importance=2, due=due, link=link,
                      why="New order with a collection less than six hours away.")
    # The first thing a person meets: a yes before anything is typed. (In 'unusual' mode, only for unusual orders.)
    if decision("type_web") != "now":
        _ask_before_typing(ref, data, f"{config.SHIPPER_NAME} booked {ref} on their website. Shall I type it in?",
                           link, fingerprint(data))


# ---------- enter + prove, with a guard against duplicates ----------

def _read_back(portal_ref, kind="prove"):
    """A read-only agent run (the 'auditor' sign-in cannot change anything) that looks the order up in the TMS
    by the customer's reference and reads every field back."""
    job_id = _new_job(kind, portal_ref)
    res, started = _run(job_id, {"kind": "prove", "portal_ref": portal_ref, "sim_steps": 4}, p_prove(portal_ref),
                        base_url() + f"/tms/login?next=/tms/orders?q={portal_ref}", ProofAnswer,
                        agent=config.AGENT_READ)
    return job_id, res, started


def _read_back_sure(portal_ref, expected, kind="prove"):
    """Read the order back. If the reading does not match, read once more before bothering a person: one misread
    is possible, two matching misreads are not. Returns ('match' | 'differs' | 'missing' | 'failed', answer, problems)."""
    problems = []
    for attempt in (1, 2):
        job_id, res, started = _read_back(portal_ref, kind)
        a = res.answer if res.ok else {}
        if not res.ok:
            _finish(job_id, res, started, "The read did not finish")
            return "failed", {}, ["The checking run did not finish."]
        if not a.get("found"):
            _finish(job_id, res, started, "Not in the TMS")
            return "missing", {}, ["The order is not in the transport system."]
        problems = _compare(portal_ref, expected, a)
        _finish(job_id, res, started, "Match on every field" if not problems else "; ".join(problems))
        if not problems:
            return "match", a, []
        if attempt == 1:
            say(None, f"Reviewer: one reading of {portal_ref} did not match. Reading it once more to be sure.",
                "Reviewer")
    return "differs", a, problems


def _compare(portal_ref, expected, a):
    """Plain code, not the agent, decides whether the TMS record matches the customer's order."""
    checks = {"customer_reference": portal_ref, "account_code": (order(portal_ref) or {}).get("account")
              or config.ACCOUNT_CODE,
              **{k: expected[k] for k in ORDER_FIELDS}}
    return [f"{LABELS.get(key, key.replace('_', ' ').capitalize())}: TMS has '{a.get(key, '')}', "
            f"customer has '{want}'" for key, want in checks.items() if norm(a.get(key)) != norm(want)]


def _mark_proved(portal_ref, a):
    _set_order(portal_ref, state="proved", proof="pass", proof_detail="All fields match",
               tms_ref=a.get("tms_reference", ""), proved=time.time())
    for kind in ("proof_failed", "run_failed", "handed_over"):
        board.withdraw(portal_ref, kind)


def _hand_to_person(portal_ref, expected, title, problems, state="handed_over"):
    last = db.one("SELECT replay_url FROM jobs WHERE portal_ref=? AND replay_url!='' ORDER BY id DESC", (portal_ref,))
    _set_order(portal_ref, state=state, proof="fail", proof_detail="; ".join(problems))
    say(None, f"Reviewer could not pass {portal_ref}. A person needs to look.", "Reviewer")
    log(None, "handoff", f"Reviewer -> board: {portal_ref} NOT PASSED, handed to a person: " + "; ".join(problems)[:200])
    board.propose("handed_over" if state == "handed_over" else "proof_failed", portal_ref,
                  str(time.time()), title, notes="; ".join(problems), area="Exceptions", importance=3,
                  due=due_ts(expected), link=(last or {}).get("replay_url") or f"/tms/orders?q={portal_ref}",
                  why="The agent could not confirm this order is correct in the transport system.")


def _propose_reply(portal_ref, preapproved=False):
    """Reviewer has passed the order: work out what Responder should tell the customer, and ask a person first.
    Nothing reaches a customer without a yes. `preapproved` is for a change the person has just said yes to
    ('change it and tell the customer'): one yes covers both."""
    o = order(portal_ref)
    if not config.CONFIRM_BACK or not o or o["proof"] != "pass" or not o["tms_ref"] \
            or o["confirm"] in ("told", "checked", "telling"):
        return None
    d, tms = o["data"], o["tms_ref"]
    if o.get("source") in ("email", "phone"):
        kind, to_name = "email", o["meta"].get("sender", "the customer")
        to_addr = o["meta"].get("sender_address", "")
        if "@" not in to_addr:      # Checker did not read an address to reply to: a person has to do this one
            _set_order(portal_ref, confirm="failed")
            board.propose("confirm_failed", portal_ref, "no-address", f"Tell {to_name} yourself: {portal_ref} is "
                          f"booked as {tms}", notes="I could not read an email address to reply to.",
                          area="Customer queries", importance=2, due=due_ts(d), link="/mail/inbox",
                          why="The customer is still waiting for a confirmation.")
            return None
        subject = f"Booked: your order {portal_ref} (our job {tms})"
        body = (f"Hello, thank you for your order {portal_ref}. It is booked with us as job {tms}: pick-up from "
                f"{d['collection_site']} on {d['collection_date']} at {d['collection_time']}, delivery to "
                f"{d['delivery_site']}, {d['pallets']} pallets of {d['goods']}. If anything is not right, please "
                f"reply to this email. {config.HAULIER_NAME}")
    else:
        kind, to_name, to_addr = "portal", config.SHIPPER_NAME, ""
        subject = f"Confirm order {portal_ref} on the {config.SHIPPER_NAME} order page"
        body = (f"Tell {config.SHIPPER_NAME} that order {portal_ref} is booked: mark it confirmed on their order "
                f"page with your job number {tms}. They will see: CONFIRMED, carrier reference {tms}.")
    db.run("UPDATE replies SET status='replaced' WHERE portal_ref=? AND status='proposed'", (portal_ref,))
    board.withdraw(portal_ref, "reply_approval")
    token = secrets.token_urlsafe(9)
    rid = db.run("INSERT INTO replies(token,portal_ref,kind,to_name,to_addr,subject,body,tms_ref,status,created) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?)", (token, portal_ref, kind, to_name, to_addr, subject, body, tms,
                                                 "approved" if preapproved else "proposed", time.time()))
    if preapproved:
        by_timer = db.one("SELECT t.id FROM approvals a JOIN timers t ON t.key=a.token WHERE a.portal_ref=? AND "
                          "a.status='approved' AND t.state='fired' ORDER BY a.id DESC", (portal_ref,))
        log(None, "gate", (f"AUTO-APPROVED earlier (no objection): telling the customer about {portal_ref} is covered "
                           f"by the change that went ahead") if by_timer else
            f"HUMAN APPROVAL GIVEN earlier: telling the customer about {portal_ref} is covered by the yes to the change")
        return _send_reply(rid)
    _set_order(portal_ref, confirm="waiting")
    if not start_timer("tell_email" if kind == "email" else "tell_page", token,
                       f"Responder will tell {to_name} that {portal_ref} is booked"):
        say(None, f"Responder is ready to tell {to_name} that {portal_ref} is booked. I need your yes first.",
            "Responder")
        log(None, "gate", f"HUMAN APPROVAL ASKED: tell {to_name} that {portal_ref} is booked as {tms}?")
    board.propose("reply_approval", portal_ref, str(rid), f"Say yes or no: tell {to_name} that {portal_ref} is booked",
                  notes="Nothing is sent to a customer until you say yes.", area="Approvals", importance=2,
                  due=due_ts(d), link=f"/reply/{token}", why="A customer hears from us only after a person's yes.")
    return rid


def answer_reply(token, yes, by="person"):
    """The person's yes or no to telling the customer. Only a waiting request can be answered, and only once."""
    if db.change("UPDATE replies SET status=?, decided=? WHERE token=? AND status='proposed'",
                 ("approved" if yes else "refused", time.time(), token)) == 0:
        return False
    r = db.one("SELECT * FROM replies WHERE token=?", (token,))
    board.complete(r["portal_ref"], "reply_approval", actor="user")
    _timer_answered(token)
    if by == "person":
        log(None, "gate", f"HUMAN APPROVAL {'GIVEN' if yes else 'REFUSED'}: tell {r['to_name']} about {r['portal_ref']}" + ("" if yes else ". Nothing was sent."))
    if yes:
        spawn(send_reply, r["id"])
    else:
        _set_order(r["portal_ref"], confirm="refused")
        say(None, f"You said no. {r['to_name']} has not been told about {r['portal_ref']}.", "Responder")
    return True


def send_reply(rid):
    """Start Responder for an approved reply. The order is reserved while it runs."""
    r = db.one("SELECT * FROM replies WHERE id=?", (rid,))
    with _guard:
        if not r or r["status"] != "approved" or busy(r["portal_ref"]):
            return None
        hold = _new_job("hold", r["portal_ref"])
    try:
        return _send_reply(rid)
    finally:
        db.run("DELETE FROM jobs WHERE id=?", (hold,))


def _send_reply(rid):
    r = db.one("SELECT * FROM replies WHERE id=?", (rid,))
    ref, o = r["portal_ref"], order(r["portal_ref"])
    db.run("UPDATE replies SET status='sending' WHERE id=?", (rid,))
    _set_order(ref, confirm="telling")
    log(None, "handoff", f"board -> Responder: approved message about {ref} for {r['to_name']}")
    if r["kind"] == "portal":
        say(None, f"Responder is telling {r['to_name']} that {ref} is booked, on their order page.", "Responder")
        job_id = _new_job("confirm", ref)
        task = {"kind": "confirm", "portal_ref": ref, "tms_ref": r["tms_ref"], "sim_steps": 6}
        res, started = _run(job_id, task, p_confirm(ref, r["tms_ref"]),
                            base_url() + f"/portal/login?next=/portal/orders/{ref}/confirm", ConfirmAnswer)
        told = bool(res.ok and res.answer.get("confirmed"))
    else:
        say(None, f"Responder is sending the approved email to {r['to_name']} about {ref}.", "Responder")
        job_id = _new_job("reply", ref)
        task = {"kind": "reply", "portal_ref": ref, "to": r["to_addr"], "subject": r["subject"], "body": r["body"],
                "sim_steps": 8}
        res, started = _run(job_id, task, p_reply(r["to_addr"], r["subject"], r["body"]),
                            base_url() + "/mail/login?next=/mail/compose", ReplyAnswer)
        told = bool(res.ok and res.answer.get("sent"))
    _finish(job_id, res, started, "Agent reports the customer was told" if told else "The customer was not told")
    if not told:
        db.run("UPDATE replies SET status='failed' WHERE id=?", (rid,))
        _set_order(ref, confirm="failed")
        say(None, f"Responder could not tell {r['to_name']} about {ref}. A person needs to do that.", "Responder")
        board.propose("confirm_failed", ref, str(rid), f"Tell {r['to_name']} yourself: {ref} is booked as "
                      f"{r['tms_ref']}", notes="The order is in your transport system and checked, but the customer "
                      "has not been told.", area="Customer queries", importance=2, due=due_ts(o["data"]),
                      link="/portal/orders" if r["kind"] == "portal" else "/mail/sent",
                      why="The customer is still waiting for a confirmation.")
        return False
    db.run("UPDATE replies SET status='sent', sent=? WHERE id=?", (time.time(), rid))
    _set_order(ref, confirm="told", confirmed=time.time())
    board.withdraw(ref, "confirm_failed")
    say(None, f"Responder told {r['to_name']}: {ref} is booked as {r['tms_ref']}."
              + (" Over to Reviewer." if r["kind"] == "email" else ""), "Responder")
    if r["kind"] == "email" and config.REVIEW_REPLIES:
        _review_reply(rid)
    return True


def _unpack_review(a):
    """What Reviewer read, as (to, subject, body). In one live run the agent put all three into the body field
    ('To: ... Subject: ... Body: ...') and left the other two empty. The content was right; only the packing was
    off. So if 'to' or 'subject' is empty, look for those labels inside the body before comparing."""
    to, subject, body = str(a.get("to") or ""), str(a.get("subject") or ""), str(a.get("body") or "")
    if not _squash(to) or not _squash(subject):
        m_to = re.search(r"(?im)^\s*To\s*[:=]\s*(.+)$", body)
        m_subject = re.search(r"(?im)^\s*Subject\s*[:=]\s*(.+)$", body)
        m_body = re.search(r"(?ims)^\s*(?:Body|Message)\s*[:=]\s*(.+)$", body)
        if m_to and m_subject and m_body:
            to, subject, body = m_to.group(1), m_subject.group(1), m_body.group(1)
    return to, subject, body


def _review_reply(rid):
    """Reviewer reads the sent email back with a read-only sign-in; our code compares it with what was approved.
    A reading that does not match is read once more before a person is bothered.
    (For a confirmation on the customer's page, Checker's next look does the same job: see monitor().)"""
    r = db.one("SELECT * FROM replies WHERE id=?", (rid,))
    ref = r["portal_ref"]
    log(None, "handoff", f"board -> Reviewer: read back the email sent about {ref}")
    say(None, f"Reviewer is reading back the email sent about {ref}.", "Reviewer")
    wrong = []
    for attempt in (1, 2):
        job_id = _new_job("review", ref)
        res, started = _run(job_id, {"kind": "review", "portal_ref": ref, "subject": r["subject"], "sim_steps": 5},
                            p_review(r["subject"]), base_url() + "/mail/login?next=/mail/sent", ReviewAnswer,
                            agent=config.AGENT_READ)
        a = res.answer if res.ok else {}
        wrong = []
        if not res.ok:
            wrong.append("the read-back did not finish")
        elif not a.get("found"):
            wrong.append("the email is not in the sent folder")
        else:
            got_to, got_subject, got_body = _unpack_review(a)
            wrong += [name for name, got, want in (("To", got_to, r["to_addr"]), ("Subject", got_subject, r["subject"]),
                                                    ("Message", got_body, r["body"])) if _squash(got) != _squash(want)]
        _finish(job_id, res, started, "The sent email says what was approved" if not wrong else
                "Differs from what was approved: " + ", ".join(wrong))
        if not wrong:
            break
        if attempt == 1:
            say(None, f"Reviewer: one reading of the email about {ref} did not match. Reading it once more.",
                "Reviewer")
    if not wrong:
        db.run("UPDATE replies SET status='reviewed', review='match' WHERE id=?", (rid,))
        _set_order(ref, confirm="checked")
        board.withdraw(ref, "reply_differs")
        say(None, f"Reviewer checked the email about {ref}: it says what you approved.", "Reviewer")
        log(None, "handoff", f"Reviewer -> board: email about {ref} PASSED (code compared it with the approved words)")
        return True
    db.run("UPDATE replies SET review=? WHERE id=?", ("; ".join(wrong), rid))
    say(None, f"Reviewer could not confirm the email about {ref}. A person needs to look.", "Reviewer")
    board.propose("reply_differs", ref, str(rid), f"Look at the email sent about {ref}: Reviewer could not match it "
                  f"to what you approved", notes="; ".join(wrong), area="Exceptions", importance=3,
                  link="/mail/sent", why="A sent message must say exactly what a person approved.")
    return False


def tell(portal_ref):
    """Ask again whether to tell the customer (the button on a finished order, or after a no or a failure)."""
    with _guard:
        o = order(portal_ref)
        if not o or o["proof"] != "pass" or o["state"] != "proved" or busy(portal_ref):
            return None
    return _propose_reply(portal_ref)


def enter(portal_ref):
    with _guard:
        o = order(portal_ref)
        if not o or o["state"] not in ("new", "enter_failed", "proof_failed", "handed_over", "declined") \
                or busy(portal_ref):
            return None
        _set_order(portal_ref, state="checking")
        first_job, _ = _new_job("hold", portal_ref), None   # reserves the order so it cannot be started twice
    data = o["data"]
    try:
        # 1. Guard against duplicates: look first. Read-only.
        log(None, "handoff", f"board -> Reviewer: look first, is {portal_ref} already in the transport system?")
        say(None, f"Reviewer is looking first: is {portal_ref} already in the transport system?", "Reviewer")
        outcome, a, problems = _read_back_sure(portal_ref, data, kind="check")
        if outcome == "match":
            say(None, f"Reviewer: {portal_ref} was already there and every detail matches. Nothing typed twice.",
                "Reviewer")
            _mark_proved(portal_ref, a)
            _propose_reply(portal_ref)
            return True
        if outcome == "differs":
            _hand_to_person(portal_ref, data, f"Check {portal_ref}: already in the system but details differ",
                            problems, state="proof_failed")
            return False

        # 2. Type it in, then prove it. At most one retry, and only if the proof says it is not there.
        for attempt in (1, 2):
            if attempt == 1:
                say(None, f"Reviewer: {portal_ref} is not there yet. Over to Logger.", "Reviewer")
            log(None, "handoff", f"board -> Logger: type {portal_ref} into the transport system (try {attempt} of 2)")
            say(None, f"Logger is typing {portal_ref} into the transport system." if attempt == 1 else
                f"Logger: {portal_ref} did not save. Trying one more time.", "Logger")
            _set_order(portal_ref, state="entering")
            job_id = _new_job("enter", portal_ref)
            task = {"kind": "enter", "portal_ref": portal_ref, "data": data, "account": o["account"],
                    "sim_steps": 11}
            res, started = _run(job_id, task, p_enter(portal_ref, data, o["account"]),
                                base_url() + "/tms/login?next=/tms/orders/new", EntryAnswer)
            claimed = (res.answer.get("tms_reference") or "").strip() if res.ok else ""
            _finish(job_id, res, started, f"Agent reports {claimed or 'no reference'}")
            if re.fullmatch(r"CW-\d+", claimed):
                _set_order(portal_ref, tms_ref=claimed)

            log(None, "handoff", f"Logger -> board -> Reviewer: Logger reports {claimed or 'no reference'} for "
                                 f"{portal_ref}; Reviewer reads it back")
            say(None, (f"Logger saved {portal_ref} as {claimed}. " if claimed else f"Logger has finished {portal_ref}. ")
                + "Over to Reviewer.", "Logger")
            say(None, f"Reviewer is checking that {portal_ref} was saved correctly.", "Reviewer")
            _set_order(portal_ref, state="proving")
            outcome, a, problems = _read_back_sure(portal_ref, data)
            if outcome == "match":
                say(None, f"Reviewer checked {portal_ref}: saved as {a.get('tms_reference')}, every detail matches.",
                    "Reviewer")
                log(None, "handoff", f"Reviewer -> board: {portal_ref} PASSED (code compared 8 fields with the order)")
                _mark_proved(portal_ref, a)
                _propose_reply(portal_ref)
                return True
            if outcome == "differs":
                _hand_to_person(portal_ref, data, f"Check {portal_ref}: saved, but details differ", problems,
                                state="proof_failed")
                return False
        _hand_to_person(portal_ref, data, f"Enter {portal_ref} by hand: the agent could not save it", problems)
        return False
    finally:
        db.run("DELETE FROM jobs WHERE id=?", (first_job,))


def prove(portal_ref, expected=None, held=False):
    """Prove again on request, or after a change. The order is reserved while it runs (unless the caller already
    holds it), so two checks or a check and a change can never run on the same order at once."""
    hold = None
    if not held:
        with _guard:
            o = order(portal_ref)
            if not o or not o["tms_ref"] or busy(portal_ref):
                return None
            hold = _new_job("hold", portal_ref)
    try:
        o = order(portal_ref)
        expected = expected or o["data"]
        _set_order(portal_ref, state="proving")
        say(None, f"Reviewer is checking that {portal_ref} is correct in the transport system.", "Reviewer")
        outcome, a, problems = _read_back_sure(portal_ref, expected)
        if outcome == "match":
            say(None, f"Reviewer checked {portal_ref}: every detail matches.", "Reviewer")
            log(None, "handoff", f"Reviewer -> board: {portal_ref} PASSED")
            _mark_proved(portal_ref, a)
            return True
        _hand_to_person(portal_ref, expected, f"Check {portal_ref}: transport system does not match the "
                        f"customer's order", problems, state="proof_failed")
        return False
    finally:
        if hold:
            db.run("DELETE FROM jobs WHERE id=?", (hold,))


# ---------- amend, with approval ----------

def make_approval_tool(job_id, portal_ref, tms_ref, changes, data):
    def request_planner_approval(tms_reference: str, change_summary: str) -> str:
        """Ask the human transport planner to approve an amendment to an existing TMS order. You MUST call this
        before amending any order and wait for the reply. Returns 'APPROVED' with the one-time supervisor code
        to type into the amend form, or 'DENIED', or 'TIMED OUT'. Never amend without an APPROVED reply."""
        if norm(tms_reference) != norm(tms_ref):
            return f"DENIED. This approval is only for {tms_ref}. Do not amend any other order."
        # One request and one decision per run: asking again returns the same answer, never a second request.
        earlier = db.one("SELECT * FROM approvals WHERE job_id=? ORDER BY id DESC", (job_id,))
        if earlier and earlier["status"] == "denied":
            return "DENIED. The planner refused this change. Do not amend the order. Stop now."
        if earlier and earlier["status"] == "expired":
            return "TIMED OUT. Nobody approved in time. Do not amend the order. Stop now."
        if earlier:
            appr_id = earlier["id"]
        else:
            token = secrets.token_urlsafe(9)
            appr_id = db.run("INSERT INTO approvals(token,job_id,portal_ref,tms_ref,summary,changes_json,status,"
                             "created) VALUES (?,?,?,?,?,?,?,?)", (token, job_id, portal_ref, tms_ref,
                                                                 change_summary[:300], json.dumps(changes), "pending",
                                                                 time.time()))
            db.run("UPDATE jobs SET status='awaiting_approval' WHERE id=?", (job_id,))
            if not start_timer("change", token, f"Logger will change order {portal_ref}"):
                say(job_id, f"Logger needs your yes before changing {portal_ref}. It is waiting.")
                log(job_id, "gate", f"HUMAN APPROVAL ASKED: change {portal_ref} ({tms_ref})?")
            what = "; ".join(f"{PLAIN.get(c['field'], c['field']).lower()} {c['old'] or 'blank'} to {c['new']}"
                             for c in changes)
            board.propose("approval", portal_ref, str(appr_id), f"Say yes or no: change {portal_ref}, {what}",
                          notes="The agent is waiting. It cannot save the change without your yes.",
                          area="Approvals", importance=3, due=due_ts(data), link=f"/approve/{token}",
                          why="The customer changed a booked order; changes need the planner's yes.")
        deadline = time.time() + config.APPROVAL_WAIT_S
        while time.time() < deadline:
            a = db.one("SELECT status, code FROM approvals WHERE id=?", (appr_id,))
            if a["status"] == "approved":
                db.run("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
                log(job_id, "gate", "APPROVED: tool result returned to the session with a one-time code")
                return f"APPROVED. Supervisor code: {a['code']}"
            if a["status"] == "denied":
                db.run("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
                log(job_id, "gate", "REFUSED: tool result returned to the session, it must stop. Nothing was changed.")
                return "DENIED. The planner refused this change. Do not amend the order. Stop now."
            time.sleep(1)
        # Only a request that is still waiting can time out: a yes or no given at the last moment stands.
        if db.change("UPDATE approvals SET status='expired', decided=? WHERE id=? AND status='pending'",
                     (time.time(), appr_id)) == 0:
            return request_planner_approval(tms_reference, change_summary)
        db.run("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
        board.withdraw(portal_ref, "approval")
        return "TIMED OUT. Nobody approved in time. Do not amend the order. Stop now."
    return request_planner_approval


PLAIN = {"Collection time": "Pick-up time", "Collection date": "Pick-up date", "Collection site": "Pick-up place",
         "Delivery site": "Delivery place", "Pallets": "Number of pallets", "Goods": "Goods"}


def decide(token, approve, by="person"):
    """Called when the person taps yes or no on the phone page. Only a request that is still waiting can be
    answered, and only once: the update itself checks that, so two taps cannot both count."""
    code = f"{secrets.randbelow(900000) + 100000}" if approve else None
    if db.change("UPDATE approvals SET status=?, code=?, decided=? WHERE token=? AND status='pending'",
                 ("approved" if approve else "denied", code, time.time(), token)) == 0:
        return False
    a = db.one("SELECT portal_ref FROM approvals WHERE token=?", (token,))
    _timer_answered(token)
    board.complete(a["portal_ref"], "approval", actor="user" if by == "person" else board.ACTOR_AGENT)
    return True


def amend(portal_ref):
    with _guard:
        o = order(portal_ref)
        if not o or o["state"] not in ("change_detected", "change_denied", "amend_failed") or not o["pending"] \
                or busy(portal_ref):
            return None
        hold = _new_job("hold", portal_ref)   # the order stays reserved until the proof has finished
        job_id = _new_job("amend", portal_ref)
        _set_order(portal_ref, state="amending")
    try:
        new, tms_ref = o["pending"], o["tms_ref"]
        changes = diff(o["data"], new)
        gaps = missing_fields(new)
        if gaps or not changes or not tms_ref:
            db.run("UPDATE jobs SET status='failed', error=?, finished=? WHERE id=?",
                   ("Change cannot be applied: " + (", ".join(gaps) + " missing" if gaps else "nothing to change"),
                    time.time(), job_id))
            _set_order(portal_ref, state="amend_failed")
            _not_made(portal_ref, o["data"], "the customer's new details are incomplete" if gaps else
                      "there was nothing to change")
            return False
        tool = make_approval_tool(job_id, portal_ref, tms_ref, changes, new)
        task = {"kind": "amend", "portal_ref": portal_ref, "tms_ref": tms_ref, "changes": changes, "data": new,
                "sim_steps": 9}
        res, started = _run(job_id, task, p_amend(tms_ref, portal_ref, changes, new),
                            base_url() + f"/tms/login?next=/tms/orders/{tms_ref}/amend", AmendAnswer, tools=[tool],
                            max_time_s=config.MAX_TIME_S + config.APPROVAL_WAIT_S)
        # The run is over. A request nobody answered is closed, and a code that was not used stops working.
        db.run("UPDATE approvals SET status='expired', decided=? WHERE job_id=? AND status='pending'",
               (time.time(), job_id))
        appr = db.one("SELECT * FROM approvals WHERE job_id=? ORDER BY id DESC", (job_id,))
        decision = appr["status"] if appr else "never asked"
        saved = bool(appr and appr["code_used"])       # the TMS only uses up a code when it saves the change
        db.run("UPDATE approvals SET status='expired' WHERE job_id=? AND status='approved' AND code_used IS NULL",
               (job_id,))
        _finish(job_id, res, started, f"Approval: {decision}" + ("" if decision != "approved" else
                                                                (", change saved" if saved else ", change NOT saved")))
        board.withdraw(portal_ref, "approval")
        if decision == "denied":
            _set_order(portal_ref, state="change_denied")
            say(None, f"You said no. Nothing was changed for {portal_ref}.", "Logger")
            board.propose("change_refused", portal_ref, fingerprint(new),
                          f"Tell {config.SHIPPER_NAME} the change to {portal_ref} was refused",
                          area="Customer queries", importance=2, due=due_ts(o["data"]), link="/portal/orders",
                          why="You said no to the change; the customer still expects the new details.")
            return False
        if not saved:
            _set_order(portal_ref, state="amend_failed")
            _not_made(portal_ref, o["data"], {"expired": "nobody answered in time",
                                              "never asked": "the agent stopped before asking you"}.get(
                                                  decision, "the agent could not save it"))
            return False
        # Saved in the TMS: from now on the new details are what the order should say, whatever the proof finds.
        latest = order(portal_ref)
        newer = latest["pending"] and fingerprint(latest["pending"]) != fingerprint(new)
        _set_order(portal_ref, data_json=json.dumps(new), fingerprint=fingerprint(new),
                   pending_json=json.dumps(latest["pending"]) if newer else None)
        log(None, "handoff", f"Logger -> board -> Reviewer: change to {portal_ref} saved; Reviewer reads it back")
        say(None, f"Logger changed {portal_ref}. Over to Reviewer.", "Logger")
        ok = prove(portal_ref, expected=new, held=True)
        if ok and newer:     # the customer changed it again while we were working: that is the next job
            _set_order(portal_ref, state="change_detected")
        elif ok:             # your yes to the change also covers telling the customer it is done
            _propose_reply(portal_ref, preapproved=True)
        return ok
    finally:
        db.run("DELETE FROM jobs WHERE id=?", (hold,))


def _not_made(portal_ref, data, why):
    say(None, f"Logger did not change {portal_ref}: {why}.", "Logger")
    board.propose("change_not_made", portal_ref, str(time.time()),
                  f"Change to {portal_ref} was not made: {why}", notes="Nothing was changed in the transport "
                  "system. Press 'Make the change' to try again, or do it by hand.", area="Exceptions", importance=3,
                  due=due_ts(data), link="/portal/orders", why="A customer's change is still waiting.")


# ---------- do everything that is waiting ----------

def look():
    """Look everywhere work comes in: the customer's page (two readers) and the orders mailbox (one reader)."""
    mail = threading.Thread(target=read_mail, daemon=True)
    if config.READ_MAIL:
        mail.start()
    monitor()
    if config.READ_MAIL:
        mail.join()


def process_all():
    look()
    todo = db.q("SELECT portal_ref, state FROM orders WHERE state IN ('new','change_detected') ORDER BY portal_ref")
    for o in todo:
        if o["state"] == "new":
            say(None, f"Checker found new order {o['portal_ref']}. Over to Reviewer and Logger.", "Checker")
            log(None, "handoff", f"Checker -> board: new order {o['portal_ref']}; board starts Reviewer, then Logger")
        else:
            say(None, f"Checker found a change to {o['portal_ref']}. Over to Logger, who will ask for your yes.",
                "Checker")
            log(None, "handoff", f"Checker -> board: change to {o['portal_ref']}; board starts Logger (needs approval)")
    threads = [spawn(enter if o["state"] == "new" else amend, o["portal_ref"]) for o in todo]
    for t in threads:
        t.join()


def watcher():
    """Monitoring by itself: while 'keep watching' is on, look at the customer page every few minutes and do what
    is found. Runs inside the app; it never starts a new look while runs are still going."""
    while True:
        time.sleep(3)
        try:
            if db.get_meta("watch", "0") != "1" or active_jobs():
                continue
            if time.time() - float(db.get_meta("watch_last", "0")) < config.WATCH_EVERY_S:
                continue
            db.set_meta("watch_last", time.time())
            process_all()
        except Exception:
            traceback.print_exc()


def watch_state():
    on = db.get_meta("watch", "0") == "1"
    left = max(0, int(config.WATCH_EVERY_S - (time.time() - float(db.get_meta("watch_last", "0")))))
    return {"on": on, "every_min": round(config.WATCH_EVERY_S / 60, 1), "next_s": left}


# ---------- analytics ----------

def analytics():
    m = mode()
    jobs = db.q("SELECT * FROM jobs WHERE mode=? AND status IN ('done','failed') AND kind!='hold'", (m,))
    reads = [j for j in jobs if j["kind"] in ("prove", "check")]
    matched = [j for j in reads if (j["note"] or "").startswith("Match")]
    proved_refs = {j["portal_ref"] for j in matched}
    proved = [o for o in db.q("SELECT * FROM orders") if o["proof"] == "pass" and o["portal_ref"] in proved_refs]
    per_order = {}
    for j in jobs:
        if j["kind"] in ("check", "enter", "prove", "amend", "confirm") and j["seconds"]:
            per_order[j["portal_ref"]] = per_order.get(j["portal_ref"], 0) + j["seconds"]
    handled_secs = [per_order[o["portal_ref"]] for o in proved if o["portal_ref"] in per_order]
    proofs = [j for j in jobs if j["kind"] == "prove"]
    proofs_ok = [j for j in proofs if (j["note"] or "").startswith("Match")]
    waits = [o["proved"] - o["detected"] for o in proved if o["proved"] and o["detected"]]
    steps = [j["steps"] for j in jobs if j["steps"]]
    secs = [j["seconds"] for j in jobs if j["seconds"]]
    changes_made = db.one("SELECT COUNT(*) AS n FROM approvals a JOIN jobs j ON j.id=a.job_id "
                          "WHERE a.code_used IS NOT NULL AND j.mode=?", (m,))["n"]
    return {
        "mode": m,
        "handled": len(proved),
        "amendments": changes_made,
        "avg_seconds": round(sum(handled_secs) / len(handled_secs)) if handled_secs else None,
        "success_rate": round(100 * len(proofs_ok) / len(proofs)) if proofs else None,
        "proofs": len(proofs), "proofs_ok": len(proofs_ok),
        "entries": len([j for j in jobs if j["kind"] == "enter"]),
        "minutes_saved": len(proved) * config.MANUAL_MINUTES_PER_ORDER,
        "avg_wait": round(sum(waits) / len(waits)) if waits else None,
        "runs": len(jobs), "runs_failed": len([j for j in jobs if j["status"] == "failed"]),
        "sec_per_step": round(sum(secs) / sum(steps), 1) if steps and secs else None,
        "manual_minutes": config.MANUAL_MINUTES_PER_ORDER,
    }
