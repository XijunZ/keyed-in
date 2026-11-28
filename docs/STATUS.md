# Status

Last updated: 15:17 GMT, Sat 28 Nov 2026

## In one paragraph
Four computer-use agents (Checker, Logger, Reviewer, Responder), each its own H Agents API session, work four
mock websites through a temporary public address; the board passes work between them. **You choose who
decides** (the Settings page): by default the board stops for a person's yes before anything is typed, changed
or sent ("Ask me every time"); in "Work on your own" each of those steps shows an 8-second countdown with a
Stop button and goes ahead if nobody stops it. Both modes ran live today on the real H agent. Live agent runs today: 240 in all; 230 finished; 9 were stopped by us on purpose; 1 ended with an answer our own check wrongly rejected. Of the finished ones, three gave a wrong or oddly packed answer early in the day (caught and guarded), and since 14:01 the mailbox reading's answer has arrived damaged five times out of five (see "Found in live runs and fixed"): the board now recovers it or asks a person, and never takes it as "no new emails".

## Board rework after the owner's look (14:35 to 14:40, live in the 14:36 run below)
- **Gone from the page:** the "Next (not built yet)" cards and the long footer (one short line now). No vault card.
- **One mode control:** a single two-part switch, "Ask me every time | Work on your own", with the sentence for
  the chosen mode beside it. "Choose step by step" opens a panel in place under it (same two-part switch on each
  line, grouped "Changes a system / Reaches a customer / Reaches our own team", and a Done button). The separate
  Settings page still answers at `/settings` but nothing links to it.
- **Equal split, whole width.** Left: plain-words board. Right: "H Company agents at work", with the agents'
  live screens as the biggest thing: two across (one fills the width when only one is working), each with a
  caption bar over the picture (agent, a pulsing dot while working, the current action in plain words from the
  real session events, the step count). **Click a screen to zoom it**; "Back to all" or Esc returns; it keeps
  updating while zoomed. The session rows and the event feed are below.
- **Decisions over the screens:** amber cards at the top of the screen area. In "Work on your own": the step, a
  time bar that drains over the 8 seconds, the seconds left and one **Stop**; the screens dim while a countdown
  runs. In "Ask me every time": the question with **Yes** and **No**. The same draining bar is in the top amber
  bar and on the phone-sized page; answering in any place clears all of them.
- **Brief result notes** over the screens for five seconds after a decision: grey "Went ahead after 8 seconds,
  nobody stopped it", red "Stopped. Nothing was done", green "Yes: going ahead" (added 14:56).
- **Cut (not built):** a ring-shaped timer; the vault.
- Screenshots: `docs/screens/board-1920.jpg`, `board-1920-zoomed.jpg`, `board-1440.jpg`,
  `board-1440-countdown.jpg` (all from the live 14:36 run).

## Live run on the reworked board and the newest mock-site look, "Work on your own" (14:36 to 14:55 GMT)
Hands-free from a clean start (`scripts/demo_run.py`), with no help from me. **40 agent runs, all completed,
18 min 12 s. Every flow ran:** three website orders, the emailed order (stopped, corrected, yes), a second email
with the learned pick-up place applied by itself, the phone call (ElevenLabs), and a change to a booked order.
- First countdown cards at 0:52, nothing typed. Eight-second holds measured: 8.1 to 8.4 s for each step that had
  a free session; longer (9.6 to 31.6 s) only where the step then queued for one of the three sessions. None early.
- Log: 13 × `WORKING ON ITS OWN`, 12 × `AUTO-APPROVED AFTER 8 s (NO OBJECTION)`, 1 × `STOPPED BY A PERSON`,
  1 × `HUMAN APPROVAL GIVEN`.
- **The mailbox and phone readings arrived damaged three times again** (the form empty); **all three were
  recovered by the board** from the agent's own written answer, nothing went to a person and nothing was lost.
- Timings: website orders told by 6:06; emailed order emailed by 7:19; second email and phone call done by
  14:10; the change done and the customer told again by 18:12. Longer than the 14:05 run (15:30) mainly
  because the two new orders and the change ran one after the other this time.
