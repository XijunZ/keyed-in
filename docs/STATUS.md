# Status

Last updated: 12:32 GMT, Sat 28 Nov 2026

## In one paragraph
Four computer-use agents (Checker, Logger, Reviewer, Responder), each its own H Agents API session, work three
mock websites through a temporary public address, and the board passes work between them and stops for a
person's yes. Everything below has run on the live H agent today. 87 live agent runs in all: 82 finished, and
all of those did the right thing except one misread early on (found, stopped, now guarded); 5 were stopped by
us on purpose; none failed on the agent's side.

## The four-agent version, run live from a clean start (12:18 to 12:32 GMT, 25 agent runs, none failed)
| Step | Agent | What happened |
|---|---|---|
| Look | Checker | Three sessions at once: two readers of the customer's page (they agreed) and one mailbox reader (one order found, one statement ignored). |
| Look first | Reviewer | Read-only: none of the three website orders was in the transport system yet. |
| Type in | Logger | All three saved first time, three sessions at once. |
| Read back | Reviewer | All three matched the customer's orders on every field. "Done and checked." |
| **Yes gate** | person | Three "Shall I tell the customer?" requests. Yes on the phone page, yes on the board, no on the board. |
| Tell | Responder | The two with a yes were marked confirmed on the customer's page. The one with a no was left alone. |
| **Yes gate** | person | "Yes, type it in" for the emailed order. |
| Emailed order | Reviewer, Logger, Reviewer | Looked first, typed in under the right customer account, read back: matched. |
| **Yes gate** | person | Yes to the confirmation email, with its exact words shown. |
| Email | Responder, Reviewer | Responder typed and sent the approved email from the mock outbox (which refuses anything else). Reviewer read the sent email back; it matched word for word. |
| Change | Checker, Logger | Customer changed a pick-up time. Checker's two readers agreed. Logger asked for a yes, got it, made exactly that change. |
| After the change | Reviewer, Responder | Read back: matched. Responder confirmed again on the customer's page (the one yes covered both). |

## Timings (our clock, agent `h/web-surfer-flash`, model holo4-35b-a3b)
A cloud browser takes 21 to 28 seconds to start; after that each step takes about 4 seconds.
| Agent | Run | Steps | Seconds |
|---|---|---|---|
| Checker | read the customer page (each of two readers) | 4 to 5 | 44 to 68 |
| Checker | read the mailbox | 5 to 8 | 42 to 57 |
| Reviewer | look first | 3 to 4 | 37 to 57 |
| Logger | type an order in | 6 to 13 | 63 to 98 |
| Reviewer | read back and compare | 5 | 42 to 53 |
| Logger | change with approval | 9 | 61 to 90 (includes waiting for the yes) |
| Responder | confirm on the customer's page | 5 to 6 | 48 to 59 |
| Responder | send the approved email | 5 | 54 |
| Reviewer | read the sent email back | 6 | 53 |
One website order, from found to "done and checked": about 2 minutes 50 seconds; telling the customer after the
yes: about 50 seconds more. Three orders at once: about 4 minutes to all three checked.

## What is on the board
- Left, plain words: what is happening now, the four agents as lanes with their last line, the orders with a
  plain status and any yes/no, the "needs a person" list, three numbers.
- Right, technical on purpose: "H Company agents at work": one row per real session (agent, model, status, steps,
  seconds, watch and replay links), how many sessions are running out of three, and a feed of real events
  (each action, custom tool calls, typed answers, hand-offs, human approvals). Passwords are masked.

## Found in live runs and fixed
- **A misread.** A single read of the customer page returned "NV-7041" for "NV-70418". Stopped by hand before
  anything was typed. Now two readers must agree line by line, the row count must match the page, order numbers
  must fit the customer's pattern, and the agent gets the page's text as well as its picture. Since then: nine
  two-reader looks, all agreed correctly.
- **"Interrupted" label.** Our clean-up stopped sessions a second before they closed themselves, so H's own view
  labels five early runs "Interrupted" although their work was done. Later runs close normally.
- Sign-in wasted steps (wording fixed); slow to notice a finished run (polling 20s, now 3s); two saves at once
  in the mock TMS could clash (now one at a time); the mock mailbox was blocked at the public gate on its first
  live look (fixed in a minute).

## Acted on from the two reviews (review/findings.md, review/codex-findings.md)
Live view and replay links; plain-words narration; one big button; phone page wording; the supervisor code is tied
to the exact change approved; one request and one answer per run, late taps do not count; unused codes stop
working; an order is reserved from first look to last check; reset and mode switch refused while runs are going;
a failure in our own code affects only that order; restart recovery; plain errors on the planner's screen;
cards when a change was not made; the "changes applied" number counts only saved changes; private passwords
for the mock sites on the public run; `requirements.txt`.

## Works locally only (practice mode: a script fills the forms; 107 checks in `tests/test_local.py`)
- "Handed to a person" after an order will not save (one retry, then the list). Approval time-out.
- A change beyond what was approved is refused by the TMS; an email that was not approved is refused by the outbox.
- Misread guards (dropped digit, missing row, proof misread). Emailed order with a detail missing.

## Not built
- A phone-call transcript mock (the third way in is email instead).
- Learning from corrections (the feedback loop): not started.
- Drag to re-rank (arrow buttons instead). H's vault for passwords.

## Not verified, and open points for the owner
- **Replay links for someone not signed in to H.** Sessions are shared and their records are public (checked),
  and H's documentation says sharing makes the Agent View link public, but the page was only viewed signed in.
- **Passwords are visible in replays.** The agents are given the mock sites' passwords in their instructions,
  so anyone with a replay link can read them and, while the tunnel is up, sign in to the mock sites (invented
  data only). The proper fix is H's vault: not built.
- **Publishing.** The working history carries a personal name and email as commit author and is never pushed.
  A clean copy with a fresh one-commit history is made by `scripts/make_public_copy.py`; the list of what
  would go public is `docs/PUBLISH-LIST.md`. Nothing is published until the owner has read it and said yes.
- The tunnel and the app run on this Mac: if it sleeps or the tunnel drops, live runs stop.
- Not tried: more than three orders at once; H credits running out.

## Public address (temporary, today only)
- `(a temporary address, not published)` (a Cloudflare quick tunnel to `localhost:5057`, opened
  11:14 GMT after the user's direct yes; it ends when `cloudflared` is stopped and the address then dies).
- Checked from outside: the three mock sites (`/tms`, `/portal`, `/mail`), the yes/no pages (`/approve/<link>`,
  `/reply/<link>`), `/static/` and `/healthz` answer; the board (`/`), its buttons (`/act/...`) and the demo
  controls (`/demo/...`) return "not found". The app listens on 127.0.0.1 only.

## How to run and how to demo
- Run guide: `README.md`. The app is running now at http://localhost:5057 in live mode.
- Demo order that works (run as a whole, live, 12:18 to 12:32): **Start again** (in "Pretend to be the customer")
  → **Look for new orders and do them** → answer the yes/no requests at the top of the list (one on the
  phone-sized page) → **Yes, type it in** for the emailed order, then yes to its email → **Customer changes a
  finished job** → the big button again → say yes to the change.
- For a short video: one order takes about three minutes of real time, so record once and speed it up. The
  right-hand panel and "watch" links (H's own live view of the agent's browser) are the best footage.

## Blockers
- None.
