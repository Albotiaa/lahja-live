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
5. **Live demo**: a web app with a share link. Speak into the microphone, play a sample or upload a clip,
   and watch the captions appear.

Runtime: *Runtime > Change runtime type > T4 GPU*, then *Runtime > Run all* (about 15 minutes).
""")

md("## 1. Setup")
code("""
!pip -q install gradio==6.33.0 rapidfuzz
""")
code("""
import io, os, re, time, unicodedata, warnings
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
import librosa
from rapidfuzz.distance import Levenshtein
from datasets import load_dataset, Audio
from transformers import GenerationConfig, WhisperForConditionalGeneration, WhisperProcessor
from transformers.modeling_outputs import BaseModelOutput
from transformers.models.whisper.generation_whisper import _dynamic_time_warping, _median_filter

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
    model = WhisperForConditionalGeneration.from_pretrained(model_id, dtype=DTYPE, attn_implementation="sdpa").to(DEVICE).eval()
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

Word times come from Whisper's own alignment heads: after the text is decoded, one more forward
pass reads their cross-attention, and dynamic time warping maps each token to the audio frame it
attends to (20 ms frames), the method of openai/whisper.

To keep each pass short, the audio encoder runs once and both steps reuse its output, and decoding
uses PyTorch's fused (SDPA) attention. Only the timing pass switches to plain attention, because
the fused kernels do not return the attention weights it reads.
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

PROMPT = processor.tokenizer.convert_tokens_to_ids(
    ["<|startoftranscript|>", "<|ar|>", "<|transcribe|>", "<|notimestamps|>"])
EOT = processor.tokenizer.eos_token_id

FAST = True   # False = the submitted decoder (plain attention, encoder run twice), kept for comparison

@contextmanager
def attention(model, impl):
    # switch the attention kernels for one block of code
    old = model.config._attn_implementation
    model.config._attn_implementation = impl
    try:
        yield
    finally:
        model.config._attn_implementation = old

