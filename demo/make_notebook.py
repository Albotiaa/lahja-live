"""Builds demo/Lahja_Live_Colab.ipynb, the course notebook for the final demo.

The notebook is self-contained (it does not need this private repository):
it ports the scoring normalisation (lahja/delivery/normalise.py), the loop
guard (lahja/engine/loopguard.py) and the LocalAgreement-2 commit policy
(lahja/engine/policy.py) into short cells, runs a small accuracy check on
public test splits, replays an utterance as a live stream, and launches a
Gradio demo with a share link.

    .venv/bin/python demo/make_notebook.py          -> demo/Lahja_Live_Colab.ipynb
    .venv/bin/python demo/make_notebook.py --script -> demo/_notebook_as_script.py (local test)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

CELLS: list[tuple[str, str]] = []


def md(text: str) -> None:
    CELLS.append(("markdown", text.strip("\n")))


SPACE: list[str] = []   # code cells that also go into the Hugging Face Space app


def code(text: str, space: bool = False) -> None:
    CELLS.append(("code", text.strip("\n")))
    if space:
        SPACE.append(text.strip("\n"))


md("""
# Lahja Live: real-time Arabic dialect captions

AIN4312 final project. Lahja Live turns the audio of a TikTok LIVE into Arabic captions
(Gulf, Egyptian and MSA) that a streamer adds to their stream as one overlay link.

This notebook shows the core of the system end to end, on a free Colab T4:

1. **Recogniser**: Whisper large-v3-turbo fine-tuned on Arabic dialects, against the stock model.
2. **Accuracy check**: character error rate (CER) on small samples of public test sets.
3. **Streaming**: how a growing audio buffer becomes *draft* words (may still change) and
   *committed* words (never change), with the LocalAgreement-2 rule.
4. **Results** of the full evaluation that ran on the project laptop.
5. **Live demo**: a Gradio app with a share link. Upload or record Arabic speech and watch the captions appear.

Runtime: *Runtime > Change runtime type > T4 GPU*, then *Runtime > Run all* (about 15 minutes).
""")

md("## 1. Setup")
code("""
!pip -q install gradio rapidfuzz
""")
code("""
import io, os, re, time, unicodedata, warnings
from collections import deque
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
import librosa
from rapidfuzz.distance import Levenshtein
from datasets import load_dataset, Audio
from transformers import GenerationConfig, WhisperForConditionalGeneration, WhisperProcessor

from transformers.utils import logging as hf_logging
hf_logging.set_verbosity_error()   # keep the notebook output readable
warnings.filterwarnings("ignore")

DEVICE = "cuda:0" if torch.cuda.is_available() else "cpu"
DTYPE = torch.float16 if DEVICE.startswith("cuda") else torch.float32
print("device:", DEVICE, torch.cuda.get_device_name(0) if DEVICE.startswith("cuda") else "")
SR = 16_000  # Whisper expects 16 kHz mono audio
""", space=True)

md("""
## 2. Scoring normalisation and CER

Both systems are scored on the same normalised text (report Section 4.5): diacritics, tatweel
and punctuation are removed, alef forms, alef maqsura and ta marbuta are unified, and Eastern
Arabic digits become Western digits. CER = character edits / reference characters, pooled over
all utterances of a set.
""")
code("""
DIACRITICS = re.compile(r"[\\u0610-\\u061A\\u064B-\\u065F\\u0670\\u06D6-\\u06ED]")
ALEF = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
SCORING_ONLY = str.maketrans({"ى": "ي", "ة": "ه"})
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

def for_scoring(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = DIACRITICS.sub("", text).replace("ـ", "")
    text = text.translate(ALEF).translate(SCORING_ONLY).translate(DIGITS)
    # every punctuation mark or symbol (Unicode categories P and S) becomes a space
    text = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text).lower()
    return re.sub(r"\\s+", " ", text).strip()

def pooled_cer(refs, hyps) -> float:
    edits = sum(Levenshtein.distance(for_scoring(r), for_scoring(h)) for r, h in zip(refs, hyps))
    chars = sum(len(for_scoring(r)) for r in refs)
    return edits / max(1, chars)

