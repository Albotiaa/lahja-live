// Lahja Live dashboard (FR-08): start and stop captions, pick a style, set
// vocabulary, copy the overlay link, watch a 9:16 preview.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);

  const T = {
    en: {
      nav_live: "Live captions", nav_style: "Caption style", nav_vocab: "Vocabulary", nav_link: "Overlay link", nav_guide: "Setup guide",
      off_title: "Captions are off", off_text: "Turn on to start listening to your microphone.",
      on_title: "Captions are live", starting: "Starting microphone…",
      receiving: "Receiving audio", listening: "Listening, no speech yet", delay: "median delay", speech: "speech detected",
      paused_title: "Captions are paused", paused_text: "Viewers see nothing until you turn captions back on.",
      mic_error: "Microphone not available: ", conn_lost: "Connection lost, reconnecting…", decode_error: "Recognition error, see server log",
      mic: "Microphone", mic_default: "Default microphone", level: "Level",
      dialect_note: "Gulf, Egyptian and MSA are recognised automatically. English words stay in Latin script.",
      style: "Caption style", p_clean: "Clean", p_boxed: "Boxed", p_bold: "Bold", p_highlight: "Highlight",
      size: "Text size", position: "Position", upper: "Upper", middle: "Middle", lower: "Lower", mask: "Mask profanity",
      vocab: "Vocabulary", vocab_hint: "Your name, game titles, slang: one per line, most important first.", save: "Save",
      vocab_saved: n => `${n} saved`, vocab_cut: (k, n) => `${k} of ${n} fit the prompt limit`,
      link: "Overlay link · paste into TikTok LIVE Studio or OBS", copy: "Copy link", copied: "Copied",
      link_hint: "Add it as a Link source (LIVE Studio) or Browser source (OBS), sized 1080 × 1920.", guide: "Setup guide",
      preview_note: "Captions appear here exactly as viewers will see them.", lang: "العربية",
    },
    ar: {
      nav_live: "الترجمة المباشرة", nav_style: "شكل الترجمة", nav_vocab: "الكلمات الخاصة", nav_link: "رابط العرض", nav_guide: "دليل الإعداد",
      off_title: "الترجمة متوقفة", off_text: "شغّلها لبدء الاستماع إلى الميكروفون.",
      on_title: "الترجمة شغالة", starting: "جارٍ تشغيل الميكروفون…",
      receiving: "يستقبل الصوت", listening: "يستمع، لا يوجد كلام بعد", delay: "متوسط التأخير", speech: "يوجد كلام",
      paused_title: "الترجمة موقوفة مؤقتًا", paused_text: "المشاهدون لا يرون شيئًا حتى تعيد تشغيلها.",
      mic_error: "الميكروفون غير متاح: ", conn_lost: "انقطع الاتصال، جارٍ إعادة المحاولة…", decode_error: "خطأ في التعرف، راجع سجل الخادم",
      mic: "الميكروفون", mic_default: "الميكروفون الافتراضي", level: "المستوى",
      dialect_note: "الخليجية والمصرية والفصحى تُعرف تلقائيًا. الكلمات الإنجليزية تبقى بالحروف اللاتينية.",
      style: "شكل الترجمة", p_clean: "بسيط", p_boxed: "بخلفية", p_bold: "بارز", p_highlight: "تمييز",
      size: "حجم الخط", position: "الموضع", upper: "أعلى", middle: "وسط", lower: "أسفل", mask: "إخفاء الألفاظ النابية",
      vocab: "الكلمات الخاصة", vocab_hint: "اسمك، أسماء الألعاب، كلماتك المعتادة: كلمة في كل سطر، الأهم أولًا.", save: "حفظ",
      vocab_saved: n => `تم حفظ ${n}`, vocab_cut: (k, n) => `${k} من ${n} ضمن الحد المسموح`,
      link: "رابط العرض · الصقه في TikTok LIVE Studio أو OBS", copy: "نسخ الرابط", copied: "تم النسخ",
      link_hint: "أضفه كمصدر رابط (LIVE Studio) أو مصدر متصفح (OBS) بمقاس 1080 × 1920.", guide: "دليل الإعداد",
      preview_note: "تظهر الترجمة هنا كما سيراها المشاهدون.", lang: "English",
    },
  };
  let lang = safeGet("lahja.lang") || "en";
  const t = (k, ...a) => { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; };

  function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } }

  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    $("lang").textContent = t("lang");
    renderStatus();
  }
  $("lang").onclick = () => { lang = lang === "en" ? "ar" : "en"; safeSet("lahja.lang", lang); applyLang(); };

  // ------------------------------------------------------------ stream
  let stream = null;   // {stream_id, key, token, overlay_path, style, vocabulary, mask}
  let style = { preset: "boxed", size: 1, position: "middle" };

  async function ensureStream() {
    const saved = JSON.parse(safeGet("lahja.stream") || "null");
    if (saved) {
      const r = await fetch(`/api/streams/${saved.stream_id}?key=${encodeURIComponent(saved.key)}`);
      if (r.ok) return { ...(await r.json()), key: saved.key };
    }
    const r = await fetch("/api/streams", { method: "POST" });
    const s = await r.json();
    safeSet("lahja.stream", JSON.stringify({ stream_id: s.stream_id, key: s.key }));
    return s;
  }

  // ------------------------------------------------------------ control socket
  let ws = null, wsReady = false, retry = 500;
  const pending = [];
  function send(obj) {
    if (wsReady) ws.send(JSON.stringify(obj)); else pending.push(obj);
  }
  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${proto}//${location.host}/ws/audio/${stream.stream_id}?key=${encodeURIComponent(stream.key)}`);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      wsReady = true; retry = 500; connLost = false;
      while (pending.length) ws.send(JSON.stringify(pending.shift()));
      if (capturing) send({ type: "start" });
      renderStatus();
    };
    ws.onmessage = ev => {
      let m; try { m = JSON.parse(ev.data); } catch { return; }
      if (m.type === "status") { lastStatus = m; renderStatus(); }
      else if (m.type === "started") { started = true; renderStatus(); }
      else if (m.type === "vocabulary") {
        const n = $("vocabulary").value.split("\n").filter(s => s.trim()).length;
        const kept = m.prompt ? m.prompt.split("، ").length : 0;
        $("vocab-status").textContent = m.prompt && kept < n ? t("vocab_cut", kept, n) : t("vocab_saved", m.words.length);
      }
    };
    ws.onclose = () => {
      wsReady = false; started = false; connLost = true; renderStatus();
      setTimeout(connect, retry); retry = Math.min(retry * 2, 8000);
    };
  }

  // ------------------------------------------------------------ microphone
  let capturing = false, started = false, connLost = false, micError = null, lastStatus = null;
  let ctx = null, media = null, node = null, paused = false;

  async function startCapture() {
    micError = null; capturing = true; started = false; renderStatus();
    try {
      const deviceId = $("mic").value;
      media = await navigator.mediaDevices.getUserMedia({ audio: {
        deviceId: deviceId ? { exact: deviceId } : undefined,
        channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true,
      } });
      ctx = new AudioContext();
      await ctx.audioWorklet.addModule("/static/dashboard/pcm-worklet.js");
      node = new AudioWorkletNode(ctx, "pcm-framer");
      node.port.onmessage = ev => {
        $("meter").style.width = Math.min(100, ev.data.rms * 400) + "%";
        if (wsReady && started) ws.send(ev.data.pcm);
      };
      ctx.createMediaStreamSource(media).connect(node);
      send({ type: "start" });
      listMics();
    } catch (e) {
      micError = e.message || String(e);
      stopCapture(false);
    }
  }

  function stopCapture(notify = true) {
    capturing = false; started = false;
    if (notify) send({ type: "stop" });
    node?.disconnect(); node = null;
    media?.getTracks().forEach(tr => tr.stop()); media = null;
    ctx?.close(); ctx = null;
    $("meter").style.width = "0";
    $("power").checked = false;
    renderStatus();
  }

  async function listMics() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const sel = $("mic"), cur = sel.value;
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput");
    sel.querySelectorAll("option:not([value=''])").forEach(o => o.remove());
    devs.forEach(d => {
      if (!d.deviceId || d.deviceId === "default") return;
      const o = document.createElement("option");
      o.value = d.deviceId; o.textContent = d.label || d.deviceId.slice(0, 8);
      sel.append(o);
    });
    sel.value = cur;
  }

  $("power").onchange = e => { if (e.target.checked) startCapture(); else stopCapture(); };
  $("mic").onchange = () => { if (capturing) { stopCapture(); $("power").checked = true; startCapture(); } };

  function renderStatus() {
    const title = $("status-title"), text = $("status-text"), dot = $("dot");
    dot.className = "dot";
    if (micError) { title.textContent = t("off_title"); text.textContent = t("mic_error") + micError; dot.classList.add("err"); return; }
    if (!capturing) { title.textContent = t("off_title"); text.textContent = t("off_text"); return; }
    if (connLost) { title.textContent = t("on_title"); text.textContent = t("conn_lost"); dot.classList.add("err"); return; }
    if (!started) { title.textContent = t("on_title"); text.textContent = t("starting"); return; }
    dot.classList.add("on");
    title.textContent = t("on_title");
    const s = lastStatus || {};
    const parts = [s.in_speech ? t("speech") : t("receiving")];
    if (s.median_delay_s != null) parts.push(`${t("delay")} ${s.median_delay_s.toFixed(1)} s`);
    if (s.errors) parts.push(t("decode_error"));
    text.textContent = parts.join(" · ");
  }

  // ------------------------------------------------------------ style
  function renderStyle() {
    document.querySelectorAll(".preset").forEach(b => b.setAttribute("aria-checked", String(b.dataset.preset === style.preset)));
    document.querySelectorAll("#position button").forEach(b => b.classList.toggle("on", b.dataset.pos === style.position));
    $("size").value = style.size;
  }
  function pushStyle() {
    renderStyle();
    send({ type: "style", ...style, sent_ms: Date.now() });
  }
  document.querySelectorAll(".preset").forEach(b => b.onclick = () => { style.preset = b.dataset.preset; pushStyle(); });
  document.querySelectorAll("#position button").forEach(b => b.onclick = () => { style.position = b.dataset.pos; pushStyle(); });
  let sizeTimer = null;
  $("size").oninput = e => {
    style.size = parseFloat(e.target.value);
    clearTimeout(sizeTimer); sizeTimer = setTimeout(pushStyle, 60);
  };
  $("mask").onchange = e => send({ type: "mask", on: e.target.checked });

  $("save-vocab").onclick = () => {
    const words = $("vocabulary").value.split("\n").map(s => s.trim()).filter(Boolean);
    send({ type: "vocabulary", words });
  };

  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("overlay-url").textContent);
      $("copy").textContent = t("copied");
      setTimeout(() => { $("copy").textContent = t("copy"); }, 1500);
    } catch { window.getSelection().selectAllChildren($("overlay-url")); }
  };

  document.querySelectorAll(".nav nav a[href^='#']").forEach(a => a.onclick = () => {
    document.querySelectorAll(".nav nav a").forEach(x => x.classList.remove("active"));
    a.classList.add("active");
  });

  // ------------------------------------------------------------ boot
  (async () => {
    applyLang();
    try {
      stream = await ensureStream();
    } catch (e) {
      micError = "server unreachable"; renderStatus(); return;
    }
    style = { ...style, ...(stream.style || {}) };
    renderStyle();
    $("vocabulary").value = (stream.vocabulary || []).join("\n");
    $("mask").checked = !!stream.mask;
    const url = location.origin + stream.overlay_path;
    $("overlay-url").textContent = url;
    $("preview").src = stream.overlay_path;
    connect();
    listMics();
  })();
})();
