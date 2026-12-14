/* Shotz.ai Controller — Minimal Editorial Studio, Live CV Canvas & Voice Claude Director */

const LIVE_HLS_DEMO_URL = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8";

const CHORD_FINGERINGS = {
  Am: { frets: [-1, 0, 2, 2, 1, 0] },
  F:  { frets: [1, 3, 3, 2, 1, 1] },
  C:  { frets: [-1, 3, 2, 0, 1, 0] },
  G:  { frets: [3, 2, 0, 0, 0, 3] },
  Em: { frets: [0, 2, 2, 0, 0, 0] },
  Dm: { frets: [-1, -1, 0, 2, 3, 1] },
  D:  { frets: [-1, -1, 0, 2, 3, 2] },
  E:  { frets: [0, 2, 2, 1, 0, 0] },
};

const state = {
  projectId: null,
  mode: "pickleball",
  analysis: null,
  plan: null,
  outputs: null,
  isAnalyzing: false,
  isRendering: false,
  rafId: null,
  recognition: null,
  isListening: false,
};

const el = (id) => document.getElementById(id);

function showView(name) {
  el("viewHome").classList.toggle("active", name === "home");
  el("viewStudio").classList.toggle("active", name === "studio");
  el("tabHome").classList.toggle("active", name === "home");
  el("tabStudio").classList.toggle("active", name === "studio");
}

function fmtTime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const rem = (s % 60).toFixed(2).padStart(5, "0");
  return `${String(m).padStart(2, "0")}:${rem}`;
}

async function apiJson(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json();
}

/* ========================================================= */
/* INIT & HEALTH                                             */
/* ========================================================= */
async function checkHealth() {
  try {
    const h = await apiJson("/api/health");
    el("engineStatusText").textContent = h.claude_configured ? "Claude + CV" : "Local AI + CV";
  } catch {
    el("engineStatusText").textContent = "Offline";
  }
}

/* ========================================================= */
/* PROJECT LAUNCHERS                                         */
/* ========================================================= */
async function launchProject({ name, mode, sourceType, livestreamUrl = null, file = null, maxSeconds = 35 }) {
  state.mode = mode;
  state.analysis = null;
  state.plan = null;
  state.outputs = null;
  resetTimeline();
  updateModePills(mode);

  const created = await apiJson("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, mode, source_type: sourceType, livestream_url: livestreamUrl, max_seconds: maxSeconds }),
  });

  state.projectId = created.project_id;
  el("studioProjectTitle").textContent = name;
  el("studioProjectMeta").textContent = mode.toUpperCase();
  showView("studio");

  if (file) {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("mode", mode);
    const up = await apiJson(`/api/projects/${state.projectId}/upload`, { method: "POST", body: fd });
    setVideoSource(up.source_video_url);
  } else if (created.source_video_url) {
    setVideoSource(created.source_video_url);
  }

  appendChat("assistant", `Loaded "${name}". Scanning frames & audio...`);
  await runAnalysis();
}

function setVideoSource(url) {
  const vid = el("studioVideo");
  vid.src = url;
  vid.load();
  el("exportsGallery").innerHTML = `<div class="empty-msg">Click <strong>Export MP4</strong> to render broadcast &amp; 9:16 highlight clips.</div>`;
}

