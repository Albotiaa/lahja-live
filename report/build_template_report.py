"""Build the final report as one document in the course template (AIN_4311_Research_Project_Template.docx).

  cover, declaration, abstract, contents, lists, abbreviations   template front matter, rewritten
  Sections 1-3                                                   October 2026 report (report/october/, from extract_october.py)
  Sections 4-13                                                  report/Lahja_Live_Sections_4-13.docx, copied as is
                                                                 (keeps the hand edits in 6.1 and 7); its tables are
                                                                 renumbered 10-30 because the old Table 10 (data plan)
                                                                 is replaced by Section 4
  acknowledgements, references [1]-[78], appendices A and B

Run:  .venv/bin/python report/build_template_report.py
Out:  report/Lahja_Live_Final_Report.docx

The contents page and the lists of tables and figures are Word fields. Word offers to update
them when the file is opened; answer Yes to fill in the page numbers.
"""
from __future__ import annotations

import copy
import io
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "AIN_4311_Research_Project_Template.docx"
OCT = ROOT / "report" / "october"
LATER = ROOT / "report" / "Lahja_Live_Sections_4-13.docx"
DIALECTS = ROOT / "site" / "dialects.json"
OUT = ROOT / "report" / "Lahja_Live_Final_Report.docx"

TITLE = "Lahja Live: Real-Time Arabic Dialect Captions for TikTok LIVE"
AUTHOR = "Abdulrahman Alboti"
STUDENT_ID = "2358265"
DATE = "11.12.2026"

ABSTRACT = (
    "TikTok LIVE has no captions, and Arab viewers who watch on muted phones cannot follow Arabic "
    "streams. Lahja Live captions a live stream in Gulf, Egyptian and Modern Standard Arabic (MSA) and "
    "delivers the captions as one overlay link that a streamer adds to TikTok LIVE Studio or OBS. The "
    "recogniser is Whisper large-v3-turbo fine-tuned on Arabic dialects, wrapped in a streaming layer "
    "(voice activity detection, a LocalAgreement-2 word commit rule and a repetition-loop guard) and a "
    "caption cleaner. Offline, the dialect model cut the Gulf (SADA) character error rate (CER) from "
    "41.5% to 22.3%. Replayed at real-time speed through the full system it reached 21.6%, rewrote at "
    "most about 1% of displayed words, and came within one CER point of the commercial Deepgram Nova-3 "
    "on Gulf and code-switched speech. Its median draft latency on an Apple M4 Pro was 1.3 to 1.6 s, "
    "about half a second slower than Deepgram, but Deepgram rewrote 18 to 27% of the words it showed. "
    "Dialect CER (about 20%), tail latency on a laptop GPU and phantom captions on music remain above "
    "their targets."
)
KEYWORDS = ("Arabic Speech Recognition, Dialectal Arabic, Live Captioning, Streaming ASR, Whisper, "
            "TikTok LIVE, Hallucination.")

ABBREVIATIONS = [
    ("ASR", "Automatic speech recognition"), ("CER", "Character error rate"), ("CI", "Confidence interval"),
    ("CPU", "Central processing unit"), ("CTC", "Connectionist temporal classification"),
    ("CUDA", "Compute Unified Device Architecture"),
    ("FLEURS", "Few-shot Learning Evaluation of Universal Representations of Speech"),
    ("FR", "Functional requirement"), ("GPU", "Graphics processing unit"), ("JSON", "JavaScript Object Notation"),
    ("LCP", "Longest common prefix"), ("LoRA", "Low-rank adaptation"), ("MENA", "Middle East and North Africa"),
    ("MGB", "Multi-Genre Broadcast challenge"), ("MMS", "Massively Multilingual Speech"),
    ("MSA", "Modern Standard Arabic"), ("MUSAN", "Music, Speech, and Noise corpus"),
    ("NADI", "Nuanced Arabic Dialect Identification shared task"), ("NLP", "Natural language processing"),
    ("OBS", "Open Broadcaster Software"), ("PCM", "Pulse-code modulation"), ("PN", "Project network"),
    ("PR", "Performance requirement"), ("RM", "Responsibility matrix"), ("RTL", "Right to left"),
    ("SADA", "Saudi Audio Dataset for Arabic"), ("SDPA", "Scaled dot-product attention"),
    ("VAD", "Voice activity detection"), ("WBS", "Work breakdown structure"),
    ("WCAG", "Web Content Accessibility Guidelines"), ("WER", "Word error rate"), ("WP", "Work package"),
]

