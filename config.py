"""All names and settings in one place. Everything here is fictional demo data."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

# --- Names (one-line changes) ---
PRODUCT_NAME = os.getenv("PRODUCT_NAME", "Keyed In")
PRODUCT_TAGLINE = os.getenv("PRODUCT_TAGLINE", "Typed in for you. Checked, too.")
HAULIER_NAME = "Brindlecote Haulage"          # the fictional haulier using the desk
TMS_NAME = "Cargowick TMS"                # the fictional legacy TMS (no API)
SHIPPER_NAME = "Norvane Provisions"        # the fictional customer
PORTAL_NAME = "Norvane Orders"
ACCOUNT_CODE = "NVP01"                    # the shipper's account code in the TMS

# --- Mock-site logins (fictional test accounts for the mock sites only) ---
# The values below are the defaults in the public code. For a run on a public address set your own in `.env`
# (TMS_PLANNER_PASSWORD, TMS_AUDITOR_PASSWORD, PORTAL_PASSWORD) so a stranger cannot sign in to the mock sites.
TMS_USERS = {
    "planner": {"password": os.getenv("TMS_PLANNER_PASSWORD", "depot-2468"), "role": "planner"},     # create, amend
    "auditor": {"password": os.getenv("TMS_AUDITOR_PASSWORD", "readonly-1357"), "role": "auditor"},  # read-only
}
PORTAL_USERS = {"brindlecote": {"password": os.getenv("PORTAL_PASSWORD", "carrier-8642")}}
MAIL_USERS = {   # the shared orders mailbox: one sign-in that can send, one that can only read (for the Reviewer)
    "orders": {"password": os.getenv("MAIL_PASSWORD", "inbox-9753"), "role": "send"},
    "reader": {"password": os.getenv("MAIL_READER_PASSWORD", "lookonly-8642"), "role": "read"},
}
CALLS_USERS = {"frontdesk": {"password": os.getenv("CALLS_PASSWORD", "ringring-7531")}}   # the phone system
# Customers who order by email or phone: a word from their name -> (account code in the TMS, name, email on file)
EMAIL_ACCOUNTS = {"harbwick": ("HBW01", "Harbwick Tiles", "despatch@harbwick-tiles.example")}
# ElevenLabs speech-to-text, used only when ELEVENLABS_API_KEY is set in .env (otherwise a labelled stand-in)
ELEVENLABS_STT_URL = os.getenv("ELEVENLABS_STT_URL", "https://api.elevenlabs.io/v1/speech-to-text")
ELEVENLABS_STT_MODEL = os.getenv("ELEVENLABS_STT_MODEL", "scribe_v2")   # checked in the ElevenLabs docs, 28 Nov 2026

# --- Where things live ---
DB_PATH = Path(os.getenv("DESK_DB", ROOT / "data" / "desk.sqlite"))
# The address the H agent's cloud browser uses to reach the mock sites. Must be public for live runs.
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
PORT = int(os.getenv("PORT", "5057"))
# Optional passcode for the desk when it is on a public address. Empty = no gate (local use).
DESK_PASSCODE = os.getenv("DESK_PASSCODE", "")
SECRET_KEY = os.getenv("FLASK_SECRET", "local-dev-only-not-a-secret")

# --- Agent settings ---
H_API_BASE = os.getenv("H_API_BASE", "https://agp.eu.hcompany.ai")   # H's API address (EU region)
AGENT_ACT = os.getenv("AGENT_ACT", "h/web-surfer-flash")      # runs that click and type
AGENT_READ = os.getenv("AGENT_READ", "h/web-surfer-flash")    # runs that only read
MAX_STEPS = int(os.getenv("MAX_STEPS", "25"))
MAX_TIME_S = int(os.getenv("MAX_TIME_S", "240"))
MAX_PARALLEL_RUNS = int(os.getenv("MAX_PARALLEL_RUNS", "3"))  # H allows three sessions at once on the free plan
APPROVAL_WAIT_S = int(os.getenv("APPROVAL_WAIT_S", "170"))    # how long the agent waits for a person
WATCH_EVERY_S = int(os.getenv("WATCH_EVERY_S", "180"))        # "keep watching": seconds between looks
AUTO_SECONDS = int(os.getenv("AUTO_SECONDS") or 8)            # "work on your own": seconds a person has to stop a step

# What the agent sees at each step: the picture of the page AND its text, so it copies characters, not pixels.
BROWSER_MODE = {"type": "visual", "markdown": True}
# What this customer's order numbers look like. A reading that does not fit is never acted on.
ORDER_REF_PATTERN = os.getenv("ORDER_REF_PATTERN", r"NV-\d{5}")

# Also read the shared orders mailbox at each look (one more agent run).
READ_MAIL = os.getenv("READ_MAIL", "1") == "1"
# After Responder sends an email, Reviewer reads it back from the sent folder (one more agent run).
REVIEW_REPLIES = os.getenv("REVIEW_REPLIES", "1") == "1"
# After an order is typed in and checked, mark it confirmed on the customer's page (one more agent run).
CONFIRM_BACK = os.getenv("CONFIRM_BACK", "1") == "1"

# --- Analytics assumption (shown on screen as an assumption) ---
MANUAL_MINUTES_PER_ORDER = 6

# What the public address may serve. Default: the two mock sites only. The desk stays on this computer.
PUBLIC_PATHS = tuple(os.getenv("PUBLIC_PATHS", "/tms,/portal,/mail,/calls,/healthz,/approve/,/reply/,/order/,/static/").split(","))

# --- Connections panel: where work comes in and where it goes out. Honest labels: only "working" ones work. ---
CONNECTIONS_IN = [
    ("Customer's order website", "working", "Checker signs in and reads new and changed orders, like a person would. (Mock website.)"),
    ("Orders sent by email", "working", "Checker opens the shared orders mailbox and reads each new email. You say yes before an emailed order is typed in. (Mock mailbox.)"),
    ("Orders taken by phone", "working", "The recorded call is turned into text (by ElevenLabs speech-to-text when a key is set; otherwise a labelled stand-in), and Checker reads it on the phone system's page. You say yes before it is typed in. (Mock phone system.)"),
    ("Another transport system", "planned", "Pick up jobs passed over from a pallet network or a partner haulier."),
]
CONNECTIONS_OUT = [
    ("Your transport system", "working", "Logger types each order in and Reviewer checks it saved. No special link needed: they use the screen. (Mock system.)"),
    ("Confirmation on your customer's website", "working", "After your yes, Responder marks the order as confirmed on your customer's page, with your job number."),
    ("Confirmation email to the customer", "working", "After your yes, Responder sends the email you approved, word for word, and Reviewer reads it back. (Mock mailbox.)"),
    ("Message to planners and drivers", "planned", "Post a short note in the team chat or driver app when an order is in or changed."),
    ("Your accounts package", "planned", "Pass the finished job on for invoicing."),
]
