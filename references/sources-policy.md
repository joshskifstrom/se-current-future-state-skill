# Sources policy: latest, direct, legitimate

Two kinds of sources feed every report. Both are held to "latest first."

## A. Customer inputs: newest takes priority

**Accepted:** call and meeting transcripts (Zoom, Gong, Teams, .vtt/.srt/.txt), SE
meeting notes, emails (.eml or pasted), chat threads (Slack), images (whiteboards,
flowcharts, screenshots: read them with the Read tool and describe what they show),
customer documents, CRM notes, and edit requests from the published page.

**Rules**
1. **Ask for what's new first.** At the start of every run on an existing account, ask:
   "Any calls, emails, meetings, images or notes since <newest source date>?" Ingest
   them before changing anything else.
2. **Newest wins on conflict.** If a newer source contradicts an older one (volumes,
   priorities, scope, decisions, who owns what), the newer one replaces it. Note the
   change in the changelog.
3. **Re-test the story, not just the facts.** Use cases drift. On every run, check that
   the insight, the top 3 priorities and the roadmap are still supported by the most
   recent inputs. If they're only backed by older sources, say so in the change plan
   and propose an update or a confirmation question.
4. **Nothing sits unprocessed.** Every file in `sources/` must be registered in
   `account.sources`. The validator fails otherwise.
5. **Every meeting gets an executive call overview:** `summary`, `attendees`
   (role + org; names in `name_private`) and `outcomes`. These feed "Progress to date."

## B. Twilio product facts: live, direct sources only

The capability catalog is an **index, not a source of truth**. Every build re-checks
each claim against live sources the same day, and `validate.py` fails on any check
older than the build date.

**Legitimate sources, in priority order**
1. **twilio-docs MCP:** `mcp__plugin_twilio-developer-kit_twilio-docs__twilio__search`
   with `source: "docs"`, then `twilio__retrieve` for API details. Search topics
   `twilio_docs` first, then `support_docs` (help.twilio.com) for limits and known issues.
2. **twilio.com pages** via the MCP topic `twilio_com`, or WebFetch: product pages,
   pricing pages, and the changelog at twilio.com/en-us/changelog. Use these for new
   releases, GA and beta status changes, and deprecations.
3. **Official Twilio GitHub orgs** (`twilio`, `twilio-labs`) for SDKs and sample code
   referenced in recommendations.
4. **A Twilio product manager on a recorded call:** acceptable for *unreleased*
   features only. Mark the item `tbc` / "pending general availability" in
   customer-facing text, and re-check against the docs at every build until it appears.

**Not legitimate:** third-party blogs, forums, LLM memory, and old decks. These can
prompt a search, but are never the citation.

**What to record** (`validation_private.core/additional[]`): `capability`, `date`
(today), `result`, `claims`, `docs` (URL). Optionally add `doc_modified` (the page's
`dateModified`, when the result shows one) and `sources_checked` (a list of URLs).

**What to look for on every pass**
- Status changes: beta → GA, GA → deprecated, renamed products (for example "Twilio
  AI connector" → Twilio Agent Connect).
- New limits or new capabilities that change a recommendation, such as a channel
  becoming supported or a feature leaving beta.
- Anything the report calls "pending" or "to be confirmed" that the docs now settle.
  Update it and note it in the changelog.

Add newly verified facts to `capability-catalog.md` with the date.
