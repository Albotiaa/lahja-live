// Lahja Live opener: soundtrack synthesised from scratch (no samples, no music library).
// Low ambient pad + sound effects locked to the video's frames.
// Usage: node scripts/sound.mjs  -> public/soundtrack.wav
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, "..");
const tl = JSON.parse(fs.readFileSync(path.join(root, "src/timeline.json"), "utf8"));
const caps = JSON.parse(fs.readFileSync(path.join(root, "src/captions.json"), "utf8"));

const SR = 48000;
const FPS = tl.fps;
const LEN = Math.round((tl.total / FPS) * SR);
const T = (frame) => frame / FPS; // frames -> seconds
const S = tl.scenes;

// ---------- buses ----------
const dryL = new Float32Array(LEN), dryR = new Float32Array(LEN);
const padL = new Float32Array(LEN), padR = new Float32Array(LEN);
const verbIn = new Float32Array(LEN); // mono send into the reverb

// ---------- helpers ----------
let seed = 1234567;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296) * 2 - 1;
const db = (d) => Math.pow(10, d / 20);
const panGains = (p) => {
  const a = ((p + 1) * Math.PI) / 4; // -1..1 -> 0..pi/2, equal power
  return [Math.cos(a), Math.sin(a)];
};
function put(t0, n, fn, gain, pan = 0, send = 0) {
  const s0 = Math.round(t0 * SR);
  for (let i = 0; i < n; i++) {
    const s = s0 + i;
    if (s < 0 || s >= LEN) continue;
    const v = fn(i / SR, i) * gain;
    const p = typeof pan === "function" ? pan(i / n) : pan;
    const [gl, gr] = panGains(p);
    dryL[s] += v * gl;
    dryR[s] += v * gr;
    verbIn[s] += v * send;
  }
}
// RBJ biquad, recomputed on demand
function biquad(type, f, q) {
  const w = (2 * Math.PI * Math.min(f, SR * 0.45)) / SR;
  const c = Math.cos(w), sn = Math.sin(w), a = sn / (2 * q);
  let b0, b1, b2;
  if (type === "bp") { b0 = a; b1 = 0; b2 = -a; }
  else if (type === "lp") { b0 = (1 - c) / 2; b1 = 1 - c; b2 = (1 - c) / 2; }
  else { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2; }
  const a0 = 1 + a;
  return { b0: b0 / a0, b1: b1 / a0, b2: b2 / a0, a1: (-2 * c) / a0, a2: (1 - a) / a0, x1: 0, x2: 0, y1: 0, y2: 0 };
}
function run(fl, x) {
  const y = fl.b0 * x + fl.b1 * fl.x1 + fl.b2 * fl.x2 - fl.a1 * fl.y1 - fl.a2 * fl.y2;
  fl.x2 = fl.x1; fl.x1 = x; fl.y2 = fl.y1; fl.y1 = y;
  return y;
}
function retune(fl, type, f, q) {
  const n = biquad(type, f, q);
  fl.b0 = n.b0; fl.b1 = n.b1; fl.b2 = n.b2; fl.a1 = n.a1; fl.a2 = n.a2;
}
// cubic-bezier(0.16, 1, 0.3, 1): the same curve the video uses for counters
function bezier(x1, y1, x2, y2) {
  const bx = (t) => 3 * x1 * t * (1 - t) ** 2 + 3 * x2 * t * t * (1 - t) + t ** 3;
  const by = (t) => 3 * y1 * t * (1 - t) ** 2 + 3 * y2 * t * t * (1 - t) + t ** 3;
  return (x) => {
    let lo = 0, hi = 1;
    for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (bx(m) < x) lo = m; else hi = m; }
    return by((lo + hi) / 2);
  };
}
const OUT = bezier(0.16, 1, 0.3, 1);

// ---------- instruments ----------
// UI tick: a short bright transient. Used for word reveals and counters.
function tick(t, { gain = db(-30), freq = 2600, pan = 0, send = 0.08, len = 0.035 } = {}) {
  const hp = biquad("hp", 1800, 0.7);
  put(t, Math.round(len * SR), (s) => {
    const env = Math.exp(-s / 0.006);
    return run(hp, rnd()) * 0.5 * Math.exp(-s / 0.0015) + Math.sin(2 * Math.PI * freq * s) * env;
  }, gain, pan, send);
}
// Soft text cue: rounder, lower, a little room.
const textCue = (t, g = db(-31), pan = -0.1) => tick(t, { gain: g, freq: 1500, pan, send: 0.22, len: 0.06 });

