---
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
