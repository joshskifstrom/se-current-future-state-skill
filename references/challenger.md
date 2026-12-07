# Challenger, applied lightly

The document should *feel* like a Challenger conversation: it teaches something,
it's tailored to each role, and it leads to a clear next step. It should never
read like a pitch. Rule of thumb: **if a sentence could appear on a Twilio product
page, it doesn't belong in the exec summary.**

## Where each element lives

| Challenger element | Field(s) | What good looks like |
|---|---|---|
| Warmer: show we understand their world | `exec_summary.brief.problem`, `exec_summary.lede` | The problem in their words and numbers, credited to what they've already built. |
| Reframe: the commercial insight | `exec_summary.brief.problem`, `exec_summary.stakes` | The reframe shows up in how the problem is stated and what standing still costs. There's no separate insight block (team decision). Keep any sharper "teaching" line in `account_notes` as the SE's talk track. |
| Rational drowning: cost of the status quo | `exec_summary.stakes` (2–4), `value.levers` | Quantified with *their* figures (stated or derived). Each stake names a consequence, not a feature gap. |
| Emotional impact: what it feels like | `exec_summary.brief.customer_impact`, `journey.stages[].today`, `exec_summary.stakes` | The end customer's or agent's experience today. Verbatim stakeholder quotes stay in the private build. |
| A new way | `future_state.narrative`, `roadmap` | Describe the approach before the products. Preserve what they built. |
| Our solution | `pains[].capabilities`, `future_state.diagram` | Products show up here, each tied to a pain ID. |
| Tailor | `stakeholders[].priorities`, `quotes` (**private-only**); `account_notes."Challenger: Tailor"` | The account team sees each role's priorities and how to approach each person. Customer-facing builds show the *result* of tailoring (the right priorities and language), never the profile itself. |
| Take control | `next_steps` (mutual, both sides), `open_questions` (next agenda), roadmap exit criteria | Owners on both sides, dates, and a decision point. |

## Writing the reframe (Teach): use it in the brief's problem statement or the account-team talk track
1. Find the gap between what they believe the problem is and what the evidence
   shows. Example: they think "the bot underperforms"; the evidence shows "the
   metric counts calls the bot never had a chance to win."
2. Headline in ≤ 15 words. Put the twist in `_underscores_`; it renders in red.
3. Body: why it matters, then the better way. Three or four sentences. No product names.
4. Cite the sources that prove it.

## Tone guardrails (customer-facing fields)
- Speak to the reader: "you" and "your", never the company name or "the customer".
- Don't describe how the document was produced ("built from our discovery call…"). The appendix lists sources.
- Never print the words "Challenger", "teach", "reframe", "rational drowning",
  "upsell", "whitespace" or "pitch".
- Prefer "we heard / we observed / we recommend" over "Twilio offers / best-in-class".
- Every recommendation traces to a pain with evidence. No orphan products.
- At most 3 priorities in the summary and at most 3 further opportunities. If a
  stakeholder has pushed back on add-ons, respect that and record it in
  `account_notes`.
- Estimates are labeled as estimates. Overclaiming kills credibility with engineers.
- Pricing, credits and discounts never appear in customer-facing fields.
