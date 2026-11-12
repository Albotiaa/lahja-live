"""A real log-Mel spectrogram for the learning app -> learn/data/audio.json

Takes one MSA utterance from a dev streaming session (FLEURS ar_eg, CC BY 4.0:
"لم يبدُ لي ذلك منطقياً؛ بالتأكيد لم يكن عادلاً.") and computes, with numpy
only, the same 128-bin log-Mel features Whisper computes before its encoder
(mlx_whisper.audio.log_mel_spectrogram: 25 ms Hann window, 10 ms hop, Mel
filterbank from mlx_whisper's mel_filters.npz, log10, clamp to max - 8,
(x + 4) / 4). No audio is copied into the app: only derived numbers (the
spectrogram quantised to 8 bits, a waveform envelope and one 100 ms frame).

Needs numpy and the mel_filters.npz asset of mlx-whisper (the project's
virtualenv has both). No model is loaded.

    nice -n 15 .venv/bin/python learn/tools/build_audio.py --root "/path/to/Lahja Live"
"""
from __future__ import annotations

import base64
import wave
from pathlib import Path

import numpy as np

from common import parse_root, write_json

SR = 16000
N_FFT, HOP = 400, 160
SESSION = "msa_fleurs_dev/msa_fleurs_dev-s00"
T0, T1 = 32.5, 39.6           # session seconds (the utterance starts at 32.806)
FRAME_AT = 35.3               # a 100 ms frame inside speech


def mel_filters(root: Path) -> np.ndarray:
    hits = sorted((root / ".venv" / "lib").glob("python*/site-packages/mlx_whisper/assets/mel_filters.npz"))
    if not hits:
        raise SystemExit("mel_filters.npz not found in the project's virtualenv")
    return np.load(hits[0])["mel_128"]          # (128, 201)


def log_mel(audio: np.ndarray, filters: np.ndarray) -> np.ndarray:
    window = np.hanning(N_FFT + 1)[:-1]
    pad = N_FFT // 2
    x = np.concatenate([audio[1:pad + 1][::-1], audio, audio[-(pad + 1):-1][::-1]])   # reflect, as mlx_whisper.stft
    n = (len(x) - N_FFT + HOP) // HOP
    frames = np.lib.stride_tricks.as_strided(x, shape=(n, N_FFT), strides=(x.strides[0] * HOP, x.strides[0]))
    spec = np.fft.rfft(frames * window, axis=-1)
    mag = np.abs(spec[:-1]) ** 2                    # drop the last frame, as Whisper does
    mel = mag @ filters.T                           # (frames, 128)
    log = np.log10(np.maximum(mel, 1e-10))
    log = np.maximum(log, log.max() - 8.0)
    return (log + 4.0) / 4.0


def main() -> None:
    _, root = parse_root(__doc__)
    path = root / "data" / "sessions" / f"{SESSION}.wav"
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2
        a, b = int(T0 * SR), int(T1 * SR)
        w.setpos(a)
        pcm = np.frombuffer(w.readframes(b - a), dtype="<i2")
    audio = pcm.astype(np.float32) / 32768.0
    filters = mel_filters(root)
    S = log_mel(audio, filters)                    # (frames, 128)
    lo, hi = float(S.min()), float(S.max())
    q = np.round((S - lo) / (hi - lo) * 255).astype(np.uint8)   # time-major, 128 values per frame

    env = []
    for i in range(0, len(audio), HOP):            # one min/max pair per 10 ms
        seg = audio[i:i + HOP]
        env += [round(float(seg.min()), 3), round(float(seg.max()), 3)]
    rms_db = []
    for i in range(0, len(audio) - 511, 512):      # Silero's 512-sample (32 ms) windows
        seg = audio[i:i + 512]
        rms_db.append(round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)), 1))
    f0 = int((FRAME_AT - T0) * SR)
    frame = pcm[f0:f0 + 1600].astype(int).tolist()

    # Continuous triangle edges of the 128 filters (Slaney Mel scale, as
    # librosa.filters.mel with htk=False, which produced mel_filters.npz):
    # filter k rises from f[k] to f[k+1] and falls to f[k+2].
    f_sp, min_log_hz, min_log_mel, logstep = 200.0 / 3, 1000.0, 15.0, np.log(6.4) / 27.0
    to_mel = lambda f: f / f_sp if f < min_log_hz else min_log_mel + np.log(f / min_log_hz) / logstep
    to_hz = lambda m: m * f_sp if m < min_log_mel else min_log_hz * np.exp(logstep * (m - min_log_mel))
    edges = [to_hz(m) for m in np.linspace(to_mel(0.0), to_mel(SR / 2), filters.shape[0] + 2)]
    bands = [[round(edges[k]), round(edges[k + 1]), round(edges[k + 2])] for k in range(filters.shape[0])]
    # Check against the stored matrix: each filter's strongest FFT bin lies inside its triangle.
    for k in range(filters.shape[0]):
        peak_hz = np.argmax(filters[k]) * SR / N_FFT
        assert edges[k] - SR / N_FFT <= peak_hz <= edges[k + 2] + SR / N_FFT, (k, peak_hz, bands[k])

    write_json("audio.json", {
        "source": "FLEURS ar_eg (CC BY 4.0), dev utterance msa_fleurs_dev-00000277 inside session msa_fleurs_dev-s00",
        "text": "لم يبدُ لي ذلك منطقياً؛ بالتأكيد لم يكن عادلاً.",
        "t0": T0, "t1": T1, "sr": SR, "hop_s": HOP / SR, "n_fft": N_FFT,
        "mel": {"frames": int(S.shape[0]), "bins": int(S.shape[1]), "lo": round(lo, 4), "hi": round(hi, 4),
                "b64": base64.b64encode(q.tobytes()).decode()},
        "envelope": env, "vad_rms_db": rms_db,
        "frame": {"at": FRAME_AT, "samples": frame},
        "mel_bands_hz": bands,
    })


if __name__ == "__main__":
    main()
