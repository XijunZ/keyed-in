# Status

Last updated: 13:45 GMT, Sat 28 Nov 2026

## In one paragraph
Four computer-use agents (Checker, Logger, Reviewer, Responder), each its own H Agents API session, work four
mock websites through a temporary public address; the board passes work between them and **stops for a person's
yes before anything is typed, changed or sent**. Everything in the "live" tables below has run on the real H
agent today. 178 live agent runs in all: 172 finished; 5 were stopped by us on purpose; 1 ended with an answer
our own check wrongly rejected (an empty mailbox reported without its empty list; now accepted). Of the 172,
three gave a wrong or oddly packed answer (one dropped digit, two read-backs with three values in one field);
all three were caught before any harm and are now guarded.

## Approval comes first (changed at 13:20 after the owner's feedback)
**What a person saw before:** pressing the big button made the agents type every website order straight into
the transport system. The first "yes" request only appeared four to five minutes later ("Shall I tell the
customer?"), so it looked as if nothing was ever asked.
**What a person sees now:** about one minute after pressing the big button, a full-width amber bar: "Waiting for
your yes: 4 things. Nothing more is typed, changed or sent until you answer." It has "Show me", "Yes, type in all
3" and "Answer on a phone-sized page". The top line reads "Checker found 3 new orders on the customer's website.
Shall I type them in? Logger is waiting for your yes." Logger's lane turns amber and says "waiting for you", the
browser tab's title shows "(4) Waiting for your yes", and the technical log shows "HUMAN APPROVAL ASKED" in
capitals. Each order also has its own yes and no, and its own phone-sized page with a "Next one waiting" link.
After a no the order stays on the board marked "You said no. Nothing was typed in" (with "Type it in after
all"), and the log shows "HUMAN APPROVAL REFUSED ... Nothing was typed in."
**The setting,** shown under the lanes: "Ask me before typing orders in: every time / only when something looks
unusual" (unusual means a pick-up less than six hours away or more than one full load). It starts on "every time".
Changes to booked orders and anything told to a customer always wait for a yes, whatever the setting.
**The four yes gates, all run live:** before an order is typed in (website, email or phone); before a booked order
is changed; before a customer is told anything. In the rehearsal below, 0 orders had been typed when the first
request appeared.

## Extras: what is live, what is a stand-in, what is only "next"
Use these words in the deck and the video.

| Extra | State | Say it like this |
|---|---|---|
| A yes before anything is typed, changed or sent | **Live.** Four gates, all run on the real agent; the first appears about a minute after the big button. A setting chooses "every time" or "only when something looks unusual". | "Nothing is typed, changed or sent until you say yes." |
| Orders by email | **Live.** Run on the real agent five times. | "Checker reads the shared orders mailbox on screen. You say yes before an emailed order is typed in." |
| Orders by phone, with ElevenLabs | **Live, including the real speech-to-text call.** One recorded call (made-up, spoken by a standard pre-made ElevenLabs computer voice, 24 seconds, with a greeting, a correction and a spelled-out reference) is turned into text by ElevenLabs speech-to-text and shown on a mock phone-system page with a play button; Checker reads it on screen. Run live three times: once with a stand-in text, twice with the real speech-to-text, the last one end to end. | "A recorded call is turned into text by ElevenLabs, and Checker reads it like a person would." Do not say it listens to live calls: it is one recorded demo call. Without a key the page uses a stand-in text and says so. |
| Telling the customer | **Live.** Confirmation on the customer's page (eleven times) and the approved email from the mock outbox (three times). Only after a yes. | "Responder tells the customer after your yes." The email goes from a mock outbox, not a real mail system. |
| Learns from your corrections | **Live, one kind of correction.** A detail of an emailed or phoned order corrected before saying yes becomes a rule for that customer; Checker applied it by itself on its next reads (three times), across email and phone. | "It remembers your corrections and gives them to the agent next time." It is not model training; do not say the model learns or is retrained. |
| Keep looking by itself | **Live.** Run once: found and did a new order with nobody pressing anything. | "It can keep looking every few minutes." |
| Live pictures of the agents' browsers in the technical panel | **Live.** | "You can see each agent's browser." |
| Reviewer's verdicts page ("Reviewer is right / wrong, here is why") | **Next. Not built.** Shown as a "next" card. Reviewer's verdicts themselves are live (in the order list and the technical log). | "Next." |
| Learning from a "no" with a reason, or an overruled verdict | **Next. Not built.** | "Next." |
| Support-desk tickets as a way in | **Next. Not built.** | "Next." |
| Passwords in H's vault | **Next. Not built.** | "Next." |
| Message to planners and drivers; accounts package; another transport system | **Planned.** Static labels in the Connections panel only. | "Planned." |

## Final rehearsal with approval first: the whole demo from a clean start, hands-free (13:24 to 13:39 GMT)
30 agent runs, 15 minutes 4 seconds in all. Script: `scripts/demo_run.py` (it answers the yes requests itself).
| Part | Real time | Result |
|---|---|---|
| Big button: Checker looks (two page readers and a mailbox reader) | 1 min 8 s | **First thing the person meets: three website orders waiting for a yes. Nothing typed.** |
| "Yes, type in all 3": Reviewer looks first, Logger types, Reviewer reads back (three at once) | 3 min 3 s | All three saved first time; every read-back matched. One order held for a missing detail. |
| Yes/no to telling the customers; the emailed order (corrected, then typed in and checked) | 2 min 54 s | Two customers told after a yes, one left alone after a no. The correction became a rule. |
| Confirmation email sent and read back | 2 min 27 s | Responder sent exactly the approved email. Reviewer's first read-back packed its answer oddly and did not match; it read once more, as designed, and that matched. |
| Next email arrives; Checker looks | 50 s | Checker wrote the corrected pick-up place by itself. |
| A customer phones in an order | 48 s | ElevenLabs speech-to-text, then Checker read the phone page: correct order, corrected pick-up place applied, waiting for a yes. |
| Customer changes an order: look, then Logger asks for a yes | 1 min 22 s | Both readers agreed on the change. The mailbox reader's answer was rejected by our check (an empty mailbox reported without its empty list): handled as "could not read the mailbox this time", nothing else affected. Fixed afterwards and re-run live. |
| After the yes: change made, read back, customer told again | 2 min 31 s | Saved with the one-time code, matched, re-confirmed on the customer's page. |
After the two fixes, run live again (13:40 to 13:44): a look with an empty mailbox (fine), and the phoned order
from the ElevenLabs transcript all the way through: typed in, read back, approved email sent, read back in three
proper fields at the first read.

An earlier hands-free rehearsal without the first yes (12:43 to 12:58, 28 runs, 14 min 23 s) also completed.

**Does anything take longer than two minutes of real time?** No single agent run does: the longest was 98 seconds
(typing an order in). The pieces:
- Fit in two minutes: the look that ends in the first yes request (about 1 min 10 s); a yes on the phone page and
  Responder confirming on the customer's page (45 to 59 s); Checker reading the phone call (46 to 63 s); the
  learned rule showing on the next email (50 s).
- Do not fit: typing in and checking after the yes (about 3 minutes, for one order or for three at once); the
  email sent and read back (about 2 minutes); a customer change from look to "customer told" (about 4 minutes).
- **For a two-minute slot, live:** press **Start again**, then the big button. In about 70 seconds the amber bar
  appears. Tap **Yes** on the phone-sized page and show Logger starting to type in its browser (the live picture
  on the right, or a "watch" link). That is the look, the approval and the agent at work in under two minutes.
  Show the rest (read-back, telling the customer, email, phone call, change) from the recording.
- **Alternative two-minute slot, staged:** run beforehand until the orders show "Waiting for your yes to tell
  the customer" (that wait has no time limit), then tap **Yes, tell them** and show Responder; the customer's
  page shows CONFIRMED in under a minute.

## One complete order to show: NV-70418 in the 12:43 rehearsal
These six sessions are from the 12:43 rehearsal, so they show the flow for one order from Checker to Responder
(the first yes was added afterwards and is not in them). "watch" opens H's own Agent View of that session (live
view and replay). "record" is the session's public record,
readable without an H sign-in. The mock-site passwords that appear in these sessions' instructions have been
replaced and no longer work.
| Agent | Run | Steps | Seconds | Replay | Public record |
|---|---|---|---|---|---|
| Checker | Checker reads the customer's page (one of two readers) | 4 | 61 | [watch](https://platform.hcompany.ai/agents/sessions/30d16a99-ab21-4325-b1d5-751027bfce1a) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/30d16a99-ab21-4325-b1d5-751027bfce1a) |
| Checker | Checker reads the customer's page (one of two readers) | 5 | 58 | [watch](https://platform.hcompany.ai/agents/sessions/56c896bf-8f3d-48b4-a564-93c83fef3146) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/56c896bf-8f3d-48b4-a564-93c83fef3146) |
| Reviewer | Reviewer looks first | 4 | 75 | [watch](https://platform.hcompany.ai/agents/sessions/7323d406-fccf-4ccc-92a3-13eb5e957467) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/7323d406-fccf-4ccc-92a3-13eb5e957467) |
| Logger | Logger types the order in | 13 | 90 | [watch](https://platform.hcompany.ai/agents/sessions/83f35791-94f0-4569-a9e2-fa02c89e9de9) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/83f35791-94f0-4569-a9e2-fa02c89e9de9) |
| Reviewer | Reviewer reads it back | 5 | 53 | [watch](https://platform.hcompany.ai/agents/sessions/0844c524-5feb-4b0e-a3b7-db20bbe6c0e6) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/0844c524-5feb-4b0e-a3b7-db20bbe6c0e6) |
| Responder | Responder confirms on the customer's page | 5 | 45 | [watch](https://platform.hcompany.ai/agents/sessions/31e44ece-98b4-468b-9ad2-d1e451f78e45) | [record](https://agp.eu.hcompany.ai/share/api/v1/trajectories/31e44ece-98b4-468b-9ad2-d1e451f78e45) |

## Run live between the two rehearsals (12:59 to 13:17 GMT)
- **Phone call, stand-in text:** Checker read the call record (6 steps, 50 s) and turned "H T four four nine one"
  and "two thirty in the afternoon" into a correct order, applying the learned pick-up place by itself. After a
  yes: Reviewer looked first, Logger typed it in, Reviewer's read-back matched (3 min 3 s). After a second yes:
  Responder sent the approved email to the address on file and Reviewer's read-back passed (1 min 54 s).
- **Phone call, real ElevenLabs speech-to-text, end to end (13:12 to 13:17):** the 24-second recorded call was
  transcribed in under a second and shown on the phone-system page as "Turned into text by ElevenLabs". Checker
  read it (6 steps, 56 s): it took "seven pallets, sorry, eight pallets" as 8, "half past two in the afternoon"
  as 14:30 and "HT4491" as HT-4491. After a yes: Reviewer looked first, Logger typed it in under the right
  account, Reviewer's read-back matched (2 min 45 s). After a second yes: Responder sent the approved email to
  the address on file and Reviewer's read-back matched (1 min 39 s). Six runs, 5 min 21 s, nothing wrong.
- **The recording.** The first version was made with the account's first listed voice, which turned out to be a
  "professional" library voice. It was replaced, before anything was published, by one made with a standard
  pre-made voice, and the script now only ever uses pre-made voices.
- **Live pictures** of the agents' browsers in the technical panel, the "yes, tell all" button, the public-record
  links and the plainer wording: all seen on the live board.

## Timings (our clock, agent `h/web-surfer-flash`, model holo4-35b-a3b)
A cloud browser takes 21 to 28 seconds to start; after that each step takes about 4 seconds.
| Agent | Run | Steps | Seconds |
|---|---|---|---|
| Checker | read the customer page (each of two readers) | 4 to 5 | 44 to 68 |
| Checker | read the mailbox | 4 to 9 | 42 to 73 |
| Checker | read a phone-call record | 5 to 6 | 50 to 63 |
| (ElevenLabs) | speech-to-text on the 24-second recorded call | - | under 1 |
| Reviewer | look first | 3 to 4 | 37 to 77 |
| Logger | type an order in | 6 to 13 | 63 to 98 |
| Reviewer | read back and compare | 4 to 5 | 42 to 66 |
| Logger | change with approval | 9 | 61 to 90 (includes waiting for the yes) |
| Responder | confirm on the customer's page | 5 to 6 | 45 to 59 |
| Responder | send the approved email | 5 to 6 | 54 to 58 |
| Reviewer | read the sent email back | 5 to 6 | 51 to 54 |

## What is on the board
- Across the top, whenever something waits for the person: the amber "Waiting for your yes" bar.
- Left, plain words: what is happening now, the four agents as lanes with their last line, the orders with a
  plain status and any yes/no, the "needs a person" list, what the board has learned, three numbers.
- Right, technical on purpose and labelled as such: "H Company agents at work": live pictures of the agents'
  browsers, one row per real session (agent, model, status, steps, seconds, watch, replay and public-record
  links), how many sessions are running out of three, and a feed of real events (each action, custom tool
  calls, typed answers, hand-offs, human approvals, lessons). Passwords are masked.

## Found in live runs and fixed
- **A misread.** A single read of the customer page returned "NV-7041" for "NV-70418". Stopped by hand before
  anything was typed. Now two readers must agree line by line, the row count must match the page, order numbers
  must fit the customer's pattern, and the agent gets the page's text as well as its picture. Since then every
  two-reader look has agreed correctly.
- **An empty list dropped.** With no unread emails, one mailbox read came back without its (empty) list of
  messages and our check rejected it. The look carried on without the mailbox. An empty answer is now accepted.
- **A badly packed answer.** In the rehearsal Reviewer put the To, Subject and Message of a sent email into one
  answer field. The email was right; the check failed safe and asked a person. Now the check unpacks that form,
  reads once more before bothering a person (that second read saved the 13:24 rehearsal), and the answer shape now
  says what goes in each field.
- **"Interrupted" label.** Our clean-up stopped sessions a second before they closed themselves, so H's own view
  labels five early runs "Interrupted" although their work was done. Later runs close normally.
- Sign-in wasted steps (wording fixed); slow to notice a finished run (polling 20s, now 3s); two saves at once
  in the mock TMS could clash (now one at a time); the mock mailbox was blocked at the public gate on its first
  live look (fixed in a minute).

## Acted on from the reviews (review/findings.md rounds 1 to 3, review/codex-findings.md)
Live view and replay links; plain-words narration; one big button; phone page wording; the supervisor code is tied
to the exact change approved; one request and one answer per run, late taps do not count; unused codes stop
working; an order is reserved from first look to last check; reset and mode switch refused while runs are going;
a failure in our own code affects only that order; restart recovery; plain errors on the planner's screen;
cards when a change was not made; private passwords for the mock sites; `requirements.txt`; a "yes, tell all"
button; the technical side labelled as not needed by the planner; "job number" instead of "saved as"; a
public-record link beside every replay; fresh-history public copy.

## Works locally only (practice mode: a script fills the forms; 142 checks in `tests/test_local.py`)
- "Handed to a person" after an order will not save (one retry, then the list). Approval time-out.
- A change beyond what was approved is refused by the TMS; an email that was not approved is refused by the outbox.
- Misread guards (dropped digit, missing row, proof misread).

## Not verified, and open points for the owner
- **Replay ("watch") links for someone not signed in to H.** Sessions are shared and their public records open
  without a sign-in (checked); H's documentation says sharing makes the Agent View link public, but that page was
  only viewed signed in. One check in a private browser window would settle it. The "record" links are the fallback.
- **Passwords in replays.** The agents are given the mock sites' passwords in their instructions, so a replay
  shows them. The passwords were replaced at 12:59 and again at 13:45: every run before 13:45 shows dead ones.
  Runs after 13:45 show working ones while the tunnel is up (invented data only). Replace them again, or stop
  the tunnel, before sharing any later replay link.
- **ElevenLabs.** The recorded call in `static/calls/` (a made-up call in a standard pre-made voice) was made on
  the owner's ElevenLabs account; check that plan's terms allow publishing generated audio before the file goes
  public. Two short text-to-speech calls and four speech-to-text calls were made on that account today.
- **Publishing.** The working history is never pushed. The public repository has one clean commit; the copy tool
  adds one more on top at the freeze; `docs/PUBLISH-LIST.md` lists what would go and what changed. Nothing is
  pushed until the owner says yes.
- The tunnel and the app run on this Mac: if it sleeps or the tunnel drops, live runs stop.
- Not tried: more than three orders at once; H credits running out.

## Public address (temporary, today only)
- `(a temporary address, not published)` (a Cloudflare quick tunnel to `localhost:5057`, opened
  11:14 GMT after the user's direct yes; it ends when `cloudflared` is stopped and the address then dies).
- Checked from outside: the four mock sites (`/tms`, `/portal`, `/mail`, `/calls`), the yes/no pages
  (`/approve/<link>`, `/reply/<link>`), `/static/` and `/healthz` answer; the board (`/`), its buttons
  (`/act/...`), the demo controls (`/demo/...`) and the browser pictures (`/shot/...`) return "not found". The
  app listens on 127.0.0.1 only.

## How to run and how to demo
- Run guide: `README.md`. The app is running now at http://localhost:5057 in live mode.
- "Start again" (in "Pretend to be the customer") puts everything back to the start in under a second.
- Demo order that works (the whole of it run live from a clean start at 13:24): **Start again** → **Look for
  new orders and do them** → the amber bar appears: **Yes, type in all 3** (or yes and no one by one, or on the
  phone-sized page) → answer "Shall I tell the customer?" the same way → for the emailed order open **Something is
  not right? Correct it before saying yes**, change the pick-up place, say yes → **A customer phones in an order**:
  play the call on the phone page, see the ElevenLabs text, Checker reads it and the order arrives already
  corrected, marked "Learned from you" → **Customer changes a finished job**, the big button again, say yes.
- For a short video: record once and speed it up. The right-hand panel (live browser pictures, the event feed)
  and the "watch" links are the best footage of the agents working.

## Blockers
- None.
