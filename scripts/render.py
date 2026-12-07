#!/usr/bin/env python3
"""Render an account's current/future-state report.

    python3 render.py <account_dir>          # build private + public HTML
    python3 render.py --init <account_dir>   # scaffold a new account folder

<account_dir>/account.json  — single source of truth (real names allowed)
<account_dir>/aliases.json  — anonymization map + deny list for the public build

Outputs:
    <account_dir>/private/index.html   real names + account-team notes (never publish)
    <account_dir>/public/index.html    anonymized; written ONLY if the leak check passes
                                       (otherwise public/index.BLOCKED.html + exit 1)

Privacy rules applied to the public build:
    * any object with "private": true is dropped
    * any key ending in "_private" is dropped
    * the "account_notes" section is dropped
    * alias replacements are applied to every string
    * check_public.scan() must return zero findings
"""
import copy
import hashlib
import subprocess
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
TEMPLATE = SKILL_DIR / "assets" / "template.html"
sys.path.insert(0, str(HERE))
from check_public import scan  # noqa: E402

# ----------------------------------------------------------------- privacy ---

# Whole sections that never leave the private build. "What we heard" (stakeholder
# priorities + quotes) reads as sales intelligence to a customer audience.
PRIVATE_ONLY_KEYS = {"account_notes", "stakeholders", "quotes", "heard_lede"}

SHARED_SECTIONS = [("summary", "Summary"), ("current", "Current state"), ("future", "Future state"),
                   ("journey", "Experience"), ("map", "Capability map"), ("value", "Value"),
                   ("roadmap", "Roadmap"), ("next", "Next steps"), ("progress", "Progress"),
                   ("appendix", "Appendix")]
MEETING_TYPES = {"transcript", "meeting", "call"}

# Second-person voice: the report speaks to the customer ("you", "your"), never names them.
YOUR_SYSTEMS = "Your systems"            # diagram legend for customer-owned components
YOUR_TEAM = "Your team"                  # attendee group label in Progress to date
SIDE_LABEL = {"Customer": "You", "Twilio": "Twilio", "Joint": "Joint"}   # mutual action plan owners


def section_numbers(acct):
    """Sequential section numbers for the shared (customer-facing) sections; same in every build."""
    def present(i):
        if i == "journey":
            return bool((acct.get("journey") or {}).get("stages"))
        if i == "progress":
            return any(s.get("summary") for s in acct.get("sources", []))
        return True
    ids = [i for i, _ in SHARED_SECTIONS if present(i)]
    return {i: f"{n:02d}" for n, i in enumerate(ids, 1)}


def read_guide(nums):
    g = f"**Leaders:** Section {nums['summary']} is a five-minute read."
    g += f" **Program owners:** value, roadmap and next steps are in Sections {nums['value']}–{nums['next']}."
    g += f" **Engineers:** architecture detail is in Sections {nums['current']}–{nums['future']} and the capability map in {nums['map']}."
    return g


def strip_private(obj):
    if isinstance(obj, dict):
        if obj.get("private") is True:
            return None
        out = {}
        for k, v in obj.items():
            if k.endswith("_private") or k in PRIVATE_ONLY_KEYS:
                continue
            s = strip_private(v)
            if s is not None:
                out[k] = s
        return out
    if isinstance(obj, list):
        return [x for x in (strip_private(i) for i in obj) if x is not None]
    return obj


def _compile_aliases(aliases):
    reps = aliases.get("replacements", [])
    reps = sorted(reps, key=lambda r: len(r["find"]), reverse=True)
    out = []
    for r in reps:
        flags = re.I if r.get("ignore_case") else 0
        pat = re.compile(r"(?<![\w])" + re.escape(r["find"]) + r"(?![\w])", flags)
        out.append((pat, r["replace"]))
    return out


SENTENCE_START = set(".!?>\n[\"|*")


def _sub_one(s, pat, repl):
    def f(m):
        before = s[: m.start()].rstrip(" ")
        if repl[:1].islower() and (before == "" or before[-1] in SENTENCE_START):
            return repl[0].upper() + repl[1:]
        return repl
    return pat.sub(f, s)


def apply_aliases(obj, compiled):
    if isinstance(obj, dict):
        return {k: apply_aliases(v, compiled) for k, v in obj.items()}
    if isinstance(obj, list):
        return [apply_aliases(v, compiled) for v in obj]
    if isinstance(obj, str):
        s = obj
        for pat, repl in compiled:
            s = _sub_one(s, pat, repl)
        s = re.sub(r"\b([Tt]he) the\b", r"\1", s)  # "the the outreach agent"
        s = re.sub(r"\b([Yy]our) your\b", r"\1", s)            # "your Atlas" → "your your outreach agent"
        s = re.sub(r"\b([Tt])he your\b", lambda m: "Your" if m.group(1) == "T" else "your", s)
        s = re.sub(r"\b([Oo]n|[Ff]or|[Tt]o|[Ww]ith|[Ii]n) the you\b", r"\1 you", s)
        s = re.sub(r"\b([Aa]) the\b", r"\1", s)
        return s
    return obj

