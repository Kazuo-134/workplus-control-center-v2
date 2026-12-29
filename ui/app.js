(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const N_SEG = 28;
  const COLOR_HOT = "#FF2E54";
  const COLOR_WARN = "#FFB020";
  const COLOR_CYAN = "#00E5FF";
  const COLOR_OK = "#00E699";
  const TEXT_MUTED = "#70819E";
  const OFF_SEG = "#151E30";
  const TRACK_BG = "#182235";

  const PAGE_TITLES = {
    overview: "DASHBOARD PERFORMA",
    eco: "MODE HEMAT DAYA (5–15 W)",
    tuning: "CUSTOM POWER TUNING",
    monitor: "THERMAL & POWER MONITOR",
    apps: "AUTO PROFILE GAME / APLIKASI",
    guide: "PANDUAN & KAMUS WATT",
    settings: "PENGATURAN & DIAGNOSTIK",
  };

  function el(tag, attrs = {}, parent = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function blendHex(fg, bg, alpha) {
    const parse = (h) => {
      const s = h.replace("#", "");
      return [
        parseInt(s.slice(0, 2), 16),
        parseInt(s.slice(2, 4), 16),
        parseInt(s.slice(4, 6), 16),
      ];
    };
    const [r1, g1, b1] = parse(fg);
    const [r2, g2, b2] = parse(bg);
    const a = Math.max(0, Math.min(1, alpha));
    const toH = (n) => Math.round(n).toString(16).padStart(2, "0");
    return `#${toH(r1 * a + r2 * (1 - a))}${toH(g1 * a + g2 * (1 - a))}${toH(b1 * a + b2 * (1 - a))}`;
  }

  function tempToColor(temp, limit = 95) {
    if (temp >= Math.max(84, limit - 2) || temp >= 86) return COLOR_HOT;
    if (temp >= Math.max(75, limit - 8) || temp >= 77) return COLOR_WARN;
    return COLOR_CYAN;
  }

  function paintRange(sl, color) {
    const min = Number(sl.min);
    const max = Number(sl.max);
    const val = Number(sl.value);
    const pct = max > min ? Math.max(0, Math.min(100, ((val - min) / (max - min)) * 100)) : 0;
    sl.style.background = `linear-gradient(to right, ${color} 0%, ${color} ${pct}%, ${TRACK_BG} ${pct}%, ${TRACK_BG} 100%)`;
  }

  function clamp(val, lo, hi) {
    return Math.max(lo, Math.min(hi, Math.round(Number(val))));
  }

  /* ---- Reusable In-Place SVG Segmented Gauge ---- */
  function createGauge(containerId, title, unit, accent, isTemp = false) {
    const host = document.getElementById(containerId);
    const svg = el("svg", { viewBox: "0 0 200 184", preserveAspectRatio: "xMidYMid meet" }, host);

    const cx = 100, cy = 102, rOut = 69, rIn = 51, rr = 75;
    const dot = el("circle", { cx: 60, cy: 16, r: 3, fill: accent }, svg);
    const titleText = el(
      "text",
      { x: 103, y: 19.5, fill: TEXT_MUTED, "font-size": 10.5, "font-weight": 800, "text-anchor": "middle", "letter-spacing": 0.6 },
      svg
    );
    titleText.textContent = title;

    requestAnimationFrame(() => {
      try {
        dot.setAttribute("cx", String(titleText.getBBox().x - 8));
      } catch (_) {}
    });

    const toPt = (deg, rad) => {
      const a = (deg * Math.PI) / 180;
      return [cx + rad * Math.cos(a), cy - rad * Math.sin(a)];
    };
    const [sx, sy] = toPt(220, rr);
    const [ex, ey] = toPt(-40, rr);
    el("path", { d: `M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${rr} ${rr} 0 1 1 ${ex.toFixed(1)} ${ey.toFixed(1)}`, fill: "none", stroke: "#1A2438", "stroke-width": 1.2 }, svg);

    const segs = [];
    const glows = [];
    for (let i = 0; i < N_SEG; i++) {
      const deg = 220 - (260 * (i + 0.5)) / N_SEG;
      const [x1, y1] = toPt(deg, rIn);
      const [x2, y2] = toPt(deg, rOut);
      const coords = { x1: x1.toFixed(1), y1: y1.toFixed(1), x2: x2.toFixed(1), y2: y2.toFixed(1) };
      glows.push(el("line", { ...coords, stroke: OFF_SEG, "stroke-width": 9, opacity: 0, "stroke-linecap": "butt" }, svg));
      segs.push(el("line", { ...coords, stroke: OFF_SEG, "stroke-width": 5.5, "stroke-linecap": "butt" }, svg));
    }

    const valText = el("text", { x: cx, y: cy - 3, fill: TEXT_MUTED, "font-size": 31, "font-weight": 800, "text-anchor": "middle" }, svg);
    valText.textContent = "--";
    const unitText = el("text", { x: cx, y: cy + 16, fill: TEXT_MUTED, "font-size": 11.5, "font-weight": 700, "text-anchor": "middle" }, svg);
    unitText.textContent = unit;
    const pctText = el("text", { x: cx, y: cy + 31, fill: TEXT_MUTED, "font-size": 9.5, "font-weight": 700, "text-anchor": "middle" }, svg);

    el("rect", { x: 42, y: 158, width: 116, height: 19, rx: 4, fill: "#080C14", stroke: "#1F293D", "stroke-width": 1 }, svg);
    const subText = el("text", { x: cx, y: 171, fill: TEXT_MUTED, "font-size": 9.2, "font-weight": 700, "text-anchor": "middle" }, svg);
    subText.textContent = `LIMIT -- ${unit}`;

    let lastSig = "";
    return {
      update(val, maxVal, color) {
        const c = color || accent;
        const vStr = val !== null && val !== undefined ? val.toFixed(1) : "--";
        const mStr = maxVal !== null && maxVal !== undefined ? `LIMIT ${maxVal.toFixed(1)} ${unit}` : `LIMIT -- ${unit}`;
        const ratio = val !== null && val !== undefined && maxVal > 0 ? Math.max(0, Math.min(1, val / maxVal)) : 0;
        const lit = val !== null && val !== undefined ? Math.round(ratio * N_SEG) : 0;
        const sig = `${vStr}|${mStr}|${c}|${lit}`;
        if (sig === lastSig) return;
        lastSig = sig;

        dot.setAttribute("fill", c);
        valText.textContent = vStr;
        valText.setAttribute("fill", val !== null && val !== undefined ? c : TEXT_MUTED);
        subText.textContent = mStr;
        pctText.textContent = val !== null && val !== undefined && maxVal > 0 ? `${Math.round(ratio * 100)}%` : "";
        pctText.setAttribute("fill", blendHex(c, TEXT_MUTED, 0.55));

        for (let i = 0; i < N_SEG; i++) {
          if (i < lit) {
            const frac = i / Math.max(1, N_SEG - 1);
            const sCol = isTemp
              ? (frac >= 0.78 ? COLOR_HOT : frac >= 0.56 ? COLOR_WARN : COLOR_CYAN)
              : blendHex("#FFFFFF", c, 0.22 * frac);
            segs[i].setAttribute("stroke", sCol);
            glows[i].setAttribute("stroke", sCol);
            glows[i].setAttribute("opacity", "0.24");
          } else {
            segs[i].setAttribute("stroke", OFF_SEG);
            glows[i].setAttribute("opacity", "0");
          }
        }
      },
    };
  }

  /* ---- Live SVG Temperature Chart ---- */
  function createTempChart(svgId) {
    const svg = document.getElementById(svgId);
    const W = 460, H = 150, pl = 38, pr = 12, pt = 14, pb = 14;
    const gw = W - pl - pr, gh = H - pt - pb;

    const defs = el("defs", {}, svg);
    const grad = el("linearGradient", { id: "temp-area-grad", x1: "0", y1: "0", x2: "0", y2: "1" }, defs);
    const stopTop = el("stop", { offset: "0%", "stop-color": COLOR_CYAN, "stop-opacity": "0.22" }, grad);
    const stopBot = el("stop", { offset: "100%", "stop-color": COLOR_CYAN, "stop-opacity": "0.0" }, grad);

    [0.25, 0.5, 0.75].forEach((f) => {
      const vx = pl + gw * f;
      el("line", { x1: vx, y1: pt, x2: vx, y2: pt + gh, stroke: "#111A2B", "stroke-width": 1 }, svg);
    });

    const yLabels = [0, 0.5, 1].map((f) => {
      const yy = pt + gh * f;
      el("line", { x1: pl, y1: yy, x2: W - pr, y2: yy, stroke: "#19253B", "stroke-width": 1 }, svg);
      return el("text", { x: pl - 6, y: yy + 3, fill: TEXT_MUTED, "font-size": 8.5, "font-weight": 700, "text-anchor": "end" }, svg);
    });

    const limLine = el("line", { x1: pl, x2: W - pr, y1: pt, y2: pt, stroke: COLOR_HOT, "stroke-width": 1.1, "stroke-dasharray": "5 4" }, svg);
    const limBadge = el("g", {}, svg);
    el("rect", { x: 0, y: 0, width: 58, height: 14, rx: 3, fill: "#2B101A", stroke: COLOR_HOT, "stroke-width": 0.9 }, limBadge);
    const limText = el("text", { x: 29, y: 10, fill: "#FF9EB0", "font-size": 7.6, "font-weight": 800, "text-anchor": "middle" }, limBadge);

    const areaPath = el("path", { d: "", fill: "url(#temp-area-grad)" }, svg);
    const lineHalo = el("path", { d: "", fill: "none", stroke: COLOR_CYAN, "stroke-width": 4.5, opacity: 0.22, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    const linePath = el("path", { d: "", fill: "none", stroke: COLOR_CYAN, "stroke-width": 2.1, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    const dotHalo = el("circle", { r: 6.5, fill: COLOR_CYAN, opacity: 0.28, visibility: "hidden" }, svg);
    const dotCore = el("circle", { r: 3.3, fill: COLOR_CYAN, stroke: "#EEF4FF", "stroke-width": 1.2, visibility: "hidden" }, svg);
    const emptyText = el("text", { x: pl + gw / 2, y: pt + gh / 2 + 4, fill: TEXT_MUTED, "font-size": 10, "font-weight": 700, "text-anchor": "middle" }, svg);
    emptyText.textContent = "MENUNGGU DATA SENSOR...";

    let lastSig = "";
    return {
      update(vals, limit, maxlen = 90) {
        const lim = Number.isFinite(limit) ? limit : 100;
        const last = vals.length ? vals[vals.length - 1] : null;
        const sig = `${vals.length}|${last}|${lim}|${vals[0] || 0}`;
        if (sig === lastSig) return;
        lastSig = sig;

        const yMin = vals.length ? Math.min(40, ...vals.map((v) => v - 5)) : 40;
        const yMax = vals.length ? Math.max(90, lim + 5, ...vals.map((v) => v + 5)) : 100;
        const span = Math.max(10, yMax - yMin);
        const toY = (v) => pt + gh * (1 - Math.max(0, Math.min(1, (v - yMin) / span)));

        yLabels[0].textContent = `${Math.round(yMax)}°`;
        yLabels[1].textContent = `${Math.round((yMax + yMin) / 2)}°`;
        yLabels[2].textContent = `${Math.round(yMin)}°`;

        const ly = toY(lim);
        limLine.setAttribute("y1", ly.toFixed(1));
        limLine.setAttribute("y2", ly.toFixed(1));
        limText.textContent = `TCTL ${Math.round(lim)}°`;
        limBadge.setAttribute("transform", `translate(${W - pr - 60}, ${Math.max(2, ly - 16).toFixed(1)})`);

        if (!vals.length) {
          emptyText.setAttribute("visibility", "visible");
          areaPath.setAttribute("d", "");
          lineHalo.setAttribute("d", "");
          linePath.setAttribute("d", "");
          dotHalo.setAttribute("visibility", "hidden");
          dotCore.setAttribute("visibility", "hidden");
          return;
        }
        emptyText.setAttribute("visibility", "hidden");

        const stepX = gw / Math.max(1, maxlen - 1);
        const offX = pl + gw - (vals.length - 1) * stepX;
        const pts = vals.map((v, i) => [offX + i * stepX, toY(v)]);
        const col = tempToColor(last, lim);
        const dLine = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
        const baseY = (pt + gh).toFixed(1);
        const dArea = `${dLine} L ${pts[pts.length - 1][0].toFixed(1)} ${baseY} L ${pts[0][0].toFixed(1)} ${baseY} Z`;

        stopTop.setAttribute("stop-color", col);
        stopBot.setAttribute("stop-color", col);
        lineHalo.setAttribute("stroke", col);
        lineHalo.setAttribute("d", dLine);
        linePath.setAttribute("stroke", col);
        linePath.setAttribute("d", dLine);
        areaPath.setAttribute("d", vals.length >= 2 ? dArea : "");

        const [lx, lyy] = pts[pts.length - 1];
        dotHalo.setAttribute("cx", lx.toFixed(1));
        dotHalo.setAttribute("cy", lyy.toFixed(1));
        dotHalo.setAttribute("fill", col);
        dotHalo.setAttribute("visibility", "visible");
        dotCore.setAttribute("cx", lx.toFixed(1));
        dotCore.setAttribute("cy", lyy.toFixed(1));
        dotCore.setAttribute("fill", col);
        dotCore.setAttribute("visibility", "visible");
      },
    };
  }

  /* ---- Persistent Widgets & DOM ---- */
  const gauges = {
    cpu: createGauge("gauge-cpu", "CPU TEMP", "°C", COLOR_CYAN, true),
    igpu: createGauge("gauge-igpu", "iGPU TEMP", "°C", COLOR_CYAN, true),
    stapm: createGauge("gauge-stapm", "STAPM", "W", COLOR_OK, false),
    fast: createGauge("gauge-fast", "PPT FAST", "W", COLOR_CYAN, false),
    slow: createGauge("gauge-slow", "PPT SLOW", "W", COLOR_WARN, false),
  };
  const tempChart = createTempChart("temp-chart-svg");

  const dom = {
    pageTitle: document.getElementById("page-title"),
    pages: {
      overview: document.getElementById("page-overview"),
      eco: document.getElementById("page-eco"),
      tuning: document.getElementById("page-tuning"),
      monitor: document.getElementById("page-monitor"),
      apps: document.getElementById("page-apps"),
      guide: document.getElementById("page-guide"),
      settings: document.getElementById("page-settings"),
    },
    drawer: document.getElementById("drawer"),
    backdrop: document.getElementById("drawer-backdrop"),
    chipBat: document.getElementById("chip-bat"),
    chipPoll: document.getElementById("chip-poll"),
    btnEngine: document.getElementById("btn-engine"),
    modeBadge: document.getElementById("mode-badge"),
    igpuTemp: document.getElementById("igpu-temp"),
    igpuClk: document.getElementById("igpu-clk"),
    igpuClkBar: document.getElementById("igpu-clk-bar"),
    igpuLoad: document.getElementById("igpu-load"),
    igpuLoadBar: document.getElementById("igpu-load-bar"),
    igpuVram: document.getElementById("igpu-vram"),
    igpuVramShr: document.getElementById("igpu-vram-shr"),
    igpuPwr: document.getElementById("igpu-pwr"),
    customHint: document.getElementById("custom-hint"),
    btnApplyCustom: document.getElementById("btn-apply-custom"),
    selBoost: document.getElementById("sel-boost"),
    miniMinMax: document.getElementById("mini-minmax"),
    subEco: document.getElementById("sub-mode-eco"),
    sideMode: document.getElementById("side-mode"),
    sideTempTxt: document.getElementById("side-temp-txt"),
    sideTempBar: document.getElementById("side-temp-bar"),
    sideBatTxt: document.getElementById("side-bat-txt"),
    sideBatBar: document.getElementById("side-bat-bar"),
    sideLock: document.getElementById("side-lock"),
    statusDot: document.getElementById("status-dot"),
    statusText: document.getElementById("status-text"),
    barLock: document.getElementById("bar-lock"),
    btnReset: document.getElementById("btn-reset"),
    toast: document.getElementById("toast"),
    // Eco page
    ecoBatInfo: document.getElementById("eco-bat-info"),
    ecoCustomBox: document.getElementById("eco-custom-box"),
    ecoCardCustomWatt: document.getElementById("eco-card-custom-watt"),
    ecoSelBoost: document.getElementById("eco-sel-boost"),
    ecoHint: document.getElementById("eco-hint"),
    ecoChkAutoBat: document.getElementById("eco-chk-auto-bat"),
    ecoChkAutoAc: document.getElementById("eco-chk-auto-ac"),
    ecoChkSlowPoll: document.getElementById("eco-chk-slow-poll"),
    btnEcoSave: document.getElementById("btn-eco-save"),
    btnEcoApply: document.getElementById("btn-eco-apply"),
    // Tuning page
    tunChkLinkApu: document.getElementById("tun-chk-link-apu"),
    tunSelBoost: document.getElementById("tun-sel-boost"),
    tunHint: document.getElementById("tun-hint"),
    btnTunApply: document.getElementById("btn-tun-apply"),
    // Monitor page
    monCpuNow: document.getElementById("mon-cpu-now"),
    monCpuSub: document.getElementById("mon-cpu-sub"),
    monIgpuNow: document.getElementById("mon-igpu-now"),
    monIgpuSub: document.getElementById("mon-igpu-sub"),
    monPwrNow: document.getElementById("mon-pwr-now"),
    monPwrSub: document.getElementById("mon-pwr-sub"),
    monSessNow: document.getElementById("mon-sess-now"),
    monSessSub: document.getElementById("mon-sess-sub"),
    monLogCount: document.getElementById("mon-log-count"),
    monLogBox: document.getElementById("mon-log-box"),
    btnMonResetStats: document.getElementById("btn-mon-reset-stats"),
    btnMonCopyLogs: document.getElementById("btn-mon-copy-logs"),
    btnMonClearLogs: document.getElementById("btn-mon-clear-logs"),
    // Auto App page
    appsStatusChip: document.getElementById("apps-status-chip"),
    appsChkEnabled: document.getElementById("apps-chk-enabled"),
    appsInputExe: document.getElementById("apps-input-exe"),
    appsSelMode: document.getElementById("apps-sel-mode"),
    appsSelExit: document.getElementById("apps-sel-exit"),
    btnAppsBrowse: document.getElementById("btn-apps-browse"),
    btnAppsPick: document.getElementById("btn-apps-pick"),
    btnAppsAdd: document.getElementById("btn-apps-add"),
    appsRulesCount: document.getElementById("apps-rules-count"),
    appsRulesList: document.getElementById("apps-rules-list"),
    // Process Modal
    procBackdrop: document.getElementById("proc-modal-backdrop"),
    procModal: document.getElementById("proc-modal"),
    btnProcClose: document.getElementById("btn-proc-close"),
    procSearch: document.getElementById("proc-search"),
    procChkSys: document.getElementById("proc-chk-sys"),
    btnProcRefresh: document.getElementById("btn-proc-refresh"),
    procList: document.getElementById("proc-list"),
    // Guide page
    guideSourceChip: document.getElementById("guide-source-chip"),
    guideSearch: document.getElementById("guide-search"),
    guideNavList: document.getElementById("guide-nav-list"),
    guideContent: document.getElementById("guide-content"),
    // Settings page
    setSelPoll: document.getElementById("set-sel-poll"),
    setPollInfo: document.getElementById("set-poll-info"),
    setChkReapply: document.getElementById("set-chk-reapply"),
    setChkTray: document.getElementById("set-chk-tray"),
    setChkResetClose: document.getElementById("set-chk-reset-close"),
    btnSetResetStats: document.getElementById("btn-set-reset-stats"),
    btnSetResetDefault: document.getElementById("btn-set-reset-default"),
    diagGrid: document.getElementById("diag-grid"),
    diagAppDir: document.getElementById("diag-app-dir"),
    diagCfgPath: document.getElementById("diag-cfg-path"),
    btnDiagRefresh: document.getElementById("btn-diag-refresh"),
    btnDiagOpenApp: document.getElementById("btn-diag-open-app"),
    btnDiagOpenCfg: document.getElementById("btn-diag-open-cfg"),
    setLogTail: document.getElementById("set-log-tail"),
    btnSetCopyLogs: document.getElementById("btn-set-copy-logs"),
    btnSetExportLogs: document.getElementById("btn-set-export-logs"),
    btnSetClearLogs: document.getElementById("btn-set-clear-logs"),
  };

  /* ---- Toast Helper ---- */
  let toastTimer = null;
  let lastStatusText = "";
  function showToast(msg, color = COLOR_CYAN) {
    if (!msg) return;
    dom.toast.textContent = msg;
    dom.toast.style.borderColor = color;
    dom.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => dom.toast.classList.remove("show"), 2300);
  }

  /* ---- Slider Controls & Two-Way Sync (Overview <-> Tuning) ---- */
  const customSpecs = [
    ["fast", 5, 65, COLOR_CYAN],
    ["slow", 5, 65, COLOR_WARN],
    ["stapm", 5, 65, COLOR_OK],
    ["temp", 60, 100, COLOR_HOT],
  ];
  const ovSliders = {}, ovInputs = {};
  const tunSliders = {}, tunInputs = {};
  const ecoSpecs = [
    ["fast", 5, 15, COLOR_OK],
    ["slow", 5, 15, COLOR_CYAN],
    ["temp", 60, 75, COLOR_HOT],
  ];
  const ecoSliders = {}, ecoInputs = {};

  let customInitialized = false;
  let ecoInitialized = false;
  let selectedEcoTier = "Eco Harian";
  let lastSnap = null;

  function setPair(sl, inp, val, col) {
    sl.value = String(val);
    inp.value = String(val);
    paintRange(sl, col);
  }

  function syncApuLinkState() {
    const linked = dom.tunChkLinkApu.checked;
    if (linked) {
      setPair(tunSliders.apu, tunInputs.apu, tunSliders.slow.value, COLOR_WARN);
    }
    tunSliders.apu.disabled = linked;
    tunInputs.apu.disabled = linked;
  }

  function updateCustomHints() {
    const fast = Number(tunSliders.fast.value);
    const slow = Number(tunSliders.slow.value);
    const stapm = Number(tunSliders.stapm.value);
    const apu = Number(tunSliders.apu.value);
    const temp = Number(tunSliders.temp.value);

    let msg = `Siap diterapkan • ${fast}/${slow}W (STAPM ${stapm}W • APU ${apu}W) • ${temp}°C`;
    let col = COLOR_OK;
    if (fast >= 55 || slow >= 45 || stapm >= 45 || temp >= 92) {
      msg = "⚠ Daya/suhu tinggi — pantau suhu & batas firmware Advan";
      col = COLOR_WARN;
    } else if (fast < slow) {
      msg = "Info: PPT Fast lebih kecil dari PPT Slow (boost singkat terbatas)";
      col = COLOR_WARN;
    } else if (stapm > slow) {
      msg = "Info: STAPM > PPT Slow (daya kontinu biasanya tertahan di Slow)";
      col = TEXT_MUTED;
    }
    dom.customHint.textContent = msg;
    dom.customHint.style.color = col;
    dom.tunHint.textContent = msg;
    dom.tunHint.style.color = col;
  }

  function updateEcoHint() {
    const fast = Number(ecoSliders.fast.value);
    const slow = Number(ecoSliders.slow.value);
    const temp = Number(ecoSliders.temp.value);
    dom.ecoCardCustomWatt.textContent = `${fast} / ${slow} W`;
    if (fast < slow) {
      dom.ecoHint.textContent = "Info: Eco Fast lebih kecil dari Eco Slow";
      dom.ecoHint.style.color = COLOR_WARN;
    } else {
      dom.ecoHint.textContent = `Eco Kustom siap • ${fast}/${slow}W • ${temp}°C`;
      dom.ecoHint.style.color = COLOR_OK;
    }
  }

  function bindSyncedPair(key, lo, hi, col, primarySl, primaryInp, twinSl, twinInp, onChange) {
    primarySl.addEventListener("input", () => {
      const v = clamp(primarySl.value, lo, hi);
      primaryInp.value = String(v);
      paintRange(primarySl, col);
      if (twinSl && twinInp) setPair(twinSl, twinInp, v, col);
      onChange();
    });

    // Saat mengetik angka: hanya sync jika angka sementara sudah valid di rentang [lo, hi]
    primaryInp.addEventListener("input", () => {
      if (primaryInp.value === "") return;
      const n = Number(primaryInp.value);
      if (Number.isFinite(n) && n >= lo && n <= hi) {
        const v = Math.round(n);
        primarySl.value = String(v);
        paintRange(primarySl, col);
        if (twinSl && twinInp) setPair(twinSl, twinInp, v, col);
        onChange();
      }
    });

    const commit = () => {
      const v = Number.isFinite(Number(primaryInp.value)) && primaryInp.value !== ""
        ? clamp(primaryInp.value, lo, hi)
        : clamp(primarySl.value, lo, hi);
      setPair(primarySl, primaryInp, v, col);
      if (twinSl && twinInp) setPair(twinSl, twinInp, v, col);
      onChange();
    };
    primaryInp.addEventListener("change", commit);
    primaryInp.addEventListener("blur", commit);
    primaryInp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        commit();
        primaryInp.blur();
      }
    });
  }

  customSpecs.forEach(([key, lo, hi, col]) => {
    ovSliders[key] = document.getElementById(`sl-${key}`);
    ovInputs[key] = document.getElementById(`in-${key}`);
    tunSliders[key] = document.getElementById(`tun-sl-${key}`);
    tunInputs[key] = document.getElementById(`tun-in-${key}`);
    const after = () => {
      if (key === "slow") syncApuLinkState();
      updateCustomHints();
    };
    bindSyncedPair(key, lo, hi, col, ovSliders[key], ovInputs[key], tunSliders[key], tunInputs[key], after);
    bindSyncedPair(key, lo, hi, col, tunSliders[key], tunInputs[key], ovSliders[key], ovInputs[key], after);
  });

  tunSliders.apu = document.getElementById("tun-sl-apu");
  tunInputs.apu = document.getElementById("tun-in-apu");
  bindSyncedPair("apu", 5, 65, COLOR_WARN, tunSliders.apu, tunInputs.apu, null, null, updateCustomHints);

  dom.tunChkLinkApu.addEventListener("change", () => {
    syncApuLinkState();
    updateCustomHints();
  });

  dom.selBoost.addEventListener("change", () => { dom.tunSelBoost.value = dom.selBoost.value; });
  dom.tunSelBoost.addEventListener("change", () => { dom.selBoost.value = dom.tunSelBoost.value; });

  ecoSpecs.forEach(([key, lo, hi, col]) => {
    ecoSliders[key] = document.getElementById(`eco-sl-${key}`);
    ecoInputs[key] = document.getElementById(`eco-in-${key}`);
    bindSyncedPair(key, lo, hi, col, ecoSliders[key], ecoInputs[key], null, null, updateEcoHint);
  });

  function buildCustomPayload() {
    const slow = Number(tunSliders.slow.value);
    const linked = dom.tunChkLinkApu.checked;
    return {
      fast: Number(tunSliders.fast.value),
      slow,
      stapm: Number(tunSliders.stapm.value),
      apu: linked ? slow : Number(tunSliders.apu.value),
      link_apu: linked,
      temp: Number(tunSliders.temp.value),
      boost: Number(dom.tunSelBoost.value),
    };
  }

  function buildEcoPayload(tierOverride = null) {
    return {
      tier: tierOverride || selectedEcoTier,
      custom_fast: Number(ecoSliders.fast.value),
      custom_slow: Number(ecoSliders.slow.value),
      custom_temp: Number(ecoSliders.temp.value),
      custom_boost: Number(dom.ecoSelBoost.value),
      auto_on_battery: dom.ecoChkAutoBat.checked,
      auto_restore_ac: dom.ecoChkAutoAc.checked,
      slow_poll: dom.ecoChkSlowPoll.checked,
    };
  }

  /* ---- Drawer & Navigation ---- */
  function setDrawer(open) {
    dom.drawer.classList.toggle("open", open);
    dom.backdrop.classList.toggle("open", open);
    dom.drawer.setAttribute("aria-hidden", String(!open));
  }

  let monLogNeedsBottom = true;
  let setLogNeedsBottom = true;

  function showPage(key) {
    dom.pageTitle.textContent = PAGE_TITLES[key] || "CONTROL CENTER";
    Object.values(dom.pages).forEach((p) => p.classList.remove("active"));
    const target = dom.pages[key] || dom.pages.overview;
    target.classList.add("active");
    document.querySelectorAll(".nav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.nav === key);
    });
    if (key === "guide") loadGuideData();
    if (key === "monitor" && monLogNeedsBottom) {
      monLogNeedsBottom = false;
      if (dom.monLogBox) dom.monLogBox.scrollTop = dom.monLogBox.scrollHeight;
      requestAnimationFrame(() => {
        if (dom.monLogBox) dom.monLogBox.scrollTop = dom.monLogBox.scrollHeight;
      });
    }
    if (key === "settings" && setLogNeedsBottom) {
      setLogNeedsBottom = false;
      if (dom.setLogTail) dom.setLogTail.scrollTop = dom.setLogTail.scrollHeight;
      requestAnimationFrame(() => {
        if (dom.setLogTail) dom.setLogTail.scrollTop = dom.setLogTail.scrollHeight;
      });
    }
    setDrawer(false);
  }

  document.getElementById("btn-menu").addEventListener("click", () => {
    setDrawer(!dom.drawer.classList.contains("open"));
  });
  document.getElementById("btn-drawer-close").addEventListener("click", () => setDrawer(false));
  dom.backdrop.addEventListener("click", () => setDrawer(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      setDrawer(false);
      setProcModal(false);
    }
  });
  document.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => showPage(btn.dataset.nav));
  });

  /* ---- Backend API Calls ---- */
  function callApi(name, ...args) {
    if (!window.pywebview || !window.pywebview.api) return;
    Promise.resolve(window.pywebview.api[name](...args))
      .then((snap) => {
        if (snap) render(snap);
      })
      .catch((err) => showToast(`Error komunikasi: ${err}`, COLOR_HOT));
  }

  dom.btnEngine.addEventListener("click", () => callApi("toggle_engine"));
  dom.btnReset.addEventListener("click", () => callApi("reset_default"));
  dom.btnApplyCustom.addEventListener("click", () => callApi("apply_custom", buildCustomPayload()));
  dom.btnTunApply.addEventListener("click", () => callApi("apply_custom", buildCustomPayload()));

  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.dataset.preset;
      if (p === "Eco") callApi("apply_eco");
      else callApi("apply_preset", p);
    });
  });

  // Eco page interactions
  document.querySelectorAll("[data-eco-tier]").forEach((card) => {
    card.addEventListener("click", () => {
      selectedEcoTier = card.dataset.ecoTier;
      updateEcoCardsVisual(lastSnap);
      if (selectedEcoTier !== "Eco Kustom") {
        const shouldApply = Boolean(lastSnap && lastSnap.engine_enabled && !lastSnap.busy_write);
        callApi("save_eco", buildEcoPayload(selectedEcoTier), shouldApply);
      } else {
        dom.ecoCustomBox.classList.remove("dimmed");
        showToast("Atur slider Eco Kustom lalu klik Simpan & Terapkan Eco", COLOR_OK);
      }
    });
  });

  [dom.ecoChkAutoBat, dom.ecoChkAutoAc, dom.ecoChkSlowPoll].forEach((chk) => {
    chk.addEventListener("change", () => callApi("save_eco", buildEcoPayload(), false));
  });
  dom.btnEcoSave.addEventListener("click", () => callApi("save_eco", buildEcoPayload(), false));
  dom.btnEcoApply.addEventListener("click", () => callApi("save_eco", buildEcoPayload(), true));

  // Slot actions
  document.querySelectorAll("[data-slot-save]").forEach((btn) => {
    btn.addEventListener("click", () => callApi("save_slot", btn.dataset.slotSave, buildCustomPayload()));
  });
  document.querySelectorAll("[data-slot-apply]").forEach((btn) => {
    btn.addEventListener("click", () => callApi("apply_slot", btn.dataset.slotApply));
  });
  document.querySelectorAll("[data-slot-del]").forEach((btn) => {
    btn.addEventListener("click", () => callApi("delete_slot", btn.dataset.slotDel));
  });

  function updateEcoCardsVisual(s) {
    document.querySelectorAll("[data-eco-tier]").forEach((card) => {
      const tier = card.dataset.ecoTier;
      const isSelected = tier === selectedEcoTier;
      const isLive = Boolean(s && s.engine_enabled && s.active_is_eco && s.active_name === tier);
      card.classList.toggle("selected", isSelected);
      card.classList.toggle("active-live", isLive);
    });
    dom.ecoCustomBox.classList.toggle("dimmed", selectedEcoTier !== "Eco Kustom");
  }

  /* ---- Main Render (In-Place & Idempotent) ---- */
  function render(s) {
    lastSnap = s;
    const root = document.documentElement.style;
    root.setProperty("--accent", s.theme.accent);
    root.setProperty("--accent-dim", s.theme.dim);
    root.setProperty("--accent-fg", s.theme.fg);

    const enabled = s.engine_enabled;
    const ctrlDisabled = !enabled || s.busy_write;

    dom.btnEngine.textContent = enabled ? "● ENGINE ON" : "○ ENGINE OFF";
    dom.btnEngine.classList.toggle("on", enabled);
    dom.btnEngine.disabled = s.busy_write;
    dom.btnApplyCustom.disabled = ctrlDisabled;
    dom.btnTunApply.disabled = ctrlDisabled;
    dom.btnEcoApply.disabled = ctrlDisabled;
    dom.btnReset.disabled = ctrlDisabled;

    dom.modeBadge.textContent = s.badge_text;
    dom.modeBadge.classList.toggle("active", enabled && s.badge_text !== "STANDBY");

    const eff = s.effective_poll_interval;
    const intLbl = s.is_eco_throttled ? `${eff}s (Eco)` : `${eff}s`;
    const latLbl = s.latency_ms !== null && s.latency_ms !== undefined ? `${s.latency_ms} ms` : "-- ms";
    dom.chipPoll.textContent = `● ${intLbl} • ${latLbl}`;

    dom.chipBat.textContent = s.battery.chip_text;
    dom.chipBat.style.color = s.battery.color;
    dom.sideBatTxt.textContent = s.battery.side_text;
    dom.sideBatTxt.style.color = s.battery.color;
    dom.sideBatBar.style.width = `${Math.round(s.battery.ratio * 100)}%`;
    dom.sideBatBar.style.backgroundColor = s.battery.color;

    if (s.battery.has_battery && s.battery.percent !== null) {
      const modeB = s.battery.ac_online === 1 ? "Charger Terpasang" : `Mode Baterai (${s.battery.life_text})`;
      dom.ecoBatInfo.textContent = `BATERAI ${s.battery.percent}% • ${modeB}`;
    } else {
      dom.ecoBatInfo.textContent = "BATERAI N/A / AC";
    }

    dom.sideMode.textContent = s.side_mode;
    dom.sideMode.style.color = enabled && s.active_name ? s.theme.accent : TEXT_MUTED;

    if (!enabled) {
      dom.sideLock.textContent = "● LOCK OTOMATIS: BYPASS";
      dom.sideLock.style.color = TEXT_MUTED;
      dom.barLock.textContent = "● LOCK: BYPASS";
      dom.barLock.style.color = TEXT_MUTED;
    } else {
      const lTxt = s.lock_on ? "ON" : "OFF";
      const lCol = s.lock_on ? COLOR_OK : TEXT_MUTED;
      dom.sideLock.textContent = `● LOCK OTOMATIS: ${lTxt}`;
      dom.sideLock.style.color = lCol;
      dom.barLock.textContent = `● LOCK: ${lTxt}`;
      dom.barLock.style.color = lCol;
    }

    dom.statusText.textContent = s.status.text;
    dom.statusText.style.color = s.status.color;
    dom.statusDot.style.color = s.status.color;

    if (
      lastStatusText &&
      s.status.text !== lastStatusText &&
      !s.status.text.startsWith("Siap •") &&
      !s.status.text.startsWith("Menerapkan ") &&
      !s.status.text.startsWith("Membaca ")
    ) {
      showToast(s.status.text, s.status.color);
    }
    lastStatusText = s.status.text;

    // Sensors & Gauges
    const sn = s.sensors;
    const ig = sn.igpu;
    gauges.cpu.update(sn.temp_val, sn.temp_lim, sn.temp_color);
    gauges.igpu.update(ig.temp, sn.temp_lim || sn.last_temp_limit, ig.temp_color);
    gauges.stapm.update(sn.stapm_val, sn.stapm_lim, COLOR_OK);
    gauges.fast.update(sn.fast_val, sn.fast_lim, COLOR_CYAN);
    gauges.slow.update(sn.slow_val, sn.slow_lim, COLOR_WARN);

    if (sn.temp_val !== null && sn.temp_val !== undefined) {
      dom.sideTempTxt.textContent = `CPU: ${sn.temp_val.toFixed(1)} °C`;
      dom.sideTempTxt.style.color = sn.temp_color;
      const tRatio = Math.max(0, Math.min(1, (sn.temp_val - 35) / Math.max(10, sn.last_temp_limit - 35)));
      dom.sideTempBar.style.width = `${Math.round(tRatio * 100)}%`;
      dom.sideTempBar.style.backgroundColor = sn.temp_color;
    }

    // iGPU Strip
    dom.igpuTemp.textContent = ig.temp !== null && ig.temp !== undefined ? `${ig.temp} °C` : "-- °C";
    dom.igpuTemp.style.color = ig.temp !== null && ig.temp !== undefined ? ig.temp_color : TEXT_MUTED;

    if (ig.gfx_clk !== null && ig.gfx_clk !== undefined) {
      dom.igpuClk.textContent = `${ig.gfx_clk} / 1900 MHz`;
      dom.igpuClk.style.color = "#EEF4FF";
      dom.igpuClkBar.style.width = `${Math.min(100, Math.round((ig.gfx_clk / 1900) * 100))}%`;
    } else {
      dom.igpuClk.textContent = "-- MHz";
      dom.igpuClk.style.color = TEXT_MUTED;
      dom.igpuClkBar.style.width = "0%";
    }

    if (ig.load !== null && ig.load !== undefined) {
      dom.igpuLoad.textContent = `${Math.round(ig.load)} %`;
      dom.igpuLoad.style.color = "#EEF4FF";
      dom.igpuLoadBar.style.width = `${Math.min(100, Math.round(ig.load))}%`;
      dom.igpuLoadBar.style.backgroundColor = ig.load >= 90 ? COLOR_HOT : ig.load >= 70 ? COLOR_WARN : COLOR_OK;
    } else {
      dom.igpuLoad.textContent = "-- %";
      dom.igpuLoad.style.color = TEXT_MUTED;
      dom.igpuLoadBar.style.width = "0%";
    }

    if (ig.vram_ded_mb !== null && ig.vram_ded_mb !== undefined) {
      dom.igpuVram.textContent = `${Math.round(ig.vram_ded_mb)} MB`;
      dom.igpuVram.style.color = "#EEF4FF";
      dom.igpuVramShr.textContent = ig.vram_shr_mb !== null && ig.vram_shr_mb !== undefined ? `(+${Math.round(ig.vram_shr_mb)} MB shr)` : "";
    } else {
      dom.igpuVram.textContent = "-- MB";
      dom.igpuVram.style.color = TEXT_MUTED;
      dom.igpuVramShr.textContent = "";
    }

    dom.igpuPwr.textContent = ig.asic_pwr !== null && ig.asic_pwr !== undefined ? `${ig.asic_pwr} W` : "-- W";
    dom.igpuPwr.style.color = ig.asic_pwr !== null && ig.asic_pwr !== undefined ? COLOR_WARN : TEXT_MUTED;

    // Chart
    const h = s.history;
    dom.miniMinMax.textContent = h.temp_min !== null && h.temp_max !== null
      ? `MIN ${h.temp_min.toFixed(1)}° • MAX ${h.temp_max.toFixed(1)}°`
      : "MIN --° • MAX --°";
    tempChart.update(h.temp, sn.last_temp_limit, h.maxlen);

    // Overview Preset Tiles
    dom.subEco.textContent = `${s.eco.short} • SAVE`;
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      const p = btn.dataset.preset;
      btn.disabled = ctrlDisabled;
      const isActive = enabled && (p === "Eco" ? s.active_is_eco : !s.active_is_eco && s.active_name === p);
      btn.classList.toggle("active", isActive);
    });

    // Init Custom & Eco sliders once (tidak menimpa slider saat user sedang menggeser)
    if (!customInitialized && s.custom) {
      customInitialized = true;
      customSpecs.forEach(([k, , , col]) => {
        const v = s.custom[k];
        if (v !== undefined) {
          setPair(ovSliders[k], ovInputs[k], v, col);
          setPair(tunSliders[k], tunInputs[k], v, col);
        }
      });
      dom.tunChkLinkApu.checked = Boolean(s.custom.link_apu ?? true);
      setPair(tunSliders.apu, tunInputs.apu, s.custom.apu ?? s.custom.slow ?? 30, COLOR_WARN);
      dom.selBoost.value = String(s.custom.boost ?? -1);
      dom.tunSelBoost.value = String(s.custom.boost ?? -1);
      syncApuLinkState();
      updateCustomHints();
    }

    if (!ecoInitialized && s.eco) {
      ecoInitialized = true;
      selectedEcoTier = s.eco.tier || "Eco Harian";
      setPair(ecoSliders.fast, ecoInputs.fast, s.eco.custom_fast ?? 12, COLOR_OK);
      setPair(ecoSliders.slow, ecoInputs.slow, s.eco.custom_slow ?? 8, COLOR_CYAN);
      setPair(ecoSliders.temp, ecoInputs.temp, s.eco.custom_temp ?? 65, COLOR_HOT);
      dom.ecoSelBoost.value = String(s.eco.custom_boost ?? 0);
      dom.ecoChkAutoBat.checked = Boolean(s.eco.auto_on_battery);
      dom.ecoChkAutoAc.checked = Boolean(s.eco.auto_restore_ac);
      dom.ecoChkSlowPoll.checked = Boolean(s.eco.slow_poll);
      updateEcoHint();
    }
    updateEcoCardsVisual(s);

    // Slots 1-3
    const slots = s.slots || {};
    ["Slot 1", "Slot 2", "Slot 3"].forEach((slotName, idx) => {
      const data = slots[slotName];
      const meta = document.getElementById(`slot-meta-${idx + 1}`);
      const card = document.querySelector(`[data-slot-card="${slotName}"]`);
      const btnApply = document.querySelector(`[data-slot-apply="${slotName}"]`);
      const btnDel = document.querySelector(`[data-slot-del="${slotName}"]`);

      if (data) {
        const apuTxt = data.link_apu === false ? ` • APU ${data.apu}W` : "";
        meta.textContent = `${data.fast}/${data.slow}W • STAPM ${data.stapm}W${apuTxt} • ${data.temp}°C`;
        btnApply.disabled = ctrlDisabled;
        btnDel.disabled = false;
      } else {
        meta.textContent = "Kosong";
        btnApply.disabled = true;
        btnDel.disabled = true;
      }
      card.classList.toggle("active", Boolean(enabled && !s.active_is_eco && s.active_name === slotName));
    });

    renderMonitor(s);
    renderApps(s);
    renderSettings(s);
  }

  /* ---- Multi-Series SVG Line Chart (Monitor) ---- */
  function createMultiChart(svgId, config) {
    const svg = document.getElementById(svgId);
    const W = 500, H = 175, pl = 38, pr = 12, pt = 14, pb = 16;
    const gw = W - pl - pr, gh = H - pt - pb;

    [0.25, 0.5, 0.75].forEach((f) => {
      const vx = pl + gw * f;
      el("line", { x1: vx, y1: pt, x2: vx, y2: pt + gh, stroke: "#111A2B", "stroke-width": 1 }, svg);
    });

    const yLabels = [0, 0.5, 1].map((f) => {
      const yy = pt + gh * f;
      el("line", { x1: pl, y1: yy, x2: W - pr, y2: yy, stroke: "#19253B", "stroke-width": 1 }, svg);
      return el("text", { x: pl - 6, y: yy + 3, fill: TEXT_MUTED, "font-size": 8.5, "font-weight": 700, "text-anchor": "end" }, svg);
    });

    const limLine = el("line", { x1: pl, x2: W - pr, y1: pt, y2: pt, stroke: config.limColor || COLOR_HOT, "stroke-width": 1, "stroke-dasharray": "5 4", visibility: "hidden" }, svg);
    const limText = el("text", { x: W - pr - 2, y: pt - 4, fill: config.limColor || "#FF9EB0", "font-size": 8, "font-weight": 800, "text-anchor": "end", visibility: "hidden" }, svg);

    const lines = config.series.map((sr) => ({
      path: el("path", { d: "", fill: "none", stroke: sr.color, "stroke-width": sr.width || 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg),
      dot: el("circle", { r: 2.8, fill: sr.color, visibility: "hidden" }, svg),
    }));

    const emptyText = el("text", { x: pl + gw / 2, y: pt + gh / 2 + 4, fill: TEXT_MUTED, "font-size": 10, "font-weight": 700, "text-anchor": "middle" }, svg);
    emptyText.textContent = "MENUNGGU DATA SENSOR...";

    let lastSig = "";
    return {
      update(arrays, limitVal, maxlen = 90) {
        const sigParts = arrays.map((a) => {
          if (!a || !a.length) return "0";
          let nullCnt = 0;
          let lastVal = "";
          for (let i = 0; i < a.length; i++) {
            if (a[i] === null || a[i] === undefined) nullCnt++;
            else lastVal = a[i];
          }
          return `${a.length}:${a[0] ?? "n"}:${a[a.length - 1] ?? "n"}:${nullCnt}:${lastVal}`;
        });
        const sig = `${sigParts.join("|")}|${limitVal ?? ""}`;
        if (sig === lastSig) return;
        lastSig = sig;

        const flat = arrays.flat().filter((v) => v !== null && v !== undefined && Number.isFinite(v));
        const unit = config.unit || "";
        const limNum = Number.isFinite(limitVal) ? limitVal : null;
        if (!flat.length) {
          emptyText.setAttribute("visibility", "visible");
          lines.forEach((l) => {
            l.path.setAttribute("d", "");
            l.dot.setAttribute("visibility", "hidden");
          });
          return;
        }
        emptyText.setAttribute("visibility", "hidden");

        let yMin = config.baseMin !== undefined ? Math.min(config.baseMin, ...flat) : Math.min(...flat);
        let yMax = config.baseMax !== undefined ? Math.max(config.baseMax, ...flat) : Math.max(...flat);
        if (limNum !== null) yMax = Math.max(yMax, limNum + (config.limPad || 4));
        if (config.padBottom) yMin = Math.max(0, yMin - config.padBottom);
        const span = Math.max(8, yMax - yMin);
        const toY = (v) => pt + gh * (1 - Math.max(0, Math.min(1, (v - yMin) / span)));

        yLabels[0].textContent = `${Math.round(yMax)}${unit}`;
        yLabels[1].textContent = `${Math.round((yMax + yMin) / 2)}${unit}`;
        yLabels[2].textContent = `${Math.round(yMin)}${unit}`;

        if (limNum !== null && config.limLabel) {
          const ly = toY(limNum);
          limLine.setAttribute("y1", ly.toFixed(1));
          limLine.setAttribute("y2", ly.toFixed(1));
          limLine.setAttribute("visibility", "visible");
          limText.textContent = `${config.limLabel} ${Math.round(limNum)}${unit}`;
          limText.setAttribute("y", Math.max(10, ly - 4).toFixed(1));
          limText.setAttribute("visibility", "visible");
        } else {
          limLine.setAttribute("visibility", "hidden");
          limText.setAttribute("visibility", "hidden");
        }

        const stepX = gw / Math.max(1, maxlen - 1);
        arrays.forEach((vals, idx) => {
          const target = lines[idx];
          if (!vals || !vals.length) {
            target.path.setAttribute("d", "");
            target.dot.setAttribute("visibility", "hidden");
            return;
          }
          const offX = pl + gw - (vals.length - 1) * stepX;
          let d = "";
          let penDown = false;
          let lastPt = null;
          for (let i = 0; i < vals.length; i++) {
            const raw = vals[i];
            if (raw === null || raw === undefined || !Number.isFinite(Number(raw))) {
              penDown = false;
              continue;
            }
            const x = offX + i * stepX;
            const y = toY(Number(raw));
            d += `${penDown ? "L" : "M"} ${x.toFixed(1)} ${y.toFixed(1)} `;
            penDown = true;
            lastPt = [x, y];
          }
          target.path.setAttribute("d", d.trim());
          const lastRaw = vals[vals.length - 1];
          const hasLatest = lastRaw !== null && lastRaw !== undefined && Number.isFinite(Number(lastRaw));
          if (hasLatest && lastPt) {
            target.dot.setAttribute("cx", lastPt[0].toFixed(1));
            target.dot.setAttribute("cy", lastPt[1].toFixed(1));
            target.dot.setAttribute("visibility", "visible");
          } else {
            target.dot.setAttribute("visibility", "hidden");
          }
        });
      },
    };
  }

  const monTempChart = createMultiChart("mon-temp-chart-svg", {
    unit: "°",
    baseMin: 40,
    baseMax: 90,
    limLabel: "TCTL",
    limColor: COLOR_HOT,
    limPad: 5,
    series: [
      { color: COLOR_CYAN, width: 2.1 },
      { color: "#B36BFF", width: 1.8 },
    ],
  });

  const monPowerChart = createMultiChart("mon-power-chart-svg", {
    unit: "W",
    baseMin: 0,
    baseMax: 30,
    limLabel: "LIM",
    limColor: "#64748B",
    limPad: 5,
    series: [
      { color: COLOR_OK, width: 2 },
      { color: COLOR_CYAN, width: 1.9 },
      { color: COLOR_WARN, width: 1.9 },
    ],
  });

  function fmtOpt(val, dec = 1, unit = "") {
    return val !== null && val !== undefined && Number.isFinite(Number(val))
      ? `${Number(val).toFixed(dec)}${unit}`
      : `--${unit}`;
  }

  function appendLogLines(container, lines, maxLines = 150) {
    if (!lines || !lines.length) {
      const empty = document.createElement("div");
      empty.className = "log-empty";
      empty.textContent = "Belum ada catatan log.";
      container.replaceChildren(empty);
      return;
    }
    const isVisible = container.clientHeight > 0;
    const nearBottom = isVisible
      ? container.scrollHeight - container.scrollTop - container.clientHeight < 28
      : false;
    const frag = document.createDocumentFragment();
    lines.slice(-maxLines).forEach((line) => {
      const div = document.createElement("div");
      div.className = "log-line";
      const up = line.toUpperCase();
      if (up.includes("GAGAL") || up.includes("ERROR")) div.classList.add("err");
      else if (up.includes("OK:")) div.classList.add("ok");
      else if (up.includes("WARN") || up.includes("AUTO-LOCK") || up.includes("DILEWATI")) div.classList.add("warn");
      div.textContent = line;
      frag.appendChild(div);
    });
    container.replaceChildren(frag);
    if (isVisible && nearBottom) container.scrollTop = container.scrollHeight;
  }

  function copyTextSafe(text, okMsg) {
    if (!text) {
      showToast("Tidak ada teks untuk disalin.", COLOR_WARN);
      return;
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text)
        .then(() => showToast(okMsg, COLOR_OK))
        .catch(() => fallbackCopy(text, okMsg));
    } else {
      fallbackCopy(text, okMsg);
    }
  }

  function fallbackCopy(text, okMsg) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      showToast(okMsg, COLOR_OK);
    } catch (_) {
      showToast("Gagal menyalin ke clipboard.", COLOR_HOT);
    }
    document.body.removeChild(ta);
  }

  /* ---- Render Halaman Thermal Monitor ---- */
  let lastLogSig = "";
  function renderMonitor(s) {
    const sn = s.sensors;
    const ig = sn.igpu || {};
    const h = s.history || {};

    dom.monCpuNow.textContent = fmtOpt(sn.temp_val, 1, " °C");
    dom.monCpuNow.style.color = sn.temp_val !== null && sn.temp_val !== undefined ? sn.temp_color : TEXT_MUTED;
    dom.monCpuSub.textContent = `MIN ${fmtOpt(h.temp_min, 1, "°")} • AVG ${fmtOpt(h.temp_avg, 1, "°")} • MAX ${fmtOpt(h.temp_max, 1, "°")}`;

    dom.monIgpuNow.textContent = fmtOpt(ig.temp, 0, " °C");
    dom.monIgpuNow.style.color = ig.temp !== null && ig.temp !== undefined ? ig.temp_color : TEXT_MUTED;
    dom.monIgpuSub.textContent = `SOC ${fmtOpt(ig.soc_temp, 0, "°")} • MEM ${fmtOpt(ig.mem_clk, 0, " MHz")}`;

    dom.monPwrNow.textContent = fmtOpt(h.fast_max, 1, " W");
    dom.monPwrSub.textContent = `FAST ${fmtOpt(h.fast_max, 1, "")} • SLOW ${fmtOpt(h.slow_max, 1, "")} • STAPM ${fmtOpt(h.stapm_max, 1, "")}`;

    dom.monSessNow.textContent = String(h.sample_count ?? 0);
    dom.monSessSub.textContent = `SAMPEL • LATENSI ${s.latency_ms ?? "--"} ms`;

    monTempChart.update([h.temp || [], h.igpu_temp || []], sn.last_temp_limit, h.maxlen || 90);
    monPowerChart.update([h.stapm || [], h.fast || [], h.slow || []], sn.fast_lim, h.maxlen || 90);

    const logs = s.logs || [];
    const sig = `${logs.length}|${logs[logs.length - 1] || ""}`;
    if (sig !== lastLogSig) {
      lastLogSig = sig;
      dom.monLogCount.textContent = `${logs.length} BARIS`;
      appendLogLines(dom.monLogBox, logs, 150);
      appendLogLines(dom.setLogTail, logs.slice(-25), 25);
    }
  }

  /* ---- Render & Handler Halaman Auto Game / App ---- */
  let appsOptionsInit = false;
  let lastRulesSig = "";

  function fillSelect(sel, items, selectedVal) {
    const frag = document.createDocumentFragment();
    items.forEach((it) => {
      const opt = document.createElement("option");
      opt.value = it;
      opt.textContent = it;
      frag.appendChild(opt);
    });
    sel.replaceChildren(frag);
    if (selectedVal && items.includes(selectedVal)) sel.value = selectedVal;
  }

  function renderApps(s) {
    const ap = s.app_profiles;
    if (!ap) return;

    if (!appsOptionsInit) {
      appsOptionsInit = true;
      fillSelect(dom.appsSelMode, ap.available_modes || [], "Turbo");
      fillSelect(dom.appsSelExit, ap.exit_actions || [], ap.on_exit);
    }

    if (document.activeElement !== dom.appsSelExit && ap.on_exit) {
      dom.appsSelExit.value = ap.on_exit;
    }
    dom.appsChkEnabled.checked = Boolean(ap.enabled);
    dom.appsStatusChip.textContent = ap.status_text || "STANDBY";
    dom.appsStatusChip.style.color = ap.status_color || TEXT_MUTED;
    dom.appsRulesCount.textContent = `${(ap.rules || []).length} ATURAN`;

    // Jangan rebuilt list saat user sedang membuka dropdown mode di dalam baris
    if (dom.appsRulesList.contains(document.activeElement) && document.activeElement.tagName === "SELECT") {
      return;
    }

    const rules = ap.rules || [];
    const sig = JSON.stringify(rules);
    if (sig === lastRulesSig) return;
    lastRulesSig = sig;

    if (!rules.length) {
      const empty = document.createElement("div");
      empty.className = "rule-empty";
      empty.textContent = "Belum ada aturan aplikasi. Masukkan nama proses .exe atau klik 'Pilih Proses Aktif…'.";
      dom.appsRulesList.replaceChildren(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    rules.forEach((rule, idx) => {
      const card = document.createElement("div");
      card.className = "rule-card";
      if (rule.active) card.classList.add("is-active");
      else if (rule.suppressed) card.classList.add("is-suppressed");

      const left = document.createElement("div");
      left.className = "rule-left";

      const prio = document.createElement("span");
      prio.className = "rule-prio";
      prio.textContent = `#${idx + 1}`;

      const nameWrap = document.createElement("div");
      nameWrap.className = "rule-name-wrap";

      const exeEl = document.createElement("div");
      exeEl.className = "rule-exe";
      exeEl.textContent = rule.exe;

      const stateEl = document.createElement("div");
      stateEl.className = "rule-state";
      if (!rule.enabled) {
        stateEl.textContent = "Dinonaktifkan";
      } else if (rule.active) {
        stateEl.textContent = `● Aktif sekarang -> ${rule.mode}`;
        stateEl.classList.add("ok");
      } else if (rule.suppressed) {
        stateEl.textContent = "● Berjalan • Dilewati (manual)";
        stateEl.classList.add("warn");
      } else if (rule.running) {
        stateEl.textContent = "● Proses sedang berjalan";
        stateEl.classList.add("run");
      } else {
        stateEl.textContent = "Menunggu proses dibuka";
      }

      nameWrap.append(exeEl, stateEl);
      left.append(prio, nameWrap);

      const right = document.createElement("div");
      right.className = "rule-right";

      const modeSel = document.createElement("select");
      modeSel.className = "rule-mode-sel";
      fillSelect(modeSel, ap.available_modes || [], rule.mode);
      modeSel.addEventListener("change", () => {
        callApi("update_app_rule", rule.exe, modeSel.value, Boolean(rule.enabled));
      });

      const btnUp = document.createElement("button");
      btnUp.className = "mini-btn";
      btnUp.textContent = "↑";
      btnUp.title = "Naikkan prioritas";
      btnUp.disabled = idx === 0;
      btnUp.addEventListener("click", () => callApi("move_app_rule", rule.exe, -1));

      const btnDn = document.createElement("button");
      btnDn.className = "mini-btn";
      btnDn.textContent = "↓";
      btnDn.title = "Turunkan prioritas";
      btnDn.disabled = idx === rules.length - 1;
      btnDn.addEventListener("click", () => callApi("move_app_rule", rule.exe, 1));

      const sw = document.createElement("input");
      sw.type = "checkbox";
      sw.className = "switch";
      sw.checked = Boolean(rule.enabled);
      sw.title = "Aktif / Nonaktifkan aturan";
      sw.addEventListener("change", () => callApi("update_app_rule", rule.exe, modeSel.value, sw.checked));

      const btnDel = document.createElement("button");
      btnDel.className = "mini-btn del";
      btnDel.textContent = "✕";
      btnDel.title = `Hapus ${rule.exe}`;
      btnDel.addEventListener("click", () => callApi("delete_app_rule", rule.exe));

      right.append(modeSel, btnUp, btnDn, sw, btnDel);
      card.append(left, right);
      frag.appendChild(card);
    });
    dom.appsRulesList.replaceChildren(frag);
  }

  /* ---- Modal Pemilih Proses ---- */
  let cachedProcs = [];

  function setProcModal(open) {
    dom.procModal.classList.toggle("open", open);
    dom.procBackdrop.classList.toggle("open", open);
    dom.procBackdrop.setAttribute("aria-hidden", String(!open));
    if (open) {
      dom.procSearch.value = "";
      refreshRunningProcs();
      setTimeout(() => dom.procSearch.focus(), 60);
    }
  }

  function renderProcList() {
    const q = dom.procSearch.value.trim().toLowerCase();
    const filtered = cachedProcs.filter((p) => !q || p.exe.toLowerCase().includes(q));
    if (!filtered.length) {
      const empty = document.createElement("div");
      empty.className = "rule-empty";
      empty.textContent = "Tidak ada proses yang cocok.";
      dom.procList.replaceChildren(empty);
      return;
    }
    const frag = document.createDocumentFragment();
    filtered.forEach((p) => {
      const btn = document.createElement("button");
      btn.className = "proc-item";
      const name = document.createElement("span");
      name.textContent = p.exe;
      btn.appendChild(name);
      if (p.has_rule) {
        const tag = document.createElement("span");
        tag.className = "proc-tag";
        tag.textContent = "TERDAFTAR";
        btn.appendChild(tag);
      }
      btn.addEventListener("click", () => {
        dom.appsInputExe.value = p.exe;
        setProcModal(false);
        showToast(`Dipilih: ${p.exe}`, COLOR_CYAN);
      });
      frag.appendChild(btn);
    });
    dom.procList.replaceChildren(frag);
  }

  function refreshRunningProcs() {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.get_running_apps(dom.procChkSys.checked)
      .then((list) => {
        cachedProcs = Array.isArray(list) ? list : [];
        renderProcList();
      })
      .catch((err) => showToast(`Gagal membaca proses: ${err}`, COLOR_HOT));
  }

  /* ---- Halaman Panduan ---- */
  let guideData = null;
  let activeGuideId = null;

  function loadGuideData(force = false) {
    if (guideData && !force) return;
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.get_guide_data()
      .then((res) => {
        if (!res || !Array.isArray(res.sections)) return;
        guideData = res;
        dom.guideSourceChip.textContent = `SUMBER: ${res.source === "user_guide_data.py" ? "FILE EKSTERNAL" : "BUILT-IN v2"}`;
        if (!activeGuideId && res.sections.length) {
          activeGuideId = res.sections[0].id;
        }
        renderGuide();
      })
      .catch((err) => showToast(`Gagal memuat panduan: ${err}`, COLOR_HOT));
  }

  function extractSectionText(sec) {
    if (!sec) return "";
    const parts = [sec.title || "", sec.badge || "", sec.summary || ""];
    (sec.blocks || []).forEach((blk) => {
      if (!blk) return;
      if (blk.title) parts.push(blk.title);
      if (blk.type === "text" && blk.text) {
        parts.push(blk.text);
      } else if (blk.type === "bullets" && Array.isArray(blk.items)) {
        parts.push(...blk.items);
      } else if (blk.type === "kv" && Array.isArray(blk.items)) {
        blk.items.forEach((it) => {
          if (it) parts.push(it.k || "", it.v || "");
        });
      } else if (blk.type === "table") {
        if (Array.isArray(blk.headers)) parts.push(...blk.headers);
        if (Array.isArray(blk.rows)) {
          blk.rows.forEach((row) => {
            if (Array.isArray(row)) parts.push(...row);
          });
        }
      }
    });
    return parts.join(" ").toLowerCase();
  }

  function sectionMatchesQuery(sec, q) {
    if (!q) return true;
    return extractSectionText(sec).includes(q);
  }

  function renderGuideSectionContent(sec) {
    const frag = document.createDocumentFragment();
    const head = document.createElement("div");
    head.className = "guide-head";
    const h2 = document.createElement("h2");
    h2.textContent = sec.title;
    head.appendChild(h2);
    if (sec.summary) {
      const p = document.createElement("p");
      p.textContent = sec.summary;
      head.appendChild(p);
    }
    frag.appendChild(head);

    (sec.blocks || []).forEach((blk) => {
      const box = document.createElement("div");
      box.className = "guide-block";
      if (blk.title) {
        const h3 = document.createElement("h3");
        h3.textContent = blk.title;
        box.appendChild(h3);
      }
      if (blk.type === "text") {
        const p = document.createElement("p");
        p.style.fontSize = "11px";
        p.style.lineHeight = "1.55";
        p.style.color = "#cdd8ec";
        p.textContent = blk.text || "";
        box.appendChild(p);
      } else if (blk.type === "bullets") {
        const ul = document.createElement("ul");
        ul.className = "guide-bullets";
        (blk.items || []).forEach((it) => {
          const li = document.createElement("li");
          li.textContent = it;
          ul.appendChild(li);
        });
        box.appendChild(ul);
      } else if (blk.type === "kv") {
        const list = document.createElement("div");
        list.className = "guide-kv-list";
        (blk.items || []).forEach((it) => {
          const card = document.createElement("div");
          card.className = "guide-kv-item";
          const st = document.createElement("strong");
          st.textContent = it.k || "";
          const p = document.createElement("p");
          p.textContent = it.v || "";
          card.append(st, p);
          list.appendChild(card);
        });
        box.appendChild(list);
      } else if (blk.type === "table") {
        const wrap = document.createElement("div");
        wrap.className = "guide-table-wrap";
        const tbl = document.createElement("table");
        tbl.className = "guide-table";
        const thead = document.createElement("thead");
        const hr = document.createElement("tr");
        (blk.headers || []).forEach((h) => {
          const th = document.createElement("th");
          th.textContent = h;
          hr.appendChild(th);
        });
        thead.appendChild(hr);
        const tbody = document.createElement("tbody");
        (blk.rows || []).forEach((row) => {
          const tr = document.createElement("tr");
          row.forEach((cell) => {
            const td = document.createElement("td");
            td.textContent = cell;
            tr.appendChild(td);
          });
          tbody.appendChild(tr);
        });
        tbl.append(thead, tbody);
        wrap.appendChild(tbl);
        box.appendChild(wrap);
      }
      frag.appendChild(box);
    });
    return frag;
  }

  function renderGuide() {
    if (!guideData) return;
    const q = dom.guideSearch.value.trim().toLowerCase();
    const list = (guideData.sections || []).filter((sec) => sectionMatchesQuery(sec, q));

    if (!list.length) {
      dom.guideNavList.replaceChildren();
      const empty = document.createElement("div");
      empty.className = "rule-empty";
      empty.textContent = `Tidak ditemukan panduan untuk kata kunci "${dom.guideSearch.value}".`;
      dom.guideContent.replaceChildren(empty);
      return;
    }

    if (!list.some((sec) => sec.id === activeGuideId)) {
      activeGuideId = list[0].id;
    }

    const navFrag = document.createDocumentFragment();
    list.forEach((sec) => {
      const btn = document.createElement("button");
      btn.className = `guide-tab${sec.id === activeGuideId ? " active" : ""}`;
      const badge = document.createElement("span");
      badge.textContent = sec.badge || "INFO";
      const title = document.createElement("strong");
      title.textContent = sec.title;
      btn.append(badge, title);
      btn.addEventListener("click", () => {
        activeGuideId = sec.id;
        renderGuide();
        dom.guideContent.scrollTop = 0;
      });
      navFrag.appendChild(btn);
    });
    dom.guideNavList.replaceChildren(navFrag);

    const activeSec = list.find((s) => s.id === activeGuideId) || list[0];
    dom.guideContent.replaceChildren(renderGuideSectionContent(activeSec));
  }

  /* ---- Render Halaman Pengaturan & Diagnostik ---- */
  let lastDiagSig = "";
  function renderSettings(s) {
    const st = s.settings;
    if (st) {
      if (document.activeElement !== dom.setSelPoll && st.poll_label) {
        dom.setSelPoll.value = st.poll_label;
      }
      dom.setPollInfo.textContent = s.is_eco_throttled
        ? `Sedang di-throttle Eco ke ${s.effective_poll_interval}s (normal: ${st.poll_label}).`
        : `Seberapa sering sensor RyzenAdj & iGPU dibaca (aktif: ${st.poll_label}).`;
      dom.setChkReapply.checked = Boolean(st.reapply_enabled);
      dom.setChkTray.checked = Boolean(st.minimize_to_tray);
      dom.setChkResetClose.checked = Boolean(st.reset_on_close);
    }

    const dg = s.diagnostics;
    if (!dg) return;
    const sig = JSON.stringify(dg);
    if (sig === lastDiagSig) return;
    lastDiagSig = sig;

    const items = [
      ["Hak Administrator", dg.is_admin ? "AKTIF" : "NON-ADMIN", dg.is_admin ? "ok" : "bad"],
      ["ryzenadj.exe", dg.ryzenadj_exists ? "DITEMUKAN" : "HILANG", dg.ryzenadj_exists ? "ok" : "bad"],
      ["WinRing0x64.sys", dg.winring_exists ? "ADA" : "HILANG", dg.winring_exists ? "ok" : "bad"],
      ["System Tray Win32", dg.tray_active ? "AKTIF" : "NONAKTIF", dg.tray_active ? "ok" : "warn"],
      ["Sensor iGPU ADL2", dg.igpu_available ? "TERBACA" : "BELUM AKTIF", dg.igpu_available ? "ok" : "warn"],
      ["Latensi / Aturan", `${dg.latency_ms ?? "--"} ms • ${dg.rules_count ?? 0} rule`, ""],
    ];

    const frag = document.createDocumentFragment();
    items.forEach(([k, v, cls]) => {
      const box = document.createElement("div");
      box.className = `diag-item ${cls}`.trim();
      const sp = document.createElement("span");
      sp.textContent = k;
      const stEl = document.createElement("strong");
      stEl.textContent = v;
      box.append(sp, stEl);
      frag.appendChild(box);
    });
    dom.diagGrid.replaceChildren(frag);
    dom.diagAppDir.textContent = dg.app_dir || "-";
    dom.diagCfgPath.textContent = dg.config_path || "-";
  }

  /* ---- Event Wiring 4 Halaman Baru ---- */
  dom.btnMonResetStats.addEventListener("click", () => {
    callApi("reset_stats");
    showToast("Statistik sesi direset.", COLOR_CYAN);
  });
  dom.btnMonCopyLogs.addEventListener("click", () => {
    copyTextSafe((lastSnap && lastSnap.logs ? lastSnap.logs : []).join("\n"), "Log disalin ke clipboard.");
  });
  dom.btnMonClearLogs.addEventListener("click", () => callApi("clear_logs"));

  dom.appsChkEnabled.addEventListener("change", () => {
    callApi("save_app_settings", dom.appsChkEnabled.checked, dom.appsSelExit.value);
  });
  dom.appsSelExit.addEventListener("change", () => {
    callApi("save_app_settings", dom.appsChkEnabled.checked, dom.appsSelExit.value);
  });
  dom.btnAppsAdd.addEventListener("click", () => {
    const exe = dom.appsInputExe.value.trim();
    if (!exe) {
      showToast("Isi nama proses .exe dulu.", COLOR_WARN);
      dom.appsInputExe.focus();
      return;
    }
    callApi("add_app_rule", exe, dom.appsSelMode.value);
    dom.appsInputExe.value = "";
  });
  dom.appsInputExe.addEventListener("keydown", (e) => {
    if (e.key === "Enter") dom.btnAppsAdd.click();
  });
  dom.btnAppsPick.addEventListener("click", () => setProcModal(true));
  dom.btnAppsBrowse.addEventListener("click", () => {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.browse_exe().then((res) => {
      if (res && res.ok && res.exe) {
        dom.appsInputExe.value = res.exe;
        showToast(`Dipilih: ${res.exe}`, COLOR_CYAN);
      } else if (res && res.error) {
        showToast(`Gagal membuka dialog: ${res.error}`, COLOR_HOT);
      }
    });
  });

  dom.btnProcClose.addEventListener("click", () => setProcModal(false));
  dom.procBackdrop.addEventListener("click", () => setProcModal(false));
  dom.procSearch.addEventListener("input", renderProcList);
  dom.procChkSys.addEventListener("change", refreshRunningProcs);
  dom.btnProcRefresh.addEventListener("click", refreshRunningProcs);

  dom.guideSearch.addEventListener("input", renderGuide);

  dom.setSelPoll.addEventListener("change", () => {
    callApi("update_settings", { poll_label: dom.setSelPoll.value });
  });
  dom.setChkReapply.addEventListener("change", () => {
    callApi("update_settings", { reapply_enabled: dom.setChkReapply.checked });
  });
  dom.setChkTray.addEventListener("change", () => {
    callApi("update_settings", { minimize_to_tray: dom.setChkTray.checked });
  });
  dom.setChkResetClose.addEventListener("change", () => {
    callApi("update_settings", { reset_on_close: dom.setChkResetClose.checked });
  });
  dom.btnSetResetStats.addEventListener("click", () => {
    callApi("reset_stats");
    showToast("Statistik sesi direset.", COLOR_CYAN);
  });
  dom.btnSetResetDefault.addEventListener("click", () => callApi("reset_default"));
  dom.btnDiagRefresh.addEventListener("click", () => callApi("refresh_diagnostics"));
  dom.btnDiagOpenApp.addEventListener("click", () => {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.open_app_folder().then((r) => {
      if (r && !r.ok) showToast(`Gagal membuka folder: ${r.message}`, COLOR_HOT);
    });
  });
  dom.btnDiagOpenCfg.addEventListener("click", () => {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.open_config_folder().then((r) => {
      if (r && !r.ok) showToast(`Gagal membuka folder: ${r.message}`, COLOR_HOT);
    });
  });
  dom.btnSetCopyLogs.addEventListener("click", () => {
    copyTextSafe((lastSnap && lastSnap.logs ? lastSnap.logs : []).join("\n"), "Log disalin ke clipboard.");
  });
  dom.btnSetClearLogs.addEventListener("click", () => callApi("clear_logs"));
  dom.btnSetExportLogs.addEventListener("click", () => {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.export_logs().then((r) => {
      if (r && r.ok) showToast(r.message, COLOR_OK);
      else showToast((r && r.message) || "Gagal ekspor log.", COLOR_HOT);
    });
  });

  window.__onTelemetry = render;

  function boot() {
    if (!window.pywebview || !window.pywebview.api) return;
    window.pywebview.api.mark_ui_ready().then((snap) => {
      if (snap) render(snap);
      loadGuideData();
    });
  }

  if (window.pywebview && window.pywebview.api) {
    boot();
  } else {
    window.addEventListener("pywebviewready", boot, { once: true });
  }
})();