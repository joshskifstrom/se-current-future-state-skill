#!/usr/bin/env python3
"""Export the account story as a Twilio-branded slide deck (.pptx → Google Slides).

    <skill>/.venv/bin/python export_slides.py <account_dir> [--edition client|public]

Editions
    client  (default)  Real customer name, NO internal notes/pricing/names of people.
                       For the customer to present internally. Share directly, never publish.
    public             Anonymized with aliases.json and leak-checked (same rules as public HTML).

Output: <account_dir>/slides/<slug>-v<version>-<edition>.pptx
Open in Google Slides: drive.google.com → New → File upload → right-click → Open with → Google Slides
(or in an existing deck: File → Import slides). Fonts used (Open Sans, Tektur) are Google Fonts.

Requires python-pptx + Pillow (installed in <skill>/.venv) and Google Chrome (diagram rendering).
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check_public import scan  # noqa: E402
from render import CLASSDEFS, _compile_aliases, apply_aliases, section_numbers, strip_private  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NAVY, NAVY2, NAVY3 = "000D25", "0B1B3A", "24304A"
RED, RED_TINT, WHITE, GRAY, LIGHT = "F22F46", "FDE8EB", "FFFFFF", "9EA8BC", "D6DBE6"
BODY, DISPLAY = "Open Sans", "Tektur"
W, H = 13.333, 7.5


def rgb(h):
    return RGBColor.from_string(h)


def plain(s):
    return re.sub(r"\*\*(.+?)\*\*|`(.+?)`", lambda m: m.group(1) or m.group(2), s or "").replace("_", "")

# ------------------------------------------------------------ primitives ---

def add_runs(p, text, size, color=WHITE, bold=False, font=BODY, em=RED):
    """**bold** → bold run, _x_ → red emphasis run."""
    for tok in re.split(r"(\*\*.+?\*\*|(?<![\w])_.+?_(?![\w])|`.+?`)", text or ""):
        if not tok:
            continue
        r = p.add_run()
        if tok.startswith("**"):
            r.text, b, c = tok[2:-2], True, color
        elif tok.startswith("_") and tok.endswith("_"):
            r.text, b, c = tok[1:-1], bold, em
        elif tok.startswith("`"):
            r.text, b, c = tok[1:-1], bold, color
        else:
            r.text, b, c = tok, bold, color
        r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(size), b, font, rgb(c)


def text(s, x, y, w, h, value, size=14, color=WHITE, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, caps=False, spacing=1.12, after=4):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(0.02))
    lines = value if isinstance(value, list) else [value]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment, p.line_spacing, p.space_after = align, spacing, Pt(after)
        add_runs(p, line.upper() if caps else line, size, color, bold, font)
    return tb


def bullets(s, x, y, w, h, items, size=12, color=WHITE, after=5):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(0.02))
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after, p.line_spacing = Pt(after), 1.1
        r = p.add_run()
        r.text, r.font.size, r.font.color.rgb, r.font.name, r.font.bold = "●  ", Pt(size - 3), rgb(RED), BODY, True
        add_runs(p, it, size, color)
    return tb


def box(s, x, y, w, h, fill=NAVY2, line=None, lw=1.5, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    if fill:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb, sh.line.width = rgb(line), Pt(lw)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def bug(s, x, y, d=0.42, color=WHITE):
    ring = box(s, x, y, d, d, fill=None, line=color, lw=d * 7.5, shape=MSO_SHAPE.OVAL)
    dot = d * 0.2
    for dx, dy in [(0.29, 0.29), (0.51, 0.29), (0.29, 0.51), (0.51, 0.51)]:
        box(s, x + d * dx, y + d * dy, dot, dot, fill=color, shape=MSO_SHAPE.OVAL)
    return ring


def background(s, color=NAVY):
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(color)


def builder_lines(s, accent=True):
    pts = [(7.0, 0.6), (12.3, 1.6), (12.9, 4.4), (8.3, 4.85), (6.45, 2.9)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb, c.line.width = rgb(NAVY3), Pt(2)
    for x, y in pts[:4]:
        box(s, x - 0.18, y - 0.18, 0.36, 0.36, fill=None, line=NAVY3, lw=2, shape=MSO_SHAPE.OVAL)
        box(s, x - 0.06, y - 0.06, 0.12, 0.12, fill=None, line=NAVY3, lw=1.5, shape=MSO_SHAPE.OVAL)
    if accent:
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(8.3), Inches(4.85), Inches(12.9), Inches(4.4))
        c.line.color.rgb, c.line.width = rgb(RED), Pt(3)


class Deck:
    def __init__(self, acct):
        self.a = acct
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W), Inches(H)
        self.n = 0
        self.year = str(acct["meta"].get("updated", "2026"))[:4]

    def slide(self, notes=""):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        background(s)
        self.n += 1
        if notes:
            s.notes_slide.notes_text_frame.text = plain(notes)
        return s

    def chrome(self, s, eyebrow, title, num=True):
        text(s, 0.6, 0.42, 9.5, 0.35, eyebrow, 13, RED, True, DISPLAY, caps=True)
        text(s, 0.6, 0.72, 11.2, 1.0, title, 28, WHITE, True)
        bug(s, W - 1.0, 0.45, 0.42)
        self.footer(s, num)

    def footer(self, s, num=True):
        text(s, 0.6, H - 0.42, 6, 0.25, f"© {self.year} TWILIO INC. ALL RIGHTS RESERVED", 7, NAVY3 if False else "3A4766")
        if num:
            text(s, W - 1.2, H - 0.42, 0.6, 0.25, str(self.n), 8, GRAY, align=PP_ALIGN.RIGHT)

    def table(self, s, x, y, w, widths, rows, size=10.5, head=11):
        nr, nc = len(rows), len(rows[0])
        gf = s.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(0.35 * nr))
        t = gf.table
        t.first_row, t.horz_banding = True, False
        tot = sum(widths)
        for i, wd in enumerate(widths):
            t.columns[i].width = Emu(int(Inches(w) * wd / tot))
        for r, row in enumerate(rows):
            t.rows[r].height = Inches(0.32)
            for c, val in enumerate(row):
                cell = t.cell(r, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(RED if r == 0 else (NAVY2 if r % 2 else "111F3D"))
                cell.margin_left = cell.margin_right = Inches(0.08)
                cell.margin_top = cell.margin_bottom = Inches(0.04)
                cell.vertical_anchor = MSO_ANCHOR.TOP
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                if r == 0:
                    add_runs(p, str(val).upper(), head - 1.5, WHITE, True, DISPLAY)
                else:
                    add_runs(p, str(val), size, WHITE if c else WHITE, c == 0)
        return t

# --------------------------------------------------------------- diagrams ---

MERMAID_HTML = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;600;700&display=swap" rel="stylesheet">
<style>html,body{{margin:0;background:#fff}} #d{{display:inline-block;padding:24px}}</style></head>
<body><div id="d"><pre class="mermaid">{code}</pre></div>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{startOnLoad:false,theme:'base',securityLevel:'strict',
 flowchart:{{curve:'basis',htmlLabels:true,useMaxWidth:false,padding:14,nodeSpacing:40,rankSpacing:50}},
 sequence:{{useMaxWidth:false,mirrorActors:false,actorMargin:50}},
 themeVariables:{{fontFamily:'Arial, Helvetica, sans-serif',fontSize:'17px',primaryColor:'#FFFFFF',primaryBorderColor:'#000D25',
 primaryTextColor:'#121C2D',lineColor:'#5E6A82',clusterBkg:'#F7F8FA',clusterBorder:'#C9CED8',edgeLabelBackground:'#FFFFFF',
 actorBkg:'#000D25',actorTextColor:'#FFFFFF',actorBorder:'#000D25',actorLineColor:'#9AA3B5',signalColor:'#121C2D',
 signalTextColor:'#121C2D',sequenceNumberColor:'#FFFFFF',noteBkgColor:'#FFF6DB',noteBorderColor:'#D9A400',noteTextColor:'#121C2D'}}}});
document.fonts.ready.then(()=>mermaid.run());
</script></body></html>"""