# ------------------------------------------------------------ html helpers ---

def esc(s):
    return html.escape(str(s), quote=True)


def fmt(s):
    """Escape, then allow **bold** and `code`."""
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


def fmt_em(s):
    """Like fmt but _underscored_ text becomes the red emphasis (headlines only)."""
    s = fmt(s)
    return re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"<em>\1</em>", s)


BASIS = {
    "stated": ("Stated", "b-stated", "Stated by your team in discovery"),
    "derived": ("Derived", "b-derived", "Calculated from figures your team shared"),
    "modeled": ("Modeled", "b-modeled", "Estimate — see assumptions"),
    "tbc": ("TBC", "b-tbc", "To be confirmed"),
    "measure": ("To measure", "b-tbc", "Will be measured during the POC"),
}
STATUS = {
    "in-poc": ("In POC", "s-poc"), "live": ("Live", "s-done"), "done": ("Done", "s-done"),
    "proposed": ("Proposed", "s-prop"), "later": ("Later", "s-later"),
    "investigating": ("Investigating", "s-inv"), "open": ("Open", "s-open"),
    "in-progress": ("In progress", "s-poc"), "resolved": ("Resolved", "s-done"),
}


def badge(basis):
    label, cls, tip = BASIS.get(basis, (basis, "b-tbc", ""))
    return f'<span class="badge {cls}" title="{esc(tip)}">{esc(label)}</span>'


def status(st):
    label, cls = STATUS.get(st, (st, "s-open"))
    return f'<span class="pill {cls}">{esc(label)}</span>'


class Ctx:
    def __init__(self, acct):
        self.a = acct
        self.sources = {s["id"]: s for s in acct.get("sources", [])}
        self.caps = {c["id"]: c for c in acct.get("capabilities", [])}
        self.pains = {p["id"]: p for p in acct.get("pains", [])}
        self.num = section_numbers(acct)

    def src(self, ids):
        if not ids:
            return ""
        if isinstance(ids, str):
            ids = [ids]
        out = []
        for i in ids:
            s = self.sources.get(i)
            tip = f'{s["date"]} — {s["title"]}' if s else i
            out.append(f'<a class="src" href="#sources" title="{esc(tip)}">{esc(i)}</a>')
        return "".join(out)

    def cap_chips(self, ids):
        chips = []
        for i in ids or []:
            c = self.caps.get(i)
            name = c["name"] if c else i
            chips.append(f'<a class="chip" href="#cap-{esc(i)}">{esc(name)}</a>')
        return " ".join(chips)

    def pain_tags(self, ids):
        return " ".join(f'<span class="ptag">{esc(i)}</span>' for i in ids or [])


CLASSDEFS = """
classDef twilio fill:#FDE8EB,stroke:#F22F46,stroke-width:1.5px,color:#121C2D;
classDef cust fill:#000D25,stroke:#000D25,color:#FFFFFF;
classDef third fill:#EEF0F4,stroke:#9AA3B5,color:#121C2D;
classDef new stroke:#F22F46,stroke-width:3.5px;
classDef pain stroke:#F22F46,stroke-width:3px,stroke-dasharray:6 4;
classDef removed fill:#FFFFFF,stroke:#9AA3B5,stroke-dasharray:4 4,color:#9AA3B5;
classDef tbc fill:#FFF6DB,stroke:#D9A400,stroke-dasharray:4 3,color:#121C2D;
"""

LEGEND = (
    '<div class="legend">'
    '<span><i style="background:#FDE8EB;border:1.5px solid #F22F46"></i>Twilio</span>'
    '<span><i style="background:#000D25"></i>{cust}</span>'
    '<span><i style="background:#EEF0F4;border:1px solid #9AA3B5"></i>Third party</span>'
    '{extra}</div>'
)


def mermaid(code, caption=None, legend_extra="", cust_label="Customer"):
    code = code.strip()
    if code.startswith(("flowchart", "graph")):
        code += "\n" + CLASSDEFS
    cap = f'<figcaption>{fmt(caption)}</figcaption>' if caption else ""
    leg = LEGEND.format(cust=esc(cust_label), extra=legend_extra) if code.startswith(("flowchart", "graph")) else ""
    swipe = '<div class="swipe">Swipe sideways to see the whole diagram →</div>'
    return f'<figure class="diagram"><pre class="mermaid">{esc(code)}</pre>{swipe}{leg}{cap}</figure>'


def section(sid, num, eyebrow, title, lede, inner, extra_cls=""):
    lede_html = f'<p class="lede">{fmt(lede)}</p>' if lede else ""
    return (
        f'<section class="sec {extra_cls}" id="{sid}"><div class="wrap">'
        f'<div class="eyebrow">{esc(num)} // {esc(eyebrow)}</div>'
        f'<h2>{fmt(title)}</h2>{lede_html}{inner}</div></section>'
    )


