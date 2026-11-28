# Spec (one page)

Product name: **Keyed In** (one config value, `PRODUCT_NAME` in `config.py`; brand in `brand/brand.md`).

## Problem
A shipper books a transport job on its own website. At a small haulier, a planner re-types it by hand into a
transport management system (TMS: the software that holds the haulier's jobs). These systems have no API (no way
for other software to talk to them), so only someone at a screen can do it. The shipper waits hours unconfirmed,
and re-typing sometimes goes wrong.

## Who uses it
A planner or owner at a small transport firm. Assume no computer knowledge beyond common sense: everyday words,
one obvious button, and a strip that says in short sentences what the agent is doing right now.

## Scope
The aim is to show computer-use agents that work, and adapt to a few different jobs. Only the agents are real.
Everything around them (the customer's order website, the transport system, the orders mailbox and its outbox) is
a simple mock web page with invented data, hosted by this program.

## Four agents and the board
Each agent is a separate H Agents API session with its own standing instructions and its own sign-in. They never
talk to each other directly: the board (this program) takes each agent's typed answer and hands the work to the
next one, and it stops for a person's yes where something is carried out.

| Agent | What it does on screen | Sign-in it uses | Can it change anything? |
|---|---|---|---|
| **Checker** | Reads the customer's order page (two runs that must agree), the orders mailbox and the phone system's call records. | customer page, mailbox, phone system | No. It only reads. |
| **Logger** | Types an order into the transport system; makes an approved change. | `planner` | Yes, in the transport system only. |
| **Reviewer** | Looks first (is the order already there?), reads back what Logger saved, reads back what Responder sent. Our code compares what it read with the order. | read-only `auditor`, read-only mailbox | No. Its sign-ins cannot change anything. |
| **Responder** | Tells the customer: marks the order confirmed on their page, or sends the approved email from the mock outbox. | customer page, mailbox | Only after a person's yes. |

**Hand-offs** (each one is a plain line on the left of the board and a line in the technical log on the right):
Checker finds an order → a person says yes → Reviewer looks first → Logger types it in → Reviewer reads it back and our code compares
every field → the board asks a person "Shall I tell the customer?" → Responder tells them → Reviewer (for an
email) or Checker's next look (for the customer's page) confirms what the customer was told.
Nothing is marked done until Reviewer has passed it, and Responder does nothing until Reviewer has passed it and a
person has said yes.

**Human yes gates** (each a big yes/no on the board or a phone-sized page, an amber "Waiting for your yes" bar
across the top of the board, a "waiting for you" lane, and a HUMAN APPROVAL line in the log):
1. **before Logger types any order in**, whether it came from the website, an email or a phone call. This is the
   first thing a person meets, about a minute after pressing the big button: "Checker found 3 new orders. Shall I
   type them in?" with one yes for all website orders, or yes and no per order;
2. before Logger changes an order that is already booked (that yes also covers telling the customer it is done);
3. before Responder tells a customer anything.
**Who decides: the settings page** (`/settings`, linked from the board; a two-way switch also sits under the
lanes). Top: "Ask me every time" (the default: every gate above waits for a yes) or "Work on your own". Below,
one line per kind of decision, each set to "Ask me" or "Go ahead after 8 seconds", grouped by what it touches:
- *Changes a system:* type in a new order from the customer's website; type in an order that came by email;
  type in an order that came by phone; change an order that is already booked.
- *Reaches a customer:* mark an order confirmed on the customer's page; send an email to a customer.
- *Reaches our own team:* nothing is built yet (a message to planners or drivers is planned); it will ask first.
- *Never needs a yes:* looking and checking (Checker reading, Reviewer reading back). They change nothing.
The top switch sets every line; each line can then be changed on its own (the board then says "A mix").
The reasoning: whatever changes a system or reaches a customer or the team carries consequences, so it asks by
default; a planner who has come to trust the agents can let chosen kinds go ahead.

**The 8-second window.** For a decision set to "go ahead", the board shows a countdown card in the amber bar across the
top ("Logger will type in order NV-70418 in 8… 7…") with one big **Stop**; the phone-sized page shows the same.
If nobody presses Stop, the step goes ahead and the log prints `AUTO-APPROVED AFTER 8 s (NO OBJECTION)`. If
someone presses Stop, it becomes an ordinary request waiting for a yes or no, and the log prints `STOPPED BY A
PERSON`. The wait is kept by the program, never by asking the agent to wait: Logger's and Responder's runs are
not started until the countdown has ended, and for a change the approval tool does not hand over the one-time
code until then. A stopped countdown is never started again; switching a line back to "Ask me" stops countdowns
of that kind that are running; after a restart no old countdown goes ahead. The log never says a person
approved when a countdown did. The number of seconds is one config value (`AUTO_SECONDS`).
Each gate is enforced by the program or the mock tool, not by asking the agent nicely: Logger and Responder runs
are not started until the yes exists; the transport system refuses a change without a one-time code tied to the
approved change; the outbox refuses any message that is not the approved one, word for word. After a no, the
board and the log say plainly that nothing was typed, changed or sent.