def render_png(code, out, tmpdir):
    import html as _h
    code = code.strip()
    if code.startswith(("flowchart", "graph")):
        code += "\n" + CLASSDEFS
    page = Path(tmpdir) / (out.stem + ".html")
    page.write_text(MERMAID_HTML.format(code=_h.escape(code)), encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=15000",
                    "--force-device-scale-factor=2", "--window-size=3000,2600", f"--screenshot={out}",
                    f"file://{page}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    im = Image.open(out).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if bbox:
        pad = 30
        im = im.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad)))
    im.save(out)
    return im.size


def best_diagram(code, name, tmpdir, box_w, box_h):
    """Render the flowchart both TB and LR; keep whichever fills the slide box at the larger scale."""
    variants = [code]
    if code.lstrip().startswith("flowchart TB"):
        variants.append(code.replace("flowchart TB", "flowchart LR", 1))
    elif code.lstrip().startswith("flowchart LR"):
        variants.append(code.replace("flowchart LR", "flowchart TB", 1))
    best = None
    for i, v in enumerate(variants):
        out = Path(tmpdir) / f"{name}-{i}.png"
        w, h = render_png(v, out, tmpdir)
        scale = min(box_w / w, box_h / h)
        if not best or scale > best[0]:
            best = (scale, out, w, h)
    return best