function updateModePills(mode) {
  document.querySelectorAll("#studioModePills .pill-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  const bar = el("studioStreamBar");
  if (bar) bar.classList.toggle("hidden", mode !== "livestream");
}

/* ========================================================= */
/* LIVE ANALYSIS + TIMELINE BUILD                            */
/* ========================================================= */
async function runAnalysis() {
  if (!state.projectId || state.isAnalyzing) return;
  state.isAnalyzing = true;
  el("aiScannerOverlay").classList.remove("hidden");
  el("monitorStageBadge").textContent = "SCANNING";
  el("tlBuildStatus").textContent = "Detecting...";
  resetTimeline();

  try {
    await apiJson(`/api/projects/${state.projectId}/analyze?mode=${encodeURIComponent(state.mode)}`, {
      method: "POST",
    });

    let done = false;
    let loadedMediaUrl = el("studioVideo").getAttribute("src") || "";
    while (!done) {
      await new Promise((r) => setTimeout(r, 300));
      const st = await apiJson(`/api/projects/${state.projectId}/status`);
      el("scannerStageText").textContent = (st.stage || "working").toUpperCase();
      el("scannerMsgText").textContent = st.message || "Processing...";
      el("scannerProgressBar").style.width = `${st.percent || 10}%`;

      if (st.partial && st.partial.source_video_url && st.partial.source_video_url !== loadedMediaUrl) {
        loadedMediaUrl = st.partial.source_video_url;
        setVideoSource(loadedMediaUrl);
      }
      if (st.partial && st.partial.waveform) renderWaveformPreview(st.partial.waveform);
      if (st.phase === "analyzed") done = true;
      else if (st.phase === "error") throw new Error(st.message || "Analysis error");
    }

    const data = await apiJson(`/api/projects/${state.projectId}/events`);
    if (data.source_video_url && data.source_video_url !== loadedMediaUrl) {
      setVideoSource(data.source_video_url);
    }
    state.analysis = data.analysis;
    state.plan = data.plan;

    await animateBuildTimeline();
    syncScoreEditor();
    renderEventsList();
    applyVisualPlanBadges();

    el("monitorStageBadge").textContent = "LIVE";
    el("tlBuildStatus").textContent = `${state.analysis.events.length} events · ${state.plan.highlights.length} clips`;
    appendChat("assistant", state.plan.summary || "Timeline ready.");
  } catch (err) {
    el("monitorStageBadge").textContent = "ERROR";
    appendChat("assistant", `Error: ${err.message}`);
  } finally {
    state.isAnalyzing = false;
    el("aiScannerOverlay").classList.add("hidden");
  }
}

/* ========================================================= */
/* NLE TIMELINE                                              */
/* ========================================================= */
function resetTimeline() {
  ["tlRulerLane", "tlLaneV1", "tlLaneV2", "tlLaneV3", "tlLaneA1", "tlLaneClips"].forEach((id) => {
    el(id).innerHTML = "";
  });
}

function renderWaveformPreview(wave) {
  const lane = el("tlLaneA1");
  if (!lane || !wave || !wave.length || lane.children.length > 0) return;
  const n = wave.length;
  wave.forEach((amp, i) => {
    const bar = document.createElement("div");
    bar.className = "wave-bar";
    bar.style.left = `${(i / n) * 100}%`;
    bar.style.width = `${Math.max(0.5, 88 / n)}%`;
    bar.style.height = `${Math.max(12, Math.round(amp * 88))}%`;
    lane.appendChild(bar);
  });
}

async function animateBuildTimeline() {
  if (!state.analysis || !state.plan) return;
  const dur = Math.max(1, state.analysis.duration_seconds);

  const ruler = el("tlRulerLane");
  ruler.innerHTML = "";
  const step = dur > 30 ? 5 : 2;
  for (let t = 0; t <= dur; t += step) {
    const tick = document.createElement("div");
    tick.className = "ruler-tick";
    tick.style.left = `${(t / dur) * 100}%`;
    tick.textContent = `${t}s`;
    ruler.appendChild(tick);
  }

  const v1 = el("tlLaneV1");
  v1.innerHTML = "";
  const srcBlk = document.createElement("div");
  srcBlk.className = "tl-block blk-v1";
  srcBlk.style.left = "0%";
  srcBlk.style.width = "100%";
  srcBlk.textContent = `${state.analysis.filename} · ${dur.toFixed(1)}s`;
  v1.appendChild(srcBlk);

  const a1 = el("tlLaneA1");
  a1.innerHTML = "";
  renderWaveformPreview(state.analysis.waveform);

  await new Promise((r) => setTimeout(r, 120));

  const v2 = el("tlLaneV2");
  v2.innerHTML = "";
  const cvEvents = state.analysis.events.filter((e) => ["rally", "chord_change", "shot_impact"].includes(e.type));
  for (const ev of cvEvents) {
    if (ev.type === "shot_impact") {
      const dm = document.createElement("div");
      dm.className = "tl-diamond";
      dm.style.left = `${(ev.timestamp_seconds / dur) * 100}%`;
      dm.title = `${ev.label} @ ${ev.timestamp_seconds}s`;
      dm.onclick = (e) => { e.stopPropagation(); seekTo(ev.timestamp_seconds); };
      v2.appendChild(dm);
    } else {
      const b = document.createElement("div");
      b.className = `tl-block ${ev.type === "chord_change" ? "blk-chord" : "blk-rally"}`;
      b.style.left = `${(ev.start_seconds / dur) * 100}%`;
      b.style.width = `${Math.max(4, ((ev.end_seconds - ev.start_seconds) / dur) * 100)}%`;
      b.textContent = `${ev.label}`;
      b.onclick = (e) => { e.stopPropagation(); seekTo(ev.start_seconds); };
      v2.appendChild(b);
    }
  }

  await new Promise((r) => setTimeout(r, 130));
  renderDirectorTracks();
}

function renderDirectorTracks() {
  if (!state.analysis || !state.plan) return;
  const dur = Math.max(1, state.analysis.duration_seconds);

  const v3 = el("tlLaneV3");
  v3.innerHTML = "";
  for (const g of state.plan.graphics) {
    const b = document.createElement("div");
    const isFx = ["speed_ramp", "zoom_focus"].includes(g.type);
    b.className = `tl-block ${isFx ? "blk-fx" : "blk-hud"}`;
    b.style.left = `${(g.start_seconds / dur) * 100}%`;
    b.style.width = `${Math.max(4, ((g.end_seconds - g.start_seconds) / dur) * 100)}%`;
    b.textContent = `${g.type.replace("_", " ").toUpperCase()} · ${g.text}`;
    b.onclick = (e) => { e.stopPropagation(); seekTo(g.start_seconds); };
    v3.appendChild(b);
  }

  const clp = el("tlLaneClips");
  clp.innerHTML = "";
  for (const h of state.plan.highlights) {
    const b = document.createElement("div");
    b.className = "tl-block blk-clip";
    b.style.left = `${(h.start_seconds / dur) * 100}%`;
    b.style.width = `${Math.max(6, ((h.end_seconds - h.start_seconds) / dur) * 100)}%`;
    b.textContent = `${h.title} (${(h.end_seconds - h.start_seconds).toFixed(1)}s)`;
    b.onclick = (e) => { e.stopPropagation(); seekTo(h.start_seconds, true); };
    clp.appendChild(b);
  }
}

/* ========================================================= */
/* VIDEO MONITOR + REAL-TIME CANVAS OVERLAYS                 */
/* ========================================================= */
function seekTo(sec, autoplay = false) {
  const vid = el("studioVideo");
  vid.currentTime = Math.max(0, Math.min(vid.duration || 999, sec));
  if (autoplay) vid.play().catch(() => {});
}

function getTelemetryAt(t) {
  if (!state.analysis || !state.analysis.telemetry.length) return null;
  const arr = state.analysis.telemetry;
  let best = arr[0];
  let bestDiff = Math.abs(arr[0].t - t);
  for (let i = 1; i < arr.length; i++) {
    const d = Math.abs(arr[i].t - t);
    if (d < bestDiff) { bestDiff = d; best = arr[i]; }
  }
  return best;
}

function applyVisualPlanBadges() {
  if (!state.plan) return;
  el("monitorFilterBadge").textContent = state.plan.filter.label;
  el("monitorAspectBadge").textContent = state.plan.aspect_ratio;
  el("studioProjectTitle").textContent = state.plan.title;
  el("studioProjectMeta").textContent = `${state.plan.aspect_ratio} · ${state.plan.highlights.length} clips`;
  el("videoAspectBox").classList.toggle("portrait-9-16", state.plan.aspect_ratio === "9:16");

  const f = state.plan.filter;
  const vid = el("studioVideo");
  if (f.illustration_mode) {
    vid.style.filter = `contrast(1.42) saturate(1.5) brightness(1.03)`;
  } else if (f.preset === "neon_cyber") {
    vid.style.filter = `contrast(1.22) saturate(1.32) hue-rotate(-8deg)`;
  } else if (f.preset === "vintage_film") {
    vid.style.filter = `sepia(0.32) contrast(1.08) saturate(0.85)`;
  } else {
    vid.style.filter = `contrast(${f.contrast}) saturate(${f.saturation})`;
  }
}

function drawChordDiagram(ctx, chordName, x, y, w, h, accent) {
  const fing = CHORD_FINGERINGS[chordName] || CHORD_FINGERINGS.C;
  ctx.save();
  ctx.fillStyle = "rgba(9, 9, 11, 0.88)";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 8);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = accent;
  ctx.font = "600 10px 'JetBrains Mono', monospace";
  ctx.fillText("CHORD", x + 12, y + 18);

  ctx.fillStyle = "#fafafa";
  ctx.font = "700 24px 'Space Grotesk', sans-serif";
  ctx.fillText(chordName, x + 12, y + 44);

  const gx = x + 14;
  const gy = y + 54;
  const gw = w - 28;
  const gh = h - 68;
  ctx.strokeStyle = "rgba(255,255,255,0.28)";
  ctx.lineWidth = 1;
  for (let s = 0; s < 6; s++) {
    const sx = gx + (s * gw) / 5;
    ctx.beginPath(); ctx.moveTo(sx, gy); ctx.lineTo(sx, gy + gh); ctx.stroke();
  }
  for (let fr = 0; fr <= 4; fr++) {
    const fy = gy + (fr * gh) / 4;
    ctx.beginPath(); ctx.moveTo(gx, fy); ctx.lineTo(gx + gw, fy); ctx.stroke();
  }
  fing.frets.forEach((fr, s) => {
    const sx = gx + (s * gw) / 5;
    if (fr > 0) {
      const fy = gy + ((fr - 0.5) * gh) / 4;
      ctx.fillStyle = accent;
      ctx.beginPath(); ctx.arc(sx, fy, 4, 0, Math.PI * 2); ctx.fill();
    }
  });
  ctx.restore();
}