# Sections 1-3 were written as the October plan; these phrases pointed at that document.
OCTOBER_EDITS = {
    "problem definition and this plan.": "problem definition and the project plan.",
    "1.3 work plan and this report (Sections 1 to 4)": "1.3 work plan and the October 2026 report (Sections 1 to 3)",
    "end with the submission of this plan;": "end with the submission of the project plan;",
    "Sections 1 to 4 of this report": "October 2026 report (Sections 1 to 3)",
}
# Sections 4-13 referred back to the separate October report.
LATER_EDITS = {
    "the data plan of the October 2026 report (Table 10) to describe": "the data plan of the October 2026 report to describe",
}
ACKNOWLEDGEMENTS = [
    "I thank the course instructor for the feedback on the October project plan, and in particular for "
    "the request to compare the system on three dialects side by side, which became Appendix B.",
    "The evaluation rests on data and models that other people released openly: the SADA, Casablanca, "
    "FLEURS, Mixat and MUSAN corpora, OpenAI's Whisper, and the Arabic dialect checkpoint by A. Wasfy [43]. "
    "The TikTok creator @talal_sam agreed to have a live stream recorded for the demonstration video.",
]

ARABIC = re.compile(r"[؀-ۿ]+(?:[\s؀-ۿ]*[؀-ۿ])?")
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


# ------------------------------------------------------------------ low-level helpers

def set_text(p_el, text: str) -> None:
    """Replace a paragraph's text, keeping the formatting of its first run."""
    runs = p_el.findall(qn("w:r"))
    for r in runs[1:]:
        p_el.remove(r)
    first = runs[0]
    for child in list(first):
        if child.tag != qn("w:rPr"):
            first.remove(child)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    first.append(t)


def no_indent(p) -> None:
    p.paragraph_format.first_line_indent = Cm(0)


def add_text(p, text: str, bold=False, italic=False, sub=False, size=None):
    """Add text, splitting off Arabic so Word lays it out right to left."""
    pos = 0
    pieces = []
    for m in ARABIC.finditer(text):
        if m.start() > pos:
            pieces.append((text[pos:m.start()], False))
        pieces.append((m.group(0), True))
        pos = m.end()
    if pos < len(text):
        pieces.append((text[pos:], False))
    for piece, rtl in pieces:
        r = p.add_run(piece)
        r.bold = bold or None
        r.italic = italic or None
        if sub:
            r.font.subscript = True
        if size:
            r.font.size = size
        if rtl:
            r.font.rtl = True
            rpr = r._r.get_or_add_rPr()
            cs = OxmlElement("w:cs")
            rpr.append(cs)


def field_run(p, kind: str, instr: str = "") -> None:
    r = OxmlElement("w:r")
    if kind == "instr":
        el = OxmlElement("w:instrText")
        el.set(qn("xml:space"), "preserve")
        el.text = instr
    else:
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
    r.append(el)
    p._p.append(r)


def simple_field(p, instr: str, cached: str) -> None:
    field_run(p, "begin")
    field_run(p, "instr", instr)
    field_run(p, "separate")
    p.add_run(cached)
    field_run(p, "end")


def caption(doc, text: str):
    m = re.match(r"^(Table|Figure) (\d+)\.\s*(.*)$", text)
    kind, num, rest = m.groups()
    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    no_indent(p)
    p.paragraph_format.keep_with_next = kind == "Table"
    p.add_run(f"{kind} ")
    simple_field(p, f" SEQ {kind} \\* ARABIC ", num)
    p.add_run(f". {rest}")
    return p


