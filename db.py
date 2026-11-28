"""One small SQLite file holds the mock sites' state and the desk's own records."""
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

import config

SCHEMA = """
-- Mock TMS
CREATE TABLE IF NOT EXISTS tms_orders (
  ref TEXT PRIMARY KEY, account TEXT, customer_ref TEXT UNIQUE, collection_site TEXT, delivery_site TEXT,
  collection_date TEXT, collection_time TEXT, pallets TEXT, goods TEXT, status TEXT,
  created REAL, updated REAL, created_by TEXT);
CREATE TABLE IF NOT EXISTS tms_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, at REAL, user TEXT, action TEXT, detail TEXT);
-- Mock customer portal
CREATE TABLE IF NOT EXISTS portal_orders (
  ref TEXT PRIMARY KEY, collection_site TEXT, delivery_site TEXT, collection_date TEXT, collection_time TEXT,
  pallets TEXT, goods TEXT, status TEXT, change_note TEXT, carrier_ref TEXT, created REAL, updated REAL);
-- Mock shared orders mailbox (webmail). `truth` is for the practice runner only; the live agent never sees it.
CREATE TABLE IF NOT EXISTS mail_messages (
  id TEXT PRIMARY KEY, sender_name TEXT, sender_addr TEXT, subject TEXT, body TEXT, received REAL, unread INTEGER,
  truth TEXT);
-- Mock phone system: the call log with a written record of each call. `truth` is for the practice runner only.
CREATE TABLE IF NOT EXISTS calls (
  id TEXT PRIMARY KEY, caller_name TEXT, caller_number TEXT, received REAL, seconds INTEGER, transcript TEXT,
  source TEXT, audio TEXT, heard INTEGER, truth TEXT);
-- Desk: what the engine knows about each order (from the customer's website, an email or a phone call)
CREATE TABLE IF NOT EXISTS orders (
  portal_ref TEXT PRIMARY KEY, fingerprint TEXT, data_json TEXT, pending_json TEXT, state TEXT,
  tms_ref TEXT, proof TEXT, proof_detail TEXT, detected REAL, proved REAL, updated REAL,
  confirm TEXT DEFAULT '', confirmed REAL, source TEXT DEFAULT 'portal', account TEXT DEFAULT '',
  meta_json TEXT DEFAULT '{}');
-- Desk: every agent run
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, portal_ref TEXT, mode TEXT, status TEXT, note TEXT,
  session_id TEXT, view_url TEXT, replay_url TEXT, outcome TEXT, error TEXT, answer_json TEXT,
  steps INTEGER, seconds REAL, created REAL, started REAL, finished REAL, role TEXT DEFAULT '', agent TEXT DEFAULT '',
  model TEXT DEFAULT '', tokens_in INTEGER, tokens_out INTEGER, shot_url TEXT DEFAULT '',
  share_url TEXT DEFAULT '');
-- Desk: approvals a person must give before the agent may amend
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, job_id INTEGER, portal_ref TEXT, tms_ref TEXT,
  summary TEXT, changes_json TEXT, status TEXT, code TEXT, code_used REAL, created REAL, decided REAL);
-- Board: data model carried over from the builder's earlier to-do board project (cards, events, connectors, corrections, meta)
CREATE TABLE IF NOT EXISTS cards (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, notes TEXT, area TEXT, importance INTEGER DEFAULT 1,
  due REAL, status TEXT DEFAULT 'todo', created REAL, started REAL, done REAL, updated REAL,
  connector TEXT, source_mid TEXT, source_sent TEXT, source_link TEXT, source_meta TEXT, proposal_json TEXT,
  suggested INTEGER DEFAULT 0, manual_pos REAL, deleted INTEGER DEFAULT 0, withdrawn INTEGER DEFAULT 0,
  UNIQUE (connector, source_mid, source_sent));
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, card_id INTEGER, at REAL, kind TEXT, from_status TEXT, to_status TEXT,
  actor TEXT);
CREATE TABLE IF NOT EXISTS connectors (
  id TEXT PRIMARY KEY, name TEXT, settings_json TEXT, last_ok REAL);
CREATE TABLE IF NOT EXISTS corrections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, connector TEXT, source_mid TEXT, source_sent TEXT, proposed_json TEXT,
  verdict TEXT, detail TEXT, at REAL);
CREATE TABLE IF NOT EXISTS narration (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, at REAL, text TEXT,
  role TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
-- Desk: the technical feed shown on the right ("H Company agents at work"): one row per real session event
CREATE TABLE IF NOT EXISTS agent_log (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, at REAL, kind TEXT,
  text TEXT);
-- Desk: what Responder wants to tell a customer. Nothing is sent before a person says yes.
CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, portal_ref TEXT, kind TEXT, to_name TEXT, to_addr TEXT,
  subject TEXT, body TEXT, tms_ref TEXT, status TEXT, created REAL, decided REAL, sent REAL, review TEXT);
-- Desk: what the board has learned from a person's corrections. Remembered rules, not model training.
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, customer TEXT, agent TEXT, field TEXT, old TEXT, new TEXT,
  text TEXT, source TEXT, used INTEGER DEFAULT 0, active INTEGER DEFAULT 1);
-- Desk: countdowns in "work on your own" mode. A step goes ahead when its countdown ends, unless a person stops it.
CREATE TABLE IF NOT EXISTS timers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, key TEXT UNIQUE, label TEXT, due REAL, state TEXT, created REAL);
-- Mock orders mailbox: messages sent from it
CREATE TABLE IF NOT EXISTS mail_sent (id TEXT PRIMARY KEY, to_addr TEXT, subject TEXT, body TEXT, sent REAL,
  sent_by TEXT);
"""

