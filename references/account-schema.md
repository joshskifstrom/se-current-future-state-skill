# account.json schema

Everything the renderer reads. `src` is always a list of source IDs (`["S1","S3"]`).
Inline formatting in text fields: `**bold**` and `` `code` ``. In `meta.title` and
`_text_` renders as red emphasis (headline fields only).
Privacy: keys ending in `_private`, objects with `"private": true`, and
`account_notes` are dropped from the public build.

```jsonc
{
  "meta": {
    "slug", "customer", "customer_short", "customer_aliases": [],   // names the validator forbids in customer-facing text
    "eyebrow", "title", "subtitle", "summary_title",
    "prepared_for", "prepared_by", "prepared_by_private",
    "version", "updated" /* YYYY-MM-DD */, "status",
    // HTML header is logo + nav only: title → browser tab + deck cover; subtitle/eyebrow/prepared_* → deck cover only
    "publish": { "repo": "owner/repo", "page_id": "neutral-id", "edit_requests": true },  // optional
    // subtitle: say WHAT the document covers, never how it was built
  },
  "sources":   [{ "id": "S1", "date", "title",
                  "type": "transcript|meeting|call|notes|email|chat|image|artifact|crm|edit-request",
                  "participants_private",
                  // meetings only: the executive call overview (Progress to date)
                  "summary", "attendees": [{ "org": "customer|twilio|partner", "role", "name_private" }], "outcomes": [] }],
  "changelog": [{ "version", "date", "summary" }],

  "insight":      { "headline", "body", "src" },                       // optional, NOT rendered (removed from the exec summary); internal talk track only
  "exec_summary": { "lede",                                            // ≤30 words
                    "brief": {                                         // REQUIRED: the four exec answers
                      "problem":         { "text", "src" },            // ≤35 words, customer's terms, no product names
                      "solving_for":     { "text", "src" },            // ≤35 words
                      "value":           [{ "text", "basis", "src" }], // 2–3 items, ≤15 words each
                      "customer_impact": { "text", "src" } },          // ≤35 words, their end customer
                    "situation", "src",                                // legacy; only shown when no brief
                    "stakes": [{ "text", "src" }],                     // cost of standing still, 2–4
                    "top_pains": ["P1","P2","P3"],                     // max 3, IDs from pains[]
                    "recommendation" },
  "metrics": [{ "value", "label", "basis": "stated|derived|modeled|measure|tbc", "src" }],   // 4 is ideal

  // ---- What we heard: PRIVATE ONLY (never in public HTML or decks) ----
  "heard_lede",
  "stakeholders": [{ "role", "name_private", "priorities": [], "src" }],
  "quotes":       [{ "text", "role", "src" }],                         // role only, never a name

  "current_state": { "title", "lede", "glance": [{ "text", "src" }],   // glance: 3–5 bullets ≤20 words
                     "narrative": [],                                  // folds into "Technical detail" "diagram" /* mermaid */, "caption",
                     "observations": [{ "pains": ["P3"], "text", "src" }] },
  "future_state":  { "title", "lede", "glance": [{ "text", "src" }], "narrative": [], "diagram", "caption",
                     "changes": [{ "area", "today", "future", "why", "pains": [] }],
                     "sequence_title", "sequence" /* mermaid sequenceDiagram */, "sequence_caption" },
  "journey": { "title", "lede", "stages": [{ "stage", "today", "future", "pains": [] }] },  // own section after future state; cells ≤20 words

  "map_lede",
  "pains": [{ "id": "P1", "title", "detail", "impact",
              "evidence": [{ "text", "src": "S4" }],
              "capabilities": ["CAP_CI"], "outcome",
              "status": "in-poc|proposed|later|investigating|open|done", "src" }],
  "capabilities": [{ "id", "name", "what", "docs" }],                  // subset of the catalog

  "value": { "title", "lede",
             "levers": [{ "lever", "today", "future", "measure", "basis", "src" }],
             "assumptions": [{ "text", "src" }],
             "benchmarks": [{ "text", "source", "url" }] },            // optional, public sources only

  "roadmap_title", "roadmap_lede",
  "roadmap": [{ "name", "window", "status", "goal", "items": [], "exit": [] }],

  "next_lede", "progress_lede",   // progress_lede optional; auto "N sessions between …"
  "next_steps": [{ "action", "side": "Customer|Twilio|Joint", "owner" /* role */, "due", "status" }],
  "open_questions": [{ "ask" /* role or "Twilio" */, "q", "why", "status": "open|resolved", "answer" }],
  "expansion": [{ "name", "when", "capabilities": ["CAP_X"], "src": ["S2"] }],   // max 3, each tied to a customer signal

  "next_steps[].src": ["S3"],                                          // where the commitment was made
  "meta.docs_validated": "YYYY-MM-DD",                                 // shown in the public footer
  "validation_private": {                                              // PRIVATE ONLY, written in step 10
    "date",
    "response_review": { "date", "reviewer", "findings": [{ "claim", "issue", "resolution", "search?", "qualifier?" }] },
    "core":       [{ "capability", "date", "result": "pass|fail", "claims", "docs" }],
    "additional": [{ "capability", "date", "result", "claims", "docs" }]
  },
  "account_notes": { "<Heading>": ["bullet", "…"] }                    // PRIVATE ONLY
}
```

## Status values
`in-poc`, `live`, `done`, `proposed`, `later`, `investigating`, `open`, `in-progress`, `resolved`.

## Diagram classes (injected automatically)
`twilio` · `cust` · `third` · `new` (thick red border) · `pain` (dashed red) · `removed` · `tbc` (dashed amber)
