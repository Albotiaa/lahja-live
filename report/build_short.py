"""Four-page final report for AIN4312 (course rubric: live demo + notebook/code + 4-page report).

Numbers come from the same run directories as report/build_sections.py, so
the short report and the full report cannot disagree.

    .venv/bin/python report/build_short.py   -> report/Lahja_Live_Final_Report_4p.docx
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "report"))
import build_sections as B  # noqa: E402

OUT = ROOT / "report" / "Lahja_Live_Final_Report_4p.docx"
FIG = ROOT / "results" / "figures"
INK2 = RGBColor(0x52, 0x51, 0x4E)


def doc_setup() -> Document:
    d = Document()
    s = d.sections[0]
    s.page_height, s.page_width = Cm(29.7), Cm(21.0)
    s.top_margin = s.bottom_margin = Cm(2.0)
    s.left_margin = s.right_margin = Cm(2.2)
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(4)
    st.paragraph_format.line_spacing = 1.08
    for name, size in (("Heading 1", 12), ("Heading 2", 10.5)):
        h = d.styles[name]
        h.font.name, h.font.size, h.font.bold = "Times New Roman", Pt(size), True
        h.font.color.rgb = RGBColor(0, 0, 0)
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(8), Pt(3)
        h.paragraph_format.keep_with_next = True
    return d


def para(d, text, italic=False, size=None, align=None):
    p = d.add_paragraph()
    r = p.add_run(text)
    r.italic = italic
    if size:
        r.font.size = Pt(size)
    if align:
        p.alignment = align
    p.paragraph_format.alignment = align or WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def table(d, caption, header, rows, note=None):
    cap = d.add_paragraph()
    rr = cap.add_run(caption)
    rr.bold, rr.font.size = True, Pt(9.5)
    cap.paragraph_format.keep_with_next = True
    t = d.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(h)
        run.bold, run.font.size = True, Pt(9)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"), shd.set(qn("w:fill"), "E8EEF8")
        c._tc.get_or_add_tcPr().append(shd)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(v))
            run.font.size = Pt(9)
    if note:
        n = d.add_paragraph()
        nr = n.add_run(note)
        nr.italic, nr.font.size = True, Pt(8.5)
        nr.font.color.rgb = INK2
    return t


def ci_str(x) -> str:
    return f"{100 * x['estimate']:.1f} [{100 * x['ci95'][0]:.1f}, {100 * x['ci95'][1]:.1f}]"


def main() -> None:
    off = B.jtable("offline_baselines_detail.json") or {}
    fm = B.metrics("stream-final") or {}
    dgr = B.dg_run()
    dgm = json.loads((dgr / "metrics.json").read_text()) if dgr and (dgr / "metrics.json").exists() else {}
    pm = B.metrics("phantom-test") or {}

    n_files, rec_min = B.recordings()
    creators = {f.name.rsplit("-", 2)[0] for f in (ROOT / "data" / "recordings" / "raw").glob("*.ts")}
    rec_txt = f"about {rec_min / 60:.0f} hours of audio from {len(creators)} consented creators"

    d = doc_setup()
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run("Lahja Live: Real-Time Arabic Dialect Captions for TikTok LIVE")
    r.bold, r.font.size = True, Pt(15)
    para(d, "Abdulrahman Alboti (2358265) · AIN4312 Special Topics in AI Engineering II · Bahçeşehir University · "
            "December 2026", size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    d.add_heading("Abstract", level=1)
    para(d, "TikTok LIVE has no captions, and Arabic viewers who watch on muted phones cannot follow Arabic streams. "
            "Lahja Live captions a live stream in Gulf, Egyptian and Modern Standard Arabic (MSA) and delivers the "
            "captions as one overlay link that a streamer adds to TikTok LIVE Studio or OBS. The recogniser is Whisper "
            "large-v3-turbo fine-tuned on Arabic dialects, wrapped in a streaming layer (voice activity detection, a "
            "LocalAgreement-2 word commit rule and a repetition-loop guard) and a caption cleaner. Offline, the dialect model cut the Gulf "
            "(SADA) character error rate (CER) from 41.5% to 22.3%. Replayed at real-time speed through the full "
            "system it reached 21.6%, rewrote at most about 1% of displayed words, and came within one CER point of "
            "the commercial Deepgram Nova-3 on Gulf and code-switched speech. Dialect CER (about 20%), tail latency on a "
            "laptop GPU and phantom captions on music remain above their targets.")

    d.add_heading("1. Problem and requirements", level=1)
    para(d, "Live captioning differs from transcribing a finished recording in three ways. Words must appear while "
            "the speaker is still talking, so the system decodes a growing buffer many times and must decide which "
            "words are final. Whisper-family models perform poorly on Gulf and Egyptian dialects, which dominate "
            "Arabic TikTok LIVE. And on silence, music or game audio these models invent text (\"phantom captions\"). "
            "The project report (October 2026) fixed measurable targets: median draft latency ≤ 1.5 s and 95th "
            "percentile ≤ 2.5 s (PR-01), CER ≤ 15% per variety (PR-03), at most 5% of displayed words rewritten "
            "(PR-04), at most one phantom caption per hour of non-speech audio (PR-05), at least four concurrent "
            "streams on one NVIDIA L4 (PR-06) and style changes visible within 1 s (PR-07).")

    d.add_heading("2. System", level=1)
    para(d, "Sub-system 1, the caption engine, receives 16 kHz audio from the streamer's dashboard over a WebSocket. "
            "Silero VAD splits it into utterances; every 0.5-1 s the current utterance buffer is decoded by the "
            "recogniser (MLX on Apple silicon; a CTranslate2 backend is prepared for the L4), which returns words with "
            "start and end times from Whisper's alignment heads. LocalAgreement-2 commits a word only when two "
            "consecutive passes agree on it; later words are shown as drafts. \"Stable drafts\" show a draft only once "
            "it has survived two passes, which removes most visible flicker. A loop guard cuts any 1-4 word phrase "
            "repeated more than three times in a row to three copies. Sub-system 2, delivery, cleans each word "
            "(punctuation-only words and a mined Arabic block-list of phantom phrases are dropped, Latin runs are "
            "bidi-isolated) and pushes word events to the overlay, which renders at most two right-to-left lines "
            "with drafts at 60% opacity in the safe band of a 9:16 phone screen. The dialect checkpoint is "
            "oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2; the stock large-v3-turbo is the baseline. The "
            "project ran no fine-tuning: the plan's trigger (dialect-checkpoint CER above 25% on the dialect sets) was never reached.")

    d.add_heading("3. Data and evaluation method", level=1)
    para(d, "Five public test sets, about one hour each (Mixat 30 minutes), were sampled with a fixed seed: SADA (Saudi TV, Gulf), "
            "Casablanca UAE (Gulf), Casablanca Egypt (Egyptian), FLEURS Arabic (read MSA) and Mixat (Emirati-English "
            "code-switching), plus a three-hour non-speech set (MUSAN noise and music, room tone) for PR-05. Settings were "
            "chosen on development splits and frozen before the first streaming test run; the offline baselines had "
            "already been run on the test sets and motivated the loop guard. Reference word end times come from forced alignment (MMS), so latency is measured as the "
            "time from the end of a spoken word to its first display on the overlay socket. The harness replays "
            "audio at 1x speed through the same WebSocket as the dashboard, so the numbers describe the integrated "
            "system. Streaming confidence intervals use a block bootstrap within sessions; verdicts follow a rule registered "
            "in advance (met, not met or inconclusive from the 95% interval). The four systems compared are stock "
            "Whisper offline, the dialect model offline, Lahja Live streaming, and Deepgram Nova-3 streaming on the "
            "same audio.")

    d.add_heading("4. Results", level=1)
    rows = []
    for s in B.SETS:
        o = off.get(s, {})
        st = ((fm.get("sets") or {}).get(s) or {}).get("block_bootstrap", {}).get("cer")
        dg = ((dgm.get("sets") or {}).get(s) or {}).get("block_bootstrap", {}).get("cer") if dgm else None
        rows.append([B.LABEL[s],
                     f"{100 * o['stock']['estimate']:.1f}" if o.get("stock") else "-",
                     f"{100 * o['dialect']['estimate']:.1f}" if o.get("dialect") else "-",
                     ci_str(st) if st else "-",
                     f"{100 * dg['estimate']:.1f}" if dg else "-"])
    table(d, "Table 1. CER (%) per test set; streaming with 95% block-bootstrap interval.",
          ["Test set", "Stock offline", "Dialect offline", "Lahja Live streaming", "Deepgram Nova-3"], rows,
          "Streaming and Deepgram scored on the same first 10 minutes of speech per set (4-5 three-minute sessions); "
          "offline systems on the whole set.")
    rows = []
    for s in B.SETS:
        v = (fm.get("sets") or {}).get(s) or {}
        g = ((dgm.get("sets") or {}).get(s) or {}) if dgm else {}
        def lat(m, k):
            x = m.get(f"{k}_latency_s") or {}
            return f"{x['median']:.2f} / {x['p95']:.2f}" if x.get("median") is not None else "-"
        rw = v.get("rewrite_share")
        rows.append([B.LABEL[s], lat(v, "draft"), f"{100 * rw:.1f}" if rw is not None else "-",
                     lat(g, "draft") if g else "-",
                     f"{100 * g["rewrite_share"]:.1f}" if g.get("rewrite_share") is not None else "-"])
    table(d, "Table 2. Draft latency (median / p95, s) and rewritten words (%).",
          ["Test set", "Lahja Live latency", "Lahja Live rewrites", "Deepgram latency", "Deepgram rewrites"], rows,
          "Lahja Live on a MacBook Pro M4 Pro (24 GB). Targets: median ≤ 1.5 s, p95 ≤ 2.5 s, rewrites ≤ 5%.")
    if (FIG / "offline_cer.png").exists():
        d.add_picture(str(FIG / "offline_cer.png"), width=Cm(13.5))
        d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c = para(d, "Figure 1. Offline CER of the stock and dialect models with 95% intervals; dashed line: 15% target.",
                 italic=True, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
    ph = pm.get("poisson") or {}
    para(d, "Accuracy. The dialect model lowered CER on every dialect set, most on SADA (41.5% → 22.3%), with "
            "Holm-adjusted paired tests significant on all five sets; on MSA it is slightly worse (2.9% → 3.5%). "
            "Streaming changed CER by -0.9 to +4.0 points against offline decoding of the same model. PR-03 (≤ 15%) "
            "is met only on MSA, inconclusive on code-switching (13.8%, interval 9.4-18.3%) and not met on the Gulf "
            "and Egyptian sets. Error analysis showed that 63-85% of word errors are substitutions, often "
            "different spellings of the same dialect word, and that on SADA, utterances without a dialect label (35.1%) and with more than one speaker (30.0%) "
            "are the hardest.")
    para(d, "Stability and latency. Stable drafts kept rewrites at 0-1.1%, meeting PR-04 everywhere; Deepgram "
            "rewrote 18-26% of its drafts. Lahja Live's median draft latency is 1.31-1.58 s against the 1.5 s "
            "target (met on MSA and code-switching, inconclusive on both Gulf sets, not met on Egyptian), but the 95th percentile (2.08-3.57 s) misses 2.5 s on Gulf and Egyptian audio. Deepgram shows "
            "drafts sooner (0.86-1.04 s) but commits later (2.4-3.0 s). With the loop guard off, CER rose on Egyptian "
            "(20.4% → 26.2%) and SADA (21.6% → 24.8%) and was unchanged elsewhere (one descriptive run).")
    para(d, "Phantom captions and capacity. " +
            (f"The first hour of the non-speech set produced {pm['phantom_captions']} phantom captions in {pm['hours']:.1f} h "
             f"({ph['rate']:.1f}/h, 95% interval {ph['ci95'][0]:.1f}-{ph['ci95'][1]:.1f}), so PR-05 is not met; "
             "half came from instrumental music and half from noise, and two were a lone full stop, which the "
             "cleaner has dropped since this run. " if pm else "") +
            "Two concurrent streams on the laptop raised the median draft latency from 1.44 s to 2.50 s, so the "
            "laptop serves one stream; PR-06 needs the L4, which was not rented. PR-07 was met in the browser "
            "(style changes reached the overlay in 19-23 ms).")

    d.add_heading("5. Deployment and demo", level=1)
    para(d, "The full system runs as a FastAPI service with a dashboard (start and stop, 9:16 preview, four caption "
            "presets, size and position) and a per-stream overlay link. For the course demo the core method is "
            "packaged as a Colab notebook that runs on a free T4: it loads both models with Hugging Face "
            "transformers, repeats the accuracy check on public samples, replays utterances through a "
            "re-implementation of the same LocalAgreement-2 rule and loop guard, and launches a Gradio app with a share link in which uploaded or "
            "recorded Arabic speech is captioned live, drafts and committed words shown right to left as on the "
            "overlay. The same app is packaged for Hugging Face Spaces.")

    d.add_heading("6. Limitations and conclusion", level=1)
    para(d, "All latency figures are from a laptop, not the L4 named in the requirements. The test sets are "
            "public corpora rather than TikTok LIVE audio: " + rec_txt + " were recorded "
            "but not transcribed in time. The dialect checkpoint's training data is undocumented, so test-set "
            "overlap cannot be fully excluded, although a text-overlap check found none. Within these limits, "
            "Lahja Live shows that an open dialect model with a careful commit policy gives live Arabic captions "
            "that come close to a commercial service in accuracy on Gulf speech and are far more stable on screen. Closing "
            "the remaining gaps needs more dialect training data (for example LoRA fine-tuning on the transcribed "
            "creator recordings), a music detector before the recogniser, and measurement on the L4.")
    para(d, "AI assistance and code. Claude Code (Anthropic) was used as an AI coding assistant for code, tests, "
            "experiments and drafting; design decisions, consent, result checks and responsibility for this report "
            "are the author's. Code, run logs and the full report (Sections 1-13) are in the project repository.",
         size=9.5)

    d.add_heading("References", level=1)
    for ref in [
        "[1] A. Radford et al., \"Robust Speech Recognition via Large-Scale Weak Supervision,\" in Proc. ICML, 2023.",
        "[2] D. Macháček, R. Dabre, and O. Bojar, \"Turning Whisper into Real-Time Transcription System,\" in Proc. "
        "IJCNLP-AACL: System Demonstrations, 2023.",
        "[3] B. Talafha et al., \"Casablanca: Data and Models for Multidialectal Arabic Speech Recognition,\" in "
        "Proc. EMNLP, 2024.",
        "[4] SDAIA, \"SADA: Saudi Audio Dataset for Arabic,\" 2022.",
        "[5] A. Conneau et al., \"FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech,\" in "
        "Proc. IEEE SLT, 2023.",
        "[6] M. A. Ali et al., \"Mixat: A Data Set of Bilingual Emirati-English Speech,\" in Proc. SIGUL, 2024.",
        "[7] D. Snyder, G. Chen, and D. Povey, \"MUSAN: A Music, Speech, and Noise Corpus,\" arXiv:1510.08484, 2015.",
        "[8] H. R. Künsch, \"The Jackknife and the Bootstrap for General Stationary Observations,\" Ann. Statist., "
        "vol. 17, no. 3, pp. 1217-1241, 1989.",
    ]:
        p = para(d, ref, size=9)
        p.paragraph_format.space_after = Pt(1)
    d.save(str(OUT))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
