#!/usr/bin/env python3
"""Pre-delivery validation gate. Run before presenting ANY build to the user.

    python3 validate.py <account_dir>

Three checks, each PASS / WARN / FAIL:

  1. RESPONSE VALIDITY: is what we wrote supported by the sources?
       - every fact has a src, and every src ID exists in sources[]
       - quotes appear (near-)verbatim in the saved source files
       - cross-references resolve (pain IDs, capability IDs, top_pains ≤ 3)
       - modeled/derived figures have assumptions; status/basis values are valid
       - no Challenger/sales vocabulary or pricing in customer-facing fields
       - an independent claim review is recorded (validation_private.response_review)
  2. CORE OFFERINGS: capabilities attached to the exec-summary priorities
       - in the VALIDATED section of references/capability-catalog.md
       - MCP re-verification recorded in validation_private.core (≤ 30 days old)
  3. ADDITIONAL OFFERINGS: every other capability + expansion[]
       - same catalog + MCP-record rules
       - each expansion item tied to a customer signal (src) and capability IDs

Exit 0 = no FAIL. Writes the report to <account_dir>/private/validation.txt.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parent / "references" / "capability-catalog.md"
sys.path.insert(0, str(HERE))
from render import strip_private  # noqa: E402

TODAY = dt.date.today()
MAX_AGE_DAYS = 0          # docs must be re-checked live during THIS build (same day)
STALE_DAYS = 30           # a conclusion whose newest evidence is this much older than the newest source gets flagged
QUIET_DAYS = 21           # no new input for this long → ask the SE for recent calls/emails/meetings
TEXT_EXT = {".txt", ".md", ".eml", ".vtt", ".srt", ".json", ".csv", ".html"}
MEETING_TYPES = {"transcript", "meeting", "call"}
STATUS_OK = {"in-poc", "live", "done", "proposed", "later", "investigating", "open", "in-progress", "resolved"}
BASIS_OK = {"stated", "derived", "modeled", "measure", "tbc"}
BANNED = [r"\bchallenger\b", r"rational drowning", r"\breframe\b", r"\bupsell", r"\bwhitespace\b",
          r"\bpitch\b", r"commercial insight", r"\$\s?\d", r"\blist price\b", r"\bdiscount", r"\bcredits?\b"]
# Don't narrate how the document was built ("built from our discovery call on…").
# Exempt: the appendix's source list and version history, which exist to say exactly that.
PROVENANCE = [r"\bbuilt (from|on) (our|the|a)\b", r"\b(based on|drawn from|compiled from) (our|the) (discovery|working|recent)\b",
              r"\bfrom our (discovery|working) (call|session|meeting)s?\b"]
PROVENANCE_EXEMPT = (".changelog", ".sources")


class Report:
    def __init__(self):
        self.rows = {"1. RESPONSE VALIDITY": [], "2. CORE OFFERINGS": [], "3. ADDITIONAL OFFERINGS": [],
                     "4. RECENCY & RELEVANCE": [], "5. EXEC READABILITY": []}

    def add(self, sec, level, msg):
        self.rows[sec].append((level, msg))

    def text(self):
        out = [f"Validation report — {TODAY.isoformat()}", ""]
        for sec, rows in self.rows.items():
            worst = "FAIL" if any(r[0] == "FAIL" for r in rows) else "WARN" if any(r[0] == "WARN" for r in rows) else "PASS"
            out.append(f"{sec}: {worst}")
            for lvl, msg in rows:
                if lvl != "PASS":
                    out.append(f"   [{lvl}] {msg}")
            passes = sum(1 for r in rows if r[0] == "PASS")
            out.append(f"   ({passes} checks passed)")
            out.append("")
        return "\n".join(out)

    @property
    def failed(self):
        return any(r[0] == "FAIL" for rows in self.rows.values() for r in rows)


def norm(s):
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def catalog_validated():
    """Return {CAP_ID: validated_date} from the Validated section(s) of the catalog."""
    out, cur = {}, None
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        m = re.match(r"##\s+Validated\s*\((\d{4}-\d{2}-\d{2})\)", line)
        if m:
            cur = dt.date.fromisoformat(m.group(1))
            continue
        if line.startswith("## "):
            cur = None
        if cur:
            m = re.match(r"\|\s*(CAP_[A-Z_]+)\s*\|", line)
            if m:
                out[m.group(1)] = cur
    return out


def walk_strings(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


def check_response(a, d, R):
    S = "1. RESPONSE VALIDITY"
    src_ids = {s["id"] for s in a.get("sources", [])}
    # source files on disk
    files, saved = {}, set()
    for sid in src_ids:
        hits = sorted((d / "sources").rglob(f"{sid}-*"))
        if hits:
            saved.add(sid)
            txt = [h for h in hits if h.suffix.lower() in TEXT_EXT]
            if txt:
                files[sid] = norm(txt[0].read_text(encoding="utf-8", errors="ignore"))
    missing = sorted(src_ids - saved)
    if missing:
        R.add(S, "WARN", f"source files not saved in sources/ for {', '.join(missing)}; quotes for those can't be machine-verified")
    else:
        R.add(S, "PASS", "all sources saved")

    def need_src(label, items, key="src"):
        for i, it in enumerate(items):
            ids = it.get(key)
            ids = [ids] if isinstance(ids, str) else (ids or [])
            if not ids:
                R.add(S, "FAIL", f"{label}[{i}] has no source: “{str(it.get('text') or it.get('title') or it.get('lever') or it.get('role'))[:70]}”")
            for x in ids:
                if x not in src_ids:
                    R.add(S, "FAIL", f"{label}[{i}] cites unknown source {x}")
            if ids and all(x in src_ids for x in ids):
                R.add(S, "PASS", label)

    es = a.get("exec_summary", {})
    need_src("exec_summary", [es])
    need_src("exec_summary.stakes", es.get("stakes", []))
    need_src("metrics", a.get("metrics", []))
    need_src("stakeholders", a.get("stakeholders", []))
    need_src("quotes", a.get("quotes", []))
    need_src("current_state.observations", a.get("current_state", {}).get("observations", []))
    need_src("pains", a.get("pains", []))
    need_src("value.levers", a.get("value", {}).get("levers", []))
    need_src("value.assumptions", a.get("value", {}).get("assumptions", []))
    for p in a.get("pains", []):
        need_src(f"pains.{p.get('id')}.evidence", p.get("evidence", []))

    # quotes verbatim (allowing … elisions)
    def check_quote(text, sid, label):
        if sid not in files:
            return
        parts = [norm(x) for x in re.split(r"…|\.\.\.", text.strip('"“”')) if norm(x)]
        bad = [p for p in parts if len(p) > 12 and p not in files[sid]]
        if bad:
            R.add(S, "FAIL", f"{label} not found verbatim in {sid}: “{bad[0][:70]}”")
        else:
            R.add(S, "PASS", f"{label} verbatim")
    for i, q in enumerate(a.get("quotes", [])):
        for sid in q.get("src", []):
            check_quote(q["text"], sid, f"quotes[{i}]")
    for p in a.get("pains", []):
        for e in p.get("evidence", []):
            if e["text"].startswith(('"', "“", "\\\"")):
                check_quote(e["text"], e.get("src"), f"pains.{p['id']} evidence quote")

    # cross-references
    pains = {p["id"] for p in a.get("pains", [])}
    caps = {c["id"] for c in a.get("capabilities", [])}
    tp = es.get("top_pains", [])
    R.add(S, "FAIL" if len(tp) > 3 else "PASS", f"top_pains count = {len(tp)} (max 3)")
    for x in tp:
        if x not in pains:
            R.add(S, "FAIL", f"top_pains references unknown pain {x}")
    refs = []
    for o in a.get("current_state", {}).get("observations", []):
        refs += o.get("pains", [])
    for c in a.get("future_state", {}).get("changes", []):
        refs += c.get("pains", [])
    for s in a.get("journey", {}).get("stages", []):
        refs += s.get("pains", [])
    for x in set(refs) - pains:
        R.add(S, "FAIL", f"unknown pain ID referenced: {x}")
    for p in a.get("pains", []):
        for c in p.get("capabilities", []):
            if c not in caps:
                R.add(S, "FAIL", f"{p['id']} references capability {c} not in account.capabilities")
        if p.get("status") not in STATUS_OK:
            R.add(S, "FAIL", f"{p['id']} has invalid status {p.get('status')}")
    for n in a.get("next_steps", []):
        if n.get("status") not in STATUS_OK:
            R.add(S, "FAIL", f"next step has invalid status: {n['action'][:50]}")
        if n.get("due") and n["due"] != "TBC" and not n.get("src"):
            R.add(S, "WARN", f"next step has a target date but no source (was it agreed?): {n['action'][:60]}")
    for m in a.get("metrics", []) + a.get("value", {}).get("levers", []):
        if m.get("basis") not in BASIS_OK:
            R.add(S, "FAIL", f"invalid basis {m.get('basis')}")
    if any(l.get("basis") in ("modeled", "derived") for l in a.get("value", {}).get("levers", []) + a.get("metrics", [])) \
            and not a.get("value", {}).get("assumptions"):
        R.add(S, "FAIL", "modeled/derived figures present but value.assumptions is empty")

    # customer-facing vocabulary
    pub = strip_private(json.loads(json.dumps(a)))
    for path, s in walk_strings(pub):
        pats = BANNED + ([] if path.startswith(PROVENANCE_EXEMPT) else PROVENANCE)
        for pat in pats:
            if re.search(pat, s, re.I):
                R.add(S, "FAIL", f"customer-facing field {path} contains '{re.search(pat, s, re.I).group(0)}'")
    R.add(S, "PASS", "customer-facing vocabulary scan")

    # claims flagged as unconfirmed must never appear without their qualifier
    for f in (a.get("validation_private", {}).get("response_review", {}) or {}).get("findings", []):
        term, qual = f.get("search"), f.get("qualifier")
        if not term:
            continue
        for path, s_ in walk_strings(pub):
            if re.search(re.escape(term), s_, re.I) and not (qual and re.search(re.escape(qual), s_, re.I)):
                R.add(S, "FAIL", f"unconfirmed claim '{term}' appears without '{qual}' in {path}")

    # independent review recorded
    v = a.get("validation_private", {})
    rr = v.get("response_review")
    if not rr:
        R.add(S, "FAIL", "no independent claim review recorded (validation_private.response_review)")
    else:
        open_issues = [x for x in rr.get("findings", []) if x.get("resolution") in (None, "", "open")]
        R.add(S, "FAIL" if open_issues else "PASS",
              f"claim review on {rr.get('date')}: {len(rr.get('findings', []))} findings, {len(open_issues)} unresolved")


def check_offerings(a, R):
    validated = catalog_validated()
    v = a.get("validation_private", {})
    mcp = {x["capability"]: x for x in v.get("core", []) + v.get("additional", [])}
    pains = {p["id"]: p for p in a.get("pains", [])}
    core = []
    for pid in a.get("exec_summary", {}).get("top_pains", []):
        core += pains.get(pid, {}).get("capabilities", [])
    core = list(dict.fromkeys(core))
    all_caps = [c["id"] for c in a.get("capabilities", [])]
    exp_caps = [c for e in a.get("expansion", []) for c in e.get("capabilities", [])]
    additional = [c for c in dict.fromkeys(all_caps + exp_caps) if c not in core]

    def judge(sec, cap):
        if cap not in validated:
            R.add(sec, "FAIL", f"{cap} is not in the catalog's Validated section — verify with twilio-docs MCP and add it")
            return
        rec = mcp.get(cap)
        if not rec:
            R.add(sec, "FAIL", f"{cap}: no MCP re-verification recorded for this build")
            return
        age = (TODAY - dt.date.fromisoformat(rec["date"])).days
        if rec.get("result") != "pass":
            R.add(sec, "FAIL", f"{cap}: MCP check result '{rec.get('result')}' — {rec.get('note','')}")
        elif age > MAX_AGE_DAYS:
            R.add(sec, "FAIL", f"{cap}: last docs check was {rec['date']} ({age} day(s) ago) — re-verify against live sources during this build")
        else:
            R.add(sec, "PASS", f"{cap} verified {rec['date']}")

    for c in core:
        judge("2. CORE OFFERINGS", c)
    if len(core) > 4:
        R.add("2. CORE OFFERINGS", "WARN", f"{len(core)} core products behind the top priorities — consider narrowing to 2–4")
    for c in additional:
        judge("3. ADDITIONAL OFFERINGS", c)
    exp = a.get("expansion", [])
    if len(exp) > 3:
        R.add("3. ADDITIONAL OFFERINGS", "FAIL", f"{len(exp)} further opportunities (max 3)")
    for e in exp:
        if not e.get("capabilities"):
            R.add("3. ADDITIONAL OFFERINGS", "FAIL", f"expansion '{e['name']}' has no capability IDs")
        if not e.get("src"):
            R.add("3. ADDITIONAL OFFERINGS", "FAIL", f"expansion '{e['name']}' isn't tied to a customer signal (src)")
        else:
            R.add("3. ADDITIONAL OFFERINGS", "PASS", f"expansion '{e['name']}' tied to {e['src']}")


def check_recency(a, d, R):
    S = "4. RECENCY & RELEVANCE"
    srcs = a.get("sources", [])
    ids = {s["id"] for s in srcs}
    dates = {s["id"]: dt.date.fromisoformat(s["date"]) for s in srcs}
    # 1. nothing dropped into sources/ is left unprocessed
    for f in sorted((d / "sources").rglob("*")):
        if f.is_file() and f.name.lower() not in ("readme.md", ".ds_store"):
            m = re.match(r"(S\d+)-", f.name)
            if not m or m.group(1) not in ids:
                R.add(S, "FAIL", f"unregistered input in sources/: {f.relative_to(d)} — ingest it (newest inputs take priority)")
    inbox = d / "inbox"
    if inbox.exists() and any(p.is_file() for p in inbox.rglob("*")):
        R.add(S, "FAIL", "inbox/ has unprocessed items (e.g. edit requests) — review them with the user before presenting")
    if not srcs:
        return
    newest = max(dates.values())
    quiet = (TODAY - newest).days
    R.add(S, "WARN" if quiet > QUIET_DAYS else "PASS",
          f"newest input is {newest} ({quiet} days ago)" + (" — ask for recent calls, emails, meetings or images before presenting" if quiet > QUIET_DAYS else ""))
    # 2. every meeting has an executive call summary
    for s in srcs:
        if s.get("type") in MEETING_TYPES:
            missing = [k for k in ("summary", "attendees", "outcomes") if not s.get(k)]
            R.add(S, "FAIL" if missing else "PASS",
                  f"{s['id']} call overview missing {', '.join(missing)}" if missing else f"{s['id']} call overview present")
    # 3. headline conclusions still supported by recent evidence
    def latest(src_list):
        ds = [dates[x] for x in (src_list or []) if x in dates]
        return max(ds) if ds else None
    pains = {p["id"]: p for p in a.get("pains", [])}
    checks = [(f"top priority {pid}", pains.get(pid, {}).get("src")) for pid in a.get("exec_summary", {}).get("top_pains", [])]
    for label, src in checks:
        l = latest(src)
        if l and (newest - l).days > STALE_DAYS:
            R.add(S, "WARN", f"{label}: newest supporting evidence is {l}, {(newest - l).days} days older than the newest input — re-confirm it still holds")
        elif l:
            R.add(S, "PASS", f"{label} supported as of {l}")
    # 4. the newest input is actually reflected somewhere in the story
    newest_ids = [i for i, x in dates.items() if x == newest]
    blob = json.dumps({k: v for k, v in a.items() if k not in ("sources", "changelog", "validation_private")})
    for i in newest_ids:
        if f'"{i}"' not in blob:
            R.add(S, "WARN", f"newest input {i} isn't cited anywhere in the story — is the narrative still current?")


# Word budgets for customer-facing copy: material a champion forwards to executives.
LIMITS = {"brief": 35, "value_item": 15, "lede": 30,
          "stake": 40, "recommendation": 50, "glance": 20, "journey_cell": 20, "pain_detail": 30,
          "pain_outcome": 25, "metric_label": 14}


def words(t):
    return len(re.sub(r"[*_`]", "", t or "").split())


VOICE_HAZARDS = re.compile(r"\b[Yy]ou (is|has|was|does|runs|sells|wants|holds|pays|needs|uses|owns|calls|plans|keeps|handles)\b|\byou's\b|\bthe customer\b", re.I)


def check_voice(a, R):
    """Customer-facing copy speaks to the customer in second person and never names them."""
    S = "5. EXEC READABILITY"
    m = a.get("meta", {})
    names = [n for n in [m.get("customer"), m.get("customer_short")] + m.get("customer_aliases", []) if n]
    pat = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b", re.I) if names else None
    pub = strip_private(json.loads(json.dumps(a)))
    bad = 0
    for path, t in walk_strings(pub):
        if path.startswith((".meta.slug", ".meta.customer", ".meta.prepared_for", ".validation")):
            continue
        if pat and pat.search(t):
            bad += 1
            if bad <= 25:
                R.add(S, "FAIL", f"{path} names the customer ('{pat.search(t).group(0)}'); write it as you/your")
        h = VOICE_HAZARDS.search(t)
        if h:
            R.add(S, "FAIL", f"{path}: '{h.group(0)}': use you/your with correct grammar")
    if bad > 25:
        R.add(S, "FAIL", f"…and {bad - 25} more fields name the customer")
    if not bad:
        R.add(S, "PASS", "customer-facing copy is in second person")


def check_readability(a, R):
    S = "5. EXEC READABILITY"
    def limit(label, text, key):
        n = words(text)
        if n > LIMITS[key]:
            R.add(S, "FAIL", f"{label}: {n} words (max {LIMITS[key]}) — tighten it")
        else:
            R.add(S, "PASS", label)
    es = a.get("exec_summary", {})
    b = es.get("brief") or {}
    for k, lab in [("problem", "The problem"), ("solving_for", "What we're solving for"), ("customer_impact", "Why your customers care")]:
        item = b.get(k)
        if not item or not item.get("text"):
            R.add(S, "FAIL", f"exec brief missing '{lab}' (exec_summary.brief.{k})")
            continue
        limit(f"brief: {lab}", item["text"], "brief")
        if not item.get("src"):
            R.add(S, "FAIL", f"brief: {lab} has no source")
    vals = b.get("value") or []
    if not 2 <= len(vals) <= 3:
        R.add(S, "FAIL", f"brief: The value needs 2–3 items (has {len(vals)})")
    for i, v in enumerate(vals):
        limit(f"brief: value item {i+1}", v.get("text"), "value_item")
        if not v.get("src"):
            R.add(S, "FAIL", f"brief: value item {i+1} has no source")
    # plain language: no product names in the problem / why-customers-care answers
    names = [c["name"].split(" (")[0] for c in a.get("capabilities", [])] + ["Twilio"]
    for k in ("problem", "customer_impact"):
        t = (b.get(k) or {}).get("text", "")
        hit = [n for n in names if n and n.lower() in t.lower()]
        if hit:
            R.add(S, "WARN", f"brief: '{k}' mentions {', '.join(hit)} — keep it in the customer's terms, not product names")
    for path, t in [("exec_summary.lede", es.get("lede")), ("current_state.lede", a.get("current_state", {}).get("lede")),
                    ("future_state.lede", a.get("future_state", {}).get("lede")), ("value.lede", a.get("value", {}).get("lede")),
                    ("map_lede", a.get("map_lede")), ("roadmap_lede", a.get("roadmap_lede")), ("next_lede", a.get("next_lede")),
                    ("journey.lede", (a.get("journey") or {}).get("lede"))]:
        if t:
            limit(path, t, "lede")
    for i, st in enumerate(es.get("stakes", [])):
        limit(f"stake {i+1}", st.get("text"), "stake")
    limit("recommendation", es.get("recommendation"), "recommendation")
    for sec in ("current_state", "future_state"):
        g = a.get(sec, {}).get("glance") or []
        if not 3 <= len(g) <= 5:
            R.add(S, "FAIL", f"{sec}.glance needs 3–5 'at a glance' bullets (has {len(g)})")
        for i, x in enumerate(g):
            limit(f"{sec}.glance[{i}]", x.get("text"), "glance")
            if not x.get("src"):
                R.add(S, "FAIL", f"{sec}.glance[{i}] has no source")
    for st in (a.get("journey") or {}).get("stages", []):
        limit(f"journey '{st.get('stage')}' today", st.get("today"), "journey_cell")
        limit(f"journey '{st.get('stage')}' future", st.get("future"), "journey_cell")
    pains = {p["id"]: p for p in a.get("pains", [])}
    for pid in es.get("top_pains", []):
        p = pains.get(pid, {})
        limit(f"{pid} detail", p.get("detail"), "pain_detail")
        limit(f"{pid} outcome", p.get("outcome"), "pain_outcome")
    for m in a.get("metrics", []):
        limit(f"metric '{m.get('value')}' label", m.get("label"), "metric_label")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    d = Path(sys.argv[1]).expanduser().resolve()
    a = json.loads((d / "account.json").read_text(encoding="utf-8"))
    R = Report()
    check_response(a, d, R)
    check_offerings(a, R)
    check_recency(a, d, R)
    check_readability(a, R)
    check_voice(a, R)
    txt = R.text()
    (d / "private").mkdir(exist_ok=True)
    (d / "private" / "validation.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print("RESULT:", "FAIL — fix before presenting" if R.failed else "PASS — OK to present")
    return 1 if R.failed else 0


if __name__ == "__main__":
    sys.exit(main())
