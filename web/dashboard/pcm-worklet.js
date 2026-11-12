// AudioWorklet: microphone audio -> 16 kHz mono int16 frames of 100 ms (FR-01).
// The browser may run the AudioContext at 44.1 or 48 kHz; samples are
// resampled here by linear interpolation so the server always receives 16 kHz.
class PcmFramer extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;   // input samples per output sample
    this.pos = 0;                      // fractional read position in `carry`
    this.carry = new Float32Array(0);
    this.frame = new Int16Array(1600);
    this.fill = 0;
    this.sumSq = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    const buf = new Float32Array(this.carry.length + ch.length);
    buf.set(this.carry);
    buf.set(ch, this.carry.length);
    let p = this.pos;
    while (p + 1 < buf.length) {
      const i = Math.floor(p), f = p - i;
      const s = buf[i] * (1 - f) + buf[i + 1] * f;
      const c = Math.max(-1, Math.min(1, s));
      this.frame[this.fill++] = c < 0 ? c * 0x8000 : c * 0x7fff;
      this.sumSq += c * c;
      if (this.fill === this.frame.length) {
        const out = this.frame.buffer.slice(0);
        this.port.postMessage({ pcm: out, rms: Math.sqrt(this.sumSq / this.fill) }, [out]);
        this.fill = 0;
        this.sumSq = 0;
      }
      p += this.ratio;
    }
    const keep = Math.floor(p);
    this.carry = buf.slice(keep);
    this.pos = p - keep;
    return true;
  }
}
registerProcessor("pcm-framer", PcmFramer);