- No mock site was reverted: the restyled sites ran every flow with the usual step counts (typing in 13 to 15
  steps, read-backs 5).

## The mailbox reading and the recording (read this before recording)
The answer of the mailbox reading has arrived damaged on every run since 14:01. Three things now stand between
that and the demo: (1) the board reads the agent's own written answer when the form is empty; (2) since 14:58,
Checker is told to write every email out line by line, and if an email it opened still does not come back the
board starts **a second reading of exactly those emails by itself**; (3) only if that fails too does a card go
to a person. At 14:57 one reading came back with no written answer at all (before the second reading existed)
and the emailed order was missing from that run. **So the recording must not depend on the emailed order:** the
website orders, the phone call and the change never touch the mailbox, and the hands-free script now carries on
without the emailed order if it does not arrive. If HT-4471 is on the board a minute after the big button, use
it for the Stop-and-correct moment; if not, press Stop on a website order instead and say yes.

**Final live run on exactly the code that is running now, "Work on your own" (14:59 to 15:17 GMT):** hands-free
from a clean start, 36 agent runs, all completed, 18 min 25 s, every flow including both emailed orders, the
phone call and the change. Cards at 0:47 with nothing typed; website orders told by 5:07; emailed order
emailed by 7:27; second email and the phone call done by 14:40; change done by 18:25. Holds 8.1 to 8.4 s
(23 and 30 s for two that queued for a session). The first mailbox reading and the phone reading arrived with
an empty form and were recovered from the written answer; with the new "write it out" instruction Checker
reported both emails, so no card appeared and no second reading was needed. **The second reading itself has
therefore not run live** (local checks only).

## Recording the video: which mode, the first screen, and two minutes
**Record in "Work on your own".** The board is left at a clean start in that mode.
**First screen:** http://localhost:5057 on this Mac, full width. Left half: "What is happening now" with the
big button; the four agent lanes; the two-part switch with "Work on your own" filled; then the orders. Right
half: "H Company agents at work" with the agents' screens. To show the choice itself, click **Choose step by
step** under the switch (five seconds), then **Done**.

**Two minutes, live, in "Work on your own"** (timings from the 14:05 rehearsal):
| Clock | What to do | What appears |
|---|---|---|
| 0:00 | Press **Look for new orders and do them** | Three Checker sessions start; live browser pictures on the right. |
| 0:45 | Watch | The amber bar: "Working on its own" with three countdown cards, "Logger will type in order NV-70418 in 8… 7…", each with **Stop**. Nothing has been typed. |
| 0:53 | Watch, then press **Stop** on the card for the emailed order HT-4471 (it appears as the first three run out; you have 8 seconds) | The three website orders: log `AUTO-APPROVED AFTER 8 s (NO OBJECTION)` three times, Reviewer starts looking first. HT-4471: its card leaves the countdown bar, a second amber bar says "Waiting for your yes: 1 thing", log `STOPPED BY A PERSON`. |
| 1:00 | Watch | Lanes turn blue; the browser pictures on the right move: Reviewer looks first, then Logger starts typing at about 1:36. |
| 1:00 to 1:30 | On HT-4471 open **Something is not right? Correct it before saying yes**, change the pick-up place to "Harbwick Tiles Yard 2, Kettering", press yes | Log: `HUMAN APPROVAL GIVEN ... with 1 correction`; the lesson appears under "What I have learned". |
| 1:36 to 2:00 | Watch Logger type in its cloud browser (right-hand pictures or a "Watch it work" link) | Typing in is under way. |
After the two minutes, with nobody touching anything (rehearsal times): the orders are typed in by 4:38, read
back by 5:51, and each customer is told after another 8-second countdown (4:13 to 6:06; the email by 7:45).
The whole demo, with the phoned order and a customer's change, took 15 min 30 s.
For the 60 to 90 second video, record the whole run once and speed it up; the countdown cards and the right-hand
log are the footage to keep at normal speed.

**Know before you record:** the emailed order arrives through a recovery step (see "Blockers" at the end), and a
card about email M-1002 may appear under "Needs a person"; neither stops anything.

