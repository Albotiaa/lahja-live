// Lahja Live dashboard (FR-08). One screen: preview, one primary action, a
// setup checklist that ticks itself, style, and rarely used settings tucked
// away.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const safeGet = k => { try { return localStorage.getItem(k); } catch { return null; } };
  const safeSet = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

  const T = {
    en: {
      guide: "Setup guide", lang: "العربية", mic_default: "Default microphone",
      state_ready: "Ready", state_starting: "Starting", state_live: "Live", state_hidden: "Hidden from viewers",
      state_error: "Needs attention", state_reconnect: "Reconnecting",
      title_ready: "Captions for every muted viewer",
      text_ready: "Start captions, then talk. Gulf, Egyptian and MSA are recognised automatically.",
      title_live: "Your captions are live",
      text_live: "Talk as you normally do. Viewers see your words about a second later.",
      title_hidden: "Captions are hidden",
      text_hidden: "Still listening, but nothing reaches viewers until you show captions again.",
      title_error: "The microphone isn’t available",
      title_server: "Can’t reach the caption server",
      text_server: "Check that Lahja Live is running, then reload this page.",
      title_failing: "Captions are failing",
      text_failing: e => `Speech is not being turned into captions right now (${e}). Viewers see nothing new.`,
      title_replaced: "Captions moved to another tab",
      text_replaced: "This stream was started from another window. Close this tab or start here again.",
      link_changed: "Your overlay link changed. Copy it again and update LIVE Studio or OBS.",
      text_reconnect: "Lost the connection to the caption server. Trying again…",
      delay: d => `${d.toFixed(1)} s delay`,
      start: "Start captions", stop: "Stop captions", hide: "Hide from viewers", show: "Show to viewers",
      s1: "Copy your overlay link", copy: "Copy", copied: "Copied",
      s2: "Add it to TikTok LIVE Studio or OBS", s2_wait: "Waiting for the overlay to connect. Size it 1080 × 1920.",
      s2_ok: n => n > 1 ? `${n} overlays connected.` : "Overlay connected.",
      s3: "Start captions and talk", s3_note: "Words appear in about a second, in your dialect.", s3_ok: "Captions are reaching your overlay.",
      style: "Style", p_clean: "Clean", p_boxed: "Boxed", p_bold: "Bold", p_highlight: "Highlight",
      size: "Size", position: "Position", upper: "Top", middle: "Middle", lower: "Bottom",
      more: "Vocabulary and filters", vocab: "Words to get right",
      vocab_hint: "Your name, game titles, slang. One per line, most important first.",
      save: "Save words", vocab_saved: n => `${n} saved`, vocab_cut: (k, n) => `Saved. The first ${k} of ${n} fit the model’s limit.`,
      mask: "Mask profanity",
    },
    ar: {
      guide: "دليل الإعداد", lang: "English", mic_default: "الميكروفون الافتراضي",
      state_ready: "جاهز", state_starting: "جارٍ التشغيل", state_live: "مباشر", state_hidden: "مخفية عن المشاهدين",
      state_error: "يحتاج انتباهك", state_reconnect: "جارٍ إعادة الاتصال",
      title_ready: "ترجمة لكل مشاهد كاتم الصوت",
      text_ready: "شغّل الترجمة وابدأ الكلام. الخليجية والمصرية والفصحى تُعرف تلقائيًا.",
      title_live: "الترجمة شغالة على البث",
      text_live: "تكلم بشكل طبيعي. المشاهدون يقرؤون كلامك بعد ثانية تقريبًا.",
      title_hidden: "الترجمة مخفية",
      text_hidden: "ما زال يستمع، لكن لا يصل شيء للمشاهدين حتى تعيد إظهارها.",
      title_error: "الميكروفون غير متاح",
      title_server: "تعذر الوصول إلى خادم الترجمة",
      text_server: "تأكد أن لهجة لايف يعمل ثم أعد تحميل الصفحة.",
      title_failing: "الترجمة متعطلة",
      text_failing: e => `الكلام لا يتحول إلى ترجمة الآن (${e}). المشاهدون لا يرون جديدًا.`,
      title_replaced: "انتقلت الترجمة إلى نافذة أخرى",
      text_replaced: "شُغّل هذا البث من نافذة أخرى. أغلق هذه النافذة أو شغّل الترجمة هنا من جديد.",
      link_changed: "تغيّر رابط العرض. انسخه من جديد وحدّثه في LIVE Studio أو OBS.",
      text_reconnect: "انقطع الاتصال بخادم الترجمة. جارٍ إعادة المحاولة…",
      delay: d => `تأخير ${d.toFixed(1)} ث`,
      start: "شغّل الترجمة", stop: "أوقف الترجمة", hide: "إخفاء عن المشاهدين", show: "إظهار للمشاهدين",
      s1: "انسخ رابط العرض", copy: "نسخ", copied: "تم النسخ",
      s2: "أضفه في TikTok LIVE Studio أو OBS", s2_wait: "بانتظار اتصال العرض. اجعل المقاس 1080 × 1920.",
      s2_ok: n => n > 1 ? `${n} شاشات عرض متصلة.` : "العرض متصل.",
      s3: "شغّل الترجمة وتكلم", s3_note: "تظهر الكلمات خلال ثانية تقريبًا، بلهجتك.", s3_ok: "الترجمة تصل إلى العرض.",
      style: "الشكل", p_clean: "بسيط", p_boxed: "بخلفية", p_bold: "بارز", p_highlight: "تمييز",
      size: "الحجم", position: "الموضع", upper: "أعلى", middle: "وسط", lower: "أسفل",
      more: "الكلمات الخاصة والفلاتر", vocab: "كلمات يجب أن تُكتب صحيحة",
      vocab_hint: "اسمك، أسماء الألعاب، كلماتك المعتادة. كلمة في كل سطر، الأهم أولًا.",
      save: "حفظ الكلمات", vocab_saved: n => `تم حفظ ${n}`, vocab_cut: (k, n) => `تم الحفظ. أول ${k} من ${n} ضمن حد النموذج.`,
      mask: "إخفاء الألفاظ النابية",
    },
  };
  let lang = safeGet("lahja.lang") || "en";
  const t = (k, ...a) => { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; };

  // ------------------------------------------------------------ state
  const S = {
    stream: null, style: { preset: "boxed", size: 1, position: "middle" },
    wsReady: false, connLost: false, capturing: false, started: false, hidden: false,
    micError: null, serverError: false, replaced: false, linkChanged: false,
    status: {}, copied: safeGet("lahja.copied") === "1",
  };

  function render() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    $("lang").textContent = t("lang");

    let pill = "", label = t("state_ready"), title = t("title_ready"), text = t("text_ready");
    const failing = S.started && (S.status.engine_ok === false || S.status.recent_error || S.status.live === false);
    if (S.serverError) { pill = "error"; label = t("state_error"); title = t("title_server"); text = t("text_server"); }
    else if (S.micError) { pill = "error"; label = t("state_error"); title = t("title_error"); text = S.micError; }
    else if (S.replaced) { pill = "error"; label = t("state_error"); title = t("title_replaced"); text = t("text_replaced"); }
    else if (failing) {
      pill = "error"; label = t("state_error"); title = t("title_failing");
      text = t("text_failing", S.status.engine_ok === false ? "engine stopped" : (S.status.recent_error || "session lost"));
    }
    else if (S.capturing && S.connLost) { pill = "error"; label = t("state_reconnect"); title = t("title_live"); text = t("text_reconnect"); }
    else if (S.capturing && !S.started) { label = t("state_starting"); }
    else if (S.started && S.hidden) { pill = "hidden-state"; label = t("state_hidden"); title = t("title_hidden"); text = t("text_hidden"); }
    else if (S.started) {
      pill = "live"; title = t("title_live"); text = t("text_live");
      const d = S.status.median_delay_s;
      label = t("state_live") + (d != null ? " · " + t("delay", d) : "");
    }
    $("state-pill").className = "state " + pill;
    $("state-label").textContent = label;
    $("status-title").textContent = title;
    $("status-text").textContent = text;

    const power = $("power");
    power.textContent = S.capturing ? t("stop") : t("start");
    power.classList.toggle("stop", S.capturing);
    power.disabled = S.capturing && !S.started && !S.connLost;
    const hide = $("hide");
    hide.hidden = !S.started;
    hide.textContent = S.hidden ? t("show") : t("hide");
    hide.classList.toggle("on", S.hidden);

    // Checklist: ticks itself from what the server sees.
    const overlays = Math.max(0, (S.status.subscribers || 0) - 1);   // minus this page's preview
    $("step-link").classList.toggle("done", S.copied || overlays > 0);
    $("step-overlay").classList.toggle("done", overlays > 0);
    $("overlay-state").textContent = S.linkChanged ? t("link_changed") : (overlays > 0 ? t("s2_ok", overlays) : t("s2_wait"));
    $("step-live").classList.toggle("done", S.started && !S.hidden);
    $("live-note").textContent = S.started && !S.hidden ? t("s3_ok") : t("s3_note");

    document.querySelectorAll(".preset").forEach(b => b.setAttribute("aria-checked", String(b.dataset.preset === S.style.preset)));
    document.querySelectorAll("#position button").forEach(b => b.classList.toggle("on", b.dataset.pos === S.style.position));
    $("size").value = S.style.size;
  }

  $("lang").onclick = () => { lang = lang === "en" ? "ar" : "en"; safeSet("lahja.lang", lang); render(); };

  // ------------------------------------------------------------ server
  async function ensureStream() {
    const saved = JSON.parse(safeGet("lahja.stream") || "null");
    if (saved) {
      const r = await fetch(`/api/streams/${saved.stream_id}`, { headers: { Authorization: `Bearer ${saved.key}` } });
      if (r.ok) return { ...(await r.json()), key: saved.key };
      if (r.status !== 403 && r.status !== 404) throw new Error(`server error ${r.status}`);
      // The server no longer knows this stream: make a new one and say the link changed.
      S.linkChanged = true; S.copied = false; safeSet("lahja.copied", "0");
    }
    const r = await fetch("/api/streams", { method: "POST" });
    if (!r.ok) throw new Error(`server error ${r.status}`);
    const s = await r.json();
    safeSet("lahja.stream", JSON.stringify({ stream_id: s.stream_id, key: s.key }));
    return s;
  }

  let ws = null, retry = 500;
  const queue = [];
  const send = obj => { if (S.wsReady) ws.send(JSON.stringify(obj)); else queue.push(obj); };

  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${proto}//${location.host}/ws/audio/${S.stream.stream_id}`);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "auth", key: S.stream.key }));   // the key never goes in a URL
      S.wsReady = true; S.connLost = false; retry = 500;
      while (queue.length) ws.send(JSON.stringify(queue.shift()));
      if (S.capturing) { S.started = false; send({ type: "start" }); }
      render();
    };
    ws.onmessage = ev => {
      let m; try { m = JSON.parse(ev.data); } catch { return; }
      if (m.type === "status") { S.status = m; render(); }
      else if (m.type === "replaced") { S.replaced = true; stop(false); }
      else if (m.type === "error") { console.warn("[lahja]", m.for, m.message); if (m.for === "start") { S.micError = m.message; stop(false); } }
      else if (m.type === "started") {
        S.started = true;
        if (S.hidden) send({ type: "captions", on: false });
        render();
      }
      else if (m.type === "vocabulary") {
        const n = m.words.length, kept = m.prompt ? m.prompt.split("، ").length : 0;
        $("vocab-status").textContent = m.prompt && kept < n ? t("vocab_cut", kept, n) : t("vocab_saved", n);
      }
    };
    ws.onclose = ev => {
      S.wsReady = false; S.started = false; S.connLost = true; render();
      if (ev.code === 4409 || ev.code === 4403) return;   // replaced by another tab, or key refused: do not fight it
      setTimeout(connect, retry); retry = Math.min(retry * 2, 8000);
    };
  }

  // ------------------------------------------------------------ microphone
  let ctx = null, media = null, node = null;

  async function start() {
    S.micError = null; S.replaced = false; S.capturing = true; S.started = false; render();
    if (!ws || ws.readyState === WebSocket.CLOSED) connect();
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
        if (S.wsReady && S.started) ws.send(ev.data.pcm);
      };
      ctx.createMediaStreamSource(media).connect(node);
      send({ type: "start" });
      listMics();
    } catch (e) {
      S.micError = e.name === "NotAllowedError" ? (lang === "ar" ? "اسمح للمتصفح باستخدام الميكروفون ثم حاول مرة أخرى." : "Allow microphone access in your browser, then try again.") : (e.message || String(e));
      stop(false);
    }
  }

  function stop(notify = true) {
    S.capturing = false; S.started = false; S.hidden = false;
    if (notify) send({ type: "stop" });
    node?.disconnect(); node = null;
    media?.getTracks().forEach(tr => tr.stop()); media = null;
    ctx?.close(); ctx = null;
    $("meter").style.width = "0";
    render();
  }

  async function listMics() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const sel = $("mic"), cur = sel.value;
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput" && d.deviceId && d.deviceId !== "default");
    sel.querySelectorAll("option:not([value=''])").forEach(o => o.remove());
    devs.forEach(d => { const o = document.createElement("option"); o.value = d.deviceId; o.textContent = d.label || "Microphone"; sel.append(o); });
    sel.value = cur;
  }

  $("power").onclick = () => (S.capturing ? stop() : start());
  $("hide").onclick = () => { S.hidden = !S.hidden; send({ type: "captions", on: !S.hidden }); render(); };
  $("mic").onchange = () => { if (S.capturing) { stop(); start(); } };

  // ------------------------------------------------------------ style and settings
  const pushStyle = () => { render(); send({ type: "style", ...S.style, sent_ms: Date.now() }); };
  document.querySelectorAll(".preset").forEach(b => b.onclick = () => { S.style.preset = b.dataset.preset; pushStyle(); });
  document.querySelectorAll("#position button").forEach(b => b.onclick = () => { S.style.position = b.dataset.pos; pushStyle(); });
  let sizeTimer = null;
  $("size").oninput = e => { S.style.size = parseFloat(e.target.value); clearTimeout(sizeTimer); sizeTimer = setTimeout(pushStyle, 60); };
  $("mask").onchange = e => send({ type: "mask", on: e.target.checked });
  $("save-vocab").onclick = () => send({ type: "vocabulary", words: $("vocabulary").value.split("\n").map(s => s.trim()).filter(Boolean) });

  $("copy").onclick = async () => {
    try { await navigator.clipboard.writeText($("overlay-url").textContent); }
    catch { getSelection().selectAllChildren($("overlay-url")); }
    S.copied = true; safeSet("lahja.copied", "1");
    $("copy").textContent = t("copied");
    setTimeout(() => { $("copy").textContent = t("copy"); }, 1600);
    render();
  };

  // Space bar starts and stops captions when no field has focus.
  document.addEventListener("keydown", e => {
    if (e.code !== "Space" || e.repeat || e.target.closest("input, textarea, select, button, summary")) return;
    e.preventDefault();
    $("power").click();
  });

  // ------------------------------------------------------------ boot
  (async () => {
    render();
    try { S.stream = await ensureStream(); }
    catch (e) { S.serverError = true; render(); return; }
    S.style = { ...S.style, ...(S.stream.style || {}) };
    $("vocabulary").value = (S.stream.vocabulary || []).join("\n");
    $("mask").checked = !!S.stream.mask;
    $("overlay-url").textContent = location.origin + S.stream.overlay_path;
    $("preview").src = S.stream.overlay_path;
    render();
    connect();
    listMics();
  })();
})();
