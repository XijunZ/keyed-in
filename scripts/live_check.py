"""Run ONE live agent flow from the command line and print how long it took. Costs H credits.
Usage:  .venv/bin/python scripts/live_check.py monitor | enter NV-70418 | prove NV-70418 | amend NV-70418 | cancel
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import db  # noqa: E402
import engine  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)
what = sys.argv[1]
if what == "cancel":
    from hai_agents import Client
    client = Client(api_key=os.environ["HAI_API_KEY"])
    page = client.sessions.list_sessions()
    items = getattr(page, "items", None) or getattr(page, "sessions", None) or list(page)
    for s in items:
        status = str(getattr(getattr(s, "status", ""), "value", getattr(s, "status", "")))
        if status in ("running", "queued", "pending", "idle", "awaiting_tool_results", "paused"):
            client.sessions.cancel_session(s.id)
            print("cancelled", s.id, status)
    sys.exit(0)
if not engine.live_ready():
    sys.exit("Live runs need PUBLIC_BASE_URL and HAI_API_KEY in .env")
db.init()
db.set_meta("mode", "live")
t0 = time.time()
if what == "monitor":
    engine.monitor()
else:
    getattr(engine, what)(sys.argv[2])
first_new = db.one("SELECT COALESCE(MAX(id),0) AS n FROM jobs WHERE created < ?", (t0,))["n"]
job = db.q("SELECT * FROM jobs WHERE id > ? AND kind != 'hold' ORDER BY id DESC", (first_new,))
for j in reversed(job):
    per = round(j["seconds"] / j["steps"], 1) if j["steps"] and j["seconds"] else None
    print(json.dumps({k: j[k] for k in ("id", "kind", "portal_ref", "status", "outcome", "steps", "seconds", "note",
                                         "error", "replay_url")}, indent=1), "sec/step:", per)
print("total seconds", round(time.time() - t0, 1), "base", config.PUBLIC_BASE_URL)