function renderOverlayLoop() {
  const vid = el("studioVideo");
  const canvas = el("cvOverlayCanvas");
  const ctx = canvas.getContext("2d");

  const rect = canvas.getBoundingClientRect();
  if (rect.width > 0 && rect.height > 0 && (canvas.width !== Math.round(rect.width) || canvas.height !== Math.round(rect.height))) {
    canvas.width = Math.round(rect.width);
    canvas.height = Math.round(rect.height);
  }

  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const t = vid.currentTime || 0;
  const dur = vid.duration || (state.analysis ? state.analysis.duration_seconds : 0);

  el("timecodeDisplay").textContent = `${fmtTime(t)} / ${fmtTime(dur)}`;
  if (dur > 0) {
    el("scrubberSlider").max = dur;
    el("scrubberSlider").value = t;
    const lane = el("tlLaneV1");
    if (lane) {
      const laneW = lane.getBoundingClientRect().width;
      el("tlPlayhead").style.left = `${96 + (t / dur) * laneW}px`;
    }
  }

  let activeSpeed = 1.0;
  let activeZoom = 1.0;
  if (state.plan) {
    for (const g of state.plan.graphics) {
      if (t >= g.start_seconds && t <= g.end_seconds) {
        if (g.type === "speed_ramp") activeSpeed = Number(g.params?.rate || 0.5);
        if (g.type === "zoom_focus") activeZoom = Number(g.params?.zoom || 1.24);
      }
    }
  }
  if (Math.abs(vid.playbackRate - activeSpeed) > 0.05) vid.playbackRate = activeSpeed;
  vid.style.transform = activeZoom > 1.01 ? `scale(${activeZoom})` : "scale(1)";

  // 1. CV Boxes
  if (el("toggleCvBoxes").checked && state.analysis) {
    const tel = getTelemetryAt(t);
    if (tel && tel.tracks) {
      tel.tracks.forEach((tr) => {
        const bx = tr.x * w;
        const by = tr.y * h;
        const bw = tr.w * w;
        const bh = tr.h * h;
        const col = tr.team === "A" ? "#d9f99d" : "#38bdf8";

        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.5;
        ctx.strokeRect(bx, by, bw, bh);

        ctx.fillStyle = col;
        ctx.font = "600 10px 'JetBrains Mono', monospace";
        const tag = tr.id;
        const tw = ctx.measureText(tag).width + 8;
        ctx.fillRect(bx, Math.max(0, by - 15), tw, 14);
        ctx.fillStyle = "#09090b";
        ctx.fillText(tag, bx + 4, Math.max(10, by - 4));
        ctx.restore();
      });
    }

    const nearHit = state.analysis.events.find(
      (e) => e.type === "shot_impact" && Math.abs(e.timestamp_seconds - t) < 0.22
    );
    if (nearHit) {
      ctx.save();
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(w * 0.5, h * 0.5, 22, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  }

  // 2. Broadcast HUD
  if (el("toggleHudOverlay").checked && state.plan) {
    const accent = "#d9f99d";
    const secondary = state.plan.filter.secondary_color || "#38bdf8";
    const activeGfx = state.plan.graphics.filter((g) => t >= g.start_seconds && t <= g.end_seconds);

    if (activeGfx.some((g) => g.type === "scoreboard")) {
      ctx.save();
      const boxW = Math.min(w - 28, 280);
      ctx.fillStyle = "rgba(9, 9, 11, 0.84)";
      ctx.fillRect(14, 14, boxW, 38);
      ctx.fillStyle = accent;
      ctx.fillRect(14, 14, 3, 38);
      ctx.fillStyle = "#fafafa";
      ctx.font = "600 12px 'Space Grotesk', sans-serif";
      const s = state.plan.score;
      ctx.fillText(`${s.label_a}  ${s.player_a} — ${s.player_b}  ${s.label_b}`, 26, 37);
      ctx.restore();
    }

    const rallyG = activeGfx.find((g) => g.type === "rally_badge");
    if (rallyG) {
      ctx.save();
      ctx.fillStyle = "rgba(9, 9, 11, 0.84)";
      ctx.fillRect(w - 134, 14, 120, 26);
      ctx.fillStyle = accent;
      ctx.font = "600 10px 'JetBrains Mono', monospace";
      ctx.fillText(rallyG.text.slice(0, 14), w - 122, 31);
      ctx.restore();
    }

    if (activeSpeed < 0.9) {
      ctx.save();
      ctx.fillStyle = "rgba(192, 132, 252, 0.9)";
      ctx.fillRect(w - 110, 46, 96, 20);
      ctx.fillStyle = "#09090b";
      ctx.font = "700 10px 'JetBrains Mono', monospace";
      ctx.fillText(`${activeSpeed}x SLOW-MO`, w - 102, 59);
      ctx.restore();
    }

    const chordG = activeGfx.find((g) => g.type === "chord_hud");
    if (chordG) {
      drawChordDiagram(ctx, chordG.text, w - 138, 48, 124, 128, secondary);
    }

    const capG = activeGfx.find((g) => g.type === "viral_caption");
    if (capG) {
      ctx.save();
      ctx.font = "700 17px 'Space Grotesk', sans-serif";
      const txt = capG.text.toUpperCase();
      const tw = ctx.measureText(txt).width + 22;
      const cx = Math.max(14, (w - tw) / 2);
      ctx.fillStyle = "rgba(9, 9, 11, 0.84)";
      ctx.fillRect(cx, h * 0.72, tw, 30);
      ctx.fillStyle = accent;
      ctx.fillText(txt, cx + 11, h * 0.72 + 21);
      ctx.restore();
    }

    const l3G = activeGfx.find((g) => g.type === "lower_third");
    if (l3G) {
      ctx.save();
      ctx.fillStyle = "rgba(9, 9, 11, 0.88)";
      ctx.fillRect(14, h - 56, Math.min(w - 28, 330), 42);
      ctx.fillStyle = secondary;
      ctx.fillRect(14, h - 56, 3, 42);
      ctx.fillStyle = "#fafafa";
      ctx.font = "600 12px 'Space Grotesk', sans-serif";
      ctx.fillText(l3G.text.slice(0, 30), 25, h - 37);
      ctx.fillStyle = "#8e8e98";
      ctx.font = "11px 'Inter', sans-serif";
      ctx.fillText(l3G.subtext.slice(0, 42), 25, h - 21);
      ctx.restore();
    }
  }

  state.rafId = requestAnimationFrame(renderOverlayLoop);
}

/* ========================================================= */
/* VOICE + COMMAND DIRECTOR                                  */
/* ========================================================= */
function appendChat(role, text, meta = "") {
  const log = el("directorChatLog");
  const div = document.createElement("div");
  div.className = `cmd-entry ${role}`;
  const tag = document.createElement("span");
  tag.className = "cmd-tag";
  tag.textContent = role === "user" ? "YOU" : (meta || "DIRECTOR");
  const p = document.createElement("p");
  p.textContent = text;
  div.appendChild(tag);
  div.appendChild(p);
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function sendDirectorPrompt(promptText) {
  const prompt = (promptText || "").trim();
  if (!prompt || !state.projectId || !state.plan) return;

  appendChat("user", prompt);
  el("directorSendBtn").disabled = true;

  try {
    const res = await apiJson(`/api/projects/${state.projectId}/director`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, mode: state.mode }),
    });
    state.plan = res.plan;
    state.mode = state.plan.mode;
    updateModePills(state.mode);
    applyVisualPlanBadges();
    renderDirectorTracks();
    syncScoreEditor();
    appendChat("assistant", state.plan.assistant_reply, state.plan.applied_by.toUpperCase());
  } catch (err) {
    appendChat("assistant", `Failed: ${err.message}`);
  } finally {
    el("directorSendBtn").disabled = false;
  }
}

