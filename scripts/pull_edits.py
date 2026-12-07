#!/usr/bin/env python3
"""Pull 'Suggest an edit' requests from GitHub into <account_dir>/inbox/ for review.

    python3 pull_edits.py <account_dir>

Reads meta.publish.repo from account.json and lists open issues labeled `edit-request`
whose title starts with "[<page_id> " (as created by the public page's ✎ links).
Each one is written to inbox/edit-request-<number>.md with its author, date and body.
Nothing in account.json or sources/ is touched. The skill's approval gate decides what
gets applied. After approval, move the file into sources/ as
S<n>-<date>-edit-request-<number>.md, then comment on and close the issue (outward-facing,
so confirm with the user first).

Who can submit: anyone with access to open issues on the repo. Use a private repo and add
only the people who should be able to request changes.
"""
import json
import subprocess
import sys
from pathlib import Path


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    d = Path(sys.argv[1]).expanduser().resolve()
    a = json.loads((d / "account.json").read_text(encoding="utf-8"))
    pub = a["meta"].get("publish") or {}
    repo, page = pub.get("repo"), pub.get("page_id", "report")
    if not repo:
        print("No meta.publish.repo set; edit requests aren't enabled for this account.")
        return 1
    out = subprocess.run(
        ["gh", "issue", "list", "--repo", repo, "--label", "edit-request", "--state", "open",
         "--limit", "100", "--json", "number,title,body,author,createdAt,url"],
        capture_output=True, text=True)
    if out.returncode != 0:
        print(out.stderr.strip())
        return 1
    issues = [i for i in json.loads(out.stdout) if i["title"].startswith(f"[{page} ")]
    inbox = d / "inbox"
    inbox.mkdir(exist_ok=True)
    for i in issues:
        f = inbox / f"edit-request-{i['number']}.md"
        f.write_text(
            f"# {i['title']}\n\n- Issue: {i['url']}\n- Requested by: {i['author']['login']}\n"
            f"- Date: {i['createdAt'][:10]}\n\n{i['body']}\n", encoding="utf-8")
        print(f"#{i['number']}  {i['createdAt'][:10]}  @{i['author']['login']}  {i['title']}")
    print(f"{len(issues)} open edit request(s) → {inbox}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
