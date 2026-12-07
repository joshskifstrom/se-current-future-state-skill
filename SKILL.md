---
name: se-current-future-state
description: Use when a Twilio SE wants to turn discovery input (call transcripts, Gong/Zoom exports, SE notes, customer diagrams) into a shareable current-state vs. future-state architecture and value story, or to UPDATE an existing account's story with new calls or notes. Triggers include "build the current/future state for <customer>", "analyze these calls", "update the <customer> architecture", "add this transcript to <customer>", "make the customer-facing architecture doc", "export to Google Slides", "make a deck the customer can present", "publish the public version". Also handles "pull edit requests", "what's changed since the last call", and phone-friendly sharing. Produces branded, mobile-friendly, print-to-PDF HTML (private + anonymized public builds) and a Google Slides–ready .pptx, all gated by a validation pass that re-checks live Twilio docs and recency. Upstream of /architecture-blueprint.
version: 1.2.0
---

# Current & Future State: Twilio SE value story

Turn what the customer told us into a document that **directors, engineers and
executives** can each read in their own depth, with every Twilio recommendation
tied to something the customer actually said.

One account = one folder that **grows over time**:

```
~/dev/customers/<slug>/
  sources/          every input: transcripts, notes, emails, images (S<n>-<date>-<topic>.<ext>) — never published
  inbox/            staged edit requests pulled from the published page, pending approval — never published
  account.json      single source of truth (real names OK)               — never published
  aliases.json      anonymization map + deny list                        — never published
  private/          index.html (names + account notes + validation report), validation.txt
  public/index.html anonymized HTML — the ONLY file that may go to GitHub Pages
  slides/           <slug>-v<N>-client.pptx (customer presents internally) / -public.pptx
```

Scripts (`S=~/.claude/skills/se-current-future-state`):

| Command | Purpose |
|---|---|
| `python3 $S/scripts/render.py --init <dir>` | scaffold a new account |
| `python3 $S/scripts/validate.py <dir>` | **validation gate**: response validity, core offerings, additional offerings, recency and relevance |
| `python3 $S/scripts/pull_edits.py <dir>` | pull "Suggest an edit" requests from GitHub into `inbox/` |
| `python3 $S/scripts/serve.py <dir> [--open]` | ensure the local preview server is up and print **browser links** (`--stop`, `--status`) |
| `python3 $S/scripts/render.py <dir>` | private + public HTML (public written only if the leak check passes) |
| `$S/.venv/bin/python $S/scripts/export_slides.py <dir> [--edition client\|public]` | Google Slides–ready .pptx |
| `$S/.venv/bin/python $S/scripts/preview_slides.py <deck.pptx> <out_dir>` | PNG preview + contact sheet for visual QA |

If `$S/.venv` is missing: `python3 -m venv $S/.venv && $S/.venv/bin/pip install python-pptx`.

## Workflow

### 1. Locate or create the account
- **Existing account:** read `account.json` and `aliases.json` first. You are
  *adding to* the story, not rewriting it.
- **New account:** `render.py --init ~/dev/customers/<slug>`, then fill in `meta`.

### 2. Gather the latest inputs first (`references/sources-policy.md`)
- **Ask what's new before anything else.** "Any calls, emails, meetings, images or
  notes since <newest source date>?" Also check `inbox/` and run `pull_edits.py` if
  the account has `meta.publish.repo`.
- Accept transcripts, meeting notes, emails, chat threads, images (read them with the
  Read tool and describe what they show), documents, CRM notes and edit requests.
- Save each input into `sources/` as `S<n>-<YYYY-MM-DD>-<topic>.<ext>` (the next free
  number), even if the user pasted it. Images keep their original extension. Register
  each in `account.sources` with a neutral `title`, a `type`
  (`transcript|meeting|call|notes|email|chat|image|artifact|crm|edit-request`) and
  `participants_private`.
- **For every meeting** (`transcript|meeting|call`), also write the executive call
  overview: `summary` (2–3 sentences: what happened and why it matters), `attendees`
  (`[{org: "customer"|"twilio"|"partner", role, name_private}]`) and `outcomes`
  (decisions, commitments, results). This feeds the **Progress to date** section,
  which sits below the mutual action plan.

### 3. Extract, with a source on everything, and newest first
From each source pull: stakeholders (role, priorities), metrics, systems and data
flows, pains (with evidence), decisions, commitments and next steps, open questions,
and commercial or roadmap remarks.
- Every fact carries `src`. **No source, no fact.** Unknowns become `basis: "tbc"`,
  TBC diagram nodes or `open_questions`.