def picture(s, best, x, y, bw, bh):
    scale, path, w, h = best
    pw, ph = w * scale, h * scale
    box(s, x, y, bw, bh, fill=WHITE, radius=0.03)
    s.shapes.add_picture(str(path), Inches(x + (bw - pw) / 2), Inches(y + (bh - ph) / 2), Inches(pw), Inches(ph))

# ----------------------------------------------------------------- slides ---

def build(acct, out_path):
    d = Deck(acct)
    a, m = acct, acct["meta"]
    es = a["exec_summary"]
    caps = {c["id"]: c["name"] for c in a.get("capabilities", [])}
    pains = {p["id"]: p for p in a.get("pains", [])}
    tmp = tempfile.mkdtemp(prefix="sfs-slides-")
    N = section_numbers(a)  # same numbering as the HTML

    # 1 title
    s = d.slide(f"{m.get('subtitle','')}")
    builder_lines(s)
    bug(s, 0.6, 0.55, 0.5)
    text(s, 1.2, 0.52, 3, 0.6, "twilio", 26, WHITE, True)
    text(s, 0.6, 2.3, 8, 0.4, m.get("eyebrow", ""), 13, WHITE, True, DISPLAY, caps=True)
    t = text(s, 0.6, 2.7, 8.6, 1.6, m["title"].replace("_", ""), 46, RED, True)
    # white emphasis on the _em_ part of the title, like the HTML hero
    t.text_frame.paragraphs[0].clear()
    add_runs(t.text_frame.paragraphs[0], m["title"], 46, RED, True, em=WHITE)
    text(s, 0.6, 4.25, 7.6, 1.0, m.get("subtitle", ""), 16, LIGHT)
    meta = f"Prepared for {m.get('prepared_for','')}   ·   {m.get('prepared_by','')}   ·   v{m.get('version','')} · {m.get('updated','')}"
    text(s, 0.6, 6.25, 11, 0.4, meta, 11, GRAY)
    d.footer(s, num=False)

    # 2 executive brief: four plain-language answers, directly after the cover
    b = es.get("brief") or {}
    if b:
        s = d.slide("")
        d.chrome(s, "01 // At a glance", m.get("summary_title") or "At a glance")
        blocks = [("The problem", b.get("problem"), NAVY2), ("What we're solving for", b.get("solving_for"), NAVY2),
                  ("The value", b.get("value"), NAVY2), ("Why your customers care", b.get("customer_impact"), "3A0D18")]
        for i, (label, item, fill) in enumerate(blocks):
            x, y = 0.6 + (i % 2) * 6.15, 1.8 + (i // 2) * 2.55
            box(s, x, y, 5.95, 2.35, fill=fill)
            box(s, x, y, 5.95, 0.07, fill=RED if i == 3 else GRAY, radius=0)
            text(s, x + 0.3, y + 0.22, 5.3, 0.3, label, 11, RED, True, DISPLAY, caps=True)
            if isinstance(item, list):
                bullets(s, x + 0.3, y + 0.62, 5.35, 1.65, [x_["text"] for x_ in item][:3], 14, WHITE, 4)
            elif item:
                text(s, x + 0.3, y + 0.62, 5.35, 1.65, item["text"], 15, WHITE, True, spacing=1.2)

    # 3 by the numbers (stats), with the legacy situation paragraph only when there's no brief
    s = d.slide(es.get("situation", ""))
    d.chrome(s, "01 // By the numbers" if b else "01 // Where things stand",
             "Key figures" if b else (m.get("summary_title") or "Where things stand"))
    if not b:
        text(s, 0.6, 1.75, 12, 1.9, es.get("situation", ""), 15, LIGHT, spacing=1.25)
    mets = a.get("metrics", [])[:4]
    cw = (W - 1.2 - 0.3 * (len(mets) - 1)) / max(1, len(mets))
    for i, mt in enumerate(mets):
        x = 0.6 + i * (cw + 0.3)
        box(s, x, 4.2, cw, 2.3)
        text(s, x + 0.25, 4.4, cw - 0.4, 0.8, mt["value"], 34, RED, True, DISPLAY)
        text(s, x + 0.25, 5.25, cw - 0.4, 0.9, plain(mt["label"]), 12, WHITE)
        text(s, x + 0.25, 6.08, cw - 0.4, 0.3, {"stated": "Stated", "derived": "Derived", "modeled": "Modeled"}.get(mt.get("basis"), "TBC"), 9, GRAY, True, DISPLAY, caps=True)

    # 4 cost of standing still
    stakes = es.get("stakes", [])[:4]
    s = d.slide("\n".join(plain(x["text"]) for x in stakes))
    d.chrome(s, "01 // The cost of standing still", "What happens if nothing changes")
    for i, st in enumerate(stakes):
        x, y = 0.6 + (i % 2) * 6.15, 1.95 + (i // 2) * 2.45
        box(s, x, y, 5.95, 2.2)
        box(s, x, y, 0.09, 2.2, fill=RED, radius=0)
        text(s, x + 0.35, y + 0.3, 5.35, 1.7, st["text"], 15, LIGHT, spacing=1.25)

    # 5 three priorities, three moves
    tops = [pains[p] for p in es.get("top_pains", []) if p in pains]
    s = d.slide("\n\n".join(f"{p['id']}: {p['title']}. {p['detail']} Outcome: {p['outcome']}" for p in tops))
    d.chrome(s, "01 // Three priorities, three moves", "Where to focus first")
    cw = (W - 1.2 - 0.3 * (len(tops) - 1)) / max(1, len(tops))
    for i, p in enumerate(tops):
        x = 0.6 + i * (cw + 0.3)
        box(s, x, 1.85, cw, 5.0)
        text(s, x + 0.3, 2.05, 1, 0.3, p["id"], 12, RED, True, DISPLAY)
        text(s, x + 0.3, 2.4, cw - 0.6, 1.0, p["title"], 17, WHITE, True)
        text(s, x + 0.3, 3.45, cw - 0.6, 1.1, p["detail"], 12, GRAY)
        text(s, x + 0.3, 4.5, cw - 0.6, 0.8, "↓  " + "  ·  ".join(caps.get(c, c) for c in p.get("capabilities", [])), 13, RED, True)
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x + 0.3), Inches(5.35), Inches(x + cw - 0.3), Inches(5.35))
        c.line.color.rgb, c.line.width = rgb(NAVY3), Pt(1)
        text(s, x + 0.3, 5.45, 2, 0.3, "Outcome", 10, RED, True, DISPLAY, caps=True)
        text(s, x + 0.3, 5.75, cw - 0.6, 1.0, p["outcome"], 13, WHITE, True)

    # 6 recommendation
    s = d.slide(es.get("recommendation", ""))
    d.chrome(s, "01 // Our recommendation", "Measure, then simplify, then personalize" if "Measure" in es.get("recommendation", "") else "Our recommendation")
    box(s, 0.6, 1.9, W - 1.2, 2.2, fill=RED_TINT)
    text(s, 0.95, 2.15, W - 1.9, 1.8, es.get("recommendation", ""), 17, NAVY, spacing=1.3)
    phases = a.get("roadmap", [])[:4]
    pw = (W - 1.2 - 0.25 * (len(phases) - 1)) / max(1, len(phases))
    for i, ph in enumerate(phases):
        x = 0.6 + i * (pw + 0.25)
        box(s, x, 4.5, pw, 1.95)
        text(s, x + 0.25, 4.65, pw - 0.4, 0.3, f"Phase {i+1} · {ph['window']}", 10, RED, True, DISPLAY, caps=True)
        text(s, x + 0.25, 4.98, pw - 0.4, 0.45, ph["name"], 18, WHITE, True)
        text(s, x + 0.25, 5.45, pw - 0.4, 0.95, ph["goal"], 11, GRAY)

    # (stakeholder priorities and quotes are private-only, so never in a deck)

    # 9-10 architecture
    for key, eyebrow in [("current_state", f"{N['current']} // Current state"), ("future_state", f"{N['future']} // Future state")]:
        st = a[key]
        s = d.slide("\n\n".join(plain(x) for x in st.get("narrative", [])))
        text(s, 0.6, 0.35, 8, 0.3, eyebrow, 12, RED, True, DISPLAY, caps=True)
        text(s, 0.6, 0.6, 11.6, 0.6, st.get("title", ""), 20 if len(st.get("title", "")) < 60 else 17, WHITE, True)
        bug(s, W - 0.95, 0.38, 0.36)
        best = best_diagram(st["diagram"], key, tmp, 12.13, 5.45)
        picture(s, best, 0.6, 1.3, W - 1.2, 5.6)
        text(s, 0.6, 6.95, 11, 0.3, plain(st.get("caption", "")), 9, GRAY)
        d.footer(s)

    # 11 what changes
    ch = a["future_state"].get("changes", [])
    if ch:
        s = d.slide("")
        d.chrome(s, f"{N['future']} // What changes", "From today to the future state")
        d.table(s, 0.6, 1.75, W - 1.2, [1.3, 2.4, 3.2, 3.4],
                [["Area", "Today", "Future state", "Why it matters"]] + [[r["area"], r["today"], r["future"], r["why"]] for r in ch], 10)

    # 12 sequence
    fs = a["future_state"]
    if fs.get("sequence"):
        s = d.slide(fs.get("sequence_caption", ""))
        text(s, 0.6, 0.35, 8, 0.3, f"{N['future']} // How a call flows", 12, RED, True, DISPLAY, caps=True)
        text(s, 0.6, 0.6, 11.4, 0.6, fs.get("sequence_title", ""), 22, WHITE, True)
        bug(s, W - 0.95, 0.38, 0.36)
        best = best_diagram(fs["sequence"], "sequence", tmp, 12.13, 5.45)
        picture(s, best, 0.6, 1.3, W - 1.2, 5.6)
        d.footer(s)

    # 13 challenges → capabilities
    ps = a.get("pains", [])
    status_lbl = {"in-poc": "In POC", "proposed": "Proposed", "later": "Later", "investigating": "Investigating",
                  "open": "Open", "done": "Done", "live": "Live", "in-progress": "In progress"}
    s = d.slide(a.get("map_lede", ""))
    d.chrome(s, f"{N['map']} // Challenges → capabilities", "Every recommendation traces to a stated challenge")
    d.table(s, 0.6, 1.7, W - 1.2, [0.45, 3.0, 2.6, 4.2, 1.1],
            [["#", "Challenge", "Twilio capability", "Outcome", "Status"]] +
            [[p["id"], p["title"], ", ".join(caps.get(c, c) for c in p.get("capabilities", [])), p["outcome"], status_lbl.get(p.get("status"), p.get("status"))] for p in ps],
            9, 10)

    # 14 value
    v = a.get("value", {})
    if v.get("levers"):
        basis = {"stated": "Stated", "derived": "Derived", "modeled": "Modeled", "measure": "To measure", "tbc": "TBC"}
        s = d.slide("Assumptions:\n" + "\n".join(plain(x["text"]) for x in v.get("assumptions", [])))
        d.chrome(s, f"{N['value']} // Value", v.get("title", "How we'll know it's working"))
        d.table(s, 0.6, 1.7, W - 1.2, [2.0, 2.6, 2.6, 3.4, 1.0],
                [["Value lever", "Today", "Future state", "How we'll measure it", "Basis"]] +
                [[l["lever"], l["today"], l["future"], l["measure"], basis.get(l.get("basis"), "")] for l in v["levers"]], 10)
        text(s, 0.6, 6.55, W - 1.2, 0.5, "Modeled figures are estimates; see speaker notes for assumptions. The POC replaces them with measured numbers.", 9, GRAY)

    # 15 roadmap
    rm = a.get("roadmap", [])
    if rm:
        s = d.slide(a.get("roadmap_lede", ""))
        d.chrome(s, f"{N['roadmap']} // Roadmap", a.get("roadmap_title") or "A phased path")
        pw = (W - 1.2 - 0.25 * (len(rm) - 1)) / len(rm)
        for i, ph in enumerate(rm):
            x = 0.6 + i * (pw + 0.25)
            box(s, x, 1.75, pw, 5.15)
            text(s, x + 0.22, 1.9, pw - 0.4, 0.3, f"Phase {i+1} · {ph['window']}", 10, RED, True, DISPLAY, caps=True)
            text(s, x + 0.22, 2.22, pw - 0.4, 0.45, ph["name"], 18, WHITE, True)
            text(s, x + 0.22, 2.7, pw - 0.4, 0.8, ph["goal"], 10.5, GRAY)
            bullets(s, x + 0.22, 3.5, pw - 0.4, 2.3, ph.get("items", []), 10, LIGHT, 3)
            text(s, x + 0.22, 5.85, pw - 0.4, 0.25, "Exit criteria", 9, RED, True, DISPLAY, caps=True)
            text(s, x + 0.22, 6.1, pw - 0.4, 0.75, "; ".join(ph.get("exit", [])), 9.5, WHITE)

    # 16 mutual action plan
    ns = [n for n in a.get("next_steps", []) if n.get("status") not in ("done", "resolved")]
    per = 9  # rows per slide before it overflows
    chunks = [ns[i:i + per] for i in range(0, len(ns), per)]
    for k, chunk in enumerate(chunks):
        s = d.slide(a.get("next_lede", ""))
        title = "Mutual action plan" + (f" ({k + 1} of {len(chunks)})" if len(chunks) > 1 else "")
        d.chrome(s, f"{N['next']} // Next steps", title)
        d.table(s, 0.6, 1.7, W - 1.2, [6.0, 1.0, 2.4, 1.5, 1.3],
                [["Action", "Side", "Owner", "Target", "Status"]] +
                [[n["action"], {"Customer": "You"}.get(n["side"], n["side"]), n.get("owner", ""), n.get("due", "TBC"), status_lbl.get(n.get("status"), n.get("status", ""))] for n in chunk], 10)

    # 16b progress to date (past calls overview), newest first, 3 per slide
    calls = sorted([x for x in a.get("sources", []) if x.get("summary")], key=lambda x: x["date"], reverse=True)
    cust = "Your team"
    orgs = {"customer": cust, "twilio": "Twilio", "partner": "Partner"}
    for k in range(0, len(calls), 3):
        chunk = calls[k:k + 3]
        s = d.slide("\n\n".join(f"{x['date']} {x['title']}: {plain(x['summary'])}" for x in chunk))
        more = f" ({k // 3 + 1} of {(len(calls) + 2) // 3})" if len(calls) > 3 else ""
        d.chrome(s, f"{N['progress']} // Progress to date", "Past calls overview" + more)
        for i, x in enumerate(chunk):
            y = 1.75 + i * 1.75
            box(s, 0.6, y, W - 1.2, 1.6)
            box(s, 0.6, y, 0.09, 1.6, fill=RED, radius=0)
            text(s, 0.9, y + 0.15, 1.9, 0.3, x["date"], 12, RED, True, DISPLAY)
            groups = {}
            for p in x.get("attendees", []):
                groups.setdefault(orgs.get(p.get("org", "customer"), p.get("org", "")), []).append(p["role"])
            text(s, 0.9, y + 0.5, 1.9, 1.0, "\n".join(f"{o}: {len(r)}" for o, r in groups.items()), 9, GRAY)
            text(s, 2.9, y + 0.12, 4.7, 0.35, x["title"], 13, WHITE, True)
            text(s, 2.9, y + 0.48, 4.7, 1.05, plain(x["summary"]), 9.5, LIGHT, spacing=1.15)
            bullets(s, 7.85, y + 0.15, W - 8.65, 1.35, x.get("outcomes", [])[:3], 9.5, WHITE, 2)

    # 17 open questions
    oq = [q for q in a.get("open_questions", []) if q.get("status", "open") == "open"]
    if oq:
        s = d.slide("Agenda for our next session.")
        d.chrome(s, "Appendix // Open questions", "Agenda for our next session")
        half = (len(oq) + 1) // 2
        for col, chunk in enumerate([oq[:half], oq[half:]]):
            bullets(s, 0.6 + col * 6.2, 1.8, 5.9, 5.2, [f"**{q['ask']}:** {q['q']}" for q in chunk], 11.5, LIGHT, 8)

    # 18 thank you
    s = d.slide("")
    builder_lines(s, accent=False)
    text(s, 0.6, 3.2, W - 1.2, 1.0, "Thank you", 54, WHITE, True, DISPLAY, align=PP_ALIGN.CENTER, caps=True)
    bug(s, W - 1.0, 0.45, 0.5)
    d.footer(s, num=False)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    d.prs.save(out_path)
    return d.n


