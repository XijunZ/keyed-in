"""Task board. The data model and the 'suggested task from a connector' path follow the design of the builder's earlier to-do board project
(cards, events with an actor, connectors, corrections, never hard-delete), re-written here in Python.

The agent is a connector called 'dispatch-agent'. It proposes cards; each proposal has a source key
(connector, source_mid, source_sent) so the same finding never makes two cards."""
import json
import time

import db

CONNECTOR = "dispatch-agent"
# Findings that go straight on the list. Anything else arrives as a suggestion to accept or dismiss.
AUTO_ADD = {"approval", "proof_failed", "run_failed", "handed_over", "missing_info", "change_refused",
            "change_not_made", "unsure_read", "confirm_failed", "reply_approval", "reply_differs", "reading_lost"}
ACTOR_AGENT = f"connector:{CONNECTOR}"


def _event(card_id, kind, actor, from_status=None, to_status=None):
    db.run("INSERT INTO events(card_id,at,kind,from_status,to_status,actor) VALUES (?,?,?,?,?,?)",
           (card_id, time.time(), kind, from_status, to_status, actor))


def propose(kind, source_mid, key, title, notes="", area="Exceptions", importance=1, due=None, link="", why=""):
    """A proposal from the agent. Auto-added kinds go straight on the board; others arrive as suggestions
    the person accepts or dismisses. A proposal the person already dismissed is not made again."""
    source_sent = f"{kind}:{key}"
    if db.one("SELECT id FROM corrections WHERE connector=? AND source_mid=? AND source_sent=?",
              (CONNECTOR, source_mid, source_sent)):
        return None
    existing = db.one("SELECT id FROM cards WHERE connector=? AND source_mid=? AND source_sent=?",
                      (CONNECTOR, source_mid, source_sent))
    if existing:
        return existing["id"]
    settings = json.loads((db.one("SELECT settings_json FROM connectors WHERE id=?", (CONNECTOR,)) or
                           {"settings_json": "{}"})["settings_json"] or "{}")
    suggested = 0 if kind in set(settings.get("auto_add", [])) | AUTO_ADD else 1
    now = time.time()
    proposal = {"kind": kind, "title": title, "notes": notes, "area": area, "importance": importance, "due": due,
                "why": why}
    card_id = db.run(
        "INSERT INTO cards(title,notes,area,importance,due,status,created,updated,connector,source_mid,source_sent,"
        "source_link,source_meta,proposal_json,suggested) VALUES (?,?,?,?,?,'todo',?,?,?,?,?,?,?,?,?)",
        (title, notes, area, importance, due, now, now, CONNECTOR, source_mid, source_sent, link,
         json.dumps({"why": why, "kind": kind}), json.dumps(proposal), suggested))
    _event(card_id, "suggested" if suggested else "created", ACTOR_AGENT, None, "todo")
    db.run("UPDATE connectors SET last_ok=? WHERE id=?", (now, CONNECTOR))
    return card_id


def withdraw(source_mid, kind):
    """The connector takes back its own open cards of one kind when the finding no longer holds."""
    for c in db.q("SELECT id,status FROM cards WHERE connector=? AND source_mid=? AND source_sent LIKE ? "
                  "AND status!='done' AND deleted=0 AND withdrawn=0", (CONNECTOR, source_mid, f"{kind}:%")):
        db.run("UPDATE cards SET withdrawn=1, updated=? WHERE id=?", (time.time(), c["id"]))
        _event(c["id"], "withdrawn by connector", ACTOR_AGENT, c["status"], c["status"])


def complete(source_mid, kind, actor="user"):
    for c in db.q("SELECT id,status FROM cards WHERE connector=? AND source_mid=? AND source_sent LIKE ? "
                  "AND status!='done' AND deleted=0 AND withdrawn=0", (CONNECTOR, source_mid, f"{kind}:%")):
        set_status(c["id"], "done", actor)


def add_manual(title, due=None, importance=1, area="Planner"):
    now = time.time()
    card_id = db.run("INSERT INTO cards(title,notes,area,importance,due,status,created,updated,connector) "
                     "VALUES (?,?,?,?,?,'todo',?,?,'')", (title, "", area, importance, due, now, now))
    _event(card_id, "created", "user", None, "todo")
    return card_id