print(for_scoring("إنّ الكتابةَ، رقم ٣!"), "| CER example:", round(pooled_cer(["مرحبا بكم"], ["مرحبا بك"]), 3))
""", space=True)

md("""
## 3. Load the two recognisers

* **Stock**: `openai/whisper-large-v3-turbo`, the baseline.
* **Dialect**: `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2`, the same architecture
  fine-tuned on dialectal Arabic. Lahja Live uses this one.

The dialect checkpoint ships no feature-extractor config, so both models share the stock
processor (same mel features and tokenizer) and generation settings. Language is locked to Arabic
and decoding is greedy (one pass, no beam search), as in the live system.
""")
code("""
STOCK = os.environ.get("LAHJA_STOCK", "openai/whisper-large-v3-turbo")
DIALECT = os.environ.get("LAHJA_DIALECT", "oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2")
processor = WhisperProcessor.from_pretrained(STOCK)
gen_config = GenerationConfig.from_pretrained(STOCK)  # same alignment heads; the dialect copy stores eos as a list

def load(model_id):
    model = WhisperForConditionalGeneration.from_pretrained(model_id, dtype=DTYPE).to(DEVICE).eval()
    model.generation_config = gen_config
    return model

models = {"stock": load(STOCK), "dialect": load(DIALECT)}
print("models loaded")
""", space=True)

md("""
## 4. Decoding with word times, and the loop guard

Lahja Live needs every word with its start and end time, because the streaming policy works on
words. Whisper sometimes loops ("ال ال ال ..."); on the Gulf test set these loops caused 17% of all
character errors. The loop guard cuts any 1- to 4-word phrase repeated more than 3 times in a row
down to 3 copies (people repeat a word two or three times, practically never four).
""")
code("""
@dataclass
class Word:
    text: str
    start: float
    end: float

def collapse_loops(words, max_repeats=3, max_n=4):
    keys = [for_scoring(w.text) for w in words]
    keep = [True] * len(words)
    i = 0
    while i < len(words):
        for n in range(1, max_n + 1):
            gram = keys[i:i + n]
            if len(gram) < n or not all(gram):
                break
            reps = 1
            while keys[i + reps * n: i + (reps + 1) * n] == gram:
                reps += 1
            if reps > max_repeats:
                for j in range(i + max_repeats * n, i + reps * n):
                    keep[j] = False
                i += reps * n - 1
                break
        i += 1
    return [w for w, k in zip(words, keep) if k]

@torch.no_grad()
def decode_words(audio: np.ndarray, which="dialect", offset=0.0):
    # one greedy pass; word times come from cross-attention of the alignment heads (DTW)
    inp = processor(audio.astype(np.float32), sampling_rate=SR, return_tensors="pt", return_attention_mask=True)
    out = models[which].generate(inp.input_features.to(DEVICE, DTYPE), attention_mask=inp.attention_mask.to(DEVICE),
                                 language="ar", task="transcribe", num_beams=1, max_new_tokens=200,
                                 return_token_timestamps=True, return_dict_in_generate=True)
    ids = out["sequences"][0].tolist()
    times = out["token_timestamps"][0].tolist()
    pieces = processor.tokenizer.convert_ids_to_tokens(ids)
    words, group = [], []   # group = (token id, time) of the word being built
    dur = len(audio) / SR   # Whisper pads to 30 s: keep times inside the real audio
    def close(next_time):
        if group:
            text = processor.tokenizer.decode([i for i, _ in group]).strip()
            if text:
                end = min(next_time, dur)
                start = min(group[0][1], end)
                words.append(Word(text, offset + start, offset + end))
            group.clear()
    for k, (i, piece) in enumerate(zip(ids, pieces)):
        if i >= processor.tokenizer.eos_token_id:   # special tokens (start, language, task, end)
            close(times[k]); continue
        if piece.startswith("Ġ"):                   # byte-level BPE marks a leading space with Ġ
            close(times[k])
        group.append((i, times[k]))
    close(times[-1])
    return collapse_loops(words)

def decode_text(audio, which="dialect"):
    return " ".join(w.text for w in decode_words(audio, which))

demo_loop = [Word(t, i, i + 0.5) for i, t in enumerate("يلا يلا يلا يلا يلا يلا نبدأ".split())]
print(" ".join(w.text for w in collapse_loops(demo_loop)))
""", space=True)

md("""
## 5. A quick accuracy check on public test sets

