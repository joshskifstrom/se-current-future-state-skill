# se-current-future-state: a Claude Code skill for Twilio SEs

This skill turns discovery inputs (call transcripts, notes, emails, images) into a
current-state and future-state architecture and value story. The output is something
your champion can forward to their executives:

- **Branded HTML** in two versions: a private one for the account team, and an anonymized
  public one that's safe for GitHub Pages. It prints to PDF and works on phones.
- **A Google Slides–ready deck** (.pptx) the customer can present internally.
- **A validation gate** before anything is shared. It checks claims against the sources,
  re-checks Twilio facts against the live docs, enforces recency and readability limits,
  and runs a leak check on the public version.

## Requirements (macOS)

- [Claude Code](https://claude.com/claude-code): the terminal or the VS Code extension
- The **Twilio developer kit** plugin (validation uses its Twilio docs tool)
- Python 3 and Google Chrome
- Optional: the GitHub CLI (`gh`), for publishing to GitHub Pages

## Install (about 2 minutes)

1. Download the skill into your Claude Code skills folder:
   ```
   git clone https://github.com/joshskifstrom/se-current-future-state-skill ~/.claude/skills/se-current-future-state
   ```
2. Run the setup script:
   ```
   ~/.claude/skills/se-current-future-state/setup.sh
   ```
3. In Claude Code, install the Twilio plugin if setup says it's missing:
   ```
   /plugin install twilio-developer-kit@claude-plugins-official
   ```
   Then restart Claude Code.

## Try it

A fictional demo call is included (`assets/demo/`). In Claude Code, type:

```
/se-current-future-state build a current and future state for a demo account called northwind, using ~/.claude/skills/se-current-future-state/assets/demo/S1-2026-12-01-demo-discovery-call.txt
```

The skill walks you through it. When it finishes, it gives you clickable links that open
the report in your browser (on `http://127.0.0.1:8765`, visible only on your computer).

For a real account, paste or attach your call transcripts and say what you want, for
example: "build a current and future state for <customer> from these calls". Reports are
saved in `~/dev/customers/<customer>/`, which stays on your machine.

## Update

```
git -C ~/.claude/skills/se-current-future-state pull
```

## Good to know

- **Only `public/index.html` is ever meant to be published.** The private version, the
  account data and the source transcripts stay on your Mac.
- When you add new calls to an existing account, the skill shows you a short change plan
  and waits for your approval before editing anything.
- See `SKILL.md` for the full workflow and `references/` for the rules it follows.