// Whoosh: band-passed noise swept low->high, swelling into its peak and dropping fast.
function whoosh(tPeak, { dur = 0.7, gain = db(-21), lo = 250, hi = 3200, panFrom = 0.6, panTo = -0.2 } = {}) {
  const n = Math.round(dur * SR);
  const t0 = tPeak - dur * 0.68;
  const bp = biquad("bp", lo, 1.1), lp = biquad("lp", 400, 0.7);
  put(t0, n, (s, i) => {
    const x = i / n;
    if (i % 32 === 0) retune(bp, "bp", lo * Math.pow(hi / lo, Math.min(1, x / 0.75)), 1.1);
    const env = x < 0.68 ? Math.pow(x / 0.68, 2.2) : Math.pow(1 - (x - 0.68) / 0.32, 1.6);
    const w = rnd();
    return (run(bp, w) * 1.6 + run(lp, w) * 0.35) * env;
  }, gain, (x) => panFrom + (panTo - panFrom) * x, 0.3);
}
// Riser: filtered noise and a gliding tone that build, then a breath of silence before the hit.
function riser(t0, tHit) {
  const dur = tHit - 0.03 - t0;
  const n = Math.round(dur * SR);
  const bp = biquad("bp", 200, 2);
  let ph = 0;
  put(t0, n, (s, i) => {
    const x = i / n;
    if (i % 32 === 0) retune(bp, "bp", 200 * Math.pow(20, x), 2);
    const env = Math.pow(x, 2.6);
    const f = 110 * Math.pow(4, x * x);
    ph += (2 * Math.PI * f * (1 + 0.004 * Math.sin(2 * Math.PI * 6 * s))) / SR;
    return run(bp, rnd()) * 1.4 * env + Math.sin(ph) * 0.25 * env;
  }, db(-20), (x) => 0.3 - 0.3 * x, 0.35);
}
// Impact: sub drop + soft body + a bell shimmer that blooms in the reverb.
function impact(t) {
  let ph = 0;
  put(t, Math.round(1.4 * SR), (s) => {
    const f = 36 + 26 * Math.exp(-s / 0.09);
    ph += (2 * Math.PI * f) / SR;
    return Math.sin(ph) * Math.exp(-s / 0.38) * (1 - Math.exp(-s / 0.002));
  }, db(-13), 0, 0.05);
  const lp = biquad("lp", 900, 0.8);
  put(t, Math.round(0.4 * SR), (s) => run(lp, rnd()) * Math.exp(-s / 0.07), db(-17), 0, 0.4);
  const bell = [[587.33, 1.0, 2.4], [880, 0.6, 1.9], [1174.66, 0.45, 1.5], [1760, 0.25, 1.0], [2349.3, 0.12, 0.7]];
  put(t, Math.round(3.2 * SR), (s) =>
    bell.reduce((a, [f, g, tau]) => a + g * Math.sin(2 * Math.PI * f * s) * Math.exp(-s / tau), 0) * (1 - Math.exp(-s / 0.004)),
  db(-31), 0, 0.9);
}
// Caption word pop: a small pitched drop, panned toward the phone.
function pop(t, pan = 0.35, g = db(-33)) {
  let ph = 0;
  put(t, Math.round(0.07 * SR), (s) => {
    ph += (2 * Math.PI * (650 + 500 * Math.exp(-s / 0.012))) / SR;
    return Math.sin(ph) * Math.exp(-s / 0.022) * (1 - Math.exp(-s / 0.0008));
  }, g, pan, 0.15);
}
// Soft tonal blip for building elements (pitch climbs a scale).
function blip(t, f, g = db(-34), pan = 0) {
  put(t, Math.round(0.18 * SR), (s) =>
    (Math.sin(2 * Math.PI * f * s) + 0.25 * Math.sin(4 * Math.PI * f * s)) * Math.exp(-s / 0.05) * (1 - Math.exp(-s / 0.002)),
  g, pan, 0.3);
}
// Dull "wrong" tone: low and slightly beating.
function thud(t, g = db(-25)) {
  put(t, Math.round(0.35 * SR), (s) =>
    (Math.sin(2 * Math.PI * 155 * s) + 0.7 * Math.sin(2 * Math.PI * 163 * s)) * Math.exp(-s / 0.09) * (1 - Math.exp(-s / 0.003)),
  g, 0.1, 0.25);
}
// Counter ticks: one per whole-number step of an eased count, never closer than 28 ms.
function counter(f0, f1, from, to, step, opts) {
  let last = -1, lastVal = from;
  for (let fr = f0; fr <= f1; fr += 0.05) {
    const v = from + (to - from) * OUT((fr - f0) / (f1 - f0));
    const t = T(fr);
    if (Math.floor(v / step) !== Math.floor(lastVal / step) && t - last > 0.028) {
      tick(t, opts);
      last = t;
    }
    lastVal = v;
  }
}

