# Keyed In

**Placed 6th of 80 projects at H Company's Computer Use Agents Hackathon, London, 28 November 2026.**

Repository: https://github.com/XijunZ/keyed-in

**Typed in for you. Checked, too.** A dispatch desk for small hauliers: an AI agent reads the customer's order
portal, types each order into the haulier's transport management system (TMS), proves the record was saved, and asks
a person before changing anything already booked.

Built at H Company's Computer Use Agents Hackathon (London, 28 November 2026) on the **H Agents API**: a service
where an AI agent operates a web browser the way a person does. That matters here because small hauliers' systems
have no API (no way for other software to talk to them): the only way in is the screen.

> Everything in this repository is a demo. The haulier (Brindlecote Haulage), the customers (Norvane Provisions,
> Harbwick Tiles), the TMS (Cargowick TMS), the portal (Norvane Orders), the orders mailbox and the phone system
> are fictional and all data is invented, including the recorded phone call (a synthetic voice).

## What it does
Four computer-use agents, each its own H Agents API session with its own instructions and sign-in. They never talk
to each other directly: the board takes each agent's typed answer, hands the work to the next, and stops for a
person's yes before anything is carried out (or, if you choose "Work on your own", gives you 8 seconds to stop
each step).

| Agent | Its job |
|---|---|
| **Checker** | Reads the customer's order page (two runs at once that must agree, line by line) and the shared orders mailbox. It only reads. |
| **Logger** | Types an order into the transport system. Makes a change to a booked order only after a person's yes, and the transport system itself refuses anything but the approved change. |
| **Reviewer** | Read-only sign-ins. Looks first so nothing is typed twice, reads back what Logger saved, reads back what Responder sent. Our code compares what it read with the order; nothing is "done" until it matches. |
| **Responder** | After a person's yes, tells the customer: marks the order confirmed on their page, or sends the approved email, word for word, from the mock outbox. |

