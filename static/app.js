"use strict";

const API_STORAGE_KEY = "ai_interrogation_api_v1";
const RECORDS_STORAGE_KEY = "ai_interrogation_records_v4";
const OLD_RECORDS_KEY = "ai_interrogation_records_v3";
const RANK_ORDER = { S: 5, A: 4, B: 3, C: 2, F: 1 };
const TACTIC_LABELS = {
  normal: "💬 常规盘问",
  slam_table: "🔨 猛拍桌子",
  offer_coffee: "☕ 递热咖啡",
  fake_confession: "📄 伪造认罪书",
};

const state = {
  mode: "demo",
  difficulty: "normal", // normal | hardcore
  maxTurns: 6,
  cases: [],
  currentCaseId: "intern_db",
  customCase: null,
  blindboxCase: null,
  selectedTheme: "workplace",
  turn: 0,
  breakdown: 0,
  pressure: 0,
  heartRate: 76,
  tactic: "normal",
  tacticUses: { slam_table: 2, offer_coffee: 2, fake_confession: 1, wiretap: 1 },
  wiretapArmed: false,
  selectedEvidenceId: null,
  usedEvidences: [],
  evidenceStates: {}, // { id: "hit" | "backfired" }
  history: [],
  hitClues: [],
  ended: false,
  outcome: "ongoing", // ongoing | confessed | lawyer | escaped | manual
  confessed: false,
  lawyerCalled: false,
  loading: false,
  muted: false,
  bridgeStatus: null,
  lastReportText: "",
  records: {}, // { case_id: { grade: "S", turns: 3 } }
  stats: { evidenceAttempts: 0, evidenceHits: 0, backfires: 0, peakHr: 76 },
  apiConfig: {
    provider: "openai_compat",
    base_url: "https://api.deepseek.com/v1",
    model: "deepseek-chat",
    api_key: "",
  },
};