function toggleVoiceInput() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    el("voiceStatusTitle").textContent = "Speech API unavailable";
    el("voiceStatusSub").textContent = "Type command below";
    return;
  }
  if (state.isListening && state.recognition) {
    state.recognition.stop();
    return;
  }

  const rec = new SpeechRec();
  rec.lang = "en-US";
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  state.recognition = rec;
  state.isListening = true;
  el("voiceMicBtn").classList.add("listening");
  el("voiceStatusTitle").textContent = "Listening...";
  el("voiceStatusSub").textContent = "Speak your edit instruction";

  rec.onresult = (event) => {
    const transcript = Array.from(event.results).map((r) => r[0].transcript).join("");
    el("directorPromptInput").value = transcript;
    el("voiceStatusSub").textContent = `"${transcript}"`;
    if (event.results[event.results.length - 1].isFinal) {
      sendDirectorPrompt(transcript);
      el("directorPromptInput").value = "";
    }
  };
  rec.onerror = (ev) => {
    el("voiceStatusTitle").textContent = "Voice paused";
    el("voiceStatusSub").textContent = ev.error;
  };
  rec.onend = () => {
    state.isListening = false;
    el("voiceMicBtn").classList.remove("listening");
    el("voiceStatusTitle").textContent = "Voice Director";
  };
  rec.start();
}