def ul(items, cls="list"):
    return f'<ul class="{cls}">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"

# --------------------------------------------------------------- sections ---

def sec_summary(c):
    a = c.a
    es = a["exec_summary"]
    stats = "".join(
        f'<div class="stat card"><div class="num">{esc(m["value"])}</div>'
        f'<div class="lbl">{fmt(m["label"])}</div>'
        f'<div class="meta">{badge(m.get("basis","stated"))}{c.src(m.get("src"))}</div></div>'
        for m in a.get("metrics", [])
    )
    stakes = ul([f'{fmt(s["text"])}{c.src(s.get("src"))}' for s in es.get("stakes", [])], "stakes")
    tops = ""
    for pid in es.get("top_pains", []):
        p = c.pains.get(pid)
        if not p:
            continue
        tops += (
            '<div class="move card">'
            f'<div class="move-h"><span class="ptag">{esc(pid)}</span> {fmt(p["title"])}</div>'
            f'<p class="muted">{fmt(p["detail"])}{c.src(p.get("src"))}</p>'
            f'<div class="arrow">↓</div><div class="caps">{c.cap_chips(p.get("capabilities"))}</div>'
            f'<div class="outcome"><span class="eyebrow sm">Outcome</span>{fmt(p["outcome"])}</div>'
            "</div>"
        )
    b = es.get("brief") or {}
    def block(key, label, cls=""):
        item = b.get(key)
        if not item:
            return ""
        if isinstance(item, list):   # the value block: short bullets with stated/estimate badges
            body = ul([f'{fmt(x["text"])} {badge(x.get("basis", "stated"))}{c.src(x.get("src"))}' for x in item], "list value-list")
        else:
            body = f'<p>{fmt(item["text"])}{c.src(item.get("src"))}</p>'
        return f'<div class="brief-card card {cls}"><div class="eyebrow sm">{esc(label)}</div>{body}</div>'
    brief = (block("problem", "The problem") + block("solving_for", "What we're solving for")
             + block("value", "The value") + block("customer_impact", "Why your customers care", "impact"))
    legacy = ("" if brief else
              f'<h3>Where things stand</h3><p class="body">{fmt(es.get("situation",""))}{c.src(es.get("src"))}</p>')
    inner = (
        (f'<div class="grid g2 brief">{brief}</div>' if brief else "")
        + (f'<div class="grid g4 stats">{stats}</div>' if stats else "")
        + legacy
        + f'<h3>The cost of standing still</h3>{stakes}'
        + f'<h3>Three priorities, three moves</h3><div class="grid g3">{tops}</div>'
        + f'<div class="reco"><div class="eyebrow">Our recommendation</div><p>{fmt(es["recommendation"])}</p></div>'
    )
    return section("summary", c.num["summary"], "Executive summary", a["meta"].get("summary_title", "Executive summary"),
                   es.get("lede"), inner, "first")


def sec_heard(c):
    a = c.a
    cards = ""
    for s in a.get("stakeholders", []):
        name = f'<div class="who-name">{esc(s["name_private"])}</div>' if s.get("name_private") else ""
        cards += (
            f'<div class="card who"><div class="who-role">{esc(s["role"])}</div>{name}'
            + ul([fmt(p) for p in s.get("priorities", [])])
            + f'<div class="meta">{c.src(s.get("src"))}</div></div>'
        )
    quotes = "".join(
        f'<blockquote class="quote"><p>“{fmt(q["text"])}”</p>'
        f'<cite>— {esc(q["role"])}{c.src(q.get("src"))}</cite></blockquote>'
        for q in a.get("quotes", [])
    )
    inner = f'<div class="grid g3">{cards}</div><h3>In their words</h3><div class="grid g2">{quotes}</div>'
    if not cards and not quotes:
        return ""
    return section("heard", "★", "Account team only · What we heard", "What matters to each team",
                   a.get("heard_lede"), inner, "private-only")


def glance(items, c):
    """'At a glance' bullets: the scannable version of a section."""
    if not items:
        return ""
    return '<div class="glance">' + ul([f'{fmt(x["text"])}{c.src(x.get("src"))}' for x in items], "list") + "</div>"


def tech_detail(paras, label="Technical detail"):
    """Long-form narrative, folded away for readers who want it (printed expanded)."""
    if not paras:
        return ""
    body = "".join(f'<p class="body">{fmt(p)}</p>' for p in paras)
    return f'<details class="detail"><summary>{esc(label)}</summary>{body}</details>'