/* ---------------- Web Audio 合成音效 ---------------- */
const SoundEngine = {
  ctx: null,
  ensure() {
    if (state.muted) return null;
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      this.ctx = new AC();
    }
    if (this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
    return this.ctx;
  },
  tone(freq, duration, type = "sine", gainVal = 0.08, delay = 0) {
    const ctx = this.ensure();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(gainVal, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  },
  playSend() {
    this.tone(500, 0.06, "triangle", 0.05, 0);
    this.tone(660, 0.07, "triangle", 0.04, 0.05);
  },
  playCardSelect() {
    this.tone(760, 0.045, "triangle", 0.04, 0);
  },
  playHeartbeat(bpm) {
    const g = bpm >= 140 ? 0.12 : 0.06;
    this.tone(82, 0.1, "sine", g, 0);
    this.tone(62, 0.12, "sine", g * 0.8, 0.13);
  },
  playObjection() {
    this.tone(180, 0.12, "sawtooth", 0.12, 0);
    this.tone(520, 0.12, "sawtooth", 0.1, 0.06);
    this.tone(880, 0.24, "triangle", 0.11, 0.14);
  },
  playBackfire() {
    this.tone(240, 0.14, "sawtooth", 0.09, 0);
    this.tone(160, 0.24, "square", 0.07, 0.12);
  },
  playCoffee() {
    this.tone(523, 0.1, "sine", 0.07, 0);
    this.tone(659, 0.16, "sine", 0.07, 0.09);
  },
  playWiretap() {
    this.tone(1200, 0.05, "sine", 0.05, 0);
    this.tone(1500, 0.09, "sine", 0.05, 0.06);
  },
  playLawyerSiren() {
    this.tone(640, 0.18, "sawtooth", 0.08, 0);
    this.tone(440, 0.18, "sawtooth", 0.08, 0.18);
    this.tone(640, 0.18, "sawtooth", 0.08, 0.36);
    this.tone(440, 0.24, "sawtooth", 0.08, 0.54);
  },
  playWin() {
    this.tone(523, 0.11, "triangle", 0.09, 0);
    this.tone(659, 0.11, "triangle", 0.09, 0.1);
    this.tone(784, 0.14, "triangle", 0.1, 0.2);
    this.tone(1046, 0.3, "triangle", 0.11, 0.32);
  },
  playFail() {
    this.tone(320, 0.16, "sawtooth", 0.07, 0);
    this.tone(250, 0.2, "sawtooth", 0.07, 0.16);
    this.tone(180, 0.32, "sine", 0.08, 0.34);
  },
};

/* ---------------- Canvas 实时心电图 ---------------- */
const ecg = {
  canvas: null,
  ctx: null,
  points: [],
  phase: 0,
  lastTs: 0,
  init() {
    this.canvas = document.getElementById("ecgCanvas");
    this.ctx = this.canvas.getContext("2d");
    this.points = new Array(150).fill(0);
    requestAnimationFrame((ts) => this.loop(ts));
  },
  sampleWave(p) {
    if (p > 0.1 && p < 0.18) return Math.sin(((p - 0.1) / 0.08) * Math.PI) * 0.18;
    if (p >= 0.22 && p < 0.25) return -0.18;
    if (p >= 0.25 && p < 0.29) return 1.0;
    if (p >= 0.29 && p < 0.33) return -0.35;
    if (p >= 0.42 && p < 0.56) return Math.sin(((p - 0.42) / 0.14) * Math.PI) * 0.28;
    return (Math.random() - 0.5) * (state.heartRate > 130 ? 0.09 : 0.02);
  },
  loop(ts) {
    const dt = this.lastTs ? Math.min(0.05, (ts - this.lastTs) / 1000) : 0.016;
    this.lastTs = ts;
    this.phase = (this.phase + dt * (state.heartRate / 60)) % 1;
    const amp = state.heartRate >= 145 ? 1.15 : state.heartRate >= 115 ? 1.0 : 0.85;
    this.points.push(this.sampleWave(this.phase) * amp);
    if (this.points.length > 150) this.points.shift();
    this.draw();
    requestAnimationFrame((n) => this.loop(n));
  },
  draw() {
    const { ctx, canvas, points } = this;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(34, 211, 238, 0.08)";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 22) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 20) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }

    let color = "#10b981";
    if (state.heartRate >= 145) color = "#ef4444";
    else if (state.heartRate >= 115) color = "#f59e0b";

    ctx.strokeStyle = color;
    ctx.lineWidth = 2.1;
    ctx.shadowColor = color;
    ctx.shadowBlur = 7;
    ctx.beginPath();
    const mid = h * 0.58;
    const scaleY = h * 0.35;
    for (let i = 0; i < points.length; i++) {
      const x = (i / (points.length - 1)) * w;
      const y = mid - points[i] * scaleY;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.shadowBlur = 0;
  },
};

/* ---------------- 动态 SVG 神态立绘生成器 ---------------- */
function getMood() {
  if (state.lawyerCalled) return "smug_lawyer";
  if (state.confessed) return "broken";
  if (state.heartRate >= 145 || state.breakdown >= 70) return "panic";
  if (state.heartRate >= 115 || state.breakdown >= 35) return "nervous";
  return "calm";
}

function renderPortraitSVG() {
  const mood = getMood();
  const stage = document.getElementById("portraitStage");
  const chip = document.getElementById("emotionChip");
  stage.className = `portrait-stage ${mood}`;

  const moodMeta = {
    calm: ["神态：从容嘴硬", "calm"],
    nervous: ["神态：眼神乱飘", "nervous"],
    panic: ["神态：冷汗狂冒", "panic"],
    broken: ["神态：彻底崩溃", "broken"],
    smug_lawyer: ["神态：呼叫律师", "smug_lawyer"],
  };
  chip.textContent = moodMeta[mood][0];
  chip.className = `emotion-chip ${moodMeta[mood][1]}`;

  const cid = state.currentCaseId;
  const jacket = cid === "starship_android" ? "#1e3a5f"
    : cid === "manor_butler" ? "#1f2937"
    : cid === "studio_ai_render" ? "#3b2f4a"
    : cid === "livestream_anchor" ? "#3f1d2e"
    : cid === "manor_will" ? "#2e1a47"
    : "#1e293b";
  const skin = cid === "starship_android" ? "#dbe7f5" : cid === "manor_will" ? "#fbe5d6" : "#f1c7a6";
  const hair = cid === "manor_butler" ? "#cbd5e1" : cid === "studio_ai_render" ? "#27272a" : "#111827";

  const pupilCls = mood === "panic" || mood === "broken" ? 'class="svg-pupil-shake"' : 'class="svg-blink"';
  const headCls = mood === "panic" ? 'class="svg-head-shake"' : "";

  let browSvg = `<path d="M44 49 Q50 47 55 49" stroke="${hair}" stroke-width="2.4" fill="none"/><path d="M65 49 Q70 47 76 49" stroke="${hair}" stroke-width="2.4" fill="none"/>`;
  let mouthSvg = `<path d="M51 74 Q60 76 69 74" stroke="#7c2d12" stroke-width="2.4" fill="none" stroke-linecap="round"/>`;
  if (mood === "nervous") {
    browSvg = `<path d="M44 48 Q50 45 55 49" stroke="${hair}" stroke-width="2.4" fill="none"/><path d="M65 49 Q70 45 76 48" stroke="${hair}" stroke-width="2.4" fill="none"/>`;
    mouthSvg = `<path d="M52 75 Q56 72 60 75 T68 75" stroke="#7c2d12" stroke-width="2.4" fill="none" stroke-linecap="round"/>`;
  } else if (mood === "panic") {
    browSvg = `<path d="M43 45 L55 50" stroke="${hair}" stroke-width="2.8" fill="none"/><path d="M77 45 L65 50" stroke="${hair}" stroke-width="2.8" fill="none"/>`;
    mouthSvg = `<ellipse cx="60" cy="76" rx="7" ry="5" fill="#450a0a" stroke="#7c2d12" stroke-width="1.5"/>`;
  } else if (mood === "broken") {
    browSvg = `<path d="M43 46 L55 51" stroke="${hair}" stroke-width="2.5" fill="none"/><path d="M77 46 L65 51" stroke="${hair}" stroke-width="2.5" fill="none"/>`;
    mouthSvg = `<path d="M51 78 Q60 70 69 78" stroke="#7c2d12" stroke-width="2.6" fill="none"/>`;
  } else if (mood === "smug_lawyer") {
    mouthSvg = `<path d="M50 74 Q60 78 72 70" stroke="#4c1d95" stroke-width="2.6" fill="none" stroke-linecap="round"/>`;
  }

  let eyesSvg = `
    <g ${pupilCls}>
      <circle cx="50" cy="57" r="${mood === "panic" ? 3.5 : 2.8}" fill="#0f172a"/>
      <circle cx="70" cy="57" r="${mood === "panic" ? 3.5 : 2.8}" fill="#0f172a"/>
    </g>`;
  if (mood === "broken") {
    eyesSvg = `
      <path d="M46 56 L54 58 M54 56 L46 58" stroke="#0f172a" stroke-width="2.2"/>
      <path d="M66 56 L74 58 M74 56 L66 58" stroke="#0f172a" stroke-width="2.2"/>`;
  } else if (mood === "smug_lawyer") {
    eyesSvg = `
      <rect x="40" y="51" width="18" height="10" rx="3" fill="#090d16" stroke="#c084fc" stroke-width="1.5"/>
      <rect x="62" y="51" width="18" height="10" rx="3" fill="#090d16" stroke="#c084fc" stroke-width="1.5"/>
      <line x1="58" y1="55" x2="62" y2="55" stroke="#c084fc" stroke-width="1.5"/>`;
  }

  // Case accessories
  let accSvg = "";
  if (cid === "intern_db" && mood !== "smug_lawyer") {
    accSvg = `<rect x="41" y="51" width="17" height="11" rx="2" fill="none" stroke="#334155" stroke-width="1.8"/>
              <rect x="62" y="51" width="17" height="11" rx="2" fill="none" stroke="#334155" stroke-width="1.8"/>
              <line x1="58" y1="56" x2="62" y2="56" stroke="#334155" stroke-width="1.8"/>`;
  } else if (cid === "starship_android") {
    accSvg = `<line x1="36" y1="57" x2="84" y2="57" stroke="#22d3ee" stroke-width="1" stroke-dasharray="3 2" opacity="0.65"/>`;
  } else if (cid === "manor_butler") {
    accSvg = `<circle cx="70" cy="57" r="8.5" fill="none" stroke="#fbbf24" stroke-width="1.5"/>
              <polygon points="52,96 60,101 52,106" fill="#dc2626"/>
              <polygon points="68,96 60,101 68,106" fill="#dc2626"/>`;
  } else if (cid === "studio_ai_render") {
    accSvg = `<ellipse cx="60" cy="29" rx="27" ry="9" fill="#581c87" transform="rotate(-7 60 29)"/>`;
  } else if (cid === "livestream_anchor") {
    accSvg = `<circle cx="60" cy="56" r="34" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="2.5"/>
              <path d="M35 55 C35 30, 85 30, 85 55" fill="none" stroke="#94a3b8" stroke-width="2.6"/>
              <path d="M84 58 Q82 74 68 74" fill="none" stroke="#f43f5e" stroke-width="2.2"/>
              <circle cx="67" cy="74" r="3" fill="#0f172a"/>`;
  } else if (cid === "manor_will") {
    accSvg = `<circle cx="48" cy="91" r="2.2" fill="#f8fafc"/><circle cx="54" cy="94" r="2.2" fill="#f8fafc"/>
              <circle cx="60" cy="95" r="2.5" fill="#f8fafc"/><circle cx="66" cy="94" r="2.2" fill="#f8fafc"/>
              <circle cx="72" cy="91" r="2.2" fill="#f8fafc"/>
              <circle cx="37" cy="67" r="2.8" fill="#38bdf8"/><circle cx="83" cy="67" r="2.8" fill="#38bdf8"/>`;
  } else if (cid && cid.startsWith("bb_")) {
    accSvg = `<rect x="46" y="10" width="28" height="16" rx="4" fill="#7e22ce"/>
              <text x="60" y="22" font-size="11" fill="#fff" text-anchor="middle" font-weight="bold">盲盒</text>`;
  }

  const sweatSvg = mood === "nervous" || mood === "panic"
    ? `<path class="svg-sweat" d="M81 42 Q86 50 81 53 Q76 50 81 42 Z" fill="#38bdf8"/>`
    : "";
  const brokenHands = mood === "broken"
    ? `<path d="M30 112 Q32 76 42 74 M90 112 Q88 76 78 74" stroke="${skin}" stroke-width="7" stroke-linecap="round" fill="none"/>`
    : "";

  document.getElementById("portraitSvgBox").innerHTML = `
    <svg viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg">
      <!-- 聚光灯锥 -->
      <polygon points="36,0 84,0 115,120 5,120" fill="rgba(255,255,255,0.035)"/>
      <!-- 肩部衣服 -->
      <path d="M22 120 C24 94, 42 88, 60 88 C78 88, 96 94, 98 120 Z" fill="${jacket}" stroke="#334155" stroke-width="1.5"/>
      <rect x="52" y="80" width="16" height="14" rx="4" fill="${skin}"/>
      <g ${headCls}>
        <!-- 头发背底 -->
        <path d="M35 55 C34 26, 86 26, 85 55 C85 45, 76 34, 60 34 C44 34, 35 45, 35 55 Z" fill="${hair}"/>
        <!-- 脸部 -->
        <ellipse cx="60" cy="59" rx="23" ry="26" fill="${skin}"/>
        <!-- 头发刘海 -->
        <path d="M36 47 C42 29, 78 29, 84 47 C75 37, 50 37, 36 47 Z" fill="${hair}"/>
        ${browSvg}
        ${eyesSvg}
        ${accSvg}
        ${mouthSvg}
        ${sweatSvg}
      </g>
      ${brokenHands}
    </svg>`;
}

/* ---------------- 辅助与界面更新 ---------------- */
const $ = (id) => document.getElementById(id);

function loadSavedApiConfig() {
  try {
    const raw = localStorage.getItem(API_STORAGE_KEY);
    if (raw) state.apiConfig = { ...state.apiConfig, ...JSON.parse(raw) };
  } catch {}
}
function saveApiConfigToStorage() {
  try { localStorage.setItem(API_STORAGE_KEY, JSON.stringify(state.apiConfig)); } catch {}
}
function loadRecords() {
  try {
    const raw = localStorage.getItem(RECORDS_STORAGE_KEY) || localStorage.getItem(OLD_RECORDS_KEY);
    if (raw) state.records = JSON.parse(raw) || {};
  } catch { state.records = {}; }
}
function saveRecord(caseId, grade, turns) {
  if (!caseId || caseId === "custom" || caseId.startsWith("bb_")) return;
  const prev = state.records[caseId];
  const isHardcore = state.difficulty === "hardcore";
  const isBetter = !prev
    || (RANK_ORDER[grade] || 0) > (RANK_ORDER[prev.grade] || 0)
    || ((RANK_ORDER[grade] || 0) === (RANK_ORDER[prev.grade] || 0) && turns < prev.turns)
    || (isHardcore && !prev.hardcore && ["S", "A", "B"].includes(grade));
  if (isBetter) {
    state.records[caseId] = { grade, turns, hardcore: Boolean(isHardcore || prev?.hardcore) };
    try { localStorage.setItem(RECORDS_STORAGE_KEY, JSON.stringify(state.records)); } catch {}
  }
  updateProgressUI();
}
function spawnFloatFx(text, kind = "dmg", offsetTop = 0) {
  const layer = $("floatFxLayer");
  if (!layer) return;
  const el = document.createElement("div");
  el.className = `float-fx ${kind}`;
  el.style.top = `${50 + offsetTop}%`;
  el.textContent = text;
  layer.appendChild(el);
  setTimeout(() => el.remove(), 1300);
}
function updateProgressUI() {
  const badge = $("progressBadge");
  if (!badge) return;
  const cleared = state.cases.filter((c) => {
    const rec = state.records[c.id];
    return rec && ["S", "A", "B"].includes(rec.grade);
  }).length;
  badge.textContent = `🏆 ${cleared}/${state.cases.length || 6}`;
  const select = $("caseSelect");
  if (select && state.cases.length > 0) {
    Array.from(select.options).forEach((opt) => {
      const c = state.cases.find((x) => x.id === opt.value);
      if (c) {
        const rec = state.records[c.id];
        const hc = rec?.hardcore ? "🔥" : "";
        opt.textContent = rec ? `[${rec.grade}${hc}] ${c.title}` : c.title;
      }
    });
  }
}

function getCurrentCase() {
  if (state.currentCaseId === "custom" && state.customCase) return state.customCase;
  if (state.blindboxCase && state.currentCaseId === state.blindboxCase.id) return state.blindboxCase;
  return state.cases.find((c) => c.id === state.currentCaseId) || state.cases[0];
}

function showError(msg) {
  const banner = $("errorBanner");
  if (!msg) { banner.classList.add("hidden"); banner.textContent = ""; return; }
  banner.textContent = `⚠️ ${msg}`;
  banner.classList.remove("hidden");
}

let flashTimer = null;
function showFlashBanner(text, type = "hit") {
  if (!text) return;
  const el = $("flashBanner");
  el.textContent = text;
  const cls = type === "objection_hit" || type === "slam_hit" || type === "confessed" ? "hit"
    : type === "bluff_hit" ? "bluff"
    : type === "coffee_tip" ? "coffee"
    : type === "lawyer_called" ? "lawyer"
    : "fail";
  el.className = `flash-banner ${cls}`;
  if (flashTimer) clearTimeout(flashTimer);
  flashTimer = setTimeout(() => el.classList.add("hidden"), 1850);
}

function updateModeUI() {
  document.querySelectorAll(".mode-pill").forEach((b) => b.classList.toggle("active", b.dataset.mode === state.mode));
  const badge = $("modeBadge");
  const notice = $("bridgeNotice");
  if (state.mode === "demo") {
    badge.className = "mode-badge demo";
    badge.textContent = "演示剧本（非真 AI）";
    notice.classList.add("hidden");
  } else if (state.mode === "bridge") {
    badge.className = "mode-badge real";
    badge.textContent = "Edge 免 Key 真 AI";
    if (state.bridgeStatus) {
      notice.textContent = `📡 ${state.bridgeStatus.message}`;
      notice.classList.remove("hidden");
    }
  } else {
    badge.className = "mode-badge real";
    badge.textContent = "API 极速真 AI";
    notice.textContent = state.apiConfig.api_key
      ? `⚡ 已配置模型：${state.apiConfig.model || "默认模型"}（密钥仅存本机浏览器）`
      : "⚠️ 尚未填写 API Key，请点右上角「API」填写。";
    notice.classList.remove("hidden");
  }
}

function updateTacticsUI() {
  $("useSlam").textContent = String(state.tacticUses.slam_table);
  $("useCoffee").textContent = String(state.tacticUses.offer_coffee);
  $("useBluff").textContent = String(state.tacticUses.fake_confession);
  $("useWiretap").textContent = String(state.tacticUses.wiretap);

  document.querySelectorAll(".tactic-btn").forEach((btn) => {
    const t = btn.dataset.tactic;
    btn.classList.toggle("active", state.tactic === t);
    btn.disabled = state.ended || (t !== "normal" && state.tacticUses[t] <= 0);
  });

  const wt = $("btnWiretap");
  wt.classList.toggle("armed", state.wiretapArmed);
  wt.disabled = state.ended || (state.tacticUses.wiretap <= 0 && !state.wiretapArmed);

  // Live tactical timing indicator tags
  const hs = $("hintSlam");
  if (hs) {
    const ready = state.heartRate >= 115 || Boolean(state.selectedEvidenceId);
    hs.textContent = ready ? "有利" : "谨慎";
    hs.className = `tactic-hint ${ready ? "ready" : "risky"}`;
  }
  const hb = $("hintBluff");
  if (hb) {
    const ready = state.heartRate >= 132 || state.breakdown >= 50 || Boolean(state.selectedEvidenceId);
    hb.textContent = ready ? "可斩杀" : "高危";
    hb.className = `tactic-hint ${ready ? "ready" : "risky"}`;
  }

  // Attachment strip
  const bar = $("attachBar");
  const parts = [];
  if (state.tactic !== "normal") parts.push(`战术：${TACTIC_LABELS[state.tactic]}`);
  if (state.wiretapArmed) parts.push("🎧 本轮窃听截获内心 OS");
  if (state.selectedEvidenceId) {
    const c = getCurrentCase();
    const ev = (c?.evidences || []).find((x) => x.id === state.selectedEvidenceId);
    if (ev) parts.push(`待拍证物：${ev.icon} ${ev.title}`);
  }
  if (parts.length === 0) {
    bar.classList.add("hidden");
    bar.innerHTML = "";
  } else {
    bar.classList.remove("hidden");
    bar.innerHTML = `<span>已挂载 → ${parts.join(" ｜ ")}</span><button type="button" class="attach-clear" id="btnClearAttach">✕ 清空挂载</button>`;
    $("btnClearAttach").addEventListener("click", () => {
      state.tactic = "normal";
      state.wiretapArmed = false;
      state.selectedEvidenceId = null;
      updateTacticsUI();
      renderEvidenceList();
    });
  }
}

function renderEvidenceList() {
  const c = getCurrentCase();
  const list = $("evidenceList");
  list.innerHTML = "";
  const evs = c?.evidences || [];
  const totalKey = c?.key_evidence_count || evs.filter((e) => e.is_key).length || 3;
  const hitKeyCount = Object.values(state.evidenceStates).filter((s) => s === "hit").length;
  $("evidenceCounter").textContent = `${hitKeyCount} / ${totalKey} 真证`;

  evs.forEach((ev) => {
    const status = state.evidenceStates[ev.id];
    const armed = state.selectedEvidenceId === ev.id;
    const card = document.createElement("button");
    card.type = "button";
    card.className = "ev-card";
    if (armed) card.classList.add("armed");
    if (status === "hit") card.classList.add("hit");
    if (status === "backfired") card.classList.add("backfired");

    let stampHtml = "";
    if (armed) stampHtml = `<span class="ev-stamp armed">待拍出</span>`;
    else if (status === "hit") stampHtml = `<span class="ev-stamp hit">✓ 真证已破</span>`;
    else if (status === "backfired") stampHtml = `<span class="ev-stamp fail">✗ 伪证反噬</span>`;

    card.innerHTML = `
      <div class="ev-top">
        <span class="ev-icon">${ev.icon}</span>
        <span class="ev-title"></span>
        ${stampHtml}
      </div>
      <div class="ev-desc"></div>
    `;
    card.querySelector(".ev-title").textContent = ev.title;
    card.querySelector(".ev-desc").textContent = ev.desc;
    card.addEventListener("click", () => {
      if (state.loading || state.ended) return;
      SoundEngine.playCardSelect();
      state.selectedEvidenceId = armed ? null : ev.id;
      updateTacticsUI();
      renderEvidenceList();
    });
    list.appendChild(card);
  });
}

function updateMonitorUI() {
  const remaining = Math.max(0, state.maxTurns - state.turn);
  $("turnCounter").textContent = `${remaining}/${state.maxTurns}`;

  const bpmEl = $("bpmValue");
  bpmEl.textContent = String(state.heartRate);
  const stressTag = $("stressTag");
  const ecgCard = $("ecgCard");
  if (state.heartRate >= 145) {
    bpmEl.style.color = "#ef4444";
    stressTag.className = "stress-tag panic";
    stressTag.textContent = state.confessed ? "防线崩溃" : "极度慌乱";
    ecgCard.classList.add("alert-pulse");
  } else if (state.heartRate >= 115) {
    bpmEl.style.color = "#f59e0b";
    stressTag.className = "stress-tag nervous";
    stressTag.textContent = "心跳加快";
    ecgCard.classList.remove("alert-pulse");
  } else {
    bpmEl.style.color = "#10b981";
    stressTag.className = "stress-tag calm";
    stressTag.textContent = "相对镇定";
    ecgCard.classList.remove("alert-pulse");
  }

  $("breakdownPercent").textContent = `${state.breakdown}%`;
  $("breakdownFill").style.width = `${state.breakdown}%`;
  $("pressurePercent").textContent = `${state.pressure}%`;
  $("pressureFill").style.width = `${state.pressure}%`;

  const cluesList = $("cluesList");
  cluesList.innerHTML = "";
  if (state.hitClues.length === 0) {
    cluesList.innerHTML = '<span class="clue-empty">暂未戳中核心漏洞</span>';
  } else {
    state.hitClues.forEach((clue) => {
      const span = document.createElement("span");
      span.className = "clue-tag";
      span.textContent = `🎯 ${clue}`;
      cluesList.appendChild(span);
    });
  }
  renderPortraitSVG();
}

function renderCaseHeader() {
  const c = getCurrentCase();
  if (!c) return;
  $("suspectName").textContent = c.suspect_name;
  $("suspectRole").textContent = c.suspect_role;
  $("suspectDifficulty").textContent = c.difficulty || "自定义";
  $("caseBrief").textContent = c.brief;

  const chips = $("quickChips");
  chips.innerHTML = "";
  const prompts = c.quick_prompts || [
    "你的时间线前后矛盾，老实交代！",
    "我们已经拿到了关键物证，还要嘴硬吗？",
  ];
  prompts.forEach((text) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip-btn";
    btn.textContent = text;
    btn.addEventListener("click", () => {
      if (state.loading || state.ended) return;
      $("questionInput").value = text;
      $("questionInput").focus();
    });
    chips.appendChild(btn);
  });
}

function appendInterrogatorMessage(text, turnNum, tactic, evTitle, wiretap) {
  const feed = $("transcriptFeed");
  const row = document.createElement("div");
  row.className = "msg-row interrogator";
  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.innerHTML = `<span>第 ${turnNum} 轮 · 审讯官</span>`;
  if (tactic && tactic !== "normal") {
    const tc = document.createElement("span");
    tc.className = "tag-chip tactic";
    tc.textContent = TACTIC_LABELS[tactic];
    meta.appendChild(tc);
  }
  if (evTitle) {
    const ec = document.createElement("span");
    ec.className = "tag-chip ev";
    ec.textContent = `拍出：${evTitle}`;
    meta.appendChild(ec);
  }
  if (wiretap) {
    const wc = document.createElement("span");
    wc.className = "tag-chip ev";
    wc.textContent = "🎧 窃听中";
    meta.appendChild(wc);
  }
  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.textContent = text;
  row.appendChild(meta);
  row.appendChild(bubble);
  feed.appendChild(row);
  feed.scrollTop = feed.scrollHeight;
}

function appendSuspectMessage(data, isOpening = false) {
  const c = getCurrentCase();
  const feed = $("transcriptFeed");
  const row = document.createElement("div");
  row.className = "msg-row suspect";
  if (data.counter_attack) row.classList.add("counter");

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  const label = document.createElement("span");
  label.textContent = isOpening
    ? `开场陈述 · ${c.suspect_name}`
    : `第 ${data.turn} 轮 · ${c.suspect_name}（❤️ ${data.heart_rate} BPM）`;
  meta.appendChild(label);

  if (!isOpening) {
    const bd = data.breakdown_delta;
    const dPill = document.createElement("span");
    dPill.className = `tag-chip ${bd >= 0 ? "delta-pos" : "delta-neg"}`;
    dPill.textContent = bd >= 0 ? `破防 +${bd}%` : `反击回血 ${bd}%`;
    meta.appendChild(dPill);

    if (data.pressure_delta) {
      const pPill = document.createElement("span");
      pPill.className = "tag-chip press";
      pPill.textContent = `压力 ${data.pressure_delta > 0 ? "+" : ""}${data.pressure_delta}%`;
      meta.appendChild(pPill);
    }
  }

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";

  if (!isOpening && data.micro_expression) {
    const exp = document.createElement("div");
    exp.className = "micro-exp";
    exp.textContent = `（${data.micro_expression}）`;
    bubble.appendChild(exp);
  }
  const replyEl = document.createElement("div");
  replyEl.textContent = data.reply;
  bubble.appendChild(replyEl);

  if (!isOpening) {
    const osBar = document.createElement("div");
    osBar.dataset.innerOs = data.inner_os || "";
    if (data.wiretap) {
      osBar.className = "inner-os-bar unlocked";
      osBar.textContent = `🎧 窃听截获真实内心 OS：${data.inner_os}`;
    } else {
      osBar.className = "inner-os-bar";
      osBar.textContent = "🔒 真实内心 OS：已加密（使用窃听耳机或结案后解锁）";
    }
    bubble.appendChild(osBar);
  }

  row.appendChild(meta);
  row.appendChild(bubble);
  feed.appendChild(row);
  feed.scrollTop = feed.scrollHeight;
}

function unlockAllInnerOS() {
  document.querySelectorAll(".inner-os-bar").forEach((bar) => {
    bar.classList.add("unlocked");
    if (!bar.textContent.startsWith("🎧")) {
      bar.textContent = `🔓 真实内心 OS：${bar.dataset.innerOs || ""}`;
    }
  });
}

function computeRank() {
  if (state.outcome === "lawyer") return ["F", "rank-f", "翻车被请律师", "高压莽撞操作顶爆警戒槽，嫌犯把你晾在了审讯室。"];
  if (state.outcome === "manual") return ["C", "rank-c", "档案研究员", "提前揭秘了真相，下次亲自攻破他的防线吧！"];
  if (state.outcome === "escaped") return ["C", "rank-c", "险象环生", "6 轮问完仍未击穿防线，嫌疑人扬长而去。"];

  const { backfires, evidenceHits, evidenceAttempts } = state.stats;
  if (state.turn <= 3 && backfires === 0 && evidenceHits >= 2) {
    return ["S", "rank-s", "王牌心理神探", "闪电破案、零失误拍证，嫌疑人心理防线当场粉碎！"];
  }
  if (state.turn <= 4 && backfires === 0) {
    return ["S", "rank-s", "首席测谎专家", "精准控温节奏如手术刀，完美拿下口供！"];
  }
  if (state.turn <= 5 && backfires <= 1 && (evidenceAttempts === 0 || evidenceHits >= 1)) {
    return ["A", "rank-a", "资深刑侦精英", "逻辑严密，红白脸切换流畅，稳稳破案！"];
  }
  return ["B", "rank-b", "见习王牌审讯官", "虽然过程有点惊险，但终究把真话撬了出来！"];
}

function openRevealModal(truthText, keyEvIds = []) {
  unlockAllInnerOS();
  const c = getCurrentCase();
  const titleMap = {
    confessed: "🎯 心理防线彻底崩溃 · 审讯成功！",
    lawyer: "⚖️ 压力爆表呼叫律师 · 审讯终止！",
    escaped: "💨 轮次耗尽 · 嫌疑人逃脱",
    manual: "📂 提前揭秘 · 完整案情复盘",
  };
  $("revealTitle").textContent = titleMap[state.outcome] || "结案复盘";

  const [grade, cls, rTitle, rDesc] = computeRank();
  if (state.outcome !== "manual") {
    saveRecord(state.currentCaseId, grade, state.turn);
  }
  const gEl = $("rankGrade");
  gEl.textContent = grade;
  gEl.className = `rank-grade ${cls}`;
  $("rankTitle").textContent = rTitle;
  $("rankDesc").textContent = rDesc;
  $("statTurns").textContent = `${state.turn}/${state.maxTurns}`;
  $("statEv").textContent = `${state.stats.evidenceHits}/${state.stats.evidenceAttempts}`;
  $("statBackfire").textContent = String(state.stats.backfires);
  $("statPeakHr").textContent = `${state.stats.peakHr}`;

  $("revealTruth").textContent = truthText || "（暂无补充真相）";

  const keyWrap = $("revealKeyEvs");
  keyWrap.innerHTML = "";
  (c?.evidences || []).forEach((ev) => {
    if (keyEvIds.includes(ev.id)) {
      const p = document.createElement("span");
      p.className = "key-ev-pill";
      p.textContent = `✓ 真证：${ev.icon} ${ev.title}`;
      keyWrap.appendChild(p);
    }
  });

  const timeline = $("revealTimeline");
  timeline.innerHTML = "";
  if (state.history.length === 0) {
    timeline.innerHTML = '<div class="timeline-item">尚未提问即已提前揭秘。</div>';
  } else {
    state.history.forEach((h, i) => {
      const item = document.createElement("div");
      item.className = "timeline-item";
      const tacticInfo = h.tactic && h.tactic !== "normal" ? ` ｜ ${TACTIC_LABELS[h.tactic]}` : "";
      const evInfo = h.evTitle ? ` ｜ 拍证：${h.evTitle}` : "";
      item.innerHTML = `<div class="timeline-q"></div><div class="timeline-reply"></div><div class="timeline-os"></div>`;
      item.querySelector(".timeline-q").textContent = `第 ${i + 1} 轮${tacticInfo}${evInfo}：${h.question}`;
      item.querySelector(".timeline-reply").textContent = `表面台词（❤️ ${h.heart_rate} BPM）：${h.reply}`;
      item.querySelector(".timeline-os").textContent = `真实内心 OS：${h.inner_os}`;
      timeline.appendChild(item);
    });
  }

  const peakEntry = state.history.reduce((best, h) => (!best || h.heart_rate > best.heart_rate ? h : best), null);
  const hcTag = state.difficulty === "hardcore" ? " 🔥硬核模式" : "";
  const reportLines = [
    `🕵️《AI 审讯室 v4.0》结案战报${hcTag}`,
    `案件：${c?.title || "自定义"}（${c?.suspect_name}）`,
    `结果：${$("revealTitle").textContent}`,
    `评级：${grade} 级 · ${rTitle}`,
    `数据：${state.turn}/${state.maxTurns} 轮 ｜ 真证命中 ${state.stats.evidenceHits}/${state.stats.evidenceAttempts} ｜ 遭反击 ${state.stats.backfires} 次 ｜ 峰值心率 ${state.stats.peakHr} BPM`,
  ];
  if (peakEntry && peakEntry.inner_os) {
    reportLines.push(`最扎心内心 OS：「${peakEntry.inner_os}」`);
  }
  state.lastReportText = reportLines.join("\n");

  $("revealModal").classList.remove("hidden");
  drawHrChart();
}

function drawHrChart() {
  const canvas = $("hrChartCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const pts = [76, ...state.history.map((x) => x.heart_rate)];
  const padL = 36, padR = 18, padT = 14, padB = 22;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const minHr = 60, maxHr = 190;
  const yOf = (v) => padT + (1 - (Math.max(minHr, Math.min(maxHr, v)) - minHr) / (maxHr - minHr)) * plotH;
  const xOf = (i) => pts.length === 1 ? padL + plotW / 2 : padL + (i / (pts.length - 1)) * plotW;

  // Grid & 145 BPM danger line
  ctx.strokeStyle = "rgba(148,163,184,0.16)";
  ctx.lineWidth = 1;
  [80, 120, 160].forEach((v) => {
    const y = yOf(v);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    ctx.fillStyle = "#64748b"; ctx.font = "10px monospace";
    ctx.fillText(String(v), 6, y + 3);
  });
  const dangerY = yOf(145);
  ctx.save();
  ctx.setLineDash([5, 4]);
  ctx.strokeStyle = "rgba(239,68,68,0.65)";
  ctx.beginPath(); ctx.moveTo(padL, dangerY); ctx.lineTo(w - padR, dangerY); ctx.stroke();
  ctx.restore();

  // Area & line
  const grad = ctx.createLinearGradient(0, padT, 0, h - padB);
  grad.addColorStop(0, "rgba(34,211,238,0.32)");
  grad.addColorStop(1, "rgba(34,211,238,0.0)");
  ctx.beginPath();
  pts.forEach((v, i) => (i === 0 ? ctx.moveTo(xOf(i), yOf(v)) : ctx.lineTo(xOf(i), yOf(v))));
  ctx.lineTo(xOf(pts.length - 1), h - padB);
  ctx.lineTo(xOf(0), h - padB);
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  ctx.strokeStyle = "#22d3ee";
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  pts.forEach((v, i) => (i === 0 ? ctx.moveTo(xOf(i), yOf(v)) : ctx.lineTo(xOf(i), yOf(v))));
  ctx.stroke();

  // Points & labels
  pts.forEach((v, i) => {
    const x = xOf(i), y = yOf(v);
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fillStyle = v >= 145 ? "#ef4444" : v >= 115 ? "#f59e0b" : "#10b981";
    ctx.fill();
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "10px monospace";
    ctx.textAlign = "center";
    ctx.fillText(i === 0 ? "开局" : `R${i}`, x, h - 6);
    if (i > 0) ctx.fillText(String(v), x, y - 8);
  });
  ctx.textAlign = "left";
}

function wrapCanvasText(ctx, text, x, y, maxW, lineH, maxLines = 3) {
  const chars = Array.from(text || "");
  let line = "";
  let lines = 0;
  for (let i = 0; i < chars.length; i++) {
    const test = line + chars[i];
    if (ctx.measureText(test).width > maxW && line) {
      ctx.fillText(line, x, y + lines * lineH);
      line = chars[i];
      lines += 1;
      if (lines >= maxLines - 1) {
        const rest = chars.slice(i).join("");
        ctx.fillText(rest.length > 36 ? rest.slice(0, 35) + "…" : rest, x, y + lines * lineH);
        return;
      }
    } else {
      line = test;
    }
  }
  if (line) ctx.fillText(line, x, y + lines * lineH);
}

function exportReportPng() {
  const c = getCurrentCase();
  const [grade, , rTitle, rDesc] = computeRank();
  const canvas = document.createElement("canvas");
  canvas.width = 820;
  canvas.height = 510;
  const ctx = canvas.getContext("2d");

  const bg = ctx.createLinearGradient(0, 0, 820, 510);
  bg.addColorStop(0, "#0b1220");
  bg.addColorStop(1, "#111827");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 820, 510);

  ctx.strokeStyle = "#22d3ee";
  ctx.lineWidth = 2;
  ctx.strokeRect(14, 14, 792, 482);

  // Header
  ctx.fillStyle = "#22d3ee";
  ctx.font = "bold 20px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText("🕵️ AI 审讯室 v4.0 · 结案归档战报", 36, 54);
  if (state.difficulty === "hardcore") {
    ctx.fillStyle = "#ef4444";
    ctx.font = "bold 14px 'Microsoft YaHei UI', sans-serif";
    ctx.fillText("🔥 硬核 4 轮模式", 670, 52);
  }

  // Rank stamp box
  const stampColor = grade === "S" ? "#f59e0b" : grade === "A" ? "#06b6d4" : grade === "B" ? "#10b981" : grade === "F" ? "#ef4444" : "#64748b";
  ctx.fillStyle = stampColor;
  ctx.beginPath();
  ctx.roundRect(36, 78, 92, 92, 16);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.font = "bold 56px monospace";
  ctx.textAlign = "center";
  ctx.fillText(grade, 82, 144);
  ctx.textAlign = "left";

  ctx.fillStyle = "#f8fafc";
  ctx.font = "bold 26px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText(rTitle, 150, 114);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "15px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText(`案件：${c?.title || "自定义"} · 嫌疑人：${c?.suspect_name || ""}`, 150, 142);
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "14px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText(rDesc, 150, 168);

  // 4 stat boxes
  const stats = [
    ["审讯轮次", `${state.turn}/${state.maxTurns}`],
    ["真证命中", `${state.stats.evidenceHits}/${state.stats.evidenceAttempts}`],
    ["遭反击", `${state.stats.backfires} 次`],
    ["峰值心率", `${state.stats.peakHr} BPM`],
  ];
  stats.forEach(([label, val], idx) => {
    const x = 36 + idx * 190;
    ctx.fillStyle = "#0f172a";
    ctx.strokeStyle = "#334155";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(x, 194, 174, 72, 10);
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#64748b";
    ctx.font = "13px 'Microsoft YaHei UI', sans-serif";
    ctx.fillText(label, x + 16, 222);
    ctx.fillStyle = "#22d3ee";
    ctx.font = "bold 22px monospace";
    ctx.fillText(val, x + 16, 252);
  });

  // Mini HR sparkline
  ctx.fillStyle = "#070c16";
  ctx.strokeStyle = "#243552";
  ctx.beginPath();
  ctx.roundRect(36, 286, 748, 82, 10);
  ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#94a3b8";
  ctx.font = "12px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText("测谎心率走势", 52, 306);
  const pts = [76, ...state.history.map((h) => h.heart_rate)];
  ctx.strokeStyle = "#22d3ee";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  pts.forEach((v, i) => {
    const px = 60 + (pts.length === 1 ? 350 : (i / (pts.length - 1)) * 700);
    const py = 356 - ((Math.max(60, Math.min(190, v)) - 60) / 130) * 44;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.stroke();

  // Inner OS quote box
  const peakEntry = state.history.reduce((best, h) => (!best || h.heart_rate > best.heart_rate ? h : best), null);
  const quote = peakEntry?.inner_os ? `“${peakEntry.inner_os}”` : "（本局未触发高心率内心 OS）";
  ctx.fillStyle = "rgba(245,158,11,0.12)";
  ctx.strokeStyle = "rgba(245,158,11,0.45)";
  ctx.beginPath();
  ctx.roundRect(36, 386, 748, 92, 10);
  ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#fbbf24";
  ctx.font = "bold 13px 'Microsoft YaHei UI', sans-serif";
  ctx.fillText("🔓 最扎心真实内心 OS", 52, 412);
  ctx.fillStyle = "#fde68a";
  ctx.font = "15px 'Microsoft YaHei UI', sans-serif";
  wrapCanvasText(ctx, quote, 52, 438, 712, 22, 2);

  const link = document.createElement("a");
  link.download = `AI审讯室_战报_${grade}级.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

function resetGame() {
  state.maxTurns = state.difficulty === "hardcore" ? 4 : 6;
  state.turn = 0;
  state.breakdown = 0;
  state.pressure = 0;
  state.heartRate = 76;
  state.tactic = "normal";
  state.tacticUses = { slam_table: 2, offer_coffee: 2, fake_confession: 1, wiretap: 1 };
  state.wiretapArmed = false;
  state.selectedEvidenceId = null;
  state.usedEvidences = [];
  state.evidenceStates = {};
  state.history = [];
  state.hitClues = [];
  state.ended = false;
  state.outcome = "ongoing";
  state.confessed = false;
  state.lawyerCalled = false;
  state.loading = false;
  state.stats = { evidenceAttempts: 0, evidenceHits: 0, backfires: 0, peakHr: 76 };

  showError("");
  renderCaseHeader();
  renderEvidenceList();
  updateTacticsUI();
  updateMonitorUI();
  $("observerTip").textContent = "先听清开场白！从右侧选一件真证物拍脸，或先递咖啡套出破绽。";
  $("btnSend").disabled = false;
  $("btnSend").textContent = "审讯发问";
  $("questionInput").disabled = false;
  $("questionInput").value = "";

  const feed = $("transcriptFeed");
  feed.innerHTML = "";
  const c = getCurrentCase();
  if (c) appendSuspectMessage({ reply: c.opening_line }, true);
}

async function refreshStatus() {
  try {
    const resp = await fetch("/api/status");
    const data = await resp.json();
    if (!data.ok) throw new Error(data.error || "状态查询失败");
    state.bridgeStatus = data.bridge;
    if (data.default_max_turns) state.maxTurns = data.default_max_turns;
    if (state.cases.length === 0 && Array.isArray(data.cases)) {
      state.cases = data.cases;
      populateCaseSelect();
      resetGame();
    }
    updateModeUI();
  } catch {
    showError("无法连接到本地后端服务，请确认 server.py 正在运行。");
  }
}

function populateCaseSelect() {
  const select = $("caseSelect");
  select.innerHTML = "";
  state.cases.forEach((c) => {
    const opt = document.createElement("option");
    opt.value = c.id;
    const rec = state.records[c.id];
    opt.textContent = rec ? `[${rec.grade}] ${c.title}` : c.title;
    select.appendChild(opt);
  });
  const customOpt = document.createElement("option");
  customOpt.value = "__create_custom__";
  customOpt.textContent = "✨ 自定义嫌疑人...";
  select.appendChild(customOpt);
  select.value = state.currentCaseId;
  updateProgressUI();
}

async function handleAsk(evt) {
  evt.preventDefault();
  if (state.loading || state.ended) return;

  const input = $("questionInput");
  const rawQuestion = input.value.trim();
  const tactic = state.tactic;
  const evId = state.selectedEvidenceId;
  const wiretap = state.wiretapArmed;

  if (!rawQuestion && !evId && tactic === "normal") {
    showError("请输入提问，或先选中右侧证物 / 下方战术动作！");
    return;
  }

  const c = getCurrentCase();
  const evObj = (c?.evidences || []).find((x) => x.id === evId);
  const displayQ = rawQuestion || (evObj ? `（啪地将「${evObj.title}」拍在桌上）怎么解释这个？` : `（执行${TACTIC_LABELS[tactic]}）`);

  showError("");
  state.loading = true;
  $("btnSend").disabled = true;
  $("btnSend").textContent = "交锋中...";
  input.disabled = true;

  const nextTurn = state.turn + 1;
  appendInterrogatorMessage(displayQ, nextTurn, tactic, evObj?.title || "", wiretap);
  if (wiretap) SoundEngine.playWiretap();
  else SoundEngine.playSend();
  input.value = "";

  // Show animated thinking indicator
  const feedEl = $("transcriptFeed");
  const typingRow = document.createElement("div");
  typingRow.className = "msg-row suspect";
  typingRow.id = "typingIndicator";
  typingRow.innerHTML = `<div class="typing-bubble"><span>${c?.suspect_name || "嫌疑人"}正在斟酌措辞</span><span class="typing-dots"><span></span><span></span><span></span></span></div>`;
  feedEl.appendChild(typingRow);
  feedEl.scrollTop = feedEl.scrollHeight;

  const payload = {
    mode: state.mode,
    difficulty: state.difficulty,
    case_id: state.currentCaseId,
    question: displayQ,
    turn: nextTurn,
    max_turns: state.maxTurns,
    current_breakdown: state.breakdown,
    current_pressure: state.pressure,
    current_heart_rate: state.heartRate,
    tactic,
    wiretap,
    evidence_id: evId,
    used_evidences: state.usedEvidences,
    history: state.history,
  };
  if (state.currentCaseId === "custom" && state.customCase) payload.custom_case = state.customCase;
  if (state.mode === "api") payload.api_config = state.apiConfig;

  try {
    const resp = await fetch("/api/interrogate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!data.ok) {
      const typingEl = $("typingIndicator");
      if (typingEl) typingEl.remove();
      const feed = $("transcriptFeed");
      if (feed.lastElementChild) feed.removeChild(feed.lastElementChild);
      input.value = rawQuestion;
      showError(data.error || "审讯请求失败，请稍后重试。");
      return;
    }

    // Consume limited uses on success only
    if (tactic !== "normal") state.tacticUses[tactic] = Math.max(0, state.tacticUses[tactic] - 1);
    if (wiretap) state.tacticUses.wiretap = Math.max(0, state.tacticUses.wiretap - 1);

    // Track evidence state & stats
    if (evId) {
      if (data.evidence_outcome === "key_new") {
        state.stats.evidenceAttempts += 1;
        state.stats.evidenceHits += 1;
        state.evidenceStates[evId] = "hit";
        if (!state.usedEvidences.includes(evId)) state.usedEvidences.push(evId);
      } else if (data.evidence_outcome === "trap") {
        state.stats.evidenceAttempts += 1;
        state.evidenceStates[evId] = "backfired";
      }
    }
    if (data.counter_attack) state.stats.backfires += 1;

    state.turn = nextTurn;
    state.breakdown = data.breakdown;
    state.pressure = data.pressure;
    state.heartRate = data.heart_rate;
    state.stats.peakHr = Math.max(state.stats.peakHr, data.heart_rate);
    state.confessed = Boolean(data.confessed);
    state.lawyerCalled = Boolean(data.lawyer_called);
    state.outcome = data.outcome || "ongoing";
    if (data.clue_hit && !state.hitClues.includes(data.clue_hit)) state.hitClues.push(data.clue_hit);

    // Reset per-turn selections
    state.tactic = "normal";
    state.wiretapArmed = false;
    state.selectedEvidenceId = null;

    state.history.push({
      question: displayQ,
      reply: data.reply,
      inner_os: data.inner_os,
      heart_rate: data.heart_rate,
      clue_hit: data.clue_hit,
      tactic,
      evTitle: evObj?.title || "",
    });

    appendSuspectMessage(data, false);
    renderEvidenceList();
    updateTacticsUI();
    updateMonitorUI();
    $("observerTip").textContent = data.interrogator_tip;

    // Dramatic FX, Floating Numbers & SFX
    if (data.breakdown_delta > 0) spawnFloatFx(`+${data.breakdown_delta}% 破防`, "dmg", -6);
    else if (data.breakdown_delta < 0) spawnFloatFx(`${data.breakdown_delta}% 反噬`, "heal", -6);
    if (data.pressure_delta > 0) spawnFloatFx(`⚖️ +${data.pressure_delta}%`, "press", 14);
    else if (data.pressure_delta < 0) spawnFloatFx(`⚖️ ${data.pressure_delta}%`, "heal", 14);

    const shell = $("appShell");
    if (data.event_banner) showFlashBanner(data.event_banner, data.event_type);

    if (data.outcome === "lawyer") {
      SoundEngine.playLawyerSiren();
      shell.classList.remove("shake-heavy");
      void shell.offsetWidth;
      shell.classList.add("shake-heavy");
    } else if (data.event_type === "objection_hit" || data.event_type === "bluff_hit" || data.event_type === "slam_hit") {
      SoundEngine.playObjection();
      shell.classList.remove("shake-heavy");
      void shell.offsetWidth;
      shell.classList.add("shake-heavy");
    } else if (data.counter_attack) {
      SoundEngine.playBackfire();
      shell.classList.remove("shake");
      void shell.offsetWidth;
      shell.classList.add("shake");
    } else if (data.event_type === "coffee_tip") {
      SoundEngine.playCoffee();
    } else {
      SoundEngine.playHeartbeat(data.heart_rate);
    }

    if (state.outcome !== "ongoing") {
      state.ended = true;
      if (state.outcome === "confessed") SoundEngine.playWin();
      else if (state.outcome === "escaped") SoundEngine.playFail();
      setTimeout(() => openRevealModal(data.case_truth, data.key_evidence_ids || []), 780);
    }
  } catch {
    const typingEl = $("typingIndicator");
    if (typingEl) typingEl.remove();
    const feed = $("transcriptFeed");
    if (feed.lastElementChild) feed.removeChild(feed.lastElementChild);
    input.value = rawQuestion;
    showError("网络请求异常，请确认本地 server.py 服务仍在运行。");
  } finally {
    const typingEl = $("typingIndicator");
    if (typingEl) typingEl.remove();
    state.loading = false;
    $("btnSend").disabled = state.ended;
    $("btnSend").textContent = state.ended ? "本局已结案" : "审讯发问";
    input.disabled = state.ended;
    updateTacticsUI();
    if (!state.ended) input.focus();
  }
}

async function handleManualReveal() {
  if (state.loading) return;
  try {
    const payload = { case_id: state.currentCaseId };
    if (state.currentCaseId === "custom" && state.customCase) payload.custom_case = state.customCase;
    const resp = await fetch("/api/reveal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    state.ended = true;
    state.outcome = "manual";
    $("btnSend").disabled = true;
    $("btnSend").textContent = "本局已结案";
    $("questionInput").disabled = true;
    updateTacticsUI();
    openRevealModal(data.truth || "已提前揭秘本案。", data.key_evidence_ids || []);
  } catch {
    showError("获取真相失败，请确认本地服务正常运行。");
  }
}

function copyReport() {
  const btn = $("btnCopyReport");
  const text = state.lastReportText;
  if (!text) return;
  const done = () => {
    btn.textContent = "✅ 已复制战报";
    setTimeout(() => { btn.textContent = "📋 复制结案战报"; }, 1600);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}
function fallbackCopy(text, cb) {
  const ta = document.createElement("textarea");
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand("copy");
  document.body.removeChild(ta);
  cb();
}

function openApiModal() {
  $("apiProvider").value = state.apiConfig.provider || "openai_compat";
  $("apiBaseUrl").value = state.apiConfig.base_url || "";
  $("apiModel").value = state.apiConfig.model || "";
  $("apiKey").value = state.apiConfig.api_key || "";
  $("baseUrlField").classList.toggle("hidden", $("apiProvider").value === "gemini");
  $("apiModal").classList.remove("hidden");
}

function bindEvents() {
  document.querySelectorAll(".mode-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      showError("");
      updateModeUI();
      if (state.mode === "bridge") refreshStatus();
    });
  });

  document.querySelectorAll(".tactic-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.loading || state.ended) return;
      const t = btn.dataset.tactic;
      if (t !== "normal" && state.tacticUses[t] <= 0) return;
      state.tactic = state.tactic === t && t !== "normal" ? "normal" : t;
      updateTacticsUI();
    });
  });

  $("btnWiretap").addEventListener("click", () => {
    if (state.loading || state.ended) return;
    if (!state.wiretapArmed && state.tacticUses.wiretap <= 0) return;
    state.wiretapArmed = !state.wiretapArmed;
    updateTacticsUI();
  });

  $("caseSelect").addEventListener("change", (e) => {
    const val = e.target.value;
    if (val === "__create_custom__") {
      $("customModal").classList.remove("hidden");
      e.target.value = state.currentCaseId;
      return;
    }
    state.currentCaseId = val;
    resetGame();
  });

  $("askForm").addEventListener("submit", handleAsk);
  $("btnRestart").addEventListener("click", resetGame);
  $("btnReveal").addEventListener("click", handleManualReveal);
  $("btnSound").addEventListener("click", () => {
    state.muted = !state.muted;
    $("btnSound").textContent = state.muted ? "🔇 已静音" : "🔊 音效开";
  });

  $("btnCloseReveal").addEventListener("click", () => $("revealModal").classList.add("hidden"));
  $("btnExportPng").addEventListener("click", exportReportPng);
  $("btnCopyReport").addEventListener("click", copyReport);

  // 难度切换
  $("btnDifficulty").addEventListener("click", () => {
    state.difficulty = state.difficulty === "normal" ? "hardcore" : "normal";
    const btn = $("btnDifficulty");
    if (state.difficulty === "hardcore") {
      btn.classList.add("hardcore");
      btn.textContent = "🔥 硬核 4轮";
    } else {
      btn.classList.remove("hardcore");
      btn.textContent = "普通 6轮";
    }
    resetGame();
  });

  // 盲盒新案弹窗
  const openBlindbox = () => {
    const hint = $("blindboxModeHint");
    hint.textContent = state.mode === "demo"
      ? "🎮 当前为离线演示模式：将抽取内置隐藏惊喜案件（含 3 真证 + 2 伪证）。切到 Edge / API 模式可由真 AI 现场编造无限新案！"
      : "🤖 当前为真 AI 模式：将由大模型现场生成全新嫌疑人、真相和 5 件真假证物！";
    $("blindboxStatus").classList.add("hidden");
    $("blindboxModal").classList.remove("hidden");
  };
  $("btnBlindbox").addEventListener("click", openBlindbox);
  $("btnCloseBlindbox").addEventListener("click", () => $("blindboxModal").classList.add("hidden"));
  $("btnCancelBlindbox").addEventListener("click", () => $("blindboxModal").classList.add("hidden"));
  document.querySelectorAll(".theme-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll(".theme-card").forEach((c) => c.classList.remove("active"));
      card.classList.add("active");
      state.selectedTheme = card.dataset.theme;
    });
  });
  $("btnGenerateCase").addEventListener("click", async () => {
    const btn = $("btnGenerateCase");
    const st = $("blindboxStatus");
    btn.disabled = true;
    btn.textContent = "正在生成案卷...";
    st.className = "api-test-result pending";
    st.textContent = state.mode === "demo" ? "🎲 正在从机密档案库随机抽取盲盒..." : "⏳ 正在请求真 AI 编造全新悬疑案卷（约 5~15 秒）...";
    try {
      const resp = await fetch("/api/generate-case", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: state.mode,
          theme: state.selectedTheme,
          api_config: state.mode === "api" ? state.apiConfig : undefined,
        }),
      });
      const data = await resp.json();
      if (!data.ok || !data.case) {
        st.className = "api-test-result err";
        st.textContent = `❌ ${data.error || "抽取盲盒失败"}`;
        return;
      }
      state.blindboxCase = data.case;
      state.currentCaseId = data.case.id;
      $("blindboxModal").classList.add("hidden");
      resetGame();
      showFlashBanner("🎲 盲盒悬案已开封！", "coffee_tip");
    } catch {
      st.className = "api-test-result err";
      st.textContent = "❌ 请求本地服务失败，请确认 server.py 仍在运行。";
    } finally {
      btn.disabled = false;
      btn.textContent = "🎲 抽取并立即开审";
    }
  });
  $("btnReplayCase").addEventListener("click", () => { $("revealModal").classList.add("hidden"); resetGame(); });
  $("btnNextCase").addEventListener("click", () => {
    $("revealModal").classList.add("hidden");
    const idx = state.cases.findIndex((c) => c.id === state.currentCaseId);
    const nextCase = state.cases[(idx + 1) % state.cases.length];
    if (nextCase) {
      state.currentCaseId = nextCase.id;
      $("caseSelect").value = nextCase.id;
      resetGame();
    }
  });

  $("btnApiSettings").addEventListener("click", openApiModal);
  $("btnCloseApi").addEventListener("click", () => $("apiModal").classList.add("hidden"));
  $("apiProvider").addEventListener("change", () => {
    $("baseUrlField").classList.toggle("hidden", $("apiProvider").value === "gemini");
  });
  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.dataset.preset;
      if (p === "deepseek") {
        $("apiProvider").value = "openai_compat";
        $("apiBaseUrl").value = "https://api.deepseek.com/v1";
        $("apiModel").value = "deepseek-chat";
      } else if (p === "siliconflow") {
        $("apiProvider").value = "openai_compat";
        $("apiBaseUrl").value = "https://api.siliconflow.cn/v1";
        $("apiModel").value = "Qwen/Qwen2.5-72B-Instruct";
      } else if (p === "gemini") {
        $("apiProvider").value = "gemini";
        $("apiModel").value = "gemini-2.5-flash";
      }
      $("baseUrlField").classList.toggle("hidden", $("apiProvider").value === "gemini");
    });
  });
  $("btnSaveApi").addEventListener("click", () => {
    state.apiConfig = {
      provider: $("apiProvider").value,
      base_url: $("apiBaseUrl").value.trim(),
      model: $("apiModel").value.trim(),
      api_key: $("apiKey").value.trim(),
    };
    saveApiConfigToStorage();
    state.mode = "api";
    updateModeUI();
    $("apiModal").classList.add("hidden");
  });
  $("btnClearApiKey").addEventListener("click", () => {
    state.apiConfig.api_key = "";
    $("apiKey").value = "";
    saveApiConfigToStorage();
    updateModeUI();
  });

  $("btnTestApi").addEventListener("click", async () => {
    const resEl = $("apiTestResult");
    resEl.className = "api-test-result pending";
    resEl.textContent = "⏳ 正在测试连接...";
    try {
      const resp = await fetch("/api/test-api", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_config: {
            provider: $("apiProvider").value,
            base_url: $("apiBaseUrl").value.trim(),
            model: $("apiModel").value.trim(),
            api_key: $("apiKey").value.trim(),
          },
        }),
      });
      const data = await resp.json();
      if (data.ok) {
        resEl.className = "api-test-result ok";
        resEl.textContent = `✅ ${data.message}`;
      } else {
        resEl.className = "api-test-result err";
        resEl.textContent = `❌ ${data.error || "连接失败"}`;
      }
    } catch {
      resEl.className = "api-test-result err";
      resEl.textContent = "❌ 无法连接本地后端服务，请确认 server.py 正在运行。";
    }
  });

  // 玩法弹窗
  $("btnHelp").addEventListener("click", () => $("helpModal").classList.remove("hidden"));
  $("btnCloseHelp").addEventListener("click", () => $("helpModal").classList.add("hidden"));
  $("btnHelpOk").addEventListener("click", () => $("helpModal").classList.add("hidden"));

  // 点击遮罩层关闭任意弹窗
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.add("hidden");
    });
  });

  // 全局快捷键
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop").forEach((m) => m.classList.add("hidden"));
      return;
    }
    if (!e.altKey || state.loading || state.ended) return;
    const key = e.key.toLowerCase();
    const tacticMap = { "1": "normal", "2": "slam_table", "3": "offer_coffee", "4": "fake_confession" };
    if (tacticMap[key]) {
      e.preventDefault();
      const t = tacticMap[key];
      if (t !== "normal" && state.tacticUses[t] <= 0) return;
      state.tactic = state.tactic === t && t !== "normal" ? "normal" : t;
      updateTacticsUI();
    } else if (key === "w") {
      e.preventDefault();
      if (!state.wiretapArmed && state.tacticUses.wiretap <= 0) return;
      state.wiretapArmed = !state.wiretapArmed;
      updateTacticsUI();
    }
  });

  $("btnCloseCustom").addEventListener("click", () => $("customModal").classList.add("hidden"));
  $("btnCancelCustom").addEventListener("click", () => $("customModal").classList.add("hidden"));
  $("btnCreateCustom").addEventListener("click", () => {
    const name = $("customName").value.trim() || "神秘嫌疑人";
    const role = $("customRole").value.trim() || "头号嫌犯";
    const brief = $("customBrief").value.trim() || "坚称自己完全无辜。";
    const truth = $("customTruth").value.trim() || "心里藏着不可告人的秘密。";
    state.customCase = {
      id: "custom",
      title: `自定义｜${name}`,
      suspect_name: name,
      suspect_role: role,
      difficulty: "自定义",
      brief,
      truth,
      opening_line: `我是${name}，你把我叫进审讯室纯属搞错对象了，有话快问！`,
      key_evidence_count: 2,
      evidences: [
        { id: "ev_custom_phone", title: "手机加密聊天快照", icon: "📱", desc: "云端同步残余的模糊时间戳截图。" },
        { id: "ev_custom_cctv", title: "监控时间差记录", icon: "📹", desc: "事发前后走廊监控出现 5 分钟空白。" },
        { id: "ev_custom_receipt", title: "上周便利店普通小票", icon: "🧾", desc: "案发前 5 天的买水小票。" },
        { id: "ev_custom_umbrella", title: "门口忘拿的晴雨伞", icon: "☂️", desc: "走廊角落常见的黑色折叠伞。" },
      ],
    };
    state.currentCaseId = "custom";
    $("customModal").classList.add("hidden");
    resetGame();
  });
}

window.addEventListener("DOMContentLoaded", () => {
  loadSavedApiConfig();
  loadRecords();
  ecg.init();
  bindEvents();
  refreshStatus();
});