- Separate *what the customer said* from *what a Twilio person assumed on the call*.
  The latter is TBC until the customer confirms it.
- Next-step dates only if someone actually agreed to them; otherwise `"TBC"`.
- Quotes are verbatim; mark any cuts with `…`.
- **Newest wins.** Process inputs newest to oldest. When a newer input contradicts an
  older one (scope, volumes, priorities, owners, decisions), the newer one replaces it.
- **Relevance check:** re-test the executive brief, the top 3 priorities and the roadmap
  against the latest inputs. If use cases have shifted, propose the change in the
  plan instead of patching old text.

### 4. ⛔ Change plan and approval (required when updating an existing account)
Before writing **anything** to `account.json`, `aliases.json` or `sources/` for an
account that already has content, show the user a brief change plan and get approval
with AskUserQuestion. Options: *Approve* / *Approve with edits* / *Hold*. Keep the
plan to a scannable list:

```
Proposed changes to <customer> v<N> → v<N+1> (from S5, S6):
• New sources: S5 2026-12-02 "…"
• Pains: +P11 "…"; P3 status proposed → in-poc; P7 evidence added
• Open questions resolved: "…" (answer: …)
• Next steps: +2, 1 marked done
• Offerings: +CAP_X in expansion (signal: S5 "…") — will verify with docs
• Diagrams: future state adds <node>
• Aliases: +"<internal name>" → "<generic>"
• Progress to date: +S6 call overview (summary, attendees, outcomes)
• Relevance: brief/priorities still current | P2 superseded by S6 because …
• Edit requests: #12 (approve) · #14 (decline: conflicts with S6)
• Narrative: brief unchanged | problem reframed because …
```

Apply only what was approved. For a brand-new account, a one-line confirmation of
scope is enough.

### 5. Merge
Update items in place (same IDs). Resolve answered open questions
(`status: "resolved"`, `answer`, `src`). Bump `meta.version` and `meta.updated`, and
add a `changelog` entry.

### 6. Map pains to Twilio capabilities
- Use `references/capability-catalog.md`; copy the capabilities you use into
  `account.capabilities`.
- **Focus:** at most 3 priorities in the exec summary, backed by 2–4 core products.
  At most 3 `expansion` items, each with `capabilities` and a `src` (the customer
  signal that justifies it). Only recommend products that solve a stated pain.

### 7. Apply Challenger, lightly (`references/challenger.md`)
- **Teach:** the reframe lives in the brief's "The problem" and the cost of standing still, in
  the customer's own numbers.
- **Tailor:** per-role priorities go in `stakeholders` and `quotes`. Together these form
  "What we heard", which is **private-only**: it never appears in the public HTML or
  in any deck, because a customer reading their own stakeholders' priorities feels
  profiled. Private tailoring advice goes in `account_notes`.
- **Take control:** a mutual action plan, plus open questions as the next agenda.
- Never print Challenger vocabulary in customer-facing fields.

**Purpose and audience.** This material helps the account team toward a technical win
by giving the customer's champion something they can forward to their executives
as is. Write for a busy executive skimming on a phone: high level, plain language,
**no paragraphs in the main flow.**

**Executive summary: answer four questions first** (`exec_summary.brief`), each in
the customer's terms, with no product names in the first and last:
1. **The problem:** what's wrong or missing today. (≤35 words)
2. **What we're solving for:** the goal, and what success looks like. (≤35 words)
3. **The value:** 2–3 outcomes of ≤15 words each, each with a `basis` badge.
4. **Why your customers care:** the impact on *their* end customer (borrower,
   shopper, patient…). (≤35 words)

Then: key figures (no insight block; it was removed by team decision), the cost of standing still, three priorities / three moves, and a
recommendation of 50 words or fewer. `summary_title` states the outcome plainly
("Turn quote-form leads into live calls"), not a riddle.

**Scannable sections.** Current and future state each lead with 3–5 `glance` bullets
of 20 words or fewer, then the diagram. The long-form `narrative` folds into a
"Technical detail" panel, which prints expanded. The experience journey is its own
"Experience" section directly after the future state: a compact today → future table
with cells of 20 words or fewer; empty "today" cells render as "Not offered today."
`validate.py` section 5 ("Exec readability") enforces all of these budgets.

**Customer-facing copy rules**
- Don't narrate how the document was made. No "built from our discovery call on…",
  "based on our working sessions", or source lists in the subtitle or ledes. Sources
  live in the appendix. Good subtitle: "A current and future state view of <customer>'s
  warm call transfers on Twilio." The validator fails on provenance phrasing.