**If something must wait for the slot (staged):** let it run until the "Responder will tell ..." countdowns
show, press **Stop all**: those requests then wait with no time limit. In the slot press **Yes, tell all 3
customers**; the customer's page shows CONFIRMED in under a minute.

**To show "Ask me every time" instead:** press that switch under the lanes, then **Start again** and the big
button; the amber "Waiting for your yes: 4 things" bar appears at about one minute (see the next section).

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
**The setting** is now a whole page: see "Who decides" below. It starts on "Ask me every time".
**The four yes gates, all run live:** before an order is typed in (website, email or phone); before a booked order
is changed; before a customer is told anything. In the rehearsal below, 0 orders had been typed when the first
request appeared.

## Who decides: the settings page and the 8-second window (built 13:50 to 14:10, after the owner's request)
- **Settings page** (`/settings`, linked from the board's header and from the line under the lanes; this computer
  only, not reachable through the public address). At the top a two-way switch: **Ask me every time** (the
  default, the behaviour described above) or **Work on your own**. Below it one line per kind of decision, each
  "Ask me" or "Go ahead after 8 seconds", grouped by what it touches:
  *Changes a system* (type in a new order from the website; type in an emailed order; type in a phoned order;
  change a booked order), *Reaches a customer* (mark an order confirmed on the customer's page; send an email),
  *Reaches our own team* (nothing built yet: shown as planned, will ask first). A last panel says what **never
  needs a yes**: looking and checking (Checker reading, Reviewer reading back). The top switch sets every line;
  each line can then be changed on its own, and the board then says "A mix". The same two-way switch also sits
  on the board under the lanes, so the mode can be changed without leaving the board. "Start again" keeps the
  chosen settings.
- **The 8-second window.** In "Work on your own", each step that is set to go ahead shows a countdown card in the
  amber bar across the top of the board: "Logger will type in order NV-70418 in 8… 7…" with a big **Stop** (and
  "Stop all" when several run at once). The order's own row shows "Going ahead by itself in a few seconds,
  unless you stop it" with its own Stop; the phone-sized page shows a large countdown and one Stop button.
  If nobody stops it, the step goes ahead and the log prints `AUTO-APPROVED AFTER 8 s (NO OBJECTION)`.
  If someone presses Stop, it becomes an ordinary request in the amber "Waiting for your yes" bar and the log
  prints `STOPPED BY A PERSON`. The log never says "HUMAN APPROVAL GIVEN" for a step a countdown let through.
- **How the wait is kept.** By the program, not by asking the agent to wait: Logger's and Responder's sessions
  are not started until the countdown has ended; for a change to a booked order, the approval tool does not
  hand the one-time code to the session until then. A stopped countdown is never started again by a later look;
  switching a line back to "Ask me" stops countdowns of that kind that are running; after a restart no old
  countdown goes ahead. The number of seconds is one config value, `AUTO_SECONDS` (default 8).
- **Why these lines:** the owner's rule is that whatever changes a system, reaches a customer, or reaches the
  team carries consequences and so asks by default. "Work on your own" is the planner choosing to let them go.

## Extras: what is live, what is a stand-in, what is only "next"
Use these words in the deck and the video.

| Extra | State | Say it like this |
|---|---|---|
| A yes before anything is typed, changed or sent | **Live.** Four gates, all run on the real agent; the first appears about a minute after the big button. This is the default ("Ask me every time"). | "Nothing is typed, changed or sent until you say yes." |
| "Work on your own" with an 8-second Stop window | **Live.** Run on the real agent from a clean start (see the rehearsal below): countdowns for typing in, for telling the customer, and for a change. One countdown was stopped and then answered by a person. | "It can work on its own. Every step that changes something waits 8 seconds, and one press stops it." Do not say a person approved those steps: the log says AUTO-APPROVED, NO OBJECTION. |
| Settings page: choose per kind of decision | **Live** (it is a page of this program, no agent involved). | "You choose what it may do on its own, line by line." |
| Orders by email | **Live.** Run on the real agent five times. | "Checker reads the shared orders mailbox on screen. You say yes before an emailed order is typed in." |
| Orders by phone, with ElevenLabs | **Live, including the real speech-to-text call.** One recorded call (made-up, spoken by a standard pre-made ElevenLabs computer voice, 24 seconds, with a greeting, a correction and a spelled-out reference) is turned into text by ElevenLabs speech-to-text and shown on a mock phone-system page with a play button; Checker reads it on screen. Run live three times: once with a stand-in text, twice with the real speech-to-text, the last one end to end. | "A recorded call is turned into text by ElevenLabs, and Checker reads it like a person would." Do not say it listens to live calls: it is one recorded demo call. Without a key the page uses a stand-in text and says so. |
| Telling the customer | **Live.** Confirmation on the customer's page (eleven times) and the approved email from the mock outbox (three times). Only after a yes. | "Responder tells the customer after your yes." The email goes from a mock outbox, not a real mail system. |
| Learns from your corrections | **Live, one kind of correction.** A detail of an emailed or phoned order corrected before saying yes becomes a rule for that customer; Checker applied it by itself on its next reads (three times), across email and phone. | "It remembers your corrections and gives them to the agent next time." It is not model training; do not say the model learns or is retrained. |
| Keep looking by itself | **Live.** Run once: found and did a new order with nobody pressing anything. | "It can keep looking every few minutes." |
| Live pictures of the agents' browsers in the technical panel | **Live.** | "You can see each agent's browser." |
| Reviewer's verdicts page ("Reviewer is right / wrong, here is why") | **Next. Not built.** Shown as a "next" card. Reviewer's verdicts themselves are live (in the order list and the technical log). | "Next." |
| Learning from a "no" with a reason, or an overruled verdict | **Next. Not built.** | "Next." |
| Support-desk tickets as a way in | **Next. Not built.** | "Next." |
| Passwords in H's vault | **Next. Not built, not tried live.** A one-run check is written (`scripts/vault_check.py` in the working folder) but was never run: the time went on the mailbox reading. The agents are still given the mock sites' passwords in their instructions. | "Next." |
| Message to planners and drivers; accounts package; another transport system | **Planned.** Static labels in the Connections panel only. | "Planned." |

## Live rehearsal in "Work on your own": the whole demo from a clean start (14:05 to 14:21 GMT)
Script: `scripts/demo_run.py` (it presses the same buttons a person would; it pressed Stop once, to show a
person stepping in). This run was also the first live run on the mock sites' new look (restyled by another
session at 14:03 and loaded at the 14:05 restart). 35 agent runs, all completed, 15 minutes 30 seconds in all. One part went wrong and was caught (the second email, below).
| Clock | What happened | Result |
|---|---|---|
| 0:00 | Big button: Checker looks (two page readers and a mailbox reader) | Three sessions at once. |
| 0:45 | **First thing the person meets: three countdown cards**, "Logger will type in order NV-70418 in 8…", each with Stop | **0 orders typed while the countdowns ran.** |
| 0:53 | Nobody stopped them: `AUTO-APPROVED AFTER 8 s (NO OBJECTION)` three times | Reviewer's three "look first" sessions started 8.0 s after the cards appeared, not before. |
| 0:53 | The emailed order's countdown appears; **Stop pressed**: `STOPPED BY A PERSON` | It became an ordinary request. Then yes with the pick-up place corrected: `HUMAN APPROVAL GIVEN ... with 1 correction`; the correction became a rule. |
| 1:36 to 4:38 | Logger types the four orders in (14 to 15 steps, 86 to 94 s each) | All saved first time. |
| 3:10 to 5:51 | Reviewer reads each back with the read-only sign-in | All four matched on every field. |
| 4:13 to 6:06 | For each website order: "Responder will tell Norvane Provisions ..." countdown, 8 s, nobody stopped it; Responder confirms on the customer's page | Three customers' orders marked CONFIRMED with the job number. |
| 5:51 to 7:45 | Emailed order: countdown, Responder sends the approved email, Reviewer reads it back | "The sent email says what was approved." |
| 7:46 to 8:42 | A second email arrives; Checker looks | **Went wrong, and was caught:** the form made from Checker's answer arrived empty again, and this time the recovery could not read the agent's wording (it named the email in a heading). The board put a card in front of a person, "Read email M-1003 yourself: Checker opened it but its answer was lost". Nothing was silently dropped, but that order was not typed in. Checker's own written answer shows it had applied the learned pick-up place. Fixed afterwards (see "Found in live runs and fixed"). |
| 8:31 to 9:36 | A customer phones in an order: ElevenLabs speech-to-text, Checker reads the phone page | Correct order HT-4491. |
| 9:36 to 11:50 | Countdown for the phoned order, 8 s, nobody stopped it; Reviewer looks first; Logger types it in | Saved first time (14 steps, 86 s). |
| 11:38 | A customer changes a finished job (pressed while the phoned order was still being typed, to save time); Checker looks | Both readers agreed on the change to NV-70420. |
| 12:32 to 13:44 | Logger opens the booked order and asks through the approval tool at 12:59. **The program holds the tool for 8.0 s.** Nobody stops it: `AUTO-APPROVED AFTER 8 s (NO OBJECTION)`; only then is the one-time code handed over and the change saved | 10 steps, 72 s including the hold. |
| 13:44 to 15:30 | Reviewer reads the change back; Responder marks the customer's page again (covered by the change's countdown) | Matched on every field; customer told again. |
| 12:27 to 15:30 | Phoned order: read back matched; countdown for its email, 8 s, nobody stopped it; Responder sent the approved email; Reviewer read it back | "The sent email says what was approved." |
The part after 9:36 was driven by hand with the same buttons, because the script was waiting for the second
emailed order that never came. In the log for the whole run: 11 × `WORKING ON ITS OWN`, 10 × `AUTO-APPROVED
AFTER 8 s (NO OBJECTION)`, 1 × `STOPPED BY A PERSON`, 1 × `HUMAN APPROVAL GIVEN` (the stopped order), and no
"HUMAN APPROVAL" line for any step a countdown let through.