def accept(card_id):
    db.run("UPDATE cards SET suggested=0, updated=? WHERE id=?", (time.time(), card_id))
    _event(card_id, "accepted", "user")


def dismiss(card_id, verdict="not an action"):
    """Dismissing a suggestion is kept as a correction (a rule from that earlier project), so it is not suggested again."""
    c = db.one("SELECT * FROM cards WHERE id=?", (card_id,))
    if not c:
        return
    db.run("UPDATE cards SET deleted=1, updated=? WHERE id=?", (time.time(), card_id))
    if c["connector"]:
        db.run("INSERT INTO corrections(connector,source_mid,source_sent,proposed_json,verdict,detail,at) "
               "VALUES (?,?,?,?,?,?,?)", (c["connector"], c["source_mid"], c["source_sent"], c["proposal_json"],
                                          verdict, "", time.time()))
    _event(card_id, "deleted", "user", c["status"], c["status"])


def set_status(card_id, status, actor="user"):
    c = db.one("SELECT status FROM cards WHERE id=?", (card_id,))
    if not c or c["status"] == status:
        return
    now = time.time()
    stamp = {"doing": "started", "done": "done"}.get(status)
    db.run(f"UPDATE cards SET status=?, updated=?{', ' + stamp + '=?' if stamp else ''} WHERE id=?",
           (status, now, now, card_id) if stamp else (status, now, card_id))
    _event(card_id, "moved", actor, c["status"], status)


# --- Ranking: automatic until the person re-ranks ---

def auto_key(c, now=None):
    """Overdue first, then soonest collection time, then importance, then oldest."""
    now = now or time.time()
    due = c["due"]
    return (0 if (due and due < now) else 1, due if due else float("inf"), -(c["importance"] or 0), c["created"])


def rank_mode():
    return db.get_meta("rank_mode", "auto")


def open_cards():
    cards = db.q("SELECT * FROM cards WHERE deleted=0 AND withdrawn=0 AND suggested=0 AND status!='done'")
    now = time.time()
    for c in cards:
        c["late"] = bool(c["due"] and c["due"] < now)
        c["why"] = json.loads(c["source_meta"] or "{}").get("why", "")
    if rank_mode() == "auto":
        return sorted(cards, key=auto_key)
    # Person's own order. Cards that arrived since are placed on top, in automatic order, marked new.
    fresh = sorted([c for c in cards if c["manual_pos"] is None], key=auto_key)
    for c in fresh:
        c["fresh"] = True
    return fresh + sorted([c for c in cards if c["manual_pos"] is not None], key=lambda c: c["manual_pos"])


def suggestions():
    cards = db.q("SELECT * FROM cards WHERE deleted=0 AND withdrawn=0 AND suggested=1 ORDER BY created DESC")
    for c in cards:
        c["why"] = json.loads(c["source_meta"] or "{}").get("why", "")
    return cards


def done_cards(limit=5):
    return db.q("SELECT * FROM cards WHERE deleted=0 AND status='done' ORDER BY done DESC LIMIT ?", (limit,))


def move(card_id, direction):
    """Moving a card switches the board to the person's own order, starting from what is on screen."""
    ids = [c["id"] for c in open_cards()]
    if card_id not in ids:
        return
    i = ids.index(card_id)
    j = i - 1 if direction == "up" else i + 1
    if j < 0 or j >= len(ids):
        return
    ids[i], ids[j] = ids[j], ids[i]
    for pos, cid in enumerate(ids):
        db.run("UPDATE cards SET manual_pos=? WHERE id=?", (pos, cid))
    db.set_meta("rank_mode", "manual")
    _event(card_id, f"re-ranked {direction}", "user")


def reset_rank():
    db.run("UPDATE cards SET manual_pos=NULL")
    db.set_meta("rank_mode", "auto")


def history(limit=12):
    return db.q("SELECT e.*, c.title FROM events e JOIN cards c ON c.id=e.card_id ORDER BY e.id DESC LIMIT ?",
                (limit,))