- **Page header:** the HTML always opens with the Twilio logo bar, followed directly by
  the navigation. No title block, subtitle, prepared-for/by, version, status or reading
  guide. Version history lives in the appendix. `meta.title` is used only for the
  browser tab and the deck cover, and `meta.subtitle` only on the deck cover.
- Section numbers are generated automatically, so don't hardcode them.

### 8. Diagrams (Mermaid strings in account.json)
`flowchart TB` for current and future state, plus one `sequenceDiagram`. Use quoted
labels, no `;` in sequence messages, and no subgraph IDs that match alias terms.
Classes: `twilio`, `cust`, `third`, `new`, `pain`, `removed`, `tbc`.

### 9. Voice and anonymization (`references/anonymization.md`)
**Write every customer-facing field in second person, speaking to the customer:**
"your AI agents", "you sell clicks and leads", plus specific role nouns where they're
clearer ("your borrowers", "your servicing team", "your engineers"). **Never name the
company** in customer-facing text, and never write "the customer." The same wording is
used in the public page, the private page and the client deck. The company name
appears only in private-only fields (account notes, `*_private`, stakeholders and
quotes, the validation record) and on the client deck's "Prepared for" line. Diagram
boxes use "Your systems"; the legend, Progress attendee groups ("Your team") and
next-step owners ("You") are labeled automatically. Internal product names (agents,
platforms) are fine in the text and are aliased in the public build to "your outreach
agent" and similar. `validate.py` fails on the company name, on "the customer", and on
broken grammar such as "you has". Internal product names
become generic descriptions; people become roles. Pricing, roadmap dates and
tailoring stay in private fields only.

### 10. ✅ Validation gate (required before presenting anything)
Run all three, record the results in `account.json → validation_private`, and only
present when `validate.py` reports PASS. WARN is acceptable only if you state it to
the user.

1. **Response validity: are we right about the customer?**
   - Launch an **independent reviewer subagent**. Give it the `sources/` files and
     `account.json`, but not your conclusions. Ask it to list every claim that is
     unsupported, overstated, misattributed (Twilio-said vs. customer-said),
     misquoted or invented (dates, numbers, commitments).
   - Fix each finding and record it in `validation_private.response_review.findings`
     (`claim`, `issue`, `resolution`). For claims you mark unconfirmed, add `search`
     and `qualifier` (e.g. `"search": "Google models", "qualifier": "to be confirmed"`).
     The validator then fails if the term appears anywhere without the qualifier.
   - If the sources aren't saved, do the review inline, say so in `reviewer`, and
     tell the user.
2. **Core offerings: are the products behind the top 3 priorities described correctly?**
   For each core capability, re-check every claim made about it (names, features,
   limits, beta/GA status, channel support) **live, during this build**, against the
   legitimate direct sources in `references/sources-policy.md`. Start with the
   twilio-docs MCP (`mcp__plugin_twilio-developer-kit_twilio-docs__twilio__search`), then
   check twilio.com product, pricing and changelog pages and help.twilio.com for anything
   new: releases, GA changes, deprecations, renames. The catalog is only an index;
   never treat it as proof. Record `{capability, date, result, claims, docs,
   doc_modified?, sources_checked?}` in `validation_private.core`, and fix or soften
   anything the sources don't support. Anything marked "pending general availability"
   gets re-checked every build and updated when the docs settle it.
3. **Additional offerings: are the rest correct and justified?** Apply the same MCP
   check to every other capability and expansion item (`validation_private.additional`).
   Each expansion item must cite a customer signal. Add anything newly verified to
   the catalog's Validated table with a date.

4. **Recency and relevance: is this still the customer's current story?** Confirm
   that every input in `sources/` is registered, that every meeting has a call
   overview, and that the brief and top priorities are backed by recent evidence.

Then run `validate.py <dir>`. It checks:
- sources and verbatim quotes, cross-references, and banned vocabulary or pricing in customer-facing text
- the independent-review record and catalog status
- that **every docs check is dated today** (older checks fail: re-verify live)
- unregistered files in `sources/` and unprocessed `inbox/` items (fail)
- missing call overviews (fail)
- stale headline conclusions, and no new input in 21+ days (warn)

Set `meta.docs_validated` to today; it appears in the public footer.