The full evaluation (Section 7) used about one hour of audio per variety. Here we take the first
utterances of three public test splits so the notebook stays short: SADA (Saudi, Gulf),
Casablanca Egypt (Egyptian) and Casablanca UAE (Gulf). This is a sanity check that the
dialect model beats the stock model, not the evaluation itself.
""")
code("""
N_PER_SET = int(os.environ.get("LAHJA_N", 20))
SETS = {  # name: (dataset repo, config, transcript column)
    "Gulf (SADA)":        ("MohamedRashad/SADA22", "default", "cleaned_text"),
    "Egyptian (Casablanca)": ("UBC-NLP/Casablanca", "Egypt", "transcription"),
    "Gulf (Casablanca UAE)": ("UBC-NLP/Casablanca", "UAE", "transcription"),
}

def load_audio(cell) -> np.ndarray:
    # decode the stored bytes ourselves: robust across datasets versions
    y, _ = librosa.load(io.BytesIO(cell["bytes"]), sr=SR, mono=True)
    return y

def sample_set(repo, config, column, n):
    ds = load_dataset(repo, config, split="test", streaming=True).cast_column("audio", Audio(decode=False))
    rows = []
    for row in ds:
        ref = (row.get(column) or "").strip()
        if not ref:
            continue
        y = load_audio(row["audio"])
        if 1.0 <= len(y) / SR <= 20.0:
            rows.append((y, ref))
        if len(rows) == n:
            break
    return rows

samples = {name: sample_set(*spec, N_PER_SET) for name, spec in SETS.items()}
print({k: len(v) for k, v in samples.items()})
""")
code("""
rows = []
for name, utts in samples.items():
    refs = [r for _, r in utts]
    hyps = {m: [decode_text(y, m) for y, _ in utts] for m in ("stock", "dialect")}
    rows.append({"set": name, "utterances": len(utts),
                 "stock CER %": round(100 * pooled_cer(refs, hyps["stock"]), 1),
                 "dialect CER %": round(100 * pooled_cer(refs, hyps["dialect"]), 1)})
    y, ref = utts[0]
    print(f"{name}\\n  reference: {ref}\\n  stock:     {hyps['stock'][0]}\\n  dialect:   {hyps['dialect'][0]}\\n")
quick = pd.DataFrame(rows)
quick
""")

md("""
## 6. Streaming: drafts and committed words

On a live stream we cannot wait for the speaker to finish. Every *step* (1 s here) the audio
buffer grows and is decoded again. The newest words often change between passes, so the
**LocalAgreement-2** rule (Macháček et al., 2023) only *commits* a word once two consecutive
passes agree on it; the remaining words are *drafts* (60% opacity on the overlay).
A draft is only shown once it has appeared in two passes in a row ("stable drafts"): most words
that later change were seen in a single pass, so this keeps changing words off the screen.

    committed ← committed + LCP(previous pass, current pass)     (beyond what is already committed)
    drafts    = rest of the current pass

Committed words never change on screen. When the buffer grows past 15 s it is cut at the end of
the last committed word, so each decoding pass stays short.
""")
code("""
from difflib import SequenceMatcher

OVERLAP_WINDOW_S, MAX_OVERLAP = 0.3, 5

class LocalAgreement:
    def __init__(self):
        self.committed, self.previous = [], None

    def _new_part(self, hyp):
        # drop words that re-decode audio that is already committed
        if not self.committed:
            return list(hyp)
        boundary = self.committed[-1].end
        new = [w for w in hyp if (w.start + w.end) / 2 > boundary]
        tail = [for_scoring(w.text) for w in self.committed[-MAX_OVERLAP:]]
        head = [for_scoring(w.text) for w in new[:MAX_OVERLAP] if w.start <= boundary + OVERLAP_WINDOW_S]
        for size in range(min(len(tail), len(head)), 0, -1):
            if tail[-size:] == head[:size]:
                return new[size:]
        return new

    def update(self, hyp):
        new = self._new_part(hyp)
        agreed = 0
        if self.previous is not None:
            while agreed < min(len(new), len(self.previous)) and \\
                    for_scoring(new[agreed].text) == for_scoring(self.previous[agreed].text):
                agreed += 1
        newly, drafts = new[:agreed], new[agreed:]
        self.committed += newly
        self.previous = drafts
        return newly, drafts

    def flush(self, hyp):
        rest = self._new_part(hyp)
        self.committed += rest
        self.previous = None
        return rest