TABLES = ["tms_orders", "tms_audit", "portal_orders", "mail_messages", "calls", "orders", "jobs", "approvals", "cards", "events",
          "connectors", "corrections", "meta", "narration", "agent_log", "replies", "mail_sent", "lessons", "timers"]


@contextmanager
def conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def q(sql, args=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def run(sql, args=()):
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def change(sql, args=()):
    """Run an update and return how many rows it changed (for 'only if still pending' style updates)."""
    with conn() as c:
        return c.execute(sql, args).rowcount


def get_meta(key, default=None):
    r = one("SELECT value FROM meta WHERE key=?", (key,))
    return r["value"] if r else default


def set_meta(key, value):
    run("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)))


def _day(offset):
    return (datetime.now() + timedelta(days=offset)).strftime("%d/%m/%Y")


def seed_portal_orders():
    """Invented orders. One has a missing pallet count, to show a task that needs a person."""
    return [
        ("NV-70418", "Norvane Bakery, Daventry", "Brindlecote Depot, Rugby", _day(0), "14:30", "12",
         "Chilled dough, 12 pallets"),
        ("NV-70419", "Norvane DC, Corby", "Ashcombe Retail Park, Leicester", _day(1), "07:00", "26",
         "Ambient grocery, full load"),
        ("NV-70420", "Norvane Bakery, Daventry", "Tolverne Cash and Carry, Coventry", _day(1), "10:15", "8",
         "Bread crates on pallets"),
        ("NV-70421", "Norvane DC, Corby", "Marlstone Wholesale, Northampton", _day(2), "09:00", "",
         "Mixed ambient, pallet count to be confirmed"),
    ]


def init(reset=False):
    with conn() as c:
        if reset:
            for t in TABLES:
                c.execute(f"DROP TABLE IF EXISTS {t}")
        c.executescript(SCHEMA)
        # Columns added after the first version: add them to a database made by an earlier version.
        added = {"orders": (("confirm", "TEXT DEFAULT ''"), ("confirmed", "REAL"), ("source", "TEXT DEFAULT 'portal'"),
                            ("account", "TEXT DEFAULT ''"), ("meta_json", "TEXT DEFAULT '{}'")),
                 "jobs": (("role", "TEXT DEFAULT ''"), ("agent", "TEXT DEFAULT ''"), ("model", "TEXT DEFAULT ''"),
                          ("tokens_in", "INTEGER"), ("tokens_out", "INTEGER"), ("shot_url", "TEXT DEFAULT ''"),
                          ("share_url", "TEXT DEFAULT ''")),
                 "narration": (("role", "TEXT DEFAULT ''"),)}
        for table, columns in added.items():
            have = {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
            for column, kind in columns:
                if column not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        if c.execute("SELECT COUNT(*) FROM mail_messages").fetchone()[0] == 0:
            import mock_mail
            for i, (mid, name, addr, subject, body, truth) in enumerate(mock_mail.seed_messages()):
                mock_mail.insert(c, mid, name, addr, subject, body, truth, time.time() - 1500 + i * 400)
        if c.execute("SELECT COUNT(*) FROM portal_orders").fetchone()[0] == 0:
            now = time.time()
            for i, o in enumerate(seed_portal_orders()):
                c.execute("INSERT INTO portal_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (*o, "NEW", "", "", now - 3600 + i * 300, now - 3600 + i * 300))
            # Two older jobs already in the TMS, so its list is not empty.
            for ref, cref, a, b, d, t, p, g in [
                ("CW-10411", "NV-70402", "Norvane DC, Corby", "Brindlecote Depot, Rugby", _day(-1), "08:00", "20",
                 "Ambient grocery"),
                ("CW-10412", "NV-70407", "Norvane Bakery, Daventry", "Ashcombe Retail Park, Leicester",
                 _day(-1), "13:00", "10", "Chilled dough")]:
                c.execute("INSERT INTO tms_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (ref, config.ACCOUNT_CODE, cref, a, b, d, t, p, g, "Delivered", now - 90000, now - 90000,
                           "planner"))
            c.execute("INSERT OR IGNORE INTO connectors VALUES (?,?,?,?)",
                      ("dispatch-agent", "Dispatch agent (H web surfer)",
                       json.dumps({"auto_add": ["approval", "proof_failed", "run_failed", "handed_over", "missing_info", "change_refused", "unsure_read"]}), None))