### 11. Build
```
python3 $S/scripts/render.py <dir>
$S/.venv/bin/python $S/scripts/export_slides.py <dir>                  # client edition
$S/.venv/bin/python $S/scripts/export_slides.py <dir> --edition public # only if asked
```
- If the public HTML or deck is blocked, fix the text or aliases and re-run. Never
  weaken the deny list.
- Visual QA: `preview_slides.py`, then look at `contact.png` and any dense slides.
  For HTML, use a headless Chrome screenshot.

### 12. Present
Report: what changed (the changelog line), the validation summary (1–5 with any
WARNs), and the top open questions.

**Always finish with clickable browser links.** `render.py` and `export_slides.py`
start a local preview server (`serve.py`, on `http://127.0.0.1:8765`, localhost
only) and print the links. Copy them into your final message as markdown links.
Use the `http://127.0.0.1` URLs, never `file://` paths: in the VS Code extension,
`file://` links open the HTML source in an editor tab instead of the browser.

```
**Open in your browser**
- Public (anonymized): [<slug>/public](http://127.0.0.1:8765/<slug>/public/index.html)
- Private (account team only): [<slug>/private](http://127.0.0.1:8765/<slug>/private/index.html)
- Client deck: [<slug>-v<N>-client.pptx](http://127.0.0.1:8765/<slug>/slides/<slug>-v<N>-client.pptx)
```

If the server can't start (for example, port 8765 is in use), the scripts fall back to
printing file paths; say so and give the `open` command instead. The server serves
only `public/`, `private/` and `slides/`. `account.json`, `aliases.json` and
`sources/` return 404.

Also give the copy-paste form (`open ~/dev/customers/<slug>/public/index.html`).
- **Google Slides:** upload the .pptx to Drive → *Open with Google Slides* (or, in
  an existing deck, *File → Import slides*). The client edition carries the real
  customer name and no internal notes, so share it directly with the customer and
  never publish it.
- **GitHub Pages** is outward-facing: only `public/index.html`, and only after the
  user confirms.
- **Diagrams are pre-rendered** to static SVG at build time (cached in `.cache/diagrams/`),
  so pages show diagrams instantly on phones, offline and on GitHub Pages, with no
  Mermaid runtime or CDN dependency. This needs Chrome; without it, the page falls
  back to client-side rendering.
- **Phones:** the HTML is responsive. Tables become labeled cards, diagrams scroll
  sideways, and the nav scrolls. For a phone check, take a Chrome headless screenshot
  at `--window-size=390,844`.

### 13. Edit requests from the published page
Letting selected people "edit" the published page works best as **suggest → approve →
rebuild**, not live editing. Live edits would bypass anonymization, the validation gate
and the single source of truth.
- **Setup (once per account):**
  - set `meta.publish = {"repo": "<owner>/<repo>", "page_id": "<neutral id, never the customer name>", "edit_requests": true}`;
  - use a **private** repo, and add as collaborators only the people allowed to suggest edits;
  - create the `edit-request` label.
  The public page then shows "✎ Suggest an edit" on every section, which opens a
  pre-filled GitHub issue for that section and version.
- **Each run:** `pull_edits.py <dir>` stages open requests in `inbox/`. Include them in
  the change plan as approve or decline items, each with a reason. After approval,
  move the applied ones into `sources/` as `S<n>-<date>-edit-request-<#>.md` (type
  `edit-request`), rebuild, and then comment on and close the issues with `gh issue
  close` (outward-facing, so confirm first).
- Customers who want to change the wording for their own internal use should edit
  the **client deck** in Google Slides. That copy is theirs.

## Output structure
Shared sections (public HTML, private HTML and decks), numbered automatically: Executive
summary (four-answer brief first) · Current state (glance, diagram, observations,
folded technical detail) · Future state (glance, diagram, what changes, call flow,
folded detail) · Experience (today → future, if any) · Challenges →
capabilities · Value · Roadmap · Mutual action plan · **Progress to date** (past calls
overview for executives: date, attendees by role, summary, outcomes, newest first) ·
Appendix.
**Private build only:** ★ What we heard (stakeholder priorities and quotes) · ★ Account
notes · ✓ Validation report.

## References
- `references/account-schema.md`: every field the renderer, validator and exporter read
- `references/challenger.md`: Teach / Tailor / Take Control without sounding salesy
- `references/anonymization.md`: what counts as identifying; private-field rules
- `references/capability-catalog.md`: validated Twilio capabilities mapped to pains
- `references/brand.md`: Twilio 2025 brand tokens
- `references/sources-policy.md`: latest-first customer inputs, and the legitimate direct sources for Twilio facts