def stable(drafts, prev_keys):
    # show a draft only if the previous pass had the same word in the aligned position
    keys = [for_scoring(w.text) for w in drafts]
    sm = SequenceMatcher(a=prev_keys, b=keys, autojunk=False)
    seen = {b.b + i for b in sm.get_matching_blocks() for i in range(b.size)}
    shown = []
    for i, w in enumerate(drafts):   # a prefix: never show a later word without the earlier ones
        if i not in seen:
            break
        shown.append(w)
    return shown, keys

def stream(audio, step_s=1.0, max_buffer_s=15.0, which="dialect", on_update=None):
    # Replay `audio` as if it arrived live. Returns the committed words and a log of every pass.
    policy, offset, log = LocalAgreement(), 0.0, []
    buf_start, prev_keys = 0, []
    for t in np.arange(step_s, len(audio) / SR + step_s, step_s):
        now = min(t, len(audio) / SR)
        buf = audio[buf_start:int(now * SR)]
        t0 = time.time()
        hyp = decode_words(buf, which, offset)
        newly, drafts = policy.update(hyp)
        drafts, prev_keys = stable(drafts, prev_keys)
        log.append({"audio_s": round(now, 1), "decode_s": round(time.time() - t0, 2),
                    "committed": " ".join(w.text for w in policy.committed),
                    "drafts": " ".join(w.text for w in drafts)})
        if on_update:
            on_update(policy.committed, drafts, now)
        if len(buf) / SR > max_buffer_s:
            if not policy.committed or policy.committed[-1].end <= offset:
                policy.flush(hyp)   # nothing agreed for a long time: commit what we have
            # cut the buffer at the end of the last committed word
            offset = max(offset, policy.committed[-1].end if policy.committed else now)
            buf_start = int(offset * SR)
            policy.previous, prev_keys = None, []
    final = decode_words(audio[buf_start:], which, offset)
    policy.flush(final)
    if on_update:
        on_update(policy.committed, [], len(audio) / SR)
    return policy.committed, log

y, ref = max(samples["Gulf (SADA)"], key=lambda u: len(u[0]))
words, log = stream(y)
print("reference:", ref)
print("streamed: ", " ".join(w.text for w in words))
pd.DataFrame(log)
""", space=True)

md("""
**Rewrites (PR-04).** A word that appears on screen and then disappears or turns into something else
is a *rewrite*: the viewer saw a word that changed. The target is at most 5% of displayed words. As in
the full evaluation, after every pass the old draft tail is aligned with the new committed words plus
drafts; old words with no match count as rewritten.
""")
code("""
def stream_with_rewrites(audio):
    st = {"tail": [], "n_committed": 0, "appeared": 0, "retracted": 0}
    def track(committed, drafts, now):
        new = [for_scoring(w.text) for w in committed[st["n_committed"]:] + list(drafts)]
        sm = SequenceMatcher(a=st["tail"], b=new, autojunk=False)
        kept = sum(b.size for b in sm.get_matching_blocks())
        st["retracted"] += len(st["tail"]) - kept
        st["appeared"] += len(new) - kept
        st["tail"], st["n_committed"] = [for_scoring(w.text) for w in drafts], len(committed)
    words, _ = stream(audio, on_update=track)
    return words, st["retracted"], st["appeared"]

rows = []
for name, utts in samples.items():
    refs, streamed, offline, n_rw, n_words = [], [], [], 0, 0
    for y, ref in utts[:5]:
        words, rw, shown = stream_with_rewrites(y)
        refs.append(ref); streamed.append(" ".join(w.text for w in words))
        offline.append(decode_text(y)); n_rw += rw; n_words += shown
    rows.append({"set": name, "offline CER %": round(100 * pooled_cer(refs, offline), 1),
                 "streamed CER %": round(100 * pooled_cer(refs, streamed), 1),
                 "rewritten words %": round(100 * n_rw / max(1, n_words), 1)})
