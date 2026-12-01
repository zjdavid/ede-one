/* ==========================================================================
   Deck Studio — Interactive Presentation Controller
   - Click / Arrow / Space / Presenter remote steps forward one beat at a time
   - Stepping backward snaps instantly without replaying transitions
   - Built-in teleprompter (N), fullscreen (F), camera safe zone (G), overview (O)
   - Deterministic capture API (?capture=1, window.deckAPI, window.deckShowFinal)
   ========================================================================== */

(() => {
  const stage = document.getElementById("stage");
  if (!stage) return;

  const slides = [...stage.querySelectorAll(".slide")];
  const params = new URLSearchParams(location.search);
  const capture = params.has("capture");
  if (capture) document.body.classList.add("capture");

  const stepsOf = (s) => Math.max(0, Number(s.dataset.steps || 0));

  // ---------- Hand-drawn SVG accents (circle / underline) ----------
  function buildHandPath(shape, w, h) {
    if (shape === "underline") {
      const y = h + 6;
      return `M -4 ${y} Q ${w * 0.28} ${y - 5}, ${w * 0.55} ${y + 2} T ${w + 6} ${y - 2}`;
    }
    // Organic hand-drawn ellipse loop
    const padX = 16;
    const padY = 10;
    const rx = w / 2 + padX;
    const ry = h / 2 + padY;
    const cx = w / 2;
    const cy = h / 2;
    return [
      `M ${cx - rx * 0.92} ${cy - ry * 0.25}`,
      `C ${cx - rx * 1.05} ${cy - ry * 1.05}, ${cx + rx * 0.95} ${cy - ry * 1.1}, ${cx + rx * 0.98} ${cy - ry * 0.05}`,
      `C ${cx + rx * 1.04} ${cy + ry * 0.98}, ${cx - rx * 0.92} ${cy + ry * 1.06}, ${cx - rx * 0.96} ${cy + ry * 0.1}`,
      `C ${cx - rx * 0.98} ${cy - ry * 0.35}, ${cx - rx * 0.72} ${cy - ry * 0.78}, ${cx - rx * 0.42} ${cy - ry * 0.88}`
    ].join(" ");
  }

  function ensureHandSvg(slide) {
    slide.querySelectorAll("[data-draw]").forEach((el) => {
      if (el.dataset.handMeasured) return;
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      if (!w || !h) return;

      const shape = el.dataset.draw || "circle";
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("class", "hand-svg");
      svg.style.left = "0";
      svg.style.top = "0";
      svg.style.width = `${w}px`;
      svg.style.height = `${h}px`;

      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", buildHandPath(shape, w, h));
      svg.appendChild(path);
      el.appendChild(svg);

      const len = path.getTotalLength();
      path.dataset.len = String(len);
      path.style.strokeDasharray = `${len}`;
      path.style.strokeDashoffset = `${len}`;
      el.dataset.handMeasured = "1";
    });
  }

  // ---------- Stage Fit (1920×1080 responsive scaling) ----------
  function fit() {
    const withNotes = document.body.classList.contains("notes") && !capture;
    const notesWidth = withNotes ? 468 : 0;
    const availW = Math.max(320, window.innerWidth - notesWidth - (withNotes ? 32 : 0));
    const availH = Math.max(200, window.innerHeight - (withNotes ? 32 : 0));
    const scale = Math.min(availW / 1920, availH / 1080);

    if (withNotes) {
      stage.style.left = `${(availW + 32) / 2}px`;
    } else {
      stage.style.left = "50%";
    }
    stage.style.transform = `translate(-50%, -50%) scale(${scale})`;
  }

  // ---------- HUD, Camera Guide, Teleprompter, Overview ----------
  const progressEl = document.createElement("div");
  progressEl.id = "hud-progress";
  document.body.appendChild(progressEl);

  const counterEl = document.createElement("div");
  counterEl.id = "hud-counter";
  counterEl.innerHTML = `<span class="num">1 / ${slides.length}</span><a href="../" title="返回图文阅读页">阅读版 ↗</a>`;
  document.body.appendChild(counterEl);

  const hintEl = document.createElement("div");
  hintEl.id = "hud-hint";
  hintEl.textContent = "→ / 空格：下一步 · ←：上一步 · N：提词器 · O：总览 · F：全屏 · G：摄像头留白区";
  document.body.appendChild(hintEl);
  if (!capture) {
    setTimeout(() => hintEl.classList.add("hide"), 6500);
  }

  const camGuide = document.createElement("div");
  camGuide.id = "cam-guide";
  camGuide.innerHTML = "摄像头安全区<br>x &gt; 1560 · y &gt; 720";
  stage.appendChild(camGuide);

  // Extract speaker notes per slide for teleprompter
  const says = slides.map((s) => {
    const ps = [...s.querySelectorAll(".say p")].map((p) => p.textContent.trim()).filter(Boolean);
    return ps;
  });

  // Build Teleprompter DOM
  const notesEl = document.createElement("aside");
  notesEl.id = "notes";
  notesEl.innerHTML = `
    <div class="top">
      <span class="pos"></span>
      <span class="clock">0:00</span>
    </div>
    <div class="tp"></div>
    <div class="keys">→ / 空格：下一步 · ←：上一步 · N：收起提词器 · O：总览 · F：全屏 · G：摄像头区</div>
  `;
  document.body.appendChild(notesEl);
  const tpEl = notesEl.querySelector(".tp");
  const posEl = notesEl.querySelector(".pos");
  const clockEl = notesEl.querySelector(".clock");

  const flatLines = [];
  slides.forEach((s, i) => {
    const hdr = document.createElement("div");
    hdr.className = "tp-slide-hdr";
    const title = s.dataset.title || s.querySelector("h1, h2")?.textContent.trim() || `第 ${i + 1} 页`;
    hdr.textContent = `${String(i + 1).padStart(2, "0")} · ${title}`;
    tpEl.appendChild(hdr);

    const lines = says[i].length ? says[i] : ["（本页暂无讲稿）"];
    lines.forEach((text, j) => {
      const div = document.createElement("div");
      div.className = "tp-line";
      div.textContent = text;
      div.dataset.slide = String(i);
      div.dataset.step = String(j);
      div.addEventListener("click", () => {
        show(i, Math.min(j, stepsOf(slides[i])), true);
      });
      tpEl.appendChild(div);
      flatLines.push({ slide: i, step: j, el: div });
    });
  });

  // Build Overview Grid DOM
  const overviewEl = document.createElement("div");
  overviewEl.id = "overview";
  overviewEl.innerHTML = `
    <div class="ov-head">
      <h3>幻灯片总览（共 ${slides.length} 页）</h3>
      <button class="ov-close" type="button">关闭 (O / Esc)</button>
    </div>
    <div class="ov-grid"></div>
  `;
  document.body.appendChild(overviewEl);
  const ovGrid = overviewEl.querySelector(".ov-grid");
  const ovCards = slides.map((s, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ov-card";
    const title = s.dataset.title || s.querySelector("h1, h2")?.textContent.trim() || `第 ${i + 1} 页`;
    btn.innerHTML = `<div class="ov-num">${String(i + 1).padStart(2, "0")}</div><div class="ov-title">${title}</div>`;
    btn.addEventListener("click", () => {
      document.body.classList.remove("overview");
      show(i, 0, true);
    });
    ovGrid.appendChild(btn);
    return btn;
  });
  overviewEl.querySelector(".ov-close").addEventListener("click", () => {
    document.body.classList.remove("overview");
  });

  // ---------- Core Presentation State ----------
  let si = 0;
  let k = 0;
  let startTime = 0;

  function applyStep(slide, step) {
    ensureHandSvg(slide);

    slide.querySelectorAll("[data-in]").forEach((el) => {
      const at = Number(el.dataset.in);
      el.classList.toggle("on", step >= at);
    });

    slide.querySelectorAll("[data-dim]").forEach((el) => {
      const at = Number(el.dataset.dim);
      el.classList.toggle("dimmed", step >= at);
    });

    slide.querySelectorAll("[data-out]").forEach((el) => {
      const at = Number(el.dataset.out);
      el.classList.toggle("gone-step", step >= at);
    });

    slide.querySelectorAll("[data-draw]").forEach((el) => {
      const path = el.querySelector(".hand-svg path");
      if (!path) return;
      const len = Number(path.dataset.len || 0);
      const at = el.dataset.drawAt !== undefined ? Number(el.dataset.drawAt) : Number(el.dataset.in || 0);
      path.style.strokeDashoffset = step >= at ? "0" : `${len}`;
    });
  }

  function updateNotesUI() {
    if (!document.body.classList.contains("notes")) return;
    let activeEntry = null;
    flatLines.forEach((entry) => {
      const match = entry.slide === si && entry.step === Math.min(k, Math.max(0, says[si].length - 1));
      entry.el.classList.toggle("now", match);
      if (match) activeEntry = entry;
    });
    posEl.textContent = `第 ${si + 1}/${slides.length} 页 · 步 ${k}/${stepsOf(slides[si])}`;
    if (activeEntry) {
      activeEntry.el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }

  function show(index, step = 0, instant = false) {
    const nextSlide = Math.max(0, Math.min(slides.length - 1, index));
    const maxStep = stepsOf(slides[nextSlide]);
    const nextStep = Math.max(0, Math.min(maxStep, step));

    if (!startTime && (nextSlide > 0 || nextStep > 0)) {
      startTime = Date.now();
    }

    const slideChanged = nextSlide !== si || !slides[nextSlide].classList.contains("active");
    si = nextSlide;
    k = nextStep;

    if (instant || capture) {
      document.body.classList.add("instant");
    } else {
      document.body.classList.remove("instant");
    }

    slides.forEach((s, idx) => s.classList.toggle("active", idx === si));

    if (slideChanged && !instant && !capture && k === 0) {
      applyStep(slides[si], 0);
    } else {
      applyStep(slides[si], k);
    }

    if (instant && !capture) {
      requestAnimationFrame(() => document.body.classList.remove("instant"));
    }

    // Update HUD
    const pct = slides.length > 1 ? ((si + k / Math.max(1, maxStep + 1)) / slides.length) * 100 : 100;
    progressEl.style.width = `${Math.min(100, Math.max(2, pct))}%`;
    counterEl.querySelector(".num").textContent = `${si + 1} / ${slides.length}`;
    ovCards.forEach((c, idx) => c.classList.toggle("current", idx === si));

    if (!capture) {
      history.replaceState(null, "", `#${si + 1}.${k}`);
    }
    updateNotesUI();
  }

  function next() {
    const max = stepsOf(slides[si]);
    if (k < max) {
      show(si, k + 1, false);
    } else if (si < slides.length - 1) {
      show(si + 1, 0, false);
    }
  }

  function prev() {
    if (k > 0) {
      show(si, k - 1, true);
    } else if (si > 0) {
      const prevIdx = si - 1;
      show(prevIdx, stepsOf(slides[prevIdx]), true);
    }
  }

  // Timer for teleprompter
  setInterval(() => {
    if (!startTime || !document.body.classList.contains("notes")) return;
    const sec = Math.floor((Date.now() - startTime) / 1000);
    clockEl.textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
  }, 1000);

  // ---------- Input Handlers ----------
  function fromHash() {
    const m = location.hash.match(/^#(\d+)(?:\.(\d+))?$/);
    if (!m) return [0, 0];
    return [Math.max(0, Number(m[1]) - 1), Number(m[2] || 0)];
  }

  if (!capture) {
    window.addEventListener("keydown", (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "Escape") {
        document.body.classList.remove("overview");
        return;
      }
      if (e.key === "o" || e.key === "O") {
        document.body.classList.toggle("overview");
        return;
      }
      if (document.body.classList.contains("overview")) return;

      if (["ArrowRight", " ", "PageDown", "Enter"].includes(e.key)) {
        e.preventDefault();
        next();
      } else if (["ArrowLeft", "Backspace", "PageUp"].includes(e.key)) {
        e.preventDefault();
        prev();
      } else if (e.key === "Home") {
        show(0, 0, true);
      } else if (e.key === "End") {
        show(slides.length - 1, stepsOf(slides[slides.length - 1]), true);
      } else if (e.key === "n" || e.key === "N") {
        document.body.classList.toggle("notes");
        fit();
        updateNotesUI();
      } else if (e.key === "g" || e.key === "G") {
        document.body.classList.toggle("cam-guide");
      } else if (e.key === "f" || e.key === "F") {
        if (!document.fullscreenElement) {
          document.documentElement.requestFullscreen?.().catch(() => {});
        } else {
          document.exitFullscreen?.().catch(() => {});
        }
      }
    });

    stage.addEventListener("click", (e) => {
      if (e.target.closest("a, button")) return;
      next();
    });

    let idleTimer = 0;
    window.addEventListener("mousemove", () => {
      document.body.classList.remove("idle");
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        if (!document.body.classList.contains("notes") && !document.body.classList.contains("overview")) {
          document.body.classList.add("idle");
        }
      }, 2800);
    });

    window.addEventListener("resize", fit);
  }

  // ---------- Init & Automation Capture API ----------
  fit();
  const [initSlide, initStep] = capture
    ? [Math.max(0, Number(params.get("s") || 1) - 1), Number(params.get("k") || 0)]
    : fromHash();
  show(initSlide, initStep, capture || initStep > 0);

  window.deckAPI = {
    count: slides.length,
    steps: slides.map(stepsOf),
    says,
    show: (i, step = 0, instant = true) => show(i, step, instant)
  };

  window.deckShowFinal = (i) => {
    const idx = Math.max(0, Math.min(slides.length - 1, i));
    show(idx, stepsOf(slides[idx]), true);
  };
})();