// ---------- the pad ----------
// Detuned saws through a slowly breathing low-pass. Chords: Dm9 -> Bbmaj9 (logo) -> Fadd9 (numbers) -> Dm(add9) (end).
const CHORDS = [
  { at: 0, notes: [73.42, 110, 174.61, 261.63, 329.63], sub: 36.71 },
  { at: T(S.reveal[0] + 6), notes: [58.27, 87.31, 146.83, 220, 261.63], sub: 29.14 },
  { at: T(S.numbers[0]), notes: [87.31, 130.81, 220, 261.63, 392], sub: 43.65 },
  { at: T(S.end[0] + 4), notes: [73.42, 110, 174.61, 220, 329.63], sub: 36.71 },
];
const XF = 1.2;
const voiceGain = [1, 0.8, 0.55, 0.38, 0.22];
function saw(phase) { return 2 * (phase - Math.floor(phase + 0.5)); }
{
  const tHit = T(S.reveal[0] + 6);
  const svfL = { lp: 0, bp: 0 }, svfR = { lp: 0, bp: 0 };
  const phases = CHORDS.map((c) => c.notes.map(() => [rnd() * 0.5 + 0.5, rnd() * 0.5 + 0.5, rnd() * 0.5 + 0.5]));
  const subPh = CHORDS.map(() => 0);
  for (let s = 0; s < LEN; s++) {
    const t = s / SR;
    let L = 0, R = 0, sub = 0;
    CHORDS.forEach((c, ci) => {
      const next = CHORDS[ci + 1];
      const fadeIn = ci === 0 ? 1 : Math.min(1, Math.max(0, (t - c.at) / XF));
      const fadeOut = next ? 1 - Math.min(1, Math.max(0, (t - next.at) / XF)) : 1;
      const g = Math.sin((fadeIn * Math.PI) / 2) * Math.sin((fadeOut * Math.PI) / 2);
      if (g <= 0) return;
      c.notes.forEach((f, ni) => {
        const p = phases[ci][ni];
        const det = [-0.11, 0, 0.12]; // cents-ish spread in Hz ratio terms below
        let vl = 0, vr = 0;
        for (let k = 0; k < 3; k++) {
          p[k] += (f * (1 + det[k] * 0.01)) / SR;
          if (p[k] > 1) p[k] -= 1;
          const v = saw(p[k]);
          if (k === 0) vl += v; else if (k === 2) vr += v; else { vl += v * 0.7; vr += v * 0.7; }
        }
        L += vl * voiceGain[ni] * g;
        R += vr * voiceGain[ni] * g;
      });
      subPh[ci] += (2 * Math.PI * c.sub) / SR;
      sub += Math.sin(subPh[ci]) * g;
    });
    // filter: slow breath, opens with the logo hit and settles
    const open = t > tHit ? 900 * Math.exp(-(t - tHit) / 2.2) : 0;
    const cutoff = 420 + 120 * Math.sin(2 * Math.PI * 0.07 * t) + open;
    const fc = 2 * Math.sin((Math.PI * cutoff) / SR), q = 0.9;
    for (const [svf, x, out] of [[svfL, L, 0], [svfR, R, 1]]) {
      const hp = x - svf.lp - q * svf.bp;
      svf.bp += fc * hp;
      svf.lp += fc * svf.bp;
      if (out === 0) L = svf.lp; else R = svf.lp;
    }
    // level: fade in, duck under the hit then swell back, fade out
    const fadeIn = Math.min(1, t / 3.2);
    const fadeOut = Math.min(1, Math.max(0, (tl.total / FPS - t) / 2.6));
    const duck = t > tHit ? 1 - 0.55 * Math.exp(-(t - tHit) / 0.6) : 1;
    const g = db(-39) * fadeIn * fadeOut * duck;
    padL[s] = (L + sub * 0.5) * g;
    padR[s] = (R + sub * 0.5) * g;
    verbIn[s] += (L + R) * g * 0.25;
  }
}