pd.DataFrame(rows)
""")

md("""
## 7. Results of the full evaluation (project laptop)

The complete system (Silero VAD, LocalAgreement-2 with stable drafts, loop guard, cleaner, WebSocket
delivery to the overlay) was evaluated on a MacBook Pro M4 Pro by replaying test audio in real time
through the same WebSocket the dashboard uses. CER is pooled per set with 95% block-bootstrap intervals
in the report; the numbers below are the point estimates. Targets: CER ≤ 15% (PR-03), median draft
latency ≤ 1.5 s and p95 ≤ 2.5 s (PR-01), rewrites ≤ 5% (PR-04).
""")
code("""
full = pd.DataFrame([
    # set, stock offline CER, dialect offline CER, Lahja Live streaming CER, Deepgram Nova-3 CER,
    # Lahja Live median / p95 draft latency (s), rewritten words %
    ("Gulf (SADA)",            41.5, 22.3, 21.6, 21.3, 1.48, 3.57, 0.6),
    ("Gulf (Casablanca UAE)",  25.0, 15.3, 18.9, 19.9, 1.50, 3.02, 0.3),
    ("Egyptian (Casablanca)",  23.8, 21.2, 20.4, 16.8, 1.58, 3.35, 1.1),
    ("MSA (FLEURS)",            2.9,  3.5,  5.4,  9.7, 1.31, 2.37, 0.0),
    ("Code-switch (Mixat)",    13.9, 10.4, 13.8, 14.0, 1.34, 2.08, 1.0),
], columns=["set", "stock CER %", "dialect CER %", "Lahja Live CER %", "Deepgram Nova-3 CER %",
            "median latency s", "p95 latency s", "rewrites %"])
full
""")

md("""
## 8. Live demo

Upload a clip or record from the microphone. The audio is replayed as a live stream: committed words
appear in white, drafts at 60% opacity, right to left, the way the overlay shows them on a stream.
`share=True` prints a public link that stays up while this notebook runs.
""")
code("""
import gradio as gr

def overlay_html(committed, drafts, now):
    tail = committed[-14:]  # the overlay shows the most recent words on two lines
    c = " ".join(w.text for w in tail)
    d = " ".join(w.text for w in drafts)
    return f'''<div dir="rtl" style="background:#0b0b0b;border-radius:14px;padding:18px 22px;min-height:96px;
        font:600 26px/1.5 'Noto Naskh Arabic',Tahoma,sans-serif;color:#fff">
        <span>{c}</span> <span style="opacity:.6">{d}</span></div>
        <div style="color:#6b7280;font:13px sans-serif;margin-top:6px">audio time {now:.1f} s</div>'''

import queue, threading

def caption(path, live_pace):
    if path is None:
        yield overlay_html([], [], 0), ""
        return
    y, _ = librosa.load(path, sr=SR, mono=True)
    y = y[: 90 * SR]  # demo limit: 90 s
    updates = queue.Queue()
    # the stream runs in a background thread and hands every pass to the page through a queue
    def on_update(committed, drafts, now):
        updates.put((list(committed), list(drafts), now))
    def worker():
        words, _ = stream(y, on_update=on_update)
        updates.put(None)
    threading.Thread(target=worker, daemon=True).start()
    start, last = time.time(), ([], [], 0.0)
    while (item := updates.get()) is not None:
        committed, drafts, now = item
        if live_pace:  # never show a word before its audio has "arrived"
            time.sleep(max(0.0, now - (time.time() - start)))
        last = item
        yield overlay_html(committed, drafts, now), ""
    yield overlay_html(*last), " ".join(w.text for w in last[0])

with gr.Blocks(title="Lahja Live") as app:
    gr.Markdown("# Lahja Live\\nReal-time Arabic dialect captions (Gulf, Egyptian, MSA).")
    with gr.Row():
        audio = gr.Audio(sources=["upload", "microphone"], type="filepath", label="Arabic speech")
        pace = gr.Checkbox(value=True, label="Replay at live speed")
    btn = gr.Button("Caption it", variant="primary")
    out = gr.HTML(overlay_html([], [], 0))
    final = gr.Textbox(label="Final transcript (committed words)", rtl=True)
    btn.click(caption, [audio, pace], [out, final])