def journey_strip(c):
    """Today → future, one line per moment. Folded into the current state."""
    j = c.a.get("journey") or {}
    stages = j.get("stages") or []
    if not stages:
        return ""
    def today(t):
        return "Not offered today" if (t or "").strip().lower() in ("", "n/a", "na", "none", "-") else t
    rows = "".join(
        f'<tr><td><strong>{fmt(s["stage"])}</strong></td><td class="today">{fmt(today(s.get("today")))}</td>'
        f'<td class="future">{fmt(s["future"])}</td></tr>'
        for s in stages)
    table = ('<table class="journey"><thead><tr><th style="width:20%">Moment</th><th>Today</th>'
             f'<th>With the future state</th></tr></thead><tbody>{rows}</tbody></table>')
    return section("journey", c.num["journey"], "Experience", j.get("title") or "The experience, today and tomorrow",
                   j.get("lede"), table)


def sec_current(c):
    cs = c.a["current_state"]
    obs = "".join(
        f'<tr><td>{c.pain_tags(o.get("pains"))}</td><td>{fmt(o["text"])}{c.src(o.get("src"))}</td></tr>'
        for o in cs.get("observations", [])
    )
    extra = ('<span><i style="background:#fff;border:3px dashed #F22F46"></i>Pain point</span>'
             '<span><i style="background:#FFF6DB;border:1px dashed #D9A400"></i>To be confirmed</span>')
    paras = cs.get("narrative", [])
    inner = (
        (glance(cs.get("glance"), c) or "".join(f'<p class="body">{fmt(p)}</p>' for p in paras))
        + mermaid(cs["diagram"], cs.get("caption"), extra, YOUR_SYSTEMS)
        + f'<h3>What we observed</h3><table><thead><tr><th style="width:110px">Pain</th><th>Observation</th></tr></thead><tbody>{obs}</tbody></table>'
        + (tech_detail(paras) if cs.get("glance") else "")
    )
    return section("current", c.num["current"], "Current state", cs.get("title", "How it works today"), cs.get("lede"), inner)


def sec_future(c):
    fs = c.a["future_state"]
    rows = "".join(
        f'<tr><td><strong>{fmt(r["area"])}</strong></td><td>{fmt(r["today"])}</td><td>{fmt(r["future"])}</td>'
        f'<td>{fmt(r["why"])} {c.pain_tags(r.get("pains"))}</td></tr>'
        for r in fs.get("changes", [])
    )
    extra = '<span><i style="background:#FDE8EB;border:3px solid #F22F46"></i>New or changed</span>'
    seq = mermaid(fs["sequence"], fs.get("sequence_caption")) if fs.get("sequence") else ""
    paras = fs.get("narrative", [])
    inner = (
        (glance(fs.get("glance"), c) or "".join(f'<p class="body">{fmt(p)}</p>' for p in paras))
        + mermaid(fs["diagram"], fs.get("caption"), extra, YOUR_SYSTEMS)
        + '<h3>What changes</h3><table><thead><tr><th style="width:15%">Area</th><th>Today</th>'
        + f'<th>Future state</th><th style="width:30%">Why it matters</th></tr></thead><tbody>{rows}</tbody></table>'
        + (f'<h3>{fmt(fs.get("sequence_title","How a call flows"))}</h3>{seq}' if seq else "")
        + (tech_detail(paras) if fs.get("glance") else "")
    )
    return section("future", c.num["future"], "Future state", fs.get("title", "Where this goes"), fs.get("lede"), inner)


def sec_map(c):
    rows = ""
    for p in c.a.get("pains", []):
        ev = "<br>".join(f'{fmt(e["text"])}{c.src(e.get("src"))}' for e in p.get("evidence", []))
        rows += (
            f'<tr><td><span class="ptag">{esc(p["id"])}</span></td><td><strong>{fmt(p["title"])}</strong>'
            f'<div class="muted sm">{fmt(p.get("impact",""))}</div></td><td class="sm">{ev}</td>'
            f'<td>{c.cap_chips(p.get("capabilities"))}</td><td>{fmt(p["outcome"])}</td><td>{status(p.get("status","proposed"))}</td></tr>'
        )
    inner = ('<table class="map"><thead><tr><th>#</th><th style="width:20%">Challenge</th><th style="width:24%">What we heard</th>'
             f'<th style="width:18%">Twilio capability</th><th>Outcome</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table>')
    return section("map", c.num["map"], "Challenges → capabilities", "Every recommendation traces to a stated challenge",
                   c.a.get("map_lede"), inner)


def sec_value(c):
    v = c.a.get("value", {})
    rows = "".join(
        f'<tr><td><strong>{fmt(l["lever"])}</strong></td><td>{fmt(l["today"])}</td><td>{fmt(l["future"])}</td>'
        f'<td>{fmt(l["measure"])}</td><td>{badge(l.get("basis","modeled"))}{c.src(l.get("src"))}</td></tr>'
        for l in v.get("levers", [])
    )
    assum = ul([f'{fmt(x["text"])}{c.src(x.get("src"))}' for x in v.get("assumptions", [])])
    bench = ""
    if v.get("benchmarks"):
        bench = "<h3>Public benchmarks</h3>" + ul([
            f'{fmt(b["text"])} <a class="ext" href="{esc(b["url"])}">{esc(b["source"])}</a>' for b in v["benchmarks"]])
    inner = (
        '<div class="key">' + " ".join(badge(k) for k in ["stated", "derived", "modeled", "measure"]) + "</div>"
        '<table><thead><tr><th style="width:18%">Value lever</th><th>Today</th><th>Future state</th>'
        f'<th>How we will measure it</th><th style="width:110px">Basis</th></tr></thead><tbody>{rows}</tbody></table>'
        f'<h3>Assumptions</h3>{assum}{bench}'
    )
    return section("value", c.num["value"], "Value", v.get("title", "How we'll know it's working"), v.get("lede"), inner)