**What the hold looks like in the numbers** (seconds from a card appearing to its step starting):
typing in: 8.3, 8.3, 8.3 and 8.1 s; telling a customer: 8.3, 8.1 and 8.2 s, plus 17.2 and 19.8 s for two that
then queued for a free session (three run at once); the change: 8.0 s between the agent calling the approval tool
and the tool handing over its code. None started early. The stopped one never started by itself.

## Short live run in "Ask me every time" (14:27 to 14:32 GMT)
On the final code, from a clean start (`scripts/demo_run.py ask`), on the mock sites' newest look.
| Clock | What happened | Result |
|---|---|---|
| 0:00 | Start again, switch on "Ask me every time", big button: Checker looks | Three sessions at once. |
| 0:59 | **First thing the person meets:** the amber bar, "Waiting for your yes": three website orders and the emailed order | **0 orders typed.** `HUMAN APPROVAL ASKED` four times in the log. |
| 0:59 | The mailbox reading | The form arrived empty again (the fifth time today). The board recovered the emailed order HT-4471 from Checker's own written answer by itself, and put a card in front of a person for the other email, M-1002, which Checker had opened but not reported (it is not an order). |
| 0:59 | **Yes** to NV-70418, **No** to NV-70419 | NV-70419: "You said no. Nothing was typed in"; it was not typed. |
| 0:59 to 1:39 | Reviewer looks first | Not in the TMS. |
| 1:39 to 3:12 | Logger types NV-70418 in | 13 steps, 92 s; saved as CW-10413. |
| 3:12 to 4:00 | Reviewer reads it back | Match on every field. The board then asked: "Shall I tell the customer?" |
| 4:00 to 4:54 | **Yes, tell them**; Responder confirms on the customer's page | The customer was told. |
All 7 runs completed.
An earlier attempt at 14:21 was stopped at its first look: that is the fourth mailbox failure described under "Found in live runs and fixed" (its three website orders were also waiting for a yes, with nothing typed).