/* ========================================================= */
/* SCORE & EVENTS                                            */
/* ========================================================= */
function syncScoreEditor() {
  if (!state.plan) return;
  const s = state.plan.score;
  el("teamAInput").value = s.label_a;
  el("teamBInput").value = s.label_b;
  el("scoreAVal").textContent = s.player_a;
  el("scoreBVal").textContent = s.player_b;
  el("scoreSourceBadge").textContent = s.source || "detected";
}

function renderEventsList() {
  const wrap = el("eventsListContainer");
  if (!state.analysis) return;
  el("eventsCountLabel").textContent = `${state.analysis.events.length}`;
  wrap.innerHTML = "";
  state.analysis.events.forEach((ev) => {
    const row = document.createElement("div");
    row.className = "ev-row";
    row.innerHTML = `
      <div>
        <strong>${ev.label || ev.type}</strong>
        <div style="font-size:0.65rem;color:#8e8e98">${ev.source} · ${Math.round(ev.confidence * 100)}%</div>
      </div>
      <span class="ev-time">${ev.start_seconds.toFixed(1)}s</span>
    `;
    row.onclick = () => seekTo(ev.start_seconds, true);
    wrap.appendChild(row);
  });
}

async function saveScoreCorrection() {
  if (!state.projectId || !state.plan) return;
  const payload = {
    score: {
      source: "user_correction",
      label_a: el("teamAInput").value.trim() || "Team Near",
      label_b: el("teamBInput").value.trim() || "Team Far",
      player_a: Number(el("scoreAVal").textContent) || 0,
      player_b: Number(el("scoreBVal").textContent) || 0,
      verified: true,
    },
  };
  const res = await apiJson(`/api/projects/${state.projectId}/events`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  state.analysis = res.analysis;
  state.plan = res.plan;
  syncScoreEditor();
}

/* ========================================================= */
/* H.264 EXPORT                                              */
/* ========================================================= */
async function renderBroadcastOutputs() {
  if (!state.projectId || !state.plan || state.isRendering) return;
  state.isRendering = true;

  document.querySelectorAll(".c-tab").forEach((t) => t.classList.toggle("active", t.dataset.ctab === "exports"));
  document.querySelectorAll(".c-pane").forEach((p) => p.classList.toggle("active", p.id === "paneExports"));

  el("renderStatusBox").classList.remove("hidden");
  el("renderProgressBar").style.width = "8%";
  el("renderMsgLabel").textContent = "Rendering H.264 MP4...";

  try {
    await apiJson(`/api/projects/${state.projectId}/produce`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ export_vertical_clips: true, include_overlays: el("toggleHudOverlay").checked }),
    });

    let done = false;
    while (!done) {
      await new Promise((r) => setTimeout(r, 450));
      const st = await apiJson(`/api/projects/${state.projectId}/status`);
      el("renderProgressBar").style.width = `${st.percent || 15}%`;
      el("renderMsgLabel").textContent = st.message || "Rendering...";
      if (st.phase === "rendered") done = true;
      else if (st.phase === "error") throw new Error(st.message);
    }

    const outRes = await apiJson(`/api/projects/${state.projectId}/outputs`);
    state.outputs = outRes.outputs;
    renderOutputsGallery();
  } catch (err) {
    el("renderMsgLabel").textContent = `Error: ${err.message}`;
  } finally {
    state.isRendering = false;
  }
}