def caption_to_seq(p_el) -> None:
    """Turn the number in a copied caption ('Table 12. ...') into a SEQ field."""
    runs = p_el.findall(qn("w:r"))
    t = runs[0].find(qn("w:t"))
    m = re.match(r"^(Table|Figure) (\d+)(\..*)$", t.text or "", re.S)
    assert m, f"caption run not as expected: {t.text!r}"
    kind, num, rest = m.groups()
    rpr = runs[0].find(qn("w:rPr"))

    def run(text=None, fld=None, instr=None):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        if text is not None:
            e = OxmlElement("w:t"); e.set(qn("xml:space"), "preserve"); e.text = text
        elif instr is not None:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = instr
        else:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), fld)
        r.append(e)
        return r

    new = [run(f"{kind} "), run(fld="begin"), run(instr=f" SEQ {kind} \\* ARABIC "), run(fld="separate"),
           run(num), run(fld="end"), run(rest)]
    anchor = runs[0]
    for r in new:
        anchor.addprevious(r)
    p_el.remove(anchor)


def heading(doc, text: str, level: int, new_page=False):
    p = doc.add_paragraph(text, style=f"Heading {level}")
    if new_page:
        p.paragraph_format.page_break_before = True
    return p


def shade(cell, hex_fill: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_fill)
    tcpr.append(shd)