// ---------- the cue sheet (frames from src/timeline.json and the scene code) ----------
// 1 Mute
[10, 22, 42].forEach((f) => textCue(T(S.mute[0] + f)));
whoosh(T(S.none[0] + 8), { gain: db(-20), panFrom: 0.8, panTo: 0.25 }); // phone slides in from the right
// 2 No captions
[24, 36].forEach((f) => textCue(T(S.none[0] + f), db(-31), -0.35));
whoosh(T(S.error[0] + 2), { dur: 0.55, gain: db(-25), lo: 400, hi: 2400, panFrom: 0.2, panTo: -0.4 });
// 3 Error rate
counter(S.error[0] + 6, S.error[0] + 70, 0, 41.5, 1, { gain: db(-33), freq: 3000, send: 0.05 });
textCue(T(S.error[0] + 30), db(-31), -0.3);
for (let i = 0; i < 10; i++) {
  const scale = [293.66, 329.63, 349.23, 392, 440, 493.88, 523.25, 587.33, 659.25, 698.46];
  blip(T(S.error[0] + 52 + i * 3), scale[i] * 2, db(-37), -0.6 + i * 0.1);
}
for (let i = 0; i < 4; i++) thud(T(S.error[0] + 80 + i * 4), db(-24 - i));
textCue(T(S.error[0] + 58), db(-34), -0.3);
// 4 Logo
riser(T(S.reveal[0] - 45), T(S.reveal[0] + 6));
impact(T(S.reveal[0] + 6));
textCue(T(S.reveal[0] + 14), db(-30), 0);
textCue(T(S.reveal[0] + 44), db(-32), 0);
whoosh(T(S.real[0] + 8), { gain: db(-21), panFrom: 0.8, panTo: 0.3 });
// 5 Real output
[18, 30].forEach((f) => textCue(T(S.real[0] + f), db(-31), -0.35));
textCue(T(S.real[0] + 54), db(-35), -0.35);
for (let i = 0; i < 5; i++) blip(T(S.real[0] + 84 + i * 6), [523.25, 587.33, 659.25, 783.99, 880][i], db(-38), -0.7 + i * 0.12);
{
  // one pop per caption word, at the moment Lahja Live produced it
  const seen = [];
  let prev = 0;
  for (const p of caps.passes) {
    for (let k = prev; k < p.committed.length; k++) seen[k] = { t: p.t, i: k - prev };
    prev = Math.max(prev, p.committed.length);
  }
  const dur = S.real[1] - S.real[0];
  for (const w of seen) {
    const local = (w.t - tl.clipOffset) * FPS + w.i * 2;
    if (local < 24 || local > dur - 12) continue;
    pop(T(S.real[0] + local), 0.4, db(-33 - Math.min(w.i, 6)));
  }
}
whoosh(T(S.numbers[0] + 4), { dur: 0.6, gain: db(-24), lo: 300, hi: 2800, panFrom: 0.5, panTo: -0.5 });
// 6 Numbers
textCue(T(S.numbers[0] + 4), db(-34), -0.6);
[0, 1, 2].forEach((i) => {
  const at = S.numbers[0] + 10 + i * 34;
  const pan = -0.5 + i * 0.5;
  textCue(T(at), db(-30), pan);
  const [from, to, step] = [[41.5, 22.3, 1], [0, 1.1, 0.1], [0, 1.0, 0.1]][i];
  counter(at, at + 30, from, to, step, { gain: db(-35), freq: 3200, pan, send: 0.05 });
  blip(T(at + 30), [587.33, 659.25, 880][i], db(-33), pan);
});
// 7 End

{
  const t = T(S.end[0] + 4);
  const bell = [[587.33, 1, 3], [880, 0.5, 2.4], [1174.66, 0.3, 1.8]];
  put(t, Math.round(2.9 * SR), (s) =>
    bell.reduce((a, [f, g, tau]) => a + g * Math.sin(2 * Math.PI * f * s) * Math.exp(-s / tau), 0) * (1 - Math.exp(-s / 0.006)),
  db(-27), 0, 0.8);
}