def sec_roadmap(c):
    cols = ""
    for i, ph in enumerate(c.a.get("roadmap", []), 1):
        cols += (
            f'<div class="phase card"><div class="eyebrow">Phase {i} · {esc(ph["window"])}</div>'
            f'<h4>{fmt(ph["name"])}</h4><p class="muted">{fmt(ph["goal"])}</p>'
            + ul([fmt(x) for x in ph.get("items", [])])
            + '<div class="exit"><span class="eyebrow sm">Exit criteria</span>'
            + ul([fmt(x) for x in ph.get("exit", [])]) + "</div>"
            + f'<div class="meta">{status(ph.get("status","proposed"))}</div></div>'
        )
    return section("roadmap", c.num["roadmap"], "Roadmap", c.a.get("roadmap_title", "A phased path"),
                   c.a.get("roadmap_lede"), f'<div class="grid g{min(4, max(2, len(c.a.get("roadmap", []))))} phases">{cols}</div>')


def sec_next(c):
    rows = "".join(
        f'<tr><td>{fmt(n["action"])}</td><td><span class="side side-{esc(n["side"].lower())}">{esc(SIDE_LABEL.get(n["side"], n["side"]))}</span> '
        f'{esc(n.get("owner",""))}</td><td>{esc(n.get("due","TBC"))}</td><td>{status(n.get("status","open"))}</td></tr>'
        for n in c.a.get("next_steps", [])
    )
    inner = ('<table><thead><tr><th>Action</th><th style="width:26%">Owner</th><th style="width:13%">Target</th>'
             f'<th style="width:12%">Status</th></tr></thead><tbody>{rows}</tbody></table>')
    return section("next", c.num["next"], "Next steps", "Mutual action plan", c.a.get("next_lede"), inner)


def sec_progress(c):
    """Past calls overview for executives: newest first, with attendees by role and outcomes."""
    calls = [s for s in c.a.get("sources", []) if s.get("summary")]
    if not calls:
        return ""
    calls.sort(key=lambda s: s["date"], reverse=True)
    cust = YOUR_TEAM
    orgs = {"customer": cust, "twilio": "Twilio", "partner": "Partner"}
    cards = ""
    for s in calls:
        groups = {}
        for p in s.get("attendees", []):
            who = esc(p["role"])
            if p.get("name_private"):
                who = f'{esc(p["name_private"])} <span class="muted">({esc(p["role"])})</span>'
            groups.setdefault(orgs.get(p.get("org", "customer"), p.get("org", "")), []).append(who)
        att = "".join(f'<div><span class="org">{esc(o)}</span> {", ".join(w)}</div>' for o, w in groups.items())
        outs = "".join(f"<li>{fmt(o)}</li>" for o in s.get("outcomes", []))
        cards += (
            f'<article class="call card"><div class="call-date"><span class="eyebrow">{esc(s["date"])}</span>'
            f'<span class="sid">{esc(s["id"])}</span></div><div class="call-body"><h4>{fmt(s["title"])}</h4>'
            f'<div class="attendees">{att}</div><p>{fmt(s["summary"])}</p>'
            + (f'<div class="eyebrow sm">Outcomes</div><ul class="outcomes">{outs}</ul>' if outs else "")
            + "</div></article>"
        )
    first, last = min(x["date"] for x in calls), max(x["date"] for x in calls)
    lede = c.a.get("progress_lede") or (f"1 session on {first}." if len(calls) == 1 else f"{len(calls)} sessions between {first} and {last}, newest first.")
    return section("progress", c.num["progress"], "Progress to date", "Past calls overview", lede,
                   f'<div class="timeline">{cards}</div>')


def stack_tables(body):
    """Add data-label attributes so tables collapse into labeled cards on phones."""
    def one(m):
        t = m.group(0)
        heads = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)]
        if not heads:
            return t
        def row(rm):
            i = [-1]
            def cell(cm):
                i[0] += 1
                lab = heads[i[0]] if i[0] < len(heads) else ""
                return f'<td data-label="{esc(lab)}"' + cm.group(1)
            return re.sub(r"<td(?![\w-])([^>]*)", cell, rm.group(0))
        t = re.sub(r"<tr>.*?</tr>", row, t, flags=re.S)
        return t.replace("<table", '<table data-stack="1"', 1)
    return re.sub(r"<table[^>]*>.*?</table>", one, body, flags=re.S)


