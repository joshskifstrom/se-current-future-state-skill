# Anonymization: the public build

**Standard (agreed with the SE team):** the public version must not contain the
customer's name or the customer's own product, project or system names. People are
referred to by role. Third-party vendor names in their stack (for example Genesys,
Salesforce, AWS) **may stay** because they carry architectural meaning, unless the
combination would obviously identify the customer. Ask the SE if unsure.

**Speak to the customer, don't name them** (team standard, 2026-12-07; replaces "the customer"). Customer-facing text is written in second person ("you", "your", "your borrowers", "your engineers") so it reads as written *for* them. Never use the company name, "the customer", an industry descriptor or a made-up name. Aliases for the company name are only a safety net: `<Name>'s` → `your`, `<Name>` → `you`. Internal product names alias to "your …" (for example `Atlas` → `your outreach agent`).

## What goes in `aliases.json`

| Kind | Where | Example |
|---|---|---|
| Customer legal and short names | `replacements` (safety net; the text should already say you/your) | `Acme's` → `your`, `Acme` → `you` |
| Internal product, agent and system names | `replacements` | `Atlas` → `your outreach agent`, `Orbit gateway` → `your agent gateway` |
| Multi-word phrases that would read badly | `replacements` (longer phrases win) | `Atlas traffic` → `outreach agent traffic` (no "your" in compounds that follow an adjective) |
| Full names of people | `replacements` → role | `Jordan Lee` → `VP, Engineering` |
| First names, nicknames, Twilio staff | `deny` | `Jordan`, `Sam`, your own first name |
| Callers, borrowers, test data heard on calls | `deny` | any caller names heard in recordings |
| Locations, domains, partner and broker names | `deny` or `replacements` | `Ohio`, `acme.com`, `Northwind Brokers` |

Emails and phone-number patterns are always blocked by `check_public.py`, even if
they aren't listed.

## What is stripped from the public build and all decks automatically
- **What we heard:** `stakeholders`, `quotes`, `heard_lede`. These are private-only by
  team decision (2026-12-01), because a customer reading their stakeholders' priorities
  feels profiled.
- The whole `account_notes` object (Challenger tailoring, commercial notes, risks, Twilio team)
- Any key ending in `_private` (`name_private`, `participants_private`, `prepared_by_private`)
- Any object with `"private": true` (use this for a pain, next step or lever that is internal only)

## Keep out of customer-facing fields entirely
- Pricing, list-rate estimates, credits, discounts, contract terms
- Unreleased Twilio roadmap items or dates (record them in `account_notes`)
- Unverified claims about competitors or vendors
- Anything said "off the record" or about internal politics

## Writing so substitution reads well
- Write in second person from the start ("your systems"), so the aliases rarely have to do anything.
- Avoid parenthetical internal names, e.g. "agents for broker lines (Atlas)".
- Don't write "your Atlas"; the alias already supplies "your" (the build also collapses "your your").
- After rendering, skim `public/index.html` for "the your", odd capitals, and labels
  that lost their meaning.

## Slide decks
- `--edition client` (default): real customer name, everything private stripped. This is for the customer to present internally. Share it directly; never publish it.
- `--edition public`: aliases applied and leak-checked, like the public HTML.

## Never
- Publish `private/`, `account.json`, `aliases.json` or `sources/`. The account
  folder's `.gitignore` excludes them.
- Weaken the deny list to make a build pass.