function renderOutputsGallery() {
  const gal = el("exportsGallery");
  if (!state.outputs) return;
  gal.innerHTML = "";

  const mainCard = document.createElement("div");
  mainCard.className = "export-card";
  mainCard.innerHTML = `
    <div style="font-size:0.78rem;font-weight:600;color:#d9f99d">Master Broadcast MP4</div>
    <video controls src="${state.outputs.main_video_url}?t=${Date.now()}"></video>
    <div class="export-actions">
      <a href="${state.outputs.main_video_url}" download="shotz_broadcast.mp4">Download MP4</a>
    </div>
  `;
  gal.appendChild(mainCard);

  (state.outputs.clips || []).forEach((clip) => {
    const c = document.createElement("div");
    c.className = "export-card";
    c.innerHTML = `
      <div style="font-size:0.76rem;font-weight:600">${clip.title}</div>
      <div style="font-size:0.68rem;color:#8e8e98">${clip.start_seconds}s → ${clip.end_seconds}s</div>
      <video controls src="${clip.exported_url}?t=${Date.now()}"></video>
      <div class="export-actions">
        <a href="${clip.exported_url}" download="${clip.clip_id}_16x9.mp4">16:9 Clip</a>
        ${clip.exported_vertical_url ? `<a href="${clip.exported_vertical_url}" download="${clip.clip_id}_9x16.mp4">9:16 Short</a>` : ""}
      </div>
    `;
    gal.appendChild(c);
  });
}