def add_edit_links(body, acct):
    """Public build only: a 'Suggest an edit' link per section that opens a pre-filled GitHub issue."""
    pub = acct["meta"].get("publish") or {}
    repo = pub.get("repo")
    if not (repo and pub.get("edit_requests")):
        return body
    page = pub.get("page_id", "report")
    ver = acct["meta"].get("version", "1")
    labels = dict(SHARED_SECTIONS)
    def inject(m):
        sid = m.group(2)
        q = urllib.parse.urlencode({
            "labels": "edit-request",
            "title": f"[{page} v{ver}] {labels.get(sid, sid)}: ",
            "body": f"Section: {labels.get(sid, sid)} (#{sid})\nVersion: v{ver}\n\n**What should change?**\n\n\n"
                    f"**Why? (source: recent call, email, meeting, document)**\n\n"})
        return m.group(1) + f'<a class="suggest noprint" href="https://github.com/{repo}/issues/new?{q}">✎ Suggest an edit</a>'
    return re.sub(r'(<section class="sec[^"]*" id="([a-z]+)"><div class="wrap">)', inject, body)


def sec_appendix(c):
    a = c.a
    # A. open questions grouped by who to ask
    groups = {}
    for q in a.get("open_questions", []):
        groups.setdefault(q["ask"], []).append(q)
    oq = ""
    for who, qs in groups.items():
        items = []
        for q in qs:
            ans = f'<div class="answer">Answer: {fmt(q["answer"])}</div>' if q.get("answer") else ""
            items.append(f'{status(q.get("status","open"))} {fmt(q["q"])} <span class="muted sm">— {fmt(q.get("why",""))}</span>{ans}')
        oq += f'<div class="card"><div class="who-role">Ask: {esc(who)}</div>{ul(items)}</div>'
    # B. expansion
    exp = "".join(
        f'<div class="card"><h4>{fmt(e["name"])}</h4><p class="muted">{fmt(e["when"])}</p></div>'
        for e in a.get("expansion", [])
    )
    # C. capabilities glossary
    caps = "".join(
        f'<tr id="cap-{esc(cp["id"])}"><td><strong>{esc(cp["name"])}</strong></td><td>{fmt(cp["what"])}</td>'
        f'<td><a class="ext" href="{esc(cp["docs"])}">Docs</a></td></tr>'
        for cp in a.get("capabilities", [])
    )
    # D. sources + changelog
    srcs = "".join(
        f'<tr><td><strong>{esc(s["id"])}</strong></td><td>{esc(s["date"])}</td><td>{fmt(s["title"])}'
        + (f'<div class="muted sm">{fmt(s["participants_private"])}</div>' if s.get("participants_private") else "")
        + "</td></tr>"
        for s in a.get("sources", [])
    )
    log = "".join(
        f'<tr><td>v{esc(l["version"])}</td><td>{esc(l["date"])}</td><td>{fmt(l["summary"])}</td></tr>'
        for l in a.get("changelog", [])
    )
    inner = (
        f'<h3 id="questions">A. Open questions — agenda for our next session</h3><div class="grid g2">{oq}</div>'
        + (f'<h3>B. Further opportunities (not in current scope)</h3><div class="grid g3">{exp}</div>' if exp else "")
        + f'<h3>C. Twilio capabilities referenced</h3><table><tbody>{caps}</tbody></table>'
        + f'<h3 id="sources">D. Sources</h3><table><thead><tr><th>ID</th><th>Date</th><th>Session</th></tr></thead><tbody>{srcs}</tbody></table>'
        + f'<h3>E. Version history</h3><table><tbody>{log}</tbody></table>'
    )
    return section("appendix", c.num["appendix"], "Appendix", "Open questions, references and sources", None, inner)


def sec_notes(c):
    n = c.a.get("account_notes")
    if not n:
        return ""
    blocks = ""
    for title, items in n.items():
        blocks += f'<div class="card"><h4>{esc(title)}</h4>' + ul([fmt(i) for i in items]) + "</div>"
    return section("notes", "★", "Account team only", "Internal notes — removed from the public version",
                   "Challenger tailoring, commercial context and risks. Never share externally.",
                   f'<div class="grid g2">{blocks}</div>', "private-only")

