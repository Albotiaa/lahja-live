# What I need from you

## Final submission checklist (December 2026)

The course grades the final project as live demo 15% + notebook/code 15% +
4-page report 10%. What exists and what is left for you:

| Deliverable | File | Left for you |
|---|---|---|
| 4-page report | `report/Lahja_Live_Final_Report_4p.docx` | Open in Word, check it fits 4 pages, read the AI-assistance line, submit |
| Full report Sections 4-13 | `report/Lahja_Live_Sections_4-13.docx` | Paste after Sections 1-3 of the October report if the full template report is also due; check 12.3 matches what you want to declare |
| Colab notebook (code grade) | `demo/Lahja_Live_Colab.ipynb` (also in your Colab: "Lahja_Live_Colab.ipynb") | Runtime > Change runtime type > T4, then Run all; outputs must be visible when you submit |
| Live demo | last cell of the notebook prints a `gradio.live` share link | Run the notebook shortly before the demo (the link lives 72 h at most, and only while the notebook runs) |
| Hugging Face Space (optional, "deployed") | `demo/space/` | `hf auth login` once, then `hf repo create lahja-live --repo-type space --space_sdk gradio` and `hf upload <you>/lahja-live demo/space . --repo-type space`; free CPU is slow, a T4 Space runs at live speed |

Demo script (10 min):

1. The problem (30 s): muted viewers miss everything a streamer says, and
   generic captions fail on dialect.
2. Live microphone (2 min): open the share link, choose Microphone, press
   Record and speak Gulf Arabic. Point at the white committed words, the
   faded drafts, and the three figures under the stage (caption delay,
   committed words, rewritten share).
3. A sample (1 min): Sample > Saudi plays a SADA test clip at live speed.
4. Stock vs dialect (2 min): open "Compare with stock Whisper" and decode
   the clip with both models; then scroll the notebook to the Section 5
   output, where the stock model writes "اشتركوا في القناة" (subscribe to
   the channel) on a SADA clip.
5. LocalAgreement-2 (3 min): the pass-by-pass table in Section 6.
6. Results and what failed (2 min): Sections 7 and 9.

If Colab gives no GPU on the day, play the backup GIF in your slides. The
instructor may ask you to explain any cell: each one is short and commented
for that reason.

Submission: `make submission` writes `dist/Lahja_Live_submission.zip`
(tracked source plus both reports, no audio, models or `.env`). Add the
executed notebook downloaded from Colab (File > Download > .ipynb) to it.

Step-by-step instructions for everything only you can do. Do them in any
order, whenever you have time; each one unlocks one part of the project.
Live status of everything else is in `PROGRESS.md` (or open `PROGRESS.html`
in a browser; it refreshes every minute).

| # | Task | Unlocks | Time | Cost |
|---|---|---|---|---|
| 1 | Deepgram API key | Commercial comparison (system 4) | 5 min | Free credit |
| 2 | Contact creators, tell me who agreed | Own TikTok LIVE test set | Your call | Free |
| 3 | Correct transcripts | Own test set references | ~5 min per audio minute | Free |
| 4 | GPU account for an L4 session | Latency and capacity on the target GPU | 10 min | A few dollars |
| 5 | (Optional) Run the fine-tune notebook on Colab | Better Gulf/Egyptian accuracy | ~1 h unattended | Free or Colab Pro |

Pull requests: you do not need to do anything; I merge them with merge
commits and keep `CHANGELOG.md` updated.

---

## 1. Deepgram API key

1. Go to <https://console.deepgram.com/signup> and create an account (new
   accounts get free credit; the whole comparison costs well under $1).
2. In the console, open **API Keys** → **Create a New API Key**. Name it
   `lahja-live`, permission **Member**, no expiry needed. Copy the key (it is
   shown once).
3. Create a file named `.env` in the project folder
   (`/Users/abdo/Downloads/Lahja Live/.env`) containing one line:

   ```
   DEEPGRAM_API_KEY=paste-your-key-here
   ```

   The file is git-ignored; the key never goes to GitHub or into run logs.
4. Tell me "Deepgram key added". I then run a one-minute smoke test, choose
   the language mode on dev data, and run the comparison.

## 2. Creators for your own test set

The recorder is installed. It records **only** creators listed in
`data/consent/creators.jsonl`, and I only add someone after you tell me they
agreed.

1. Open `data/consent/candidates.md`: 20 public creators (Gulf and Egyptian)
   with sources. Add your own account or friends who stream if you like.