if not os.environ.get("LAHJA_NO_LAUNCH"):
    app.queue().launch(share=True, debug=False)
""", space=True)

md("""
## 9. What worked, what did not, and why

* **Worked:** the dialect fine-tune roughly halves the Gulf error rate of the stock model (SADA 41.5% → 22.3%)
  and keeps MSA near 3%. LocalAgreement-2 keeps rewrites near 1%, far below the 5% target, and the streamed
  text costs at most 4 CER points against decoding each utterance whole.
* **Did not work:** the 15% CER target holds only for MSA; Gulf and Egyptian stay around 20%. The p95 draft
  latency (2.4–3.6 s on the laptop) misses the 2.5 s target on Gulf and Egyptian, and the non-speech test still
  produced 6 phantom captions in an hour (target ≤ 1).
* **Why:** dialect data is scarce, so the model still misspells or swaps dialect words (most errors are
  substitutions, not dropped words); and each pass re-decodes the whole buffer on a laptop GPU, so a slow pass
  delays every word behind it. A server GPU and a larger dialect training set are the next steps.
""")


def build_notebook() -> dict:
    cells = []
    for kind, src in CELLS:
        lines = src.splitlines(keepends=True)
        cell = {"cell_type": kind, "metadata": {}, "source": lines}
        if kind == "code":
            cell.update({"execution_count": None, "outputs": []})
        cells.append(cell)
    return {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
            "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                         "kernelspec": {"display_name": "Python 3", "name": "python3"},
                         "language_info": {"name": "python"}}}


SPACE_README = """---
title: Lahja Live
emoji: 💬
colorFrom: blue
colorTo: indigo
sdk: gradio
app_file: app.py
pinned: false
license: mit
---

# Lahja Live

Real-time Arabic dialect captions (Gulf, Egyptian, MSA). Upload or record Arabic speech: it is replayed as a
live stream, with draft words (may still change) and committed words (never change) shown right to left.
Recogniser: `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2` with the LocalAgreement-2 commit rule and a
repetition-loop guard. AIN4312 final project, Bahçeşehir University.

On free CPU hardware each pass takes several seconds, so captions arrive slower than live; a GPU Space
(T4 or ZeroGPU) runs at live speed.
"""


def build_space() -> None:
    body = "\n\n".join(SPACE)
    body = body.replace('models = {"stock": load(STOCK), "dialect": load(DIALECT)}', 'models = {"dialect": load(DIALECT)}')
    body = body.replace("app.queue().launch(share=True, debug=False)", "app.queue().launch()")
    body = body.replace('if not os.environ.get("LAHJA_NO_LAUNCH"):\n    ', "")
    keep = []
    for line in body.splitlines():
        if line.startswith(("print(", "demo_loop", "y, ref = max(", "words, log = stream(y)", "pd.DataFrame(log)")):
            continue
        keep.append(line)
    out = HERE / "space"
    out.mkdir(exist_ok=True)
    head = '"""Lahja Live demo app for Hugging Face Spaces. Generated by demo/make_notebook.py; edit that file."""\n'
    (out / "app.py").write_text(head + "\n".join(keep) + "\n", encoding="utf-8")
    (out / "requirements.txt").write_text("torch\ntransformers>=4.46\nlibrosa\nrapidfuzz\npandas\ndatasets\n", encoding="utf-8")
    (out / "README.md").write_text(SPACE_README, encoding="utf-8")
    print("wrote demo/space/{app.py,requirements.txt,README.md}")


if __name__ == "__main__":
    if "--space" in sys.argv:
        build_space()
    elif "--script" in sys.argv:
        body = []
        for kind, src in CELLS:
            if kind != "code":
                continue
            body.append("\n".join(l for l in src.splitlines() if not l.startswith("!")))
        (HERE / "_notebook_as_script.py").write_text("\n\n".join(body) + "\n", encoding="utf-8")
        print("wrote demo/_notebook_as_script.py")
    else:
        out = HERE / "Lahja_Live_Colab.ipynb"
        out.write_text(json.dumps(build_notebook(), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"wrote {out.relative_to(HERE.parent)}")