/* ========================================================= */
/* EVENT WIRING                                              */
/* ========================================================= */
function wireEvents() {
  el("tabHome").onclick = () => showView("home");
  el("navHomeBtn").onclick = () => showView("home");
  el("backToHomeBtn").onclick = () => showView("home");
  el("tabStudio").onclick = () => {
    showView("studio");
    if (!state.projectId) {
      launchProject({ name: "Pickleball Match", mode: "pickleball", sourceType: "sample" });
    }
  };

  // Home Before / After live preview switch
  document.querySelectorAll("#homeBaSwitch .ba-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll("#homeBaSwitch .ba-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      el("homePreviewHud").classList.toggle("raw-mode", btn.dataset.mode === "raw");
    };
  });

  el("launchPickleballDemoBtn").onclick = () =>
    launchProject({ name: "Pickleball Match", mode: "pickleball", sourceType: "sample" });
  el("cardPickleball").onclick = () =>
    launchProject({ name: "Pickleball Match", mode: "pickleball", sourceType: "sample" });
  el("cardGuitar").onclick = () =>
    launchProject({ name: "Guitar Session", mode: "guitar", sourceType: "sample" });

  el("launchStreamBtn").onclick = (e) => {
    e.stopPropagation();
    const typed = el("livestreamUrlInput").value.trim();
    const url = typed || LIVE_HLS_DEMO_URL;
    if (el("studioStreamUrlInput")) el("studioStreamUrlInput").value = url;
    launchProject({
      name: typed ? "Livestream Ingest" : "Live HLS Stream",
      mode: "livestream",
      sourceType: "livestream",
      livestreamUrl: url,
      maxSeconds: 20,
    });
  };
  el("livestreamUrlInput").onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); el("launchStreamBtn").click(); }
  };
  el("cardLivestream").onclick = () => el("launchStreamBtn").click();

  if (el("studioStreamClipBtn")) {
    el("studioStreamClipBtn").onclick = () => {
      const url = el("studioStreamUrlInput").value.trim();
      if (!url) return;
      launchProject({
        name: "Livestream Ingest",
        mode: "livestream",
        sourceType: "livestream",
        livestreamUrl: url,
      });
    };
  }
  if (el("studioHlsDemoBtn")) {
    el("studioHlsDemoBtn").onclick = () => {
      el("studioStreamUrlInput").value = LIVE_HLS_DEMO_URL;
      launchProject({
        name: "Live HLS Stream",
        mode: "livestream",
        sourceType: "livestream",
        livestreamUrl: LIVE_HLS_DEMO_URL,
        maxSeconds: 20,
      });
    };
  }

  const handleUpload = (inputEl) => {
    inputEl.onchange = () => {
      const f = inputEl.files && inputEl.files[0];
      if (!f) return;
      launchProject({
        name: f.name.replace(/\.[^.]+$/, ""),
        mode: state.mode,
        sourceType: "upload",
        file: f,
      });
    };
  };
  handleUpload(el("mobileCameraInput"));
  handleUpload(el("cardUploadInput"));

  document.querySelectorAll("#studioModePills .pill-btn").forEach((btn) => {
    btn.onclick = () => {
      state.mode = btn.dataset.mode;
      updateModePills(state.mode);
      if (state.projectId) runAnalysis();
    };
  });

  el("reanalyzeBtn").onclick = runAnalysis;
  el("renderBroadcastBtn").onclick = renderBroadcastOutputs;

  const vid = el("studioVideo");
  el("playPauseBtn").onclick = () => {
    if (vid.paused) vid.play().catch(() => {});
    else vid.pause();
  };
  vid.onplay = () => { el("playPauseBtn").textContent = "❚❚"; };
  vid.onpause = () => { el("playPauseBtn").textContent = "▶"; };
  el("skipBackBtn").onclick = () => seekTo(vid.currentTime - 2);
  el("skipFwdBtn").onclick = () => seekTo(vid.currentTime + 2);
  el("scrubberSlider").oninput = (e) => seekTo(Number(e.target.value));

  ["tlRulerLane", "tlLaneV1", "tlLaneV2", "tlLaneV3", "tlLaneA1", "tlLaneClips"].forEach((id) => {
    el(id).onclick = (ev) => {
      const dur = vid.duration || (state.analysis ? state.analysis.duration_seconds : 0);
      if (!dur) return;
      const rect = el(id).getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      seekTo(ratio * dur);
    };
  });

  document.querySelectorAll(".c-tab").forEach((t) => {
    t.onclick = () => {
      document.querySelectorAll(".c-tab").forEach((x) => x.classList.remove("active"));
      document.querySelectorAll(".c-pane").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      const target = t.dataset.ctab === "director" ? "paneDirector" : t.dataset.ctab === "events" ? "paneEvents" : "paneExports";
      el(target).classList.add("active");
    };
  });

  el("voiceMicBtn").onclick = toggleVoiceInput;
  el("directorPromptForm").onsubmit = (e) => {
    e.preventDefault();
    const val = el("directorPromptInput").value;
    el("directorPromptInput").value = "";
    sendDirectorPrompt(val);
  };

  document.querySelectorAll(".sugg-chip, .lut-chip").forEach((chip) => {
    chip.onclick = () => {
      if (chip.classList.contains("lut-chip")) {
        document.querySelectorAll(".lut-chip").forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
      }
      sendDirectorPrompt(chip.dataset.prompt);
    };
  });

  el("scoreAMinus").onclick = () => { el("scoreAVal").textContent = Math.max(0, Number(el("scoreAVal").textContent) - 1); };
  el("scoreAPlus").onclick = () => { el("scoreAVal").textContent = Number(el("scoreAVal").textContent) + 1; };
  el("scoreBMinus").onclick = () => { el("scoreBVal").textContent = Math.max(0, Number(el("scoreBVal").textContent) - 1); };
  el("scoreBPlus").onclick = () => { el("scoreBVal").textContent = Number(el("scoreBVal").textContent) + 1; };
  el("saveScoreBtn").onclick = saveScoreCorrection;
}

window.addEventListener("DOMContentLoaded", () => {
  checkHealth();
  wireEvents();
  renderOverlayLoop();
});
