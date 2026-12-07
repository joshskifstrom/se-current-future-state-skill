#!/usr/bin/env python3
"""Leak scanner for the PUBLIC report.

Fails (exit 1) if the rendered HTML contains any customer-identifying term from
aliases.json (replacement `find` values + `deny` list), any email address, or
any phone-number-shaped string.

Usage:
    python3 check_public.py <public/index.html> <aliases.json>
"""
import json
import re
import sys
from pathlib import Path

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?<![\d\w])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\d])"
    r"|(?<![\d\w])\+1\d{10}(?!\d)|(?<![\d\w.])\d{10}(?![\d.])"
)


def load_terms(aliases: dict) -> list[str]:
    terms = [r["find"] for r in aliases.get("replacements", [])]
    terms += aliases.get("deny", [])
    # de-dupe, longest first so context snippets show the most specific hit
    return sorted(set(t for t in terms if t.strip()), key=len, reverse=True)


def scan(text: str, aliases: dict) -> list[tuple[str, str]]:
    """Return a list of (what, context) findings. Empty list == clean."""
    # Ignore the <script>/<style> blocks and URLs in href/src attributes;
    # they hold library code, not customer content.
    body = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    body = re.sub(r"<script src=[^>]*></script>", " ", body)
    body = re.sub(r'(?:href|src)="[^"]*"', " ", body)
    findings = []
    for term in load_terms(aliases):
        pat = re.compile(r"(?<![\w])" + re.escape(term) + r"(?![\w])", re.I)
        for m in pat.finditer(body):
            findings.append((f"term '{term}'", _ctx(body, m)))
    for m in EMAIL_RE.finditer(body):
        findings.append(("email", _ctx(body, m)))
    for m in PHONE_RE.finditer(body):
        findings.append(("phone number", _ctx(body, m)))
    return findings


def _ctx(s: str, m: re.Match, pad: int = 40) -> str:
    a, b = max(0, m.start() - pad), min(len(s), m.end() + pad)
    return re.sub(r"\s+", " ", s[a:b]).strip()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    html = Path(sys.argv[1]).read_text(encoding="utf-8")
    aliases = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    findings = scan(html, aliases)
    if not findings:
        print("PUBLIC CHECK PASSED — no identifying terms, emails or phone numbers found.")
        return 0
    print(f"PUBLIC CHECK FAILED — {len(findings)} finding(s):")
    for what, ctx in findings:
        print(f"  - {what}: …{ctx}…")
    return 1


if __name__ == "__main__":
    sys.exit(main())