**Four kinds of work with the same four agents:** (a) a new order on the customer's website, (b) a changed order,
(c) an order that arrives by email, (d) an order taken over the phone.

**Voice as a way in (the one outside service besides the H agents).** A short recorded customer call (invented,
spoken by a synthetic voice made with ElevenLabs text-to-speech, kept in `static/calls/`) is sent to ElevenLabs
speech-to-text (`POST /v1/speech-to-text`, model `scribe_v2`, both checked in their documentation on 28 Nov 2026).
The text that comes back is stored on the mock phone system's page, which says how it was made. Checker then signs
in to that page and reads the call on screen like a person would, turning spoken wording ("two thirty in the
afternoon", "H T four four nine one") into the order's fields. A call can be misheard, so the order waits for a
person's yes before Logger types it in; its confirmation goes by email to the address on file, after a yes.
This path runs when a call comes in, not at every look. Without an ElevenLabs key the page stores a stand-in
written record and says so in plain words; nothing pretends to be speech-to-text.

**Learns from your corrections.** When a person corrects a detail of an emailed order before saying yes (for
example the pick-up place, written the way the haulier's own system names it), the board stores the correction
as a short standing rule for that customer, in plain words. On every later mailbox read the rule is put into
Checker's instructions, and when Checker's answer comes back the board checks that the rule was followed and
applies it itself if it was not. The board shows the list ("What I have learned from you", with how often each
rule was used and a "Forget this" button), marks an order that used a rule, and the technical log shows when a
rule is stored, given to an agent and applied, and by whom. To be exact about what this is: it is a feedback loop
that remembers corrections and feeds them into the next runs' instructions. No model is trained or changed.

**Other parts:** a "needs a person" list (most urgent first, re-rank by hand); three numbers; a "keep looking by
itself" switch; a static panel of where work comes in and goes out, each marked working or planned.

**Cut line:** agents (a) and (b) working live, with the log visible, are the floor. The rest are extras.

## H Agents API: what is used (all on-screen work is real `hai_agents` sessions, never faked in code)
| Feature | Where |
|---|---|
| Pre-built agent `h/web-surfer-flash` | every run |
| Sessions (`client.start_session`) with step and time caps | `engine.py`, `LiveRunner` |
| Start URL override (`agent.environments[kind=web].start_url`) | each run starts on the right page |
| Browser mode override (`agent.environments[kind=web].mode`, visual with `markdown: true`) | the agent gets the page's text as well as its picture, so it copies characters exactly |
| Structured answer (`answer_schema`, flat Pydantic models) | the agent returns fields, not prose |
| Custom tool (`tools=[request_planner_approval]`) | the agent asks a person and waits |
| Event stream (`handle.stream`) | the plain "what is happening now" strip on the left, and the technical "H Company agents at work" log on the right (every action, tool call, typed answer, step and token count) |
| Up to three sessions at once | two Checker readers and a mailbox reader together; three orders worked together |
| Agent View link (`agent_view_url`) | "Watch it work" while a run is live |
| Share links (`sessions.share_session`) | "Watch the replay" on every order |
The comparison in the proof step is plain code on purpose: the agent reads, our code judges.
A **practice mode** (a script fills the same forms) exists for local tests only; it is labelled and counted apart.

## What is mock
Four fictional websites with invented data, none with an API: the customer's order page ("Norvane Orders"), the
transport system ("Cargowick TMS"), the haulier's shared orders mailbox (webmail) and its phone system's call log. The haulier, customers,
sites, logins, orders and emails are all invented.
"Minutes saved" assumes 6 minutes of typing by hand per order (shown as an assumption).

## The mock TMS is modelled on how real ones work
Public documentation read on 28 Nov 2026 (the first-choice vendor publishes no functional documentation, so two
other established systems were used): Oracle Transportation Management cloud help (order manager: create order
release, edit, order release status, ship unit, modify order release; shipment status definitions) on
docs.oracle.com, and SAP Transportation Management help (freight order statuses) on help.sap.com.
Modelled from those pages: an "order release" with an ID assigned on save; sections for header, reference numbers
(qualifier plus value), source and destination locations, early and late pickup, and ship units (transport handling
unit, count, weight, commodity); a finder and results grid with a tick-box column and the ID as a link; several
status types side by side (planning status, delivered status); an audit trail tab; changes made through a named
"Change order" action. From general industry convention, not from those pages: the change-reason list and the
supervisor code. Nothing was copied: no vendor name, logo, colour, screenshot or text; the look is original.

## Screens
- **Board** (`/`). Across the top, whenever something waits for the person, an amber bar: "Waiting for your
  yes: N things". Below it, two halves. Left, in plain words for the planner: what is happening now, the four agents as
  lanes, the orders with a plain status and any yes/no waiting, the "needs a person" list, three numbers.
  Right, technical on purpose: "H Company agents at work", one row per real session (agent, model, status, steps,
  seconds, watch and replay links) and a feed of real events (actions, custom tool calls, typed answers, hand-offs,
  human approvals), with how many sessions are running against the limit of three.
- **Yes/no pages** (`/order/<link>` for typing an order in, `/approve/<link>` for a change, `/reply/<link>` for
  telling a customer): phone-sized, each with a "Next one waiting" link. While a countdown runs they show the
  countdown and one Stop button instead.
- **Who decides, on the board itself:** one two-part switch under the lanes and a "Choose step by step" panel
  that opens in place (the `/settings` page still answers but nothing links to it).
- **The agents' screens** fill the top of the right half, two across, each with a caption of the current action;
  click one to zoom. Decisions are drawn over them as amber cards: Yes/No, or in "Work on your own" a draining
  time bar with the seconds left and Stop. These are drawn on our own page, never sent into the agent's browser.
- **Mock TMS** (`/tms/...`), **mock customer page** (`/portal/...`), **mock orders mailbox** (`/mail/...`) and
  **mock phone system** (`/calls/...`): what the agents operate.

## Agent flows (each run starts at a given URL, about eight actions)
- **Read the customer page, twice:** two agent runs sign in at the same time and each returns every row plus the
  row count the page shows. Our code compares the two readings line by line and acts only on lines where both
  agree (and the order number fits the customer's pattern). Then it compares with what it saw before and marks
  each order new, changed or unchanged. A line the readings disagree on is left alone and looked at again;
  unsure twice running, it goes on the list for a person.
- **Read the mailbox:** sign in to the webmail, open each unread message, read it, go back; return for each
  message whether it is an order and, if so, the details as fields. Opening marks a message read, as for a
  person, and each message is handled once. Missing detail or unknown customer: on the list for a person.
- **Look first:** read-only sign-in, search the TMS for the customer's reference. Found and matching: done, nothing
  typed twice. Found but different: handed to a person.
- **Type it in:** sign in as `planner`, fill eight boxes on the New Order Release form, press Finished, return the ID.
- **Prove:** read-only sign-in (`auditor` cannot create or change anything), open the order, return the fields; our
  code compares them one by one. A reading that does not match is read once more before a person is bothered.
  Not there: one retry of typing, at most. Still not there: "handed to a person", on the list with the replay link.
- **Change:** the agent calls our tool `request_planner_approval` and waits. On yes it receives a one-time
  supervisor code tied to that order and to that exact change, types the change, the reason and the code, saves;
  a Prove run follows. On no, or if nobody answers, it stops and nothing changes.
- **Tell the customer (Responder, after a yes):** for a website order, sign in to the customer's page, open the
  order's Confirm page, type the haulier's job number, press Confirm order; Checker's next look double-checks it.
  For an emailed order, sign in to the mock outbox, type the approved To, Subject and Message, press Send;
  Reviewer then reads the sent email back with a read-only sign-in and our code compares it with what was approved.

## Guards
- **One misread can never cause action.** Found in live testing: on its third read of the customer page the
  agent returned "NV-7041" for "NV-70418", which looked like a new order. Now: two readings must agree, the row
  count must match the page, order numbers must fit the customer's pattern, and the agent is given the page's
  text as well as its picture.
- **Approval is enforced by the TMS, not by the prompt:** no valid one-time code, no change. A code works once,
  for one order, and only for the exact change that was approved; a code not used by the end of the run stops
  working. One request and one answer per run: a second tap, or a late tap after a time-out, does not count.
- **No duplicates, three ways:** look first; the TMS itself refuses a second order with the same customer reference
  (even when two saves land in the same instant); at most one retry.
- **Proof never trusts the agent's "done":** different run, read-only sign-in, comparison in code.
- **A reading that did not arrive is never taken as "nothing new".** Found live: Checker read two emails and
  wrote a correct answer, but the form H made from it arrived empty, and the emails were by then marked as read.
  Now the board keeps the agent's own written answer; if it names emails or calls that are not in the form, the
  board reads the written answer itself and says so in the log, and anything it still cannot read goes to a
  person as a card naming the email or call.
- **One thing at a time per order:** an order is reserved from the first look to the last check, so two runs can
  never work on the same order together. "Start again" is refused while runs are going.
- **Nothing stays "working" for ever:** every run has a step cap and a time cap; if our own program fails or is
  restarted, the order goes back to a state a person can see and retry.
- Through the public address only the two mock sites and approval links are reachable; the desk stays on this computer.

## Reused from the builder's own earlier project (to disclose)
The earlier project is the builder's public open-source macOS to-do board (the builder names and links it when
disclosing). Source used: the **public repository only**, at commit `65e4a50`, its `docs/data-model.md`.
**No code or file was copied.** The Swift Mac app cannot serve a browser demo, so this design was carried over and
re-written in Python (`board.py`):
- the **data model**: `cards`, `events` (history with an actor: `user` or `connector:<id>`), `connectors`,
  `corrections`, `meta`; cards are never hard-deleted (`deleted`, `withdrawn`);
- the **"suggested task from a connector" path**: the agent is a connector; a finding arrives as a proposal with a
  source key so it never makes two cards; a dismissed suggestion is kept as a correction and not suggested again;
  the connector can withdraw its own card when the finding no longer holds;
- the **ordering rule** (due first, then importance), extended with lateness.
Everything else is new today.