def sec_validation(c):
    v = c.a.get("validation_private")
    if not v:
        return ""
    rr = v.get("response_review", {})
    findings = "".join(
        f'<tr><td>{fmt(f["claim"])}</td><td>{fmt(f["issue"])}</td><td>{fmt(f.get("resolution","open"))}</td></tr>'
        for f in rr.get("findings", []))
    def caps(rows):
        return "".join(
            f'<tr><td><strong>{esc(r["capability"])}</strong></td><td>{status("done" if r["result"]=="pass" else "open")}</td>'
            f'<td>{fmt(r.get("claims",""))}</td><td>{esc(r["date"])}</td><td><a class="ext" href="{esc(r.get("docs",""))}">Docs</a></td></tr>'
            for r in rows)
    head = '<thead><tr><th>Capability</th><th>Result</th><th>Claims checked</th><th>Date</th><th></th></tr></thead>'
    inner = (
        f'<p class="muted">Reviewer: {fmt(rr.get("reviewer",""))}</p>'
        f'<h3>1. Response validity: claim review</h3><table><thead><tr><th>Claim</th><th>Issue</th><th>Resolution</th></tr></thead><tbody>{findings}</tbody></table>'
        f'<h3>2. Core offerings</h3><table>{head}<tbody>{caps(v.get("core", []))}</tbody></table>'
        f'<h3>3. Additional offerings</h3><table>{head}<tbody>{caps(v.get("additional", []))}</tbody></table>'
        '<p class="muted sm">Full automated report: <code>private/validation.txt</code> (from <code>scripts/validate.py</code>).</p>'
    )
    return section("validation", "✓", "Account team only", f'Validation report — {esc(v.get("date",""))}', None, inner, "private-only")