@torch.no_grad()
def token_times(model, enc, ids, n_frames):
    # word times from the cross-attention of the alignment heads, aligned with dynamic time warping
    # (as in openai/whisper). One extra decoder pass over the finished text, reusing the encoder
    # output: on recent transformers this is several times faster than return_token_timestamps=True.
    with attention(model, "eager"):   # SDPA returns no attention weights
        att = model(encoder_outputs=(enc,), decoder_input_ids=torch.tensor([ids[:-1]], device=DEVICE),
                    output_attentions=True, use_cache=False).cross_attentions
    w = torch.stack([att[l][0, h] for l, h in gen_config.alignment_heads])[:, :, : n_frames // 2].float()
    w = (w - w.mean(dim=-2, keepdim=True)) / w.std(dim=-2, keepdim=True)
    w = _median_filter(w, 7).mean(dim=0)
    rows, cols = _dynamic_time_warping(-w.cpu().double().numpy())
    jumps = np.pad(np.diff(rows), (1, 0), constant_values=1).astype(bool)
    return [0.0] + (cols[jumps] * 0.02).tolist()   # one time per token; encoder frames are 20 ms

@torch.no_grad()
def decode_words(audio: np.ndarray, which="dialect", offset=0.0, fast=None):
    # one greedy pass, then a time for every word
    fast = FAST if fast is None else fast
    model = models[which]
    inp = processor(audio.astype(np.float32), sampling_rate=SR, return_tensors="pt", return_attention_mask=True)
    feats = inp.input_features.to(DEVICE, DTYPE)
    settings = dict(language="ar", task="transcribe", num_beams=1, max_new_tokens=200)
    if fast:   # encoder once, shared by decoding and timing; fused attention while decoding
        enc = model.get_encoder()(feats).last_hidden_state
        out = model.generate(encoder_outputs=BaseModelOutput(last_hidden_state=enc), **settings)
    else:      # the submitted version: plain attention, and the timing pass ran the encoder again
        with attention(model, "eager"):
            out = model.generate(feats, attention_mask=inp.attention_mask.to(DEVICE), **settings)
            enc = model.get_encoder()(feats).last_hidden_state
    ids = PROMPT + [i for i in out[0].tolist() if i < EOT] + [EOT]
    times = token_times(model, enc, ids, int(inp.attention_mask.sum()))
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
        if i >= EOT:                                 # special tokens (start, language, task, end)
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
""", space=True)
code("""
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

On a live stream we cannot wait for the speaker to finish. Every *step* (0.4 s here) the audio
buffer grows and is decoded again. The newest words often change between passes, so the
**LocalAgreement-2** rule (Macháček et al., 2023) only *commits* a word once two consecutive
passes agree on it; the remaining words are *drafts* (60% opacity on the overlay).
A draft is only shown once it has appeared in two passes in a row ("stable drafts"): most words
that later change were seen in a single pass, so this keeps changing words off the screen.

    committed ← committed + LCP(previous pass, current pass)     (beyond what is already committed)
    drafts    = rest of the current pass

Committed words never change on screen. When the buffer grows past 8 s it is cut at the end of
the last committed word, so each decoding pass stays short.

`LiveSession` holds one stream: `push(chunk)` adds audio and runs one pass, `finish()` commits the
rest. The replay here and the live microphone in the demo (Section 8) run through the same class.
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

STEP_S, MAX_BUFFER_S = 0.4, 8.0   # a pass every 0.4 s over at most 8 s (submitted version: 1.0 s, 15 s)

class LiveSession:
    # One live stream. Audio arrives in chunks; every chunk triggers one decoding pass.
    # The replay below and the microphone in the demo (Section 8) both use this class.
    def __init__(self, which="dialect", max_buffer_s=MAX_BUFFER_S, fast=None):
        self.which, self.max_buffer_s, self.fast = which, max_buffer_s, fast
        self.decode_times = []                   # seconds per decoding pass
        self.policy, self.prev_keys = LocalAgreement(), []
        self.buf, self.buf_start, self.received = np.zeros(0, np.float32), 0, 0  # in samples
        self.offset, self.log, self.chunks = 0.0, [], []
        self.tail, self.n_committed = [], 0      # for counting rewrites (PR-04)
        self.appeared = self.retracted = 0
        self.delays = []                         # seconds from the end of a word to its first display

    @property
    def now(self):                               # seconds of audio received so far
        return self.received / SR

    def push(self, chunk):
        chunk = chunk.astype(np.float32)
        self.chunks.append(chunk)
        self.buf = np.concatenate([self.buf, chunk])
        self.received += len(chunk)
        t0 = time.time()
        hyp = decode_words(self.buf, self.which, self.offset, self.fast)
        newly, drafts = self.policy.update(hyp)
        drafts, self.prev_keys = stable(drafts, self.prev_keys)
        committed = list(self.policy.committed)
        decode_s = time.time() - t0
        self.decode_times.append(decode_s)
        self._track(committed, drafts, decode_s)
        self.log.append({"audio_s": round(self.now, 1), "decode_s": round(decode_s, 2),
                         "committed": " ".join(w.text for w in committed),
                         "drafts": " ".join(w.text for w in drafts)})
        if len(self.buf) / SR > self.max_buffer_s:
            if not self.policy.committed or self.policy.committed[-1].end <= self.offset:
                self.policy.flush(hyp)   # nothing agreed for a long time: commit what we have
            # cut the buffer at the end of the last committed word
            self.offset = max(self.offset, self.policy.committed[-1].end if self.policy.committed else self.now)
            cut = int(self.offset * SR)
            self.buf, self.buf_start = self.buf[cut - self.buf_start:], cut
            self.policy.previous, self.prev_keys = None, []
        return committed, drafts

    def finish(self):
        # the stream ended: decode what is left once and commit all of it
        t0 = time.time()
        self.policy.flush(decode_words(self.buf, self.which, self.offset, self.fast))
        self._track(list(self.policy.committed), [], time.time() - t0)
        return list(self.policy.committed)

    def _track(self, committed, drafts, decode_s):
        # align the previous draft tail with what is on screen now; unmatched old words were rewritten
        words = committed[self.n_committed:] + list(drafts)
        new = [for_scoring(w.text) for w in words]
        sm = SequenceMatcher(a=self.tail, b=new, autojunk=False)
        kept = {b.b + i for b in sm.get_matching_blocks() for i in range(b.size)}
        self.retracted += len(self.tail) - len(kept)
        self.appeared += len(new) - len(kept)
        self.delays += [max(0.0, self.now - w.end) + decode_s for j, w in enumerate(words) if j not in kept]
        self.tail, self.n_committed = [for_scoring(w.text) for w in drafts], len(committed)

    def stats(self):
        d, t = sorted(self.delays), sorted(self.decode_times)
        return {"delay": d[len(d) // 2] if d else None, "committed": len(self.policy.committed),
                "rewrites": 100 * self.retracted / max(1, self.appeared),
                "decode": t[len(t) // 2] if t else None}

    def audio(self):
        return np.concatenate(self.chunks) if self.chunks else np.zeros(0, np.float32)

def replay(audio, step_s=STEP_S, on_update=None, session=None):
    # Feed `audio` to a session as if it arrived live: a pass every step_s seconds, or, when a pass
    # took longer than that, right after it, over all the audio that arrived in the meantime.
    s = session or LiveSession()
    i = 0
    while i < len(audio):
        n = int(max(step_s, s.decode_times[-1] if s.decode_times else 0.0) * SR)
        committed, drafts = s.push(audio[i:i + n])
        i += n
        if on_update:
            on_update(committed, drafts, s.now)
    s.finish()
    if on_update:
        on_update(list(s.policy.committed), [], s.now)
    return s

def stream(audio, step_s=STEP_S):
    # Returns the committed words and a log of every pass.
    s = replay(audio, step_s)
    return s.policy.committed, s.log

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
drafts; old words with no match count as rewritten (`LiveSession._track` above).
""")
code("""
def stream_with_rewrites(audio):
    s = replay(audio)
    return s.policy.committed, s.retracted, s.appeared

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
**Speed.** The caption delay is the time from the end of a spoken word to its first appearance on
screen, including the time of the pass that found it. It is roughly 1.5 steps plus one pass: a word
waits half a step for the next pass, and a stable draft needs a second pass. The submitted version
decoded every 1.0 s over up to 15 s of audio, with plain attention and the encoder run twice. The fast
version decodes every 0.4 s over up to 8 s, with one encoder run and fused attention. Both run below on
the same audio: the twenty clips of each set from Section 5 back to back, one to two minutes of speech, replayed
in real time (a pass slower than the step delays the next one, so no queueing is hidden).
""")
code("""
def long_stream(utts, gap_s=0.5):
    gap = np.zeros(int(gap_s * SR), np.float32)
    return np.concatenate([np.concatenate([y, gap]) for y, _ in utts]), " ".join(ref for _, ref in utts)

VERSIONS = {"submitted": dict(step_s=1.0, max_buffer_s=15.0, fast=False),
            "fast":      dict(step_s=STEP_S, max_buffer_s=MAX_BUFFER_S, fast=True)}
rows = []
for name, utts in samples.items():
    y, ref = long_stream(utts)
    for version, v in VERSIONS.items():
        s = replay(y, v["step_s"], session=LiveSession(max_buffer_s=v["max_buffer_s"], fast=v["fast"]))
        st = s.stats()
        rows.append({"set": name, "version": version, "audio s": round(len(y) / SR),
                     "caption delay s": round(st["delay"], 2), "decode s": round(st["decode"], 2),
                     "streamed CER %": round(100 * pooled_cer([ref], [" ".join(w.text for w in s.policy.committed)]), 1),
                     "rewritten words %": round(st["rewrites"], 1)})
speed = pd.DataFrame(rows)
ratio = speed.pivot(index="set", columns="version", values="caption delay s")
print("caption delay, submitted / fast:", (ratio["submitted"] / ratio["fast"]).round(2).to_dict())
speed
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

A small web app with a share link. Three ways to feed it Arabic speech:

* **Microphone**: speak, and the audio streams to the GPU in 0.4 s chunks through `LiveSession`.
* **Sample**: a clip from the test sets above, replayed at live speed.
* **Upload**: your own clip (up to 90 s), replayed at live speed.

Committed words appear in white, drafts at 60% opacity, right to left, the way the overlay shows them on a
stream. Under the stage, three live figures: the median delay from the end of a word to its first display,
the committed word count and the share of rewritten words. `share=True` prints a public link that stays up
while this notebook runs. The first cell defines the look (our own icons, a blue and white theme); the
second wires up the app.
""")
code('''
import html
from urllib.parse import quote
import gradio as gr

# Our own icons: 24-unit grid, 1.75 stroke, round ends, drawn in the current text colour.
def icon(paths, fill="none"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" stroke="currentColor" stroke-width="1.75" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths}</svg>')

ICONS = {
    "mic": icon('<path d="M12 14.5a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5.5a3 3 0 0 0 3 3Z"/><path d="M18 11.5a6 6 0 0 1-12 0M12 17.5V21"/>'),
    "wave": icon('<path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 10v4"/>'),
    "upload": icon('<path d="M12 15V4M8 8l4-4 4 4"/><path d="M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"/>'),
}
LOGO = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#2563EB"/>'
        '<path d="M9 13.5h14" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>'
        '<path d="M9 19.5h9" stroke="#fff" stroke-opacity=".6" stroke-width="2.6" stroke-linecap="round"/></svg>')

def mask(name):  # an icon as a CSS mask, so CSS can draw it in any colour
    return f'url("data:image/svg+xml,{quote(ICONS[name].replace("currentColor", "black"))}")'

INK, MUTED, FAINT, LINE, WASH = "#0A0F1F", "#667085", "#98A2B3", "#EAECF0", "#F2F4F7"
BLUE, BLUE_INK, BLUE_WASH, NAVY = "#2563EB", "#1D4ED8", "#EFF4FF", "#0B1530"

THEME = gr.themes.Base(
    primary_hue=gr.themes.Color(c50="#EFF4FF", c100="#DBE6FE", c200="#BFD3FE", c300="#93B4FD", c400="#6090FA",
                                c500="#3B76F6", c600="#2563EB", c700="#1D4ED8", c800="#1E40AF", c900="#1E3A8A",
                                c950="#172554"),
    neutral_hue="slate",
    font=[gr.themes.GoogleFont("Inter"), gr.themes.GoogleFont("IBM Plex Sans Arabic"), "system-ui", "sans-serif"],
).set(body_background_fill="#FFFFFF", body_text_color=INK, block_shadow="none", block_border_width="0px",
      block_background_fill="transparent", block_padding="0px", layout_gap="16px")

FONTS = ('<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Arabic:wght@600;700&display=swap" rel="stylesheet">')
FORCE_LIGHT = """() => {  // the page is designed for light mode only
  const u = new URL(window.location);
  if (u.searchParams.get('__theme') !== 'light') { u.searchParams.set('__theme', 'light'); window.location.replace(u); }
}"""

CSS = f"""
/* Gradio paints every text node inside gr.HTML with .prose *, so colours below carry !important */
/* Gradio scopes rules inside @media under .contain, so page-level sizes use clamp() here instead */
.gradio-container {{ max-width: 880px !important; margin: 0 auto !important;
  padding: clamp(24px, 5vw, 40px) clamp(16px, 4vw, 24px) 32px !important; }}
.gradio-container .main {{ padding: 0 !important; }}
footer {{ display: none !important; }}
.html-container {{ padding: 0 !important; }}
.gradio-container .main > .wrap, .gradio-container main.contain {{ width: 100% !important; }}
.ll-pane .styler, .ll-pane {{ background: transparent !important; border: 0 !important; box-shadow: none !important; }}
.ll-pane {{ gap: 12px !important; }}

.ll-head {{ display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }}
.ll-head svg {{ width: 32px; height: 32px; flex: none; }}
.ll-head h1 {{ margin: 0 !important; font: 600 18px/1.2 Inter, sans-serif !important; color: {INK} !important; }}
.ll-head p {{ margin: 2px 0 0 !important; font-size: 14px !important; color: {MUTED} !important; }}

.ll-frame {{ position: relative; aspect-ratio: 16 / 9; border-radius: 16px; background: {NAVY}; overflow: hidden;
  box-shadow: 0 16px 32px -24px rgba(11, 21, 48, 0.45); }}
.ll-top {{ position: absolute; top: 16px; inset-inline: 16px; display: flex; align-items: center; gap: 12px;
  font: 500 12px/1 Inter, sans-serif; font-variant-numeric: tabular-nums; }}
.ll-top, .ll-top span {{ color: rgba(255, 255, 255, 0.64) !important; }}
.ll-live {{ display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 6px;
  background: rgba(255, 255, 255, 0.08); font-weight: 600; }}
.ll-live i {{ width: 6px; height: 6px; border-radius: 50%; background: rgba(255, 255, 255, 0.4); }}
.ll-top .ll-live.on {{ background: {BLUE}; color: #fff !important; }}
.ll-live.on i {{ background: #fff; }}
.ll-src {{ margin-inline-start: auto; }}
.ll-band {{ position: absolute; inset-inline: 8%; bottom: 10%; font-size: clamp(17px, 3vw, 28px);
  max-height: 3.3em; overflow: hidden; display: flex; flex-direction: column; justify-content: flex-end;
  -webkit-mask-image: linear-gradient(transparent 0, #000 0.5em); mask-image: linear-gradient(transparent 0, #000 0.5em); }}
.ll-cap {{ margin: 0 !important; font: 700 1em/1.6 "Noto Sans Arabic", "IBM Plex Sans Arabic", sans-serif !important;
  text-align: center; color: #fff !important; }}
.ll-cap .ll-draft {{ color: rgba(255, 255, 255, 0.6) !important; }}
.ll-frame.idle .ll-cap {{ color: rgba(255, 255, 255, 0.5) !important; }}
.ll-frame.idle .ll-cap .ll-draft {{ color: rgba(255, 255, 255, 0.3) !important; }}

.ll-figs {{ display: grid; grid-template-columns: repeat(3, 1fr); margin-top: 12px; border: 1px solid {LINE}; border-radius: 12px; }}
.ll-figs > div {{ padding: 16px 20px; }}
.ll-figs > div + div {{ border-inline-start: 1px solid {LINE}; }}
.ll-figs b {{ display: block; font: 500 28px/1 Inter, sans-serif !important; color: {INK} !important; font-variant-numeric: tabular-nums; }}
.ll-figs span {{ display: block; margin-top: 8px; font-size: 14px; color: {INK} !important; }}
.ll-figs small {{ display: block; margin-top: 2px; font-size: 12px; color: {MUTED} !important; }}

.seg {{ display: flex !important; justify-content: center; margin-top: 12px !important; background: none !important; }}
.seg > .wrap:not(.default) {{ display: inline-flex !important; gap: 4px !important; padding: 4px; border-radius: 12px; background: {WASH}; }}
.seg label {{ display: inline-flex !important; align-items: center; gap: 8px; margin: 0 !important; padding: 8px 16px !important;
  border: 0 !important; border-radius: 8px !important; background: transparent !important; box-shadow: none !important;
  color: {MUTED} !important; font-weight: 500; cursor: pointer;
  transition: color 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 150ms cubic-bezier(0.22, 1, 0.36, 1); }}
.seg label span {{ color: inherit !important; }}
/* the radio stays in the page (not display: none) so the keyboard can reach it */
.seg label input {{ position: absolute !important; opacity: 0 !important; width: 1px !important; height: 1px !important; margin: 0 !important; }}
.seg label:has(input:focus-visible) {{ outline: 2px solid {BLUE}; outline-offset: 2px; }}
.seg label::before {{ content: ""; width: 16px; height: 16px; flex: none; background: currentColor;
  -webkit-mask: var(--i) center / contain no-repeat; mask: var(--i) center / contain no-repeat; }}
.seg label:nth-of-type(1) {{ --i: {mask("mic")}; }}
.seg label:nth-of-type(2) {{ --i: {mask("wave")}; }}
.seg label:nth-of-type(3) {{ --i: {mask("upload")}; }}
.seg label:hover {{ color: {INK} !important; }}
.seg label.selected {{ background: #fff !important; color: {INK} !important; box-shadow: 0 1px 2px rgba(16, 24, 40, 0.08) !important; }}

.ll-hint {{ margin: 0 !important; text-align: center; font-size: 13px !important; color: {MUTED} !important; }}
.ll-chips {{ justify-content: center; gap: 8px !important; flex-wrap: wrap; }}
.ll-chips button, button.chip {{ flex: 0 0 auto !important; min-width: 0 !important; height: 40px; padding: 0 16px !important;
  border-radius: 10px !important; border: 1px solid {LINE} !important; background: #fff !important; color: {INK} !important;
  font-weight: 500 !important; box-shadow: none !important;
  transition: color 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 150ms cubic-bezier(0.22, 1, 0.36, 1), border-color 150ms cubic-bezier(0.22, 1, 0.36, 1); }}
.ll-chips button:hover, button.chip:hover {{ border-color: {BLUE} !important; color: {BLUE_INK} !important; background: {BLUE_WASH} !important; }}
.ll-chips button:active, button.chip:active {{ transform: scale(0.98); }}
.ll-mic, .ll-drop {{ max-width: 520px; width: 100%; margin: 0 auto !important; border: 1px solid {LINE} !important;
  border-radius: 12px !important; background: #fff !important; }}
.ll-drop {{ border-style: dashed !important; }}
.ll-mic .record-button {{ background: {BLUE} !important; color: #fff !important; border: 0 !important; border-radius: 10px !important; }}
.ll-mic .stop-button, .ll-mic .stop-button-paused {{ border-radius: 10px !important; }}
.ll-mic .icon-button-wrapper {{ display: none !important; }}
.ll-mic select {{ color: {MUTED} !important; border: 0 !important; background: transparent !important; }}

.ll-compare {{ margin-top: 8px !important; border: 1px solid {LINE} !important; border-radius: 12px !important; padding: 4px 16px !important; background: #fff !important; }}
.ll-compare .label-wrap span {{ font-weight: 500; color: {INK} !important; }}
.ll-cmp {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }}
.ll-cmp > div {{ border: 1px solid {LINE}; border-radius: 12px; padding: 16px; }}
.ll-cmp h3 {{ margin: 0 0 8px !important; display: flex; justify-content: space-between; font: 500 13px Inter, sans-serif !important; color: {MUTED} !important; }}
.ll-cmp h3 b {{ color: {INK} !important; font-weight: 500; font-variant-numeric: tabular-nums; }}
.ll-cmp p, .ll-ref p {{ margin: 0 !important; font: 600 17px/1.7 "Noto Sans Arabic", sans-serif !important; color: {INK} !important; }}
.ll-cmp .ours {{ border-color: {BLUE}; background: {BLUE_WASH}; }}
.ll-ref {{ margin-top: 12px; font-size: 13px; color: {MUTED} !important; }}
.ll-note {{ margin: 8px 0 !important; font-size: 13px !important; color: {MUTED} !important; }}

.ll-foot {{ margin: 16px 0 0 !important; text-align: center; font-size: 12px !important; color: {MUTED} !important; }}

@media (max-width: 640px) {{
  .ll-cmp {{ grid-template-columns: 1fr; }}
  .ll-figs > div {{ padding: 12px; }}
  .ll-figs b {{ font-size: 20px !important; }}
  .ll-figs span {{ font-size: 12px; }}
  .ll-figs small {{ display: none; }}
  .seg > .wrap:not(.default) {{ flex-wrap: nowrap !important; }}
  .seg label {{ padding: 8px 10px !important; font-size: 14px; }}
}}
"""

HEADER = f"""<div class="ll-head">{LOGO}<div><h1>Lahja Live</h1>
<p>Real-time Arabic dialect captions for live streams</p></div></div>"""
FOOTER = """<p class="ll-foot">Whisper large-v3-turbo fine-tuned on Arabic dialects · LocalAgreement-2 commit rule ·
AIN4312, Bahçeşehir University</p>"""

def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"

def stage_html(committed=(), drafts=(), now=0.0, stats=None, source="", live=False):
    # the caption stage (a stand-in for the stream) and the three live figures under it
    c = html.escape(" ".join(w.text for w in list(committed)[-40:]))
    d = html.escape(" ".join(w.text for w in drafts))
    idle = not (c or d or live)
    if idle:   # nothing played yet: a dimmed example of what the captions look like
        c, d, source = "يا هلا والله بالشباب، اليوم عندنا", "تحدي جديد", "Example"
    body = f'<div class="ll-band"><p class="ll-cap" dir="rtl" lang="ar">{c} <span class="ll-draft">{d}</span></p></div>'
    s = stats or {}
    delay = f'{s["delay"]:.1f} s' if s.get("delay") is not None else "–"
    rewrites = f'{s["rewrites"]:.1f}%' if s else "–"
    figs = [(delay, "Caption delay", "median, word end to screen"),
            (str(s.get("committed", 0)) if s else "–", "Words committed", "never change on screen"),
            (rewrites, "Rewritten", "words that changed, target ≤ 5%")]
    cells = "".join(f"<div><b>{v}</b><span>{k}</span><small>{n}</small></div>" for v, k, n in figs)
    return f"""<div class="ll-frame{' idle' if idle else ''}" aria-label="Caption preview">
<div class="ll-top"><span class="ll-live{' on' if live else ''}"><i></i>LIVE</span><span>{clock(now)}</span>
<span class="ll-src">{html.escape(source)}</span></div>{body}</div>
<div class="ll-figs">{cells}</div>"""
''', space=True)
code('''
import queue, threading

# one demo clip per test set: the longest of the utterances loaded in Section 5
if "samples" not in globals():   # the Hugging Face Space skips Section 5
    samples = {name: sample_set(*spec, 8) for name, spec in SETS.items()}
DEMO_CLIPS = {label: max(samples[name], key=lambda u: len(u[0])) for label, name in
              [("Saudi", "Gulf (SADA)"), ("Emirati", "Gulf (Casablanca UAE)"), ("Egyptian", "Egyptian (Casablanca)")]}

def play(y, ref, source):
    # Replay a clip as a live stream. The stream runs in a background thread and hands every pass
    # to the page through a queue; the page never shows a word before its audio has "arrived".
    s, updates = LiveSession(), queue.Queue()
    def on_update(committed, drafts, now):
        updates.put((list(committed), list(drafts), now, s.stats()))
    def worker():
        try:
            replay(y, on_update=on_update, session=s)
        finally:
            updates.put(None)
    threading.Thread(target=worker, daemon=True).start()
    start, last = time.time(), ([], [], 0.0, None)
    yield stage_html(source=source, live=True), (y, ref)
    while (item := updates.get()) is not None:
        time.sleep(max(0.0, item[2] - (time.time() - start)))
        last = item
        yield stage_html(*item, source=source, live=True), (y, ref)
    yield stage_html(last[0], [], last[2], last[3], source=source), (y, ref)

def play_sample(label):
    def run():
        y, ref = DEMO_CLIPS[label]
        yield from play(y, ref, f"{label} sample")
    return run

def play_upload(path):
    if path is None:
        yield stage_html(), None
        return
    y, _ = librosa.load(path, sr=SR, mono=True)
    yield from play(y[: 90 * SR], None, "Your clip")   # demo limit: 90 s

def to_16k(chunk):
    sr, y = chunk
    scale = np.iinfo(y.dtype).max if np.issubdtype(y.dtype, np.integer) else 1.0
    y = y.astype(np.float32) / scale
    if y.ndim > 1:
        y = y.mean(axis=1)   # stereo to mono
    return librosa.resample(y, orig_sr=sr, target_sr=SR) if sr != SR else y

def mic_start():
    return stage_html(source="Microphone", live=True), LiveSession(), None

def mic_chunk(chunk, s):
    # every chunk the browser sends (STEP_S of audio) is one decoding pass
    if chunk is None or s is None:
        return gr.skip(), s
    committed, drafts = s.push(to_16k(chunk))
    return stage_html(committed, drafts, s.now, s.stats(), "Microphone", live=True), s

def mic_stop(s):
    if s is None or s.now == 0:
        return stage_html(), None
    committed = s.finish()
    return stage_html(committed, [], s.now, s.stats(), "Microphone"), (s.audio(), None)

def compare(clip):
    # decode the current clip once with each model, side by side
    if clip is None or len(clip[0]) == 0:
        return '<p class="ll-note">Play a sample, upload a clip or record first.</p>'
    y, ref = clip
    if "stock" not in models:
        models["stock"] = load(STOCK)   # loaded on first use (the Space starts with the dialect model only)
    cards = []
    for title, which, cls in [("Stock Whisper", "stock", ""), ("Lahja Live model", "dialect", "ours")]:
        text = decode_text(y, which)
        cer = f"<b>CER {100 * pooled_cer([ref], [text]):.0f}%</b>" if ref else ""
        cards.append(f'<div class="{cls}"><h3>{title}{cer}</h3><p dir="rtl" lang="ar">{html.escape(text) or "–"}</p></div>')
    reference = f'<div class="ll-ref">Reference transcript<p dir="rtl" lang="ar">{html.escape(ref)}</p></div>' if ref else ""
    return f'<div class="ll-cmp">{"".join(cards)}</div>{reference}'

def show(mode):
    return [gr.update(visible=mode == m) for m in ("Microphone", "Sample", "Upload")]

with gr.Blocks(title="Lahja Live") as app:
    clip, session = gr.State(None), gr.State(None)
    gr.HTML(HEADER)
    stage = gr.HTML(stage_html())
    mode = gr.Radio(["Microphone", "Sample", "Upload"], value="Microphone", show_label=False,
                    container=False, elem_classes="seg")
    with gr.Group(elem_classes="ll-pane") as mic_pane:
        mic = gr.Audio(sources=["microphone"], type="numpy", streaming=True, show_label=False, elem_classes="ll-mic")
        gr.HTML('<p class="ll-hint">Record and speak Arabic. Captions follow about a second behind.</p>')
    with gr.Group(visible=False, elem_classes="ll-pane") as sample_pane:
        with gr.Row(elem_classes="ll-chips"):
            chips = {label: gr.Button(label) for label in DEMO_CLIPS}
        gr.HTML('<p class="ll-hint">Clips from the public test sets in Section 5, played at live speed.</p>')
    with gr.Group(visible=False, elem_classes="ll-pane") as upload_pane:
        upload = gr.Audio(sources=["upload"], type="filepath", show_label=False, elem_classes="ll-drop")
        gr.HTML('<p class="ll-hint">WAV or MP3 with Arabic speech, up to 90 seconds.</p>')
    with gr.Accordion("Compare with stock Whisper", open=False, elem_classes="ll-compare"):
        run_compare = gr.Button("Decode this clip with both models", elem_classes="chip")
        compared = gr.HTML()
    gr.HTML(FOOTER)

    mode.change(show, mode, [mic_pane, sample_pane, upload_pane])
    for label, button in chips.items():
        button.click(play_sample(label), None, [stage, clip], show_progress="hidden")
    upload.upload(play_upload, upload, [stage, clip], show_progress="hidden")
    mic.start_recording(mic_start, None, [stage, session, clip])
    mic.stream(mic_chunk, [mic, session], [stage, session], stream_every=STEP_S, time_limit=120,
               show_progress="hidden", concurrency_limit=1)
    mic.stop_recording(mic_stop, session, [stage, clip])
    run_compare.click(compare, clip, compared)

LAUNCH = dict(theme=THEME, css=CSS, js=FORCE_LIGHT, head=FONTS)
if not os.environ.get("LAHJA_NO_LAUNCH"):
    app.queue().launch(share=True, **LAUNCH)
''', space=True)

md("""
## 9. What worked, what did not, and why

* **Worked:** the dialect fine-tune roughly halves the Gulf error rate of the stock model (SADA 41.5% → 22.3%)
  and keeps MSA near 3%. LocalAgreement-2 keeps rewrites near 1%, far below the 5% target, and the streamed
  text costs at most 4 CER points against decoding each utterance whole. On the T4, a shorter step, an 8 s
  window and one encoder run per pass cut the caption delay by 2.2–3x (about 3–3.7 s to 1.2–1.6 s, Section 6).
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
sdk_version: 6.33.0
app_file: app.py
pinned: false
license: mit
---

# Lahja Live

Real-time Arabic dialect captions (Gulf, Egyptian, MSA). Speak into the microphone, play a test-set sample or
upload a clip. Captions appear as draft words (may still change) and committed words (never change),
right to left.
Recogniser: `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2` with the LocalAgreement-2 commit rule and a
repetition-loop guard. AIN4312 final project, Bahçeşehir University.

On free CPU hardware each pass takes several seconds, so captions arrive slower than live; a GPU Space
(T4 or ZeroGPU) runs at live speed.
"""


def build_space() -> None:
    body = "\n\n".join(SPACE)
    body = body.replace('models = {"stock": load(STOCK), "dialect": load(DIALECT)}', 'models = {"dialect": load(DIALECT)}')
    body = body.replace("app.queue().launch(share=True, **LAUNCH)", "app.queue().launch(**LAUNCH)")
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
