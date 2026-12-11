"""Recover Sections 1-3, the reference list and the figures of the October 2026 report.

The October report exists only as the printed PDF (Lahja_Live_AIN4312_Report.pdf), so the
final template-format report (build_template_report.py) takes its first three sections
from that PDF. This script reads it once and writes:

  report/october/sections_1-3.json   headings, paragraphs (with bold/italic/subscript runs),
                                     captions and tables (cell text and cell shading)
  report/october/references.json     references [1] to [70]
  report/october/fig1.png ... fig5.png   the five vector figures, rendered at 250 dpi

Needs PyMuPDF and Pillow (not in requirements.lock; run it from any environment that has
them). The outputs are committed, so building the report does not need this script.
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "Lahja_Live_AIN4312_Report.pdf"
OUT = ROOT / "report" / "october"

FIRST_PAGE, LAST_PAGE = 7, 28          # Sections 1-3, 1-indexed
REF_PAGES = range(31, 36)
# figure regions (1-indexed page: top and bottom y in points); captions sit below them
FIGS = {14: (78, 421), 19: (73, 327), 20: (73, 474), 23: (70, 197), 24: (78, 234)}
GANTT_PAGE = 24
GANTT_COLS = [254, 274, 296, 316, 338, 358, 380, 400, 421, 442, 467, 493, 518]
ARABIC_FIX = {"ةله ج": "لهجة"}          # the PDF text layer stores this word in visual order


def is_white(c) -> bool:
    return all(v > 0.97 for v in c)


def cell_fill(drawings, bbox):
    x0, y0, x1, y1 = bbox
    found = None
    for d in drawings:
        f, r = d.get("fill"), d["rect"]
        if not f or is_white(f) or r.width <= 3 or r.height <= 3:
            continue
        if r.x0 >= x0 - 1.5 and r.y0 >= y0 - 1.5 and r.x1 <= x1 + 1.5 and r.y1 <= y1 + 1.5:
            found = f
    return hex_colour(found) if found else None


def hex_colour(c) -> str:
    return "".join(f"{round(v * 255):02X}" for v in c[:3])


def cell_bold(page, bbox) -> bool:
    spans = [s for b in page.get_text("dict", clip=pymupdf.Rect(bbox))["blocks"]
             for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
    return bool(spans) and all("Bold" in s["font"] for s in spans)


def clean_cell(t: str | None) -> str:
    t = t or ""
    t = re.sub(r"(?<=\w)-\n(?=\w)", "-", t)
    return re.sub(r"\s*\n\s*", " ", t).strip()


def page_tables(page, pno):
    drawings = page.get_drawings()
    out = []
    for t in page.find_tables().tables:
        text = t.extract()
        rows = []
        for ri, row in enumerate(t.rows):
            rows.append([{"t": clean_cell(text[ri][ci] if ci < len(text[ri]) else ""),
                          "fill": cell_fill(drawings, cb) if cb else None,
                          "b": cell_bold(page, cb) if cb else False}
                         for ci, cb in enumerate(row.cells)])
        out.append({"kind": "table", "y": t.bbox[1], "bbox": list(t.bbox), "rows": rows,
                    "row_y": [(r.bbox[1], r.bbox[3]) for r in t.rows], "page": pno})
    return out


def gantt(page, tab):
    """find_tables merges two week columns of the Gantt chart, so rebuild it from the drawings."""
    drawings = page.get_drawings()
    cols = list(zip(GANTT_COLS, GANTT_COLS[1:]))
    rows = [[{"t": "Task", "fill": tab["rows"][0][0]["fill"], "b": True}]
            + [{"t": f"W{i + 1}", "fill": tab["rows"][0][0]["fill"], "b": True} for i in range(12)]]
    for ri, (y0, y1) in enumerate(tab["row_y"][1:], start=1):
        row = [{"t": tab["rows"][ri][0]["t"], "fill": None, "b": False}]
        for x0, x1 in cols:
            fill = cell_fill(drawings, (x0, y0, x1, y1))
            words = [w[4] for w in page.get_text("words")
                     if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]
            row.append({"t": " ".join(words), "fill": fill, "b": False})
        rows.append(row)
    tab["rows"] = rows
    return tab


def lines_and_objects(doc):
    events = []
    for pno in range(FIRST_PAGE, LAST_PAGE + 1):
        page = doc[pno - 1]
        tabs = page_tables(page, pno)
        if pno == GANTT_PAGE:
            tabs = [gantt(page, t) if t["rows"][0][0]["t"] == "Task" else t for t in tabs]
        boxes = [t["bbox"] for t in tabs]
        evs = list(tabs)
        fig = FIGS.get(pno)
        if fig:
            evs.append({"kind": "figure", "y": fig[0], "page": pno})
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                x0, y0, x1, y1 = l["bbox"]
                if any(x0 >= a - 1 and y0 >= c - 1 and x1 <= e + 1 and y1 <= f + 1 for a, c, e, f in boxes):
                    continue
                spans = [s for s in l["spans"] if s["text"]]
                if not spans:
                    continue
                size = max(s["size"] for s in spans)
                if size < 8 or (fig and fig[0] - 2 <= y0 <= fig[1]):
                    continue           # page numbers and text inside figures
                base = max(s["origin"][1] for s in spans if s["size"] == size)
                runs = []
                for s in spans:
                    sub = s["size"] < size - 1 and s["origin"][1] > base + 1
                    runs.append([s["text"], "Bold" in s["font"], "Italic" in s["font"], sub])
                evs.append({"kind": "line", "x": x0, "x1": x1, "y": y0, "size": size,
                            "runs": runs, "page": pno})
        evs.sort(key=lambda e: e["y"])
        events.extend(evs)
    return events


def add_runs(par, runs):
    for t, b, i, s in runs:
        if par["runs"] and par["runs"][-1][1:] == [b, i, s]:
            par["runs"][-1][0] += t
        else:
            par["runs"].append([t, b, i, s])


def group(events):
    out, prev = [], None
    for e in events:
        if e["kind"] != "line":
            if e["kind"] == "table" and prev and prev.get("kind") == "table" and not any(
                    c["fill"] for c in e["rows"][0]):
                prev["rows"].extend(e["rows"])          # table continued on the next page
                continue
            out.append(e)
            prev = e
            continue
        text = "".join(r[0] for r in e["runs"]).strip()
        all_bold = all(r[1] for r in e["runs"] if r[0].strip())
        if e["size"] > 12.5 and all_bold:
            out.append({"kind": "h1", "text": text}); prev = None; continue
        if 10 < e["size"] < 11.5:
            if prev and prev.get("kind") == "caption" and e["y"] - prev["_y"] < 16:
                prev["text"] += " " + text; prev["_y"] = e["y"]; continue
            prev = {"kind": "caption", "text": text, "_y": e["y"]}; out.append(prev); continue
        if all_bold and re.match(r"^\d+\.\d+(\.\d+)*\.\s", text):
            out.append({"kind": "h%d" % (text.split(" ")[0].count(".")), "text": text}); prev = None; continue
        x = e["x"]
        centred = x > 140 and e["x1"] < 480
        cont_list = prev is not None and prev.get("kind") == "li" and 124 < x < 136
        cont_para = prev is not None and prev.get("kind") in ("p", "li") and x < 90 and not prev.get("closed")
        if centred:
            prev = {"kind": "eq", "runs": [], "closed": True}; out.append(prev)
        elif not (cont_list or cont_para):
            prev = {"kind": "li" if 114 < x < 124 else "p", "runs": []}; out.append(prev)
        else:
            last = prev["runs"][-1]
            if not last[0].endswith(" "):
                last[0] += " "
        add_runs(prev, e["runs"])
        prev["_y"] = e["y"]
    for o in out:
        o.pop("_y", None); o.pop("closed", None); o.pop("y", None); o.pop("bbox", None); o.pop("row_y", None)
        if "runs" in o:
            for r in o["runs"]:
                r[0] = re.sub(r"[  ]{2,}", "  " if o["kind"] == "eq" else " ", r[0])
                for bad, good in ARABIC_FIX.items():
                    r[0] = r[0].replace(bad, good)
            o["runs"][0][0] = o["runs"][0][0].lstrip()
            o["runs"][-1][0] = o["runs"][-1][0].rstrip()
    return out


def references(doc):
    refs, cur = [], None
    for pno in REF_PAGES:
        for b in doc[pno - 1].get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                text = "".join(s["text"] for s in l["spans"])
                if l["spans"][0]["size"] < 8 or text.strip() == "REFERENCES":
                    continue
                m = re.match(r"^\[(\d+)\]", text.strip())
                if m and l["bbox"][0] < 90:
                    cur = {"n": int(m.group(1)), "text": ""}; refs.append(cur); continue
                if cur is None:
                    continue
                piece = text.strip()
                tail = cur["text"].split()[-1] if cur["text"].split() else ""
                url_cut = tail.startswith("http") and not tail.endswith(")") and not tail.endswith(".")
                if cur["text"] and not url_cut:
                    cur["text"] += " "
                cur["text"] += piece
    for r in refs:
        t = re.sub(r"\s+", " ", r["text"]).strip()
        t = re.sub(r"(\d)- (\d)", r"\1-\2", t)          # page ranges and DOIs split at a line end
        r["text"] = re.sub(r"(\S)\(accessed", r"\1 (accessed", t)
    return refs


def render_figures(doc):
    paths = []
    for k, (pno, (y0, y1)) in enumerate(sorted(FIGS.items()), start=1):
        page = doc[pno - 1]
        pix = page.get_pixmap(dpi=250, clip=pymupdf.Rect(70, y0 - 2, 526, y1 + 2))
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        bbox = ImageChops.difference(img, Image.new("RGB", img.size, "white")).getbbox()
        if bbox:
            pad = 12
            img = img.crop((max(bbox[0] - pad, 0), max(bbox[1] - pad, 0),
                            min(bbox[2] + pad, img.width), min(bbox[3] + pad, img.height)))
        p = OUT / f"fig{k}.png"
        img.save(p, optimize=True)
        paths.append(p)
    return paths


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(PDF)
    items = group(lines_and_objects(doc))
    (OUT / "sections_1-3.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
    refs = references(doc)
    (OUT / "references.json").write_text(json.dumps(refs, ensure_ascii=False, indent=1))
    figs = render_figures(doc)
    kinds = {}
    for it in items:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    print("items", kinds, "| references", len(refs), refs[0]["n"], "to", refs[-1]["n"], "| figures", len(figs))


if __name__ == "__main__":
    main()