def deck_text(path):
    prs = Presentation(path)
    chunks = []
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame:
                chunks.append(sh.text_frame.text)
            if sh.has_table:
                chunks += [c.text for r in sh.table.rows for c in r.cells]
        if s.has_notes_slide:
            chunks.append(s.notes_slide.notes_text_frame.text)
    return "\n".join(chunks)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    d = Path(args[0]).expanduser().resolve()
    edition = args[args.index("--edition") + 1] if "--edition" in args else "client"
    acct = json.loads((d / "account.json").read_text(encoding="utf-8"))
    data = strip_private(copy.deepcopy(acct))
    aliases = json.loads((d / "aliases.json").read_text(encoding="utf-8"))
    if edition == "public":
        data = apply_aliases(data, _compile_aliases(aliases))
    m = acct["meta"]
    out = d / "slides" / f"{m.get('slug','account')}-v{m.get('version','1')}-{edition}.pptx"
    n = build(data, out)
    if edition == "public":
        findings = scan(deck_text(out), aliases)
        if findings:
            blocked = out.with_suffix(".BLOCKED.pptx")
            out.rename(blocked)
            print(f"PUBLIC DECK BLOCKED — {len(findings)} leak(s):")
            for what, ctx in findings[:30]:
                print(f"  - {what}: …{ctx}…")
            return 1
    else:
        # client edition: make sure no internal-only material slipped through
        txt = deck_text(out)
        leaks = [k for k in json.dumps(acct.get("account_notes", {})).split('"') if len(k) > 40 and k in txt]
        if leaks:
            print("CLIENT DECK BLOCKED — internal notes found in deck text")
            return 1
    url = None
    try:
        import serve
        if serve.ensure(d.parent):
            url = f"http://{serve.HOST}:{serve.PORT}/{d.name}/slides/{out.name}"
    except Exception:  # noqa: BLE001
        pass
    print(f"{edition} deck ({n} slides): {url or out.resolve()}")
    print("Google Slides: upload to Drive → Open with Google Slides (or File → Import slides).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