// ---------- reverb: Schroeder/Freeverb style, slightly different per side ----------
function reverb(input, spread) {
  const combs = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617].map((d) => ({ buf: new Float32Array(Math.round((d + spread) * (SR / 44100))), i: 0, z: 0 }));
  const aps = [556, 441, 341, 225].map((d) => ({ buf: new Float32Array(Math.round((d + spread) * (SR / 44100))), i: 0 }));
  const out = new Float32Array(LEN);
  const fb = 0.86, damp = 0.3;
  for (let s = 0; s < LEN; s++) {
    const x = input[s] * 0.015;
    let y = 0;
    for (const c of combs) {
      const o = c.buf[c.i];
      c.z = o * (1 - damp) + c.z * damp;
      c.buf[c.i] = x + c.z * fb;
      c.i = (c.i + 1) % c.buf.length;
      y += o;
    }
    for (const a of aps) {
      const o = a.buf[a.i];
      a.buf[a.i] = y + o * 0.5;
      a.i = (a.i + 1) % a.buf.length;
      y = o - y;
    }
    out[s] = y;
  }
  return out;
}
const wetL = reverb(verbIn, 0), wetR = reverb(verbIn, 23);

// ---------- master: sum, high-pass, gentle saturation, peak-normalise ----------
const outL = new Float32Array(LEN), outR = new Float32Array(LEN);
const hpL = biquad("hp", 28, 0.7), hpR = biquad("hp", 28, 0.7);
const WET = 0.55;
const STEM = process.env.STEM; // "pad" | "sfx" for analysis
const kPad = STEM === "sfx" ? 0 : 1, kSfx = STEM === "pad" ? 0 : 1;
let peak = 0;
for (let s = 0; s < LEN; s++) {
  let l = run(hpL, kSfx * dryL[s] + kPad * padL[s] + wetL[s] * WET * (STEM ? 0 : 1));
  let r = run(hpR, kSfx * dryR[s] + kPad * padR[s] + wetR[s] * WET * (STEM ? 0 : 1));
  l = Math.tanh(l * 1.4) / 1.4;
  r = Math.tanh(r * 1.4) / 1.4;
  outL[s] = l; outR[s] = r;
  peak = Math.max(peak, Math.abs(l), Math.abs(r));
}
const target = Number(process.env.GAIN_DB ?? 0);
const norm = process.env.FIXED ? db(Number(process.env.FIXED)) : (db(-1) / peak) * db(target);
// fade the very end to silence
for (let s = 0; s < LEN; s++) {
  const tail = Math.min(1, (LEN - s) / (0.25 * SR));
  outL[s] *= norm * tail; outR[s] *= norm * tail;
}

// ---------- write 24-bit stereo WAV ----------
const bytes = 3, data = Buffer.alloc(LEN * 2 * bytes);
for (let s = 0, o = 0; s < LEN; s++) {
  for (const v of [outL[s], outR[s]]) {
    const x = Math.max(-1, Math.min(1, v));
    const n = Math.round(x * 8388607);
    data.writeIntLE(n, o, 3);
    o += 3;
  }
}
const hdr = Buffer.alloc(44);
hdr.write("RIFF", 0); hdr.writeUInt32LE(36 + data.length, 4); hdr.write("WAVE", 8);
hdr.write("fmt ", 12); hdr.writeUInt32LE(16, 16); hdr.writeUInt16LE(1, 20); hdr.writeUInt16LE(2, 22);
hdr.writeUInt32LE(SR, 24); hdr.writeUInt32LE(SR * 2 * bytes, 28); hdr.writeUInt16LE(2 * bytes, 32); hdr.writeUInt16LE(24, 34);
hdr.write("data", 36); hdr.writeUInt32LE(data.length, 40);
fs.writeFileSync(process.env.OUT ?? path.join(root, "public/soundtrack.wav"), Buffer.concat([hdr, data]));
console.log("raw peak before normalising:", peak.toFixed(3), "norm gain dB:", (20 * Math.log10(norm)).toFixed(1));
console.log(`wrote public/soundtrack.wav  ${(LEN / SR).toFixed(2)} s  peak-normalised to -1 dBFS (+${target} dB)`);