def light(hex_fill: str) -> bool:
    r, g, b = (int(hex_fill[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b > 140


HEADER_GREY = "E8EBF1"   # the October report's header tint; Sections 4-13 tables have none, so it is dropped


def table(doc, rows, widths_pt=None, font=9):
    ncol = max(len(r) for r in rows)
    t = doc.add_table(rows=0, cols=ncol)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    if widths_pt:
        t.autofit = False
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for ci, c in enumerate(row):
            cell = cells[ci]
            p = cell.paragraphs[0]
            no_indent(p)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.0
            fill = c.get("fill")
            dark = fill and not light(fill)
            add_text(p, c["t"], bold=ri == 0 or c.get("b"), size=Pt(font))
            if dark:
                for r in p.runs:
                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            if fill and fill != HEADER_GREY:
                shade(cell, fill)
            if widths_pt:
                cell.width = Pt(widths_pt[ci])
    if widths_pt:
        grid = t._tbl.tblGrid
        for gc, w in zip(grid.findall(qn("w:gridCol")), widths_pt):
            gc.set(qn("w:w"), str(int(w * 20)))
    # repeat the header row on every page
    trpr = t.rows[0]._tr.get_or_add_trPr()
    trpr.append(OxmlElement("w:tblHeader"))
    doc.add_paragraph()
    return t


# ------------------------------------------------------------------ front matter

def front_matter(doc):
    body = doc.element.body
    els = list(body.iterchildren())
    texts = ["".join(t.text or "" for t in e.iter(qn("w:t"))) for e in els]

    def find(prefix, start=0, exact=False):
        for i in range(start, len(els)):
            t = texts[i].strip()
            if (t == prefix) if exact else t.startswith(prefix):
                return i
        raise KeyError(prefix)

    i_title = find("MULTIMODAL EMOTION RECOGNITION SYSTEM")
    set_text(els[i_title], TITLE.upper())
    i_name = find("Azra")
    set_text(els[i_name], AUTHOR)
    set_text(els[i_name + 1], STUDENT_ID)
    i_date = find("ISTANBUL")
    set_text(els[i_date], f"ISTANBUL, {DATE}")

    i_abs = find("ABSTRACT", exact=True)
    i_abs_title = find("Multimodal Emotion Recognition System", i_abs)
    set_text(els[i_abs_title], TITLE)
    set_text(els[find("Azra", i_abs_title)], AUTHOR)
    set_text(els[find("Multimodality characterizes", i_abs_title)], ABSTRACT)
    i_kw = find("Key Words", i_abs_title)
    kw_runs = els[i_kw].findall(qn("w:r"))
    for r in kw_runs[3:]:
        els[i_kw].remove(r)
    kw_runs[2].find(qn("w:t")).text = KEYWORDS

    # contents, list of tables, list of figures: replace the template's entries with Word fields
    i_toc = find("TABLE OF CONTENTS", exact=True)
    i_lot = find("LIST OF TABLES", i_toc + 1, exact=True)
    i_lof = find("LIST OF FIGURES", i_lot + 1, exact=True)
    i_abbr = find("LIST OF ABBREVIATIONS", i_lof + 1, exact=True)
    toc_old = els[i_toc + 1:i_lot]
    lot_old = [e for e in els[i_lot + 1:i_lof] if e.tag == qn("w:p")]
    lof_old = [e for e in els[i_lof + 1:i_abbr] if e.tag == qn("w:p")]
    # keep paragraphs that carry a section break; drop their field runs
    keep = [e for e in lot_old + lof_old if e.find(".//" + qn("w:sectPr")) is not None]
    for e in toc_old + lot_old + lof_old:
        if e in keep:
            for r in e.findall(qn("w:r")):
                e.remove(r)
        else:
            body.remove(e)
    abbr_old = els[i_abbr + 1:find("1. OVERVIEW", i_abbr, exact=True)]
    return {"toc": els[i_toc], "lot": els[i_lot], "lof": els[i_lof], "abbr": els[i_abbr],
            "abbr_old": abbr_old, "lof_tail": keep[-1] if keep else None}


def fill_lists(doc, anchors, headings, captions):
    """Write the contents and the two lists as fields with cached entries (no page numbers yet)."""

    def field_block(after, instr, entries):
        paras = []
        for i, (style, text) in enumerate(entries):
            p = doc.add_paragraph(style=style)
            if i == 0:
                field_run(p, "begin"); field_run(p, "instr", instr); field_run(p, "separate")
            p.add_run(text)
            paras.append(p._p)
        field_run(doc.paragraphs[-1] if False else _wrap(paras[-1], doc), "end")
        prev = after
        for el in paras:
            prev.addnext(el)
            prev = el

    field_block(anchors["toc"], ' TOC \\o "1-3" \\h \\z \\u ',
                [(f"toc {lvl}", text) for lvl, text in headings])
    field_block(anchors["lot"], ' TOC \\h \\z \\c "Table" ',
                [("table of figures", c) for c in captions if c.startswith("Table")])
    field_block(anchors["lof"], ' TOC \\h \\z \\c "Figure" ',
                [("table of figures", c) for c in captions if c.startswith("Figure")])

    # abbreviations: reuse the last template entry (it carries the section break)
    old = anchors["abbr_old"]
    last = old[-1]
    for e in old[:-1]:
        e.getparent().remove(e)
    prev = anchors["abbr"]
    for i, (ab, full) in enumerate(ABBREVIATIONS):
        if i == len(ABBREVIATIONS) - 1:
            p_el = last
            for r in p_el.findall(qn("w:r")):
                p_el.remove(r)
        else:
            p_el = copy.deepcopy(last)
            for r in p_el.findall(qn("w:r")):
                p_el.remove(r)
            ppr = p_el.find(qn("w:pPr"))
            sp = ppr.find(qn("w:sectPr")) if ppr is not None else None
            if sp is not None:
                ppr.remove(sp)
            prev.addnext(p_el)
        for kind, val in (("t", ab), ("tab", None), ("t", full)):
            r = OxmlElement("w:r")
            if kind == "tab":
                r.append(OxmlElement("w:tab"))
            else:
                t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = val; r.append(t)
            p_el.append(r)
        prev = p_el


class _wrap:
    """Lets field_run append to a raw <w:p> element."""

    def __init__(self, p_el, doc):
        self._p = p_el


# ------------------------------------------------------------------ Sections 1-3

def sections_1_to_3(doc, captions, headings):
    items = json.loads((OCT / "sections_1-3.json").read_text())
    figs = iter(sorted(OCT.glob("fig*.png")))
    pending_fig = None
    for it in items:
        k = it["kind"]
        if k in ("h1", "h2", "h3"):
            lvl = int(k[1])
            heading(doc, it["text"], lvl, new_page=lvl == 1)
            headings.append((lvl, it["text"]))
        elif k in ("p", "li", "eq"):
            p = doc.add_paragraph(style="Normal")
            runs = [list(r) for r in it["runs"]]
            text = "".join(r[0] for r in runs)
            for old, new in OCTOBER_EDITS.items():
                if old in text:
                    for r in runs:
                        if old in r[0]:
                            r[0] = r[0].replace(old, new)
                            break
                    else:
                        raise ValueError(f"edit spans runs: {old}")
            if k == "li":
                p.paragraph_format.first_line_indent = Cm(-0.63)
                p.paragraph_format.left_indent = Cm(1.26)
            if k == "eq":
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                no_indent(p)
            for t, b, i, s in runs:
                add_text(p, t, bold=b, italic=i, sub=s)
        elif k == "caption":
            captions.append(it["text"])
            if pending_fig is not None:
                pending_fig = None
            caption(doc, it["text"])
        elif k == "figure":
            path = next(figs)
            from PIL import Image
            w_px = Image.open(path).width
            p = doc.add_paragraph(style="Normal")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            no_indent(p)
            p.paragraph_format.keep_with_next = True
            p.add_run().add_picture(str(path), width=Pt(min(w_px / 250 * 72, 450)))
            pending_fig = path
        elif k == "table":
            rows = it["rows"]
            for row in rows:
                for c in row:
                    for o, n in OCTOBER_EDITS.items():
                        c["t"] = c["t"].replace(o, n)
            widths = it.get("widths")
            if rows[0][0]["t"] == "Task" and len(rows[0]) == 13:      # Gantt chart
                widths = [150] + [24] * 12
                table(doc, rows, widths, font=8)
            else:
                table(doc, rows, widths)


# ------------------------------------------------------------------ Sections 4-13

def renumber_tables(text: str) -> str:
    def dec(n: str) -> str:
        v = int(n)
        return str(v - 1) if v >= 11 else n

    def fix(m):
        nums = re.sub(r"\d+", lambda x: dec(x.group(0)), m.group(3))
        return m.group(1) + m.group(2) + nums

    return re.sub(r"\b(Tables?)(\s+)(\d+(?:(?:,\s*|\s+and\s+|\s+to\s+|\s*[-–]\s*)\d+)*)", fix, text)


def sections_4_to_13(doc, captions, headings):
    src = Document(str(LATER))
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    refs_added = []
    stop = False
    for el in list(src.element.body.iterchildren()):
        if el.tag == qn("w:sectPr"):
            continue
        text = "".join(t.text or "" for t in el.iter(qn("w:t")))
        if el.tag == qn("w:p") and text.startswith("REFERENCES ADDED"):
            stop = True
            continue
        if stop:
            if re.match(r"^\[\d+\]", text):
                refs_added.append(text)
            continue
        new = copy.deepcopy(el)
        # text edits: drop the pointer to the old Table 10, then shift table numbers 11-31 down by one
        for t in new.iter(qn("w:t")):
            if t.text:
                for old, rep in LATER_EDITS.items():
                    t.text = t.text.replace(old, rep)
                t.text = renumber_tables(t.text)
        # images and other relationships
        for node in new.iter():
            for attr, rid in list(node.attrib.items()):
                if not attr.startswith("{%s}" % R_NS):
                    continue
                rel = src.part.rels[rid]
                if rel.reltype == RT.IMAGE:
                    new_rid, _ = doc.part.get_or_add_image(io.BytesIO(rel.target_part.blob))
                elif rel.is_external:
                    new_rid = doc.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
                else:
                    raise ValueError(f"unhandled relationship {rel.reltype}")
                node.set(attr, new_rid)
        if new.tag == qn("w:p"):
            ntext = "".join(t.text or "" for t in new.iter(qn("w:t")))
            ppr = new.find(qn("w:pPr"))
            style = ppr.find(qn("w:pStyle")).get(qn("w:val")) if ppr is not None and ppr.find(qn("w:pStyle")) is not None else ""
            m = re.match(r"Heading(\d)", style)
            if m:
                lvl = int(m.group(1))
                headings.append((lvl, ntext))
                if lvl == 1:
                    from docx.text.paragraph import Paragraph
                    Paragraph(new, doc._body).paragraph_format.page_break_before = True
            elif re.match(r"^(Table|Figure) \d+\. ", ntext):
                captions.append(ntext)
                caption_to_seq(new)
        sect.addprevious(new)
    return refs_added


def check_cross_run_table_refs(doc) -> list[str]:
    """Table numbers split across runs would escape the renumbering; list any such paragraph."""
    bad = []
    for p in doc.element.body.iter(qn("w:p")):
        ts = [t.text or "" for t in p.iter(qn("w:t"))]
        whole = len(re.findall(r"\bTables?\s+\d", "".join(ts)))
        parts = sum(len(re.findall(r"\bTables?\s+\d", t)) for t in ts)
        if whole != parts and not any("SEQ" in (x.text or "") for x in p.iter(qn("w:instrText"))):
            bad.append("".join(ts)[:120])
    return bad


# ------------------------------------------------------------------ back matter

def back_matter(doc, refs_added, captions, headings):
    heading(doc, "ACKNOWLEDGEMENTS", 1, new_page=True)
    headings.append((1, "ACKNOWLEDGEMENTS"))
    for t in ACKNOWLEDGEMENTS:
        p = doc.add_paragraph(style="Normal")
        add_text(p, t)

    heading(doc, "REFERENCES", 1, new_page=True)
    headings.append((1, "REFERENCES"))
    october = json.loads((OCT / "references.json").read_text())
    entries = [f"[{r['n']}] {r['text']}" for r in october] + refs_added
    nums = [int(re.match(r"\[(\d+)\]", e).group(1)) for e in entries]
    assert nums == list(range(1, len(nums) + 1)), "reference numbers are not continuous"
    for e in entries:
        p = doc.add_paragraph(style="Normal")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-1.0)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(4)
        add_text(p, e, size=Pt(10))

    heading(doc, "APPENDIX A", 1, new_page=True)
    headings.append((1, "APPENDIX A"))
    p = doc.add_paragraph(style="Normal")
    add_text(p, "Project materials", bold=True)
    for lead, text in [
        ("Project page. ", "https://lahja-live.vercel.app shows the system on a recorded TikTok LIVE test "
                           "stream and plays the three-dialect comparison of Appendix B."),
        ("Source code and evaluation logs. ", "The GitHub repository Albotiaa/lahja-live (private) holds the "
                                              "code, configuration, data manifests and the logs of every run. "
                                              "Section 12.1 describes what it contains and how to repeat the "
                                              "measurements."),
        ("Colab notebook. ", "Lahja_Live_Colab_executed.ipynb, submitted with this report, runs the core "
                             "method on a free Colab GPU without the repository and keeps its outputs."),
    ]:
        p = doc.add_paragraph(style="Normal")
        add_text(p, lead, bold=True)
        add_text(p, text)

    heading(doc, "APPENDIX B", 1, new_page=True)
    headings.append((1, "APPENDIX B"))
    p = doc.add_paragraph(style="Normal")
    add_text(p, "Three dialects side by side", bold=True)
    clips = json.loads(DIALECTS.read_text())["clips"]
    n_tab = sum(1 for c in captions if c.startswith("Table")) + 1
    p = doc.add_paragraph(style="Normal")
    add_text(p, (
        "The project page plays one clip from each of three test sets at the same time (Saudi TV speech "
        "from SADA, Egyptian and Emirati speech from Casablanca), with the captions that Lahja Live and "
        "Deepgram Nova-3 produced for that audio in the frozen test runs of Section 9.3. A clip starts at "
        "the beginning of the first test session and ends after the first utterance that finishes past "
        "28 s, so no utterance is cut in half. "
        f"Table {n_tab} scores each clip. With 3 to 9 utterances per clip, the numbers show what a viewer "
        "would see on these clips; they are not a measurement of either system, which is what Table 23 "
        "gives on the full test sets."))
    cap = (f"Table {n_tab}. The three demonstration clips: CER, median caption delay and rewritten "
           "words for Lahja Live (L), Deepgram Nova-3 (D) and stock Whisper offline (S).")
    captions.append(cap)
    caption(doc, cap)
    rows = [[{"t": h} for h in ["Clip", "Length (s)", "Utterances", "CER L / D / S (%)",
                                "Median delay L / D (s)", "Rewritten L / D (%)"]]]
    for c in clips:
        L, D = c["clip"]["lahja"], c["clip"]["deepgram"]
        rows.append([{"t": f"{c['label']} ({c['source'].split(' · ')[0]})"},
                     {"t": f"{c['duration']:.1f}"}, {"t": str(c["utterances"])},
                     {"t": f"{L['cer']:.1f} / {D['cer']:.1f} / {c['clip']['stock_cer']:.1f}"},
                     {"t": f"{L['delay_median']:.2f} / {D['delay_median']:.2f}"},
                     {"t": f"{L['rewritten']:.1f} / {D['rewritten']:.1f}"}])
    table(doc, rows, [95, 55, 60, 85, 85, 75])
    p = doc.add_paragraph(style="Normal")
    add_text(p, ("Delay is the time from the end of a spoken word to its first display. Rewritten words are "
                 "displayed words that later changed. Stock Whisper runs offline on whole utterances, so it "
                 "has no delay or rewrites to report."), italic=True, size=Pt(9))


# ------------------------------------------------------------------ build

def unique_drawing_ids(doc) -> None:
    for i, el in enumerate(doc.element.body.iter(qn("wp:docPr")), start=1):
        el.set("id", str(i))


def prune_media(doc) -> int:
    xml = doc.element.xml
    dropped = 0
    for rid, rel in list(doc.part.rels.items()):
        if rel.reltype == RT.IMAGE and f'"{rid}"' not in xml:
            del doc.part.rels[rid]
            dropped += 1
    return dropped


def main():
    doc = Document(str(TEMPLATE))
    anchors = front_matter(doc)
    body = doc.element.body
    # remove the template's sample body (everything from "1. OVERVIEW" to the final section properties)
    started = False
    for el in list(body.iterchildren()):
        text = "".join(t.text or "" for t in el.iter(qn("w:t"))).strip()
        if el.tag == qn("w:p") and text == "1. OVERVIEW":
            started = True
        if started and el.tag != qn("w:sectPr"):
            body.remove(el)

    headings = [(1, "ABSTRACT"), (1, "TABLE OF CONTENTS"), (1, "LIST OF TABLES"), (1, "LIST OF FIGURES"),
                (1, "LIST OF ABBREVIATIONS")]
    captions: list[str] = []
    sections_1_to_3(doc, captions, headings)
    refs_added = sections_4_to_13(doc, captions, headings)
    back_matter(doc, refs_added, captions, headings)

    # the field paragraphs are created at the end of the body and moved up by fill_lists
    fill_lists(doc, anchors, headings, captions)

    settings = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    after = ["hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
             "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
             "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown", "smartTagType",
             "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator"]
    nxt = next((c for c in settings if c.tag.split("}")[1] in after), None)   # schema order
    nxt.addprevious(upd) if nxt is not None else settings.append(upd)

    unique_drawing_ids(doc)
    dropped = prune_media(doc)
    doc.core_properties.title = TITLE
    doc.core_properties.author = AUTHOR
    doc.save(str(OUT))

    bad = check_cross_run_table_refs(doc)
    tab_caps = [c for c in captions if c.startswith("Table")]
    fig_caps = [c for c in captions if c.startswith("Figure")]
    assert [int(re.match(r"Table (\d+)", c).group(1)) for c in tab_caps] == list(range(1, len(tab_caps) + 1)), tab_caps
    assert [int(re.match(r"Figure (\d+)", c).group(1)) for c in fig_caps] == list(range(1, len(fig_caps) + 1)), fig_caps
    print(f"wrote {OUT.relative_to(ROOT)}: {len(headings)} headings, {len(tab_caps)} tables, "
          f"{len(fig_caps)} figures, {len(refs_added) + 70} references, {dropped} template images dropped")
    if bad:
        print("table references split across runs (not renumbered):", *bad, sep="\n  ")


if __name__ == "__main__":
    main()
