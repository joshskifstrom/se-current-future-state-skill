#!/usr/bin/env python3
"""Approximate visual preview of a .pptx (for QA without PowerPoint/Keynote).

    <skill>/.venv/bin/python preview_slides.py <deck.pptx> <out_dir>

Re-draws every slide as absolutely-positioned HTML (with the real Google Fonts),
then screenshots each with headless Chrome → out_dir/slide-NN.png and a contact
sheet out_dir/contact.png. Text that overflows its box stays visible, so
overflow problems show up the same way they would in Google Slides.
"""
import base64
import html
import subprocess
import sys
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PX = 96  # px per inch
EMU = 914400


def px(v):
    return v / EMU * PX


def color(fill):
    try:
        if fill.type == 1:  # solid
            return "#" + str(fill.fore_color.rgb)
    except Exception:
        pass
    return None


def runs_html(tf):
    out = []
    for p in tf.paragraphs:
        align = {2: "center", 3: "right"}.get(int(p.alignment) if p.alignment else 1, "left")
        lh = p.line_spacing if isinstance(p.line_spacing, float) else 1.15
        sa = p.space_after.pt * PX / 72 if p.space_after is not None else 0
        spans = []
        for r in p.runs:
            f = r.font
            size = f.size.pt * PX / 72 if f.size else 18 * PX / 72
            col = "#" + str(f.color.rgb) if f.color and f.color.type is not None else "#000"
            fam = f.name or "Open Sans"
            spans.append(f'<span style="font-family:\'{fam}\';font-size:{size:.1f}px;color:{col};'
                         f'font-weight:{700 if f.bold else 400}">{html.escape(r.text)}</span>')
        out.append(f'<p style="margin:0 0 {sa:.1f}px;text-align:{align};line-height:{lh}">{"".join(spans) or "&nbsp;"}</p>')
    return "".join(out)


def shape_html(sh):
    x, y, w, h = px(sh.left), px(sh.top), px(sh.width), px(sh.height)
    rot = f"transform:rotate({sh.rotation}deg);" if getattr(sh, "rotation", 0) else ""
    base = f"position:absolute;left:{x:.1f}px;top:{y:.1f}px;width:{w:.1f}px;height:{h:.1f}px;{rot}"
    if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
        b64 = base64.b64encode(sh.image.blob).decode()
        return f'<img style="{base}" src="data:{sh.image.content_type};base64,{b64}">'
    if sh.shape_type == MSO_SHAPE_TYPE.LINE or sh.__class__.__name__ == "Connector":
        x1, y1, x2, y2 = px(sh.begin_x), px(sh.begin_y), px(sh.end_x), px(sh.end_y)
        c = "#" + str(sh.line.color.rgb) if sh.line.color and sh.line.color.type else "#888"
        wdt = sh.line.width.pt * PX / 72 if sh.line.width else 1
        return (f'<svg style="position:absolute;left:0;top:0;overflow:visible" width="1" height="1">'
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{wdt}"/></svg>')
    if sh.has_table:
        t = sh.table
        cols = "".join(f'<col style="width:{px(c.width):.1f}px">' for c in t.columns)
        rows = ""
        for r in t.rows:
            tds = "".join(f'<td style="background:{color(c.fill) or "transparent"};padding:4px 8px;vertical-align:top">{runs_html(c.text_frame)}</td>' for c in r.cells)
            rows += f"<tr>{tds}</tr>"
        return f'<table style="position:absolute;left:{x:.1f}px;top:{y:.1f}px;width:{w:.1f}px;border-collapse:collapse;table-layout:fixed">{cols}{rows}</table>'
    style = base
    fill = color(sh.fill) if hasattr(sh, "fill") else None
    if fill:
        style += f"background:{fill};"
    try:
        if sh.line.fill.type == 1:
            lw = sh.line.width.pt * PX / 72 if sh.line.width else 1
            style += f"border:{lw:.1f}px solid #{sh.line.color.rgb};box-sizing:border-box;"
    except Exception:
        pass
    try:
        name = sh.auto_shape_type
        if "OVAL" in str(name):
            style += "border-radius:50%;"
        elif "ROUNDED" in str(name):
            style += f"border-radius:{min(w, h) * (sh.adjustments[0] if sh.adjustments else 0.1):.1f}px;"
    except Exception:
        pass
    inner = runs_html(sh.text_frame) if sh.has_text_frame and sh.text_frame.text.strip() else ""
    return f'<div style="{style}">{inner}</div>'


def main():
    deck, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    prs = Presentation(deck)
    W, H = px(prs.slide_width), px(prs.slide_height)
    shots = []
    for i, s in enumerate(prs.slides, 1):
        bg = color(s.background.fill) or "#fff"
        body = "".join(shape_html(sh) for sh in s.shapes)
        page = out / f"slide-{i:02d}.html"
        page.write_text(
            '<!doctype html><html><head><meta charset="utf-8">'
            '<link href="https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;700&family=Tektur:wght@700&display=swap" rel="stylesheet">'
            f'<style>body{{margin:0}}#s{{position:relative;width:{W}px;height:{H}px;background:{bg};overflow:hidden}}</style>'
            f'</head><body><div id="s">{body}</div></body></html>', encoding="utf-8")
        png = out / f"slide-{i:02d}.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=6000",
                        f"--window-size={int(W)},{int(H)}", f"--screenshot={png}", f"file://{page}"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page.unlink()
        shots.append(png)
    # contact sheet, 3 across
    thumbs = [Image.open(p).resize((640, 360)) for p in shots]
    rows = (len(thumbs) + 2) // 3
    sheet = Image.new("RGB", (3 * 650 + 10, rows * 370 + 10), "white")
    for k, t in enumerate(thumbs):
        sheet.paste(t, (10 + (k % 3) * 650, 10 + (k // 3) * 370))
    sheet.save(out / "contact.png")
    print(f"{len(shots)} slides → {out}")


if __name__ == "__main__":
    main()