2. Send each one you want a short message. A draft (edit freely):

   > السلام عليكم، أنا طالب هندسة ذكاء اصطناعي في جامعة بهتشه شهير، وأعمل على
   > مشروع تخرج يضيف ترجمة عربية مباشرة (بلهجتك) على بث تيك توك لايف
   > للمشاهدين اللي يتفرجون بدون صوت. أطلب إذنك أسجّل صوت بعض بثوثك المباشرة
   > لاستخدامه فقط في تقييم دقة النظام داخل المشروع. التسجيلات ما راح تنشر ولا
   > تشارك مع أحد، وتنحذف بعد التقييم، وتقدر تسحب موافقتك متى ما حبيت. شكرًا!

   English gist: AI engineering student at Bahçeşehir University; captions for
   muted viewers; permission to record the audio of some of your LIVE streams
   for evaluating accuracy only; never published or shared; deleted after the
   evaluation; you can withdraw any time.
3. Keep their reply (screenshot) as your record of consent.
4. Tell me, for example: "@nawafxy agreed on 14 Nov, Saudi". I add them and
   the recorder starts watching for their next LIVE.

Target: at least 3 creators per variety (Gulf, Egyptian) and about 30 minutes
of speech each variety. If someone withdraws, tell me and I delete their
recordings.

## 3. Correcting transcripts (after recordings exist)

1. I prepare draft transcripts (made by a model that is not one of the
   compared systems, so the references do not favour any system).
2. Run in Terminal from the project folder:

   ```
   .venv/bin/python -m tools.correct.app
   ```

   then open <http://127.0.0.1:8766>.
3. For each clip: listen, fix the text, press **⌘ Enter** to save and move on.
   **⌃ Space** plays or pauses, **⌃ ←** goes back 3 seconds, the speed button
   slows to 0.75×.
4. Rules (also shown on the page): write exactly what was said in dialect,
   no diacritics, English words in Latin letters, numbers as digits, no
   laughter or sound tags. Mark music with lyrics, unclear audio or
   non-Arabic speech as **غير صالح**.
5. Also listen to the "non-speech candidates" I list (music or game audio
   with no talking) and confirm them; they test phantom captions.

Plan on about 5 minutes per minute of audio. You can stop and resume any time;
every save is kept.

## 4. GPU account for the L4 session

The report defines latency and capacity (PR-01, PR-02, PR-06) on an NVIDIA L4.
A few hours of L4 time is enough. Recommended: **Modal** (billed per second,
about $0.80/hour, free monthly credit on new accounts).

1. Sign up at <https://modal.com> (GitHub login is fine).
2. In Terminal, from the project folder:

   ```
   .venv/bin/pip install modal
   .venv/bin/modal token new
   ```

   A browser window opens; approve it. This stores a token on your Mac only.
3. Tell me "Modal is set up" and a budget cap (e.g. $10). I run the L4
   session and stop everything when done.

Alternative: RunPod (about $0.59/hour, but the pod bills while it is up).

## 5. (Optional) Fine-tune on Google Colab

Only if we decide to fine-tune (the dialect checkpoint misses the 15% target
on Gulf SADA and Egyptian). I will put a ready notebook in
`notebooks/finetune_lora_colab.ipynb` and tell you when it is ready.

1. Open <https://colab.research.google.com> → **File → Upload notebook** →
   choose the notebook.
2. **Runtime → Change runtime type → GPU** (T4 works on the free tier; L4 or
   A100 with Colab Pro is faster).
3. **Runtime → Run all**. It downloads the training data, trains a LoRA
   adapter (about an hour), and saves `lahja_lora.zip`.
4. Download the zip (Files panel on the left) and put it in
   `/Users/abdo/Downloads/Lahja Live/models/lora/`. Tell me; I evaluate it on
   dev data before it can be used.

## Where things are (for your report)

| Need | File |
|---|---|
| Live status | `PROGRESS.md` / `PROGRESS.html` |
| Results tables | `results/tables/` (each names its source run) |
| Problems and fixes (Section 7) | `docs/ISSUES.md` |
| Experimental design (Section 8) | `docs/EVAL_PROTOCOL.md` |
| Limitations | `docs/LIMITATIONS.md` |
| Reproducibility, third-party (Section 12) | `docs/REPRODUCE.md`, `docs/THIRD_PARTY.md` |
| Change history | `CHANGELOG.md`, GitHub pull requests |