Four kinds of work run through the same four agents: a new order on the customer's website, a changed order,
an order that arrives by email, and an order taken over the phone. For the phone, a short recorded call is turned
into text by **ElevenLabs speech-to-text**, shown on a mock phone-system page, and read there on screen by Checker
(the recording itself is an invented call made with ElevenLabs text-to-speech). The board shows this in plain words on the left (what is happening now, the
four agents as lanes, each order's status, what needs a person) and, on the right, a deliberately technical log
of the real H sessions: agent, model, steps, every action, custom tool calls, typed answers, hand-offs and human
approvals.

**It learns from your corrections.** Correct a detail of an emailed order before saying yes, and the board
remembers it as a plain rule for that customer, gives it to Checker on later runs, and checks it was applied.
The rules are listed on the board and can be forgotten with one press. This is remembering corrections; the AI
model is not retrained.

Only the agents are real (plus the one speech-to-text call). The customer's website, the transport system, the
mailbox and the phone system are simple mock pages.

Design notes: [docs/spec.md](docs/spec.md). Honest state of the build: [docs/STATUS.md](docs/STATUS.md).

## H Agents API features used
All on-screen work is done by real H agent sessions (pre-built agent `h/web-surfer-flash`): sessions with step and
time caps, up to three at once; start URL and browser-mode overrides (the agent gets the page text as well as the
picture); structured answers (`answer_schema`); a custom tool (`request_planner_approval`) that the agent must
call and wait on; the event stream, shown both as plain words and as the technical log; the Agent View link
("watch") and shared sessions ("replay") for every run. See `engine.py`.

## Run it locally (no agent, no cost)
```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
```bash
.venv/bin/python tests/test_local.py
```
```bash
.venv/bin/python app.py
```
Open http://localhost:5057. The desk starts in **Simulated** mode: a script fills the same web forms the agent
would, so you can see the whole flow. Simulated runs are labelled and counted separately.

## Run it live (real agent runs, uses H credits)
The agent's browser runs in H's cloud and cannot open `localhost`, so the two mock sites must be on a public address.
1. Copy `.env.example` to `.env` and set `HAI_API_KEY`.
2. Start the app: `.venv/bin/python app.py` (it listens on this computer only, port 5057).
3. Open a temporary tunnel to it, for example `cloudflared tunnel --url http://localhost:5057`, and put the
   address it prints into `.env` as `PUBLIC_BASE_URL`. Restart the app.
4. Open http://localhost:5057 on this computer. Open "Practice or live, and other details" and press **Switch to live**.
5. Press **Look for new orders and do them**. In about a minute an amber bar asks for your yes before anything is
   typed in. Watch the lanes and the right-hand log, and answer the yes/no requests as they appear. Or switch to
   **Work on your own** (the switch under the lanes): each step then shows an 8-second countdown
   with a Stop button and goes ahead if nobody stops it. Every run has a "watch" link while it is going and a "replay" after.

What the public address serves: only the four mock sites (`/tms`, `/portal`, `/mail`, `/calls`), the phone yes/no links
(`/approve/<link>`, `/reply/<link>`) and the style sheet. The desk and its buttons answer on this computer only.

For the phone call with real speech-to-text, also set `ELEVENLABS_API_KEY` in `.env` (without it the call's
written record is a labelled stand-in). `scripts/make_call_audio.py` re-makes the recorded call.
The whole demo hands-free, for rehearsal: `.venv/bin/python scripts/demo_run.py` runs it in "Work on your own"
(about 13 minutes, uses credits); `.venv/bin/python scripts/demo_run.py ask` is a short run in "Ask me every time"
(about 5 minutes).

One run from the command line, with timings: `.venv/bin/python scripts/live_check.py monitor`
(or `enter NV-70418`, `prove NV-70418`, `amend NV-70418`).
Stop any stray agent sessions: `.venv/bin/python scripts/live_check.py cancel`.

## Files
| File | What it is |
|---|---|
| `app.py` | The board, the phone-sized yes/no pages and the demo controls |
| `engine.py` | The four agents: their instructions, the hand-offs, the checks in code, the yes gates, the numbers |
| `board.py` | Task board: cards, history, suggestions from the agent, auto-rank and re-rank |
| `mock_tms.py`, `mock_portal.py`, `mock_mail.py`, `mock_calls.py` | The four fictional websites the agents operate: transport system, customer order page, shared orders mailbox, phone system |
| `db.py`, `config.py` | One small SQLite file for all state; names and settings |
| `tests/test_local.py` | 180 local checks, no agent needed |

## Safety by design
- **A person's yes before anything is carried out**: before any order is typed in, before a booked order is
  changed, before a customer is told anything. The first request appears about a minute after the big button, as an
  amber "Waiting for your yes" bar across the top of the board. Each gate is enforced by the program or the mock tool, not by
  asking the agent nicely: runs are not started before the yes; the transport system needs a one-time code tied
  to the approved change; the outbox sends only the approved message, word for word.
- **You choose who decides** (the switch on the board, with "Choose step by step"). "Ask me every time" is the default. "Work on your own" gives
  each step that changes a system or reaches a customer an 8-second countdown with a Stop button: if nobody
  stops it, it goes ahead and the log says `AUTO-APPROVED AFTER 8 s (NO OBJECTION)`; Stop turns it back into a
  request for a yes. Each kind of decision can be set on its own. The wait is held by the program: an agent is
  not started, or not given its one-time code, until the countdown ends. Looking and checking never need a yes.
- **One misread can never cause action.** The customer page is read twice, by two agent runs at once, and the board
  acts only on lines where both agree. (In live testing a single reading once dropped a digit from an order
  number; that is why.) A check that does not match is read once more before a person is bothered.
- **Reviewer never trusts another agent's "done".** Separate run, read-only sign-in, comparison done in code.
- **No duplicates.** Reviewer looks first, the transport system refuses a customer reference it already holds, and
  a failed save is retried once at most before the order is handed to a person.
- Every run has a step cap and a time cap. Nothing stays "working" for ever.