## Earlier rehearsal with approval first: the whole demo from a clean start, hands-free (13:24 to 13:39 GMT)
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
- **The mailbox reading's answer lost on the way (from 14:01; guarded step by step until 14:27).** Until 13:33
  every mailbox reading with emails in it arrived correctly. From 14:01 it went wrong four times out of four,
  each time after Checker had opened and read the emails properly:
  14:01, the form H makes from the agent's answer arrived empty and the board took it as "no new emails"
  (silently; the emails were by then marked read); 14:06, the same, but the new recovery read the agent's own
  written answer and the order came back by itself; 14:14, the same again with a wording the recovery could not
  read, so a card asked a person to read that email; 14:22 (with the form's list made compulsory, as a test),
  the agent wrote no answer at all and the form arrived with one invented item.
  **We do not know the cause.** What we changed at 13:40 (letting the form's list be missing) is the suspect
  for the first three, but putting it back produced the fourth. What is in place now: the form alone is never
  trusted. The board compares it with the agent's own written answer and with the emails the agent opened;
  it recovers what it can from the written answer (both wordings seen live are covered by local checks) and
  says so in the log (`ANSWER DID NOT FIT THE FORM ... recovered`); every email that was opened but did not
  come back as a proper reading goes to a person as a card naming it. The same guard is on the phone reading.
  The phone reading itself arrived correctly at 14:15.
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

## Works locally only (practice mode: a script fills the forms; 175 checks in `tests/test_local.py`)
- Countdown edge cases: Stop from the phone page; switching back to "Ask me" stops a running countdown; no
  countdown goes ahead after a restart; a stopped countdown is not started again by a later look; one line
  changed on its own ("A mix"). (The countdowns themselves, and one Stop, ran live.)
- A reading whose answer cannot be read at all puts a card in front of a person.
- "Handed to a person" after an order will not save (one retry, then the list). Approval time-out.
- A change beyond what was approved is refused by the TMS; an email that was not approved is refused by the outbox.
- Misread guards (dropped digit, missing row, proof misread).

## Not verified, and open points for the owner
- The board rework and every change before it ran in the full 14:36 live run. Not run live: "Choose step by
  step" with a mix of settings (local checks only).
- **The mock sites' new look** is another session's work. The version loaded at 14:05 ran live in the 14:05
  rehearsal (every flow). That session went on editing until about 14:16; the newer version is what runs now
  (second pass: small decorative icons and initials). It ran live only in the short run below
  (customer page read by two readers, mailbox opened, sign-ins). Not run live on the second pass: the phone
  page, sending an email, changing an order. The first-pass copies are in that session's scratch folder.
- **Passwords in H's vault.** Not done. The SDK has what is needed (an H-hosted vault, items with a web address and
  values, `vault_id` on the agent's browser) and `scripts/vault_check.py` is written to try one read-only
  sign-in with no password in the instructions, but it has **not been run**: no vault was created, nothing is
  switched on, and the "Passwords in a vault" card on the board still says "next".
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
- Demo order that works in "Work on your own" (run live from a clean start at 14:05): **Start again** → **Look
  for new orders and do them** → the countdown cards appear; press **Stop** on the emailed order, let the others
  run out → on the emailed order open **Something is not right? Correct it before saying yes**, change the
  pick-up place, say yes → watch the orders being typed in, read back, and the customers told after their own
  countdowns → **A customer phones in an order**: play the call on the phone page, see the ElevenLabs text,
  Checker reads it and the order goes through its countdowns → **Customer changes a finished job**, the big
  button again: the change gets its own countdown.
- The same order in "Ask me every time" (run live from a clean start at 13:24): as above, but each step waits in
  the amber bar for **Yes** (one yes for all three website orders, or one by one, or on the phone-sized page).
- For a short video: record once and speed it up. The right-hand panel (live browser pictures, the event feed)
  and the "watch" links are the best footage of the agents working.

## Blockers
- None that stops the recording.
- **The one thing to know before recording:** since 14:01 the answer of the mailbox reading has arrived damaged
  every time (five of five). The board now recovers the emailed order by itself (it did at 14:06 and at 14:28)
  or puts a card in front of a person, so the emailed order HT-4471 should still appear about a minute after the
  big button; if it does not, look under "Needs a person" for a card naming the email. A second card may show
  there, "Look at email M-1002 yourself: Checker opened it but did not report what it was": that email is not
  an order, and the card is the board refusing to drop anything quietly. The website orders, the phone call and
  the change to a booked order do not depend on the mailbox.