# --------------------------------------------------- diagram pre-rendering ---

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"
PRERENDER_PAGE = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;600;700&display=swap" rel="stylesheet">
<script src="%(cdn)s"></script></head><body><div style="width:1100px"></div>
<script type="application/json" id="in">%(items)s</script>
<script>(async () => {
  mermaid.initialize(%(cfg)s);
  try { await document.fonts.load('400 14px "Open Sans"'); await document.fonts.load('700 14px "Open Sans"'); } catch (e) {}
  await document.fonts.ready;
  const out = {};
  for (const [k, code] of JSON.parse(document.getElementById('in').textContent)) {
    try { out[k] = (await mermaid.render('mmd-' + k, code)).svg; } catch (e) { out[k] = 'ERR:' + (e.message || e); }
  }
  const o = document.createElement('script'); o.type = 'application/json'; o.id = 'out';
  o.textContent = JSON.stringify(out).replace(/</g, '\\u003c');
  document.body.appendChild(o);
})();</script></body></html>"""


def prerender_diagrams(doc, cache_dir):
    """Replace client-side Mermaid blocks with static SVG rendered at build time.

    Static SVG shows instantly on phones and offline, and doesn't depend on the CDN or
    JS timing. Results are cached by content hash. If Chrome is missing or a diagram
    fails, that block falls back to client-side rendering.
    """
    blocks = re.findall(r'<pre class="mermaid">(.*?)</pre>', doc, re.S)
    if not blocks or not Path(CHROME).exists():
        return doc
    cfg = re.search(r"mermaid\.initialize\((\{.*?\})\);", TEMPLATE.read_text(encoding="utf-8"), re.S).group(1)
    codes = [html.unescape(b) for b in blocks]
    keys = [hashlib.sha1((cfg + c).encode()).hexdigest()[:12] for c in codes]
    cache_dir.mkdir(parents=True, exist_ok=True)
    todo = [[k, c] for k, c in dict(zip(keys, codes)).items() if not (cache_dir / f"{k}.svg").exists()]
    if todo:
        page = cache_dir / "_render.html"
        page.write_text(PRERENDER_PAGE % {"cdn": MERMAID_CDN, "cfg": cfg,
                                          "items": json.dumps(todo).replace("</", "<\\/")}, encoding="utf-8")
        # Headless Chrome sometimes captures before Mermaid finishes loading from the CDN, so retry.
        try:
            for attempt in range(3):
                r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--virtual-time-budget=90000",
                                    "--window-size=1400,1200", "--dump-dom", page.resolve().as_uri()],
                                   capture_output=True, text=True, timeout=180)
                m = re.search(r'<script type="application/json" id="out">(.*?)</script>', r.stdout, re.S)
                if m:
                    for k, svg in json.loads(m.group(1)).items():
                        if svg.startswith("<svg"):
                            (cache_dir / f"{k}.svg").write_text(svg, encoding="utf-8")
                        else:
                            print(f"  diagram {k} failed to render: {svg[:160]}")
                    break
            else:
                print("  WARNING: diagram pre-render didn't complete after 3 tries; "
                      "diagrams will render in the browser instead (needs internet)")
        except Exception as e:  # noqa: BLE001
            print(f"  WARNING: diagram pre-render skipped ({e}); diagrams will render in the browser instead")
        finally:
            page.unlink(missing_ok=True)
    it = iter(keys)
    def swap(mt):
        f = cache_dir / f"{next(it)}.svg"
        return f'<div class="mermaid-static">{f.read_text(encoding="utf-8")}</div>' if f.exists() else mt.group(0)
    doc = re.sub(r'<pre class="mermaid">.*?</pre>', swap, doc, flags=re.S)
    if '<pre class="mermaid">' not in doc:   # everything static → drop the Mermaid runtime
        doc = doc.replace(f'<script src="{MERMAID_CDN}"></script>', "")
        doc = re.sub(r"<script>\s*mermaid\.initialize\(.*?</script>", "", doc, flags=re.S)
    return doc


# ------------------------------------------------------------------ build ---

def build(acct, private):
    c = Ctx(acct)
    m = acct["meta"]
    body = "".join([sec_summary(c), sec_current(c), sec_future(c), journey_strip(c),
                    sec_map(c), sec_value(c), sec_roadmap(c), sec_next(c), sec_progress(c), sec_appendix(c)]
                   + ([sec_heard(c), sec_notes(c), sec_validation(c)] if private else []))
    body = stack_tables(body)
    if not private:
        body = add_edit_links(body, acct)
    nav = "".join(f'<a href="#{i}">{esc(t)}</a>' for i, t in SHARED_SECTIONS if i in c.num)
    if private:
        nav += ('<a href="#heard" class="pv">What we heard</a><a href="#notes" class="pv">Account notes</a>'
                '<a href="#validation" class="pv">Validation</a>')
    banner = ('<div class="private-banner noprint-ok">PRIVATE BUILD — contains names and internal notes. '
              'Do not publish or forward. Share <code>public/index.html</code> instead.</div>') if private else ""
    footer_note = ("Names and identifying details in this document have been anonymized."
                   if not private else "Private build.")
    if m.get("docs_validated"):
        footer_note += f" Twilio capabilities verified against twilio.com/docs on {m['docs_validated']}."
    tpl = TEMPLATE.read_text(encoding="utf-8")
    repl = {
        "{{TITLE}}": esc(re.sub(r"[_*`]", "", m["title"]) + (" | " + m["customer_short"] if private and m.get("customer_short") else "")),
        "{{ROBOTS}}": "noindex,nofollow" if private else "index,follow",
        "{{BANNER}}": banner,
        "{{NAV}}": nav,
        "{{BODY}}": body,
        "{{FOOTNOTE}}": esc(footer_note),
        "{{YEAR}}": esc(str(m.get("updated", "2026"))[:4]),
    }
    for k, v in repl.items():
        tpl = tpl.replace(k, v)
    return tpl


def init(acct_dir: Path):
    acct_dir.mkdir(parents=True, exist_ok=True)
    for d in ("sources", "private", "public"):
        (acct_dir / d).mkdir(exist_ok=True)
    skel = json.loads((SKILL_DIR / "assets" / "account.skeleton.json").read_text())
    if not (acct_dir / "account.json").exists():
        (acct_dir / "account.json").write_text(json.dumps(skel, indent=2))
    if not (acct_dir / "aliases.json").exists():
        (acct_dir / "aliases.json").write_text(json.dumps(
            {"replacements": [{"find": "<Customer Name>'s", "replace": "your"}, {"find": "<Customer Name>", "replace": "you"}], "deny": []}, indent=2))
    (acct_dir / ".gitignore").write_text("private/\nsources/\nslides/\ninbox/\n.cache/\naccount.json\naliases.json\n")
    print(f"Scaffolded {acct_dir}")


def print_links(d, priv, pub_path):
    """Browser links via the local preview server (falls back to file paths)."""
    try:
        import serve
        if serve.ensure(d.parent):
            print("OPEN IN BROWSER:")
            for label, url in serve.links(d).items():
                print(f"  {label}: {url}")
            return
    except Exception as e:  # noqa: BLE001
        print(f"  (preview server unavailable: {e})")
    print(f"PRIVATE (account team only): {priv}")
    print(f"PUBLIC  (anonymized):        {pub_path}")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--init":
        init(Path(args[1]).expanduser())
        return 0
    d = Path(args[0]).expanduser().resolve()
    acct = json.loads((d / "account.json").read_text(encoding="utf-8"))
    aliases = json.loads((d / "aliases.json").read_text(encoding="utf-8"))

    (d / "private").mkdir(exist_ok=True)
    (d / "public").mkdir(exist_ok=True)
    cache = d / ".cache" / "diagrams"
    (d / "private" / "index.html").write_text(prerender_diagrams(build(acct, private=True), cache), encoding="utf-8")
    priv = (d / "private" / "index.html").resolve()

    pub = apply_aliases(strip_private(copy.deepcopy(acct)), _compile_aliases(aliases))
    html_pub = prerender_diagrams(build(pub, private=False), cache)
    findings = scan(html_pub, aliases)
    blocked = d / "public" / "index.BLOCKED.html"
    if findings:
        blocked.write_text(html_pub, encoding="utf-8")
        print(f"PRIVATE (account team only): file://{priv}")
        print(f"PUBLIC BUILD BLOCKED — {len(findings)} leak(s). Fix account.json/aliases.json and re-run:")
        for what, ctx in findings[:40]:
            print(f"  - {what}: …{ctx}…")
        return 1
    if blocked.exists():
        blocked.unlink()
    (d / "public" / "index.html").write_text(html_pub, encoding="utf-8")
    pub_path = (d / "public" / "index.html").resolve()
    print("Leak check passed.")
    print_links(d, priv, pub_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
