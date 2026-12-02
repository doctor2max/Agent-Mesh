/* Agent Mesh v5.0 — Real-Time SSE Controller, Beam Renderer & HUD UI */
(function () {
  const API_BASE = window.location.origin.startsWith("http")
    ? window.location.origin
    : "http://127.0.0.1:5055";

  const IS_MAC = !!(
    window.webkit &&
    window.webkit.messageHandlers &&
    window.webkit.messageHandlers.meshWindow
  );

  const STATUS_META = {
    failed: { l: "خطأ", b: "FAILED", c: "#ef4444", g: "rgba(239,68,68,.48)", i: "⚠️", p: 6 },
    needs_review: { l: "بانتظار المراجعة", b: "REVIEW", c: "#f59e0b", g: "rgba(245,158,11,.52)", i: "🔔", p: 5 },
    delegating: { l: "نقل بيانات", b: "SYNC", c: "#a78bfa", g: "rgba(167,139,250,.45)", i: "⇄", p: 4 },
    working: { l: "يعمل الآن", b: "ACTIVE", c: "#34d399", g: "rgba(52,211,153,.42)", i: "⚡", p: 3 },
    thinking: { l: "يفكّر", b: "THINK", c: "#38bdf8", g: "rgba(56,189,248,.42)", i: "💭", p: 2 },
    done: { l: "مكتمل", b: "DONE", c: "#10b981", g: "rgba(16,185,129,.34)", i: "✓", p: 1 },
    sleeping: { l: "استعداد", b: "IDLE", c: "#818cf8", g: "rgba(129,140,248,.24)", i: "💤", p: 0 },
  };

  let state = {
    agents: [],
    connections: [],
    logs: [],
    online: false,
    logFilter: "all",
  };

  let mode = new URLSearchParams(location.search).get("mode") === "bubble" ? "bubble" : "full";
  let dragStart = null;
  let selectedColor = "#38bdf8";

  const postMac = (action) =>
    IS_MAC && window.webkit.messageHandlers.meshWindow.postMessage({ action });

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function setHUDMode(m) {
    mode = m === "bubble" ? "bubble" : "full";
    document.body.classList.toggle("mode-bubble", mode === "bubble");
    document.body.classList.toggle("mode-full", mode !== "bubble");
    document.body.classList.toggle("in-browser", !IS_MAC);
    if (IS_MAC) postMac(mode === "bubble" ? "collapse" : "expand");
    if (mode === "full") setTimeout(renderBeams, 80);
  }
  window.__setHUDMode = setHUDMode;

  function renderBubble() {
    const pill = document.getElementById("bubble-pill");
    let top = null;
    let tp = -1;
    for (const a of state.agents) {
      const p = (STATUS_META[a.status] || STATUS_META.sleeping).p;
      if (p > tp) {
        tp = p;
        top = a;
      }
    }

    const conn = state.connections[state.connections.length - 1];
    let sk = top ? top.status : "sleeping";
    if (conn && tp < 5) sk = "delegating";
    const meta = STATUS_META[sk] || STATUS_META.sleeping;

    pill.style.setProperty("--bc", meta.c);
    pill.style.setProperty("--bglow", meta.g);
    pill.classList.toggle("urgent", sk === "failed" || sk === "needs_review");

    const orb = document.getElementById("bubble-orb");
    orb.classList.toggle("idle", sk === "sleeping" || sk === "done");
    orb.textContent = meta.i;

    const eq = document.getElementById("bubble-eq");
    eq.classList.toggle("hidden", !["working", "thinking", "delegating"].includes(sk));

    const pct = top && top.progress != null ? top.progress : sk === "done" ? 100 : sk === "working" ? 60 : 12;
    const ring = document.getElementById("bubble-ring-fill");
    const circumference = 132;
    ring.style.strokeDashoffset = String(circumference - (circumference * pct) / 100);

    const bt = document.getElementById("bubble-title");
    const bs = document.getElementById("bubble-sub");
    if (conn && tp < 5) {
      const src = state.agents.find((a) => a.id === conn.from);
      const dst = state.agents.find((a) => a.id === conn.to);
      bt.textContent = `${src ? src.name : conn.from} ⇄ ${dst ? dst.name : conn.to}`;
      bs.textContent = conn.label;
    } else if (top && sk !== "sleeping") {
      bt.textContent = `${top.name} — ${meta.l}${top.progress != null ? ` (${top.progress}%)` : ""}`;
      bs.textContent = top.message || meta.l;
    } else {
      bt.textContent = `Agent Mesh (${state.agents.length})`;
      bs.textContent = "جميع الوكلاء في وضع الاستعداد";
    }

    document.getElementById("bubble-dots").innerHTML = state.agents
      .map((a) => {
        const am = STATUS_META[a.status] || STATUS_META.sleeping;
        return `<span class="b-dot" title="${escapeHtml(a.name)}: ${am.l}" style="background:${am.c};color:${am.c}"></span>`;
      })
      .join("");
  }

  function renderFullHUD() {
    const cp = document.getElementById("conn-pill");
    const cl = document.getElementById("conn-label");
    cp.classList.toggle("offline", !state.online);
    cl.textContent = state.online ? "ONLINE" : "OFFLINE";

    const activeCount = state.agents.filter((a) =>
      ["working", "thinking", "delegating"].includes(a.status)
    ).length;
    const alertCount = state.agents.filter((a) =>
      ["needs_review", "failed"].includes(a.status)
    ).length;

    document.getElementById("stat-total").textContent = state.agents.length;
    document.getElementById("stat-active").textContent = activeCount;
    document.getElementById("stat-alerts").textContent = alertCount;

    const grid = document.getElementById("agents-grid");
    grid.innerHTML = state.agents
      .map((a) => {
        const am = STATUS_META[a.status] || STATUS_META.sleeping;
        const pct =
          a.progress != null
            ? a.progress
            : a.status === "done"
            ? 100
            : a.status === "working"
            ? 55
            : a.status === "thinking"
            ? 30
            : 0;
        const shimmer = ["working", "thinking", "delegating"].includes(a.status) ? "shimmer" : "";
        const ack =
          a.status === "needs_review" || a.status === "failed"
            ? `<button class="ack-btn" data-ack="${escapeHtml(a.id)}" type="button">✓ اعتماد المراجعة</button>`
            : "";
        const delTag = a.delegated_to
          ? `<div class="delegation-tag">⇄ ${escapeHtml(a.delegated_to)}</div>`
          : "";

        return `
          <article class="agent-card st-${escapeHtml(a.status)}" data-id="${escapeHtml(a.id)}" style="--accent:${escapeHtml(a.color || am.c)}">
            <button class="card-remove" data-remove="${escapeHtml(a.id)}" type="button" title="إزالة الوكيل">✕</button>
            <div class="card-top">
              <span class="badge" style="color:${am.c}">
                <span class="badge-dot"></span>${am.b}
              </span>
              <span class="plat" title="${escapeHtml(a.platform || "AI")}">${escapeHtml(a.platform || "AI")}</span>
            </div>
            <div class="avatar-wrap">${window.AgentAvatars.render(a, am)}</div>
            <div class="agent-name">${escapeHtml(a.name)}</div>
            <div class="agent-role">${escapeHtml(a.role || "")}</div>
            ${delTag}
            <div class="agent-msg">${escapeHtml(a.message || am.l)}</div>
            ${ack}
            <div class="card-meta">
              <span>${escapeHtml(a.updated_at || "")}</span>
              <span>${a.tasks_completed ? `✓ ${a.tasks_completed}` : `${pct}%`}</span>
            </div>
            <div class="ptrack">
              <div class="pfill ${shimmer}" style="width:${pct}%;background:${am.c}"></div>
            </div>
          </article>`;
      })
      .join("");

    const filteredLogs =
      state.logFilter === "all"
        ? state.logs
        : state.logs.filter((l) => l.type === state.logFilter);

    document.getElementById("log-count").textContent = filteredLogs.length;
    document.getElementById("log-list").innerHTML = filteredLogs
      .map(
        (l) => `
        <div class="log-item t-${escapeHtml(l.type || "info")}">
          <div class="log-time">${escapeHtml(l.time || "")}</div>
          <div>${escapeHtml(l.text)}</div>
        </div>`
      )
      .join("");

    requestAnimationFrame(renderBeams);
  }

  function render() {
    renderBubble();
    renderFullHUD();
  }

  function renderBeams() {
    const svg = document.getElementById("beam-layer");
    const labelsBox = document.getElementById("beam-labels");
    const box = document.getElementById("hud-body");
    if (!svg || !box || mode === "bubble") return;

    const cr = box.getBoundingClientRect();
    let svgMarkup = `
      <defs>
        <linearGradient id="beamGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="#38bdf8"/>
          <stop offset="50%" stop-color="#a78bfa"/>
          <stop offset="100%" stop-color="#34d399"/>
        </linearGradient>
      </defs>`;
    let labelsMarkup = "";

    state.connections.forEach((c, idx) => {
      const a = box.querySelector(`[data-id="${CSS.escape(c.from)}"]`);
      const b = box.querySelector(`[data-id="${CSS.escape(c.to)}"]`);
      if (!a || !b) return;

      const ra = a.getBoundingClientRect();
      const rb = b.getBoundingClientRect();
      const x1 = ra.left - cr.left + ra.width / 2;
      const y1 = ra.bottom - cr.top - 10;
      const x2 = rb.left - cr.left + rb.width / 2;
      const y2 = rb.bottom - cr.top - 10;
      const mx = (x1 + x2) / 2;
      const ay = Math.max(y1, y2) + 34 + (idx % 3) * 20;
      const pathId = `bp-${idx}`;
      const d = `M ${x1} ${y1} Q ${mx} ${ay} ${x2} ${y2}`;

      svgMarkup += `
        <path class="beam-glow" d="${d}"/>
        <path id="${pathId}" class="beam-path" d="${d}"/>
        <circle cx="${x1}" cy="${y1}" r="4.5" fill="#38bdf8"/>
        <circle cx="${x2}" cy="${y2}" r="4.5" fill="#34d399"/>
        <circle r="4.5" fill="#ffffff" filter="drop-shadow(0 0 6px #38bdf8)">
          <animateMotion dur="1.4s" repeatCount="indefinite" path="${d}"/>
        </circle>`;

      // Midpoint of quadratic bezier at t=0.5
      const lx = 0.25 * x1 + 0.5 * mx + 0.25 * x2;
      const ly = 0.25 * y1 + 0.5 * ay + 0.25 * y2;
      if (c.label) {
        labelsMarkup += `<div class="beam-label-pill" style="left:${lx}px;top:${ly}px">⚡ ${escapeHtml(c.label)}</div>`;
      }
    });

    svg.innerHTML = svgMarkup;
    labelsBox.innerHTML = labelsMarkup;
  }

  // ---------- API Helpers ----------
  async function postJson(path, body = {}) {
    await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  }

  // ---------- Event Listeners ----------
  const pill = document.getElementById("bubble-pill");
  pill.addEventListener("mousedown", (e) => {
    dragStart = { x: e.screenX, y: e.screenY };
    if (IS_MAC && !e.target.closest(".bubble-exp")) postMac("startDrag");
  });
  pill.addEventListener("click", (e) => {
    if (dragStart && Math.hypot(e.screenX - dragStart.x, e.screenY - dragStart.y) > 6) return;
    setHUDMode("full");
  });

  document.getElementById("drag-header").addEventListener("mousedown", () => postMac("startDrag"));
  document.getElementById("btn-demo").addEventListener("click", () => postJson("/api/demo"));
  document.getElementById("btn-reset").addEventListener("click", () => postJson("/api/reset"));
  document.getElementById("btn-bubble").addEventListener("click", () => setHUDMode("bubble"));
  document.getElementById("btn-clear-logs").addEventListener("click", () => postJson("/api/logs/clear"));

  // Delegate clicks on agent cards (ack / remove)
  document.getElementById("agents-grid").addEventListener("click", async (e) => {
    const ackBtn = e.target.closest("[data-ack]");
    if (ackBtn) {
      await postJson(`/api/agents/${encodeURIComponent(ackBtn.dataset.ack)}/ack`);
      return;
    }
    const rmBtn = e.target.closest("[data-remove]");
    if (rmBtn) {
      await fetch(`${API_BASE}/api/agents/${encodeURIComponent(rmBtn.dataset.remove)}`, {
        method: "DELETE",
      });
    }
  });

  // Log filters
  document.getElementById("log-filters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    state.logFilter = btn.dataset.filter;
    document.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    renderFullHUD();
  });

  // Add Agent Modal
  const modal = document.getElementById("modal-backdrop");
  const openModal = () => {
    modal.classList.remove("hidden");
    postMac("activateForInput");
    document.getElementById("f-name").focus();
  };
  const closeModal = () => modal.classList.add("hidden");

  document.getElementById("btn-add").addEventListener("click", openModal);
  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });

  document.getElementById("color-swatches").addEventListener("click", (e) => {
    const sw = e.target.closest(".swatch");
    if (!sw) return;
    selectedColor = sw.dataset.color;
    document.querySelectorAll(".swatch").forEach((el) => el.classList.remove("active"));
    sw.classList.add("active");
  });

  document.getElementById("add-agent-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const name = String(fd.get("name") || "").trim();
    if (!name) return;
    const rawId = String(fd.get("id") || "").trim();
    const id = rawId || name.toLowerCase().replace(/[^a-z0-9]+/g, "_") || undefined;
    await postJson("/api/agents", {
      id,
      name,
      role: String(fd.get("role") || "AI Specialist").trim(),
      platform: String(fd.get("platform") || "Antigravity").trim(),
      gender: String(fd.get("gender") || "core"),
      color: selectedColor,
      status: "sleeping",
      message: "جاهز لاستقبال المهام",
    });
    e.target.reset();
    closeModal();
  });

  // ---------- SSE Live Connection ----------
  const es = new EventSource(`${API_BASE}/events`);
  es.onopen = () => {
    state.online = true;
    render();
  };
  es.onerror = () => {
    state.online = false;
    render();
  };
  es.addEventListener("snapshot", (e) => {
    const s = JSON.parse(e.data);
    state.agents = s.agents || [];
    state.connections = s.connections || [];
    state.logs = s.logs || [];
    state.online = true;
    render();
  });
  es.addEventListener("agent_upsert", (e) => {
    const a = JSON.parse(e.data);
    const i = state.agents.findIndex((x) => x.id === a.id);
    if (i >= 0) state.agents[i] = a;
    else state.agents.push(a);
    render();
  });
  es.addEventListener("agent_update", (e) => {
    const a = JSON.parse(e.data);
    const i = state.agents.findIndex((x) => x.id === a.id);
    if (i >= 0) state.agents[i] = a;
    else state.agents.push(a);
    render();
  });
  es.addEventListener("agent_remove", (e) => {
    const { id } = JSON.parse(e.data);
    state.agents = state.agents.filter((x) => x.id !== id);
    state.connections = state.connections.filter((c) => c.from !== id && c.to !== id);
    render();
  });
  es.addEventListener("connection", (e) => {
    const c = JSON.parse(e.data);
    state.connections.push(c);
    render();
    setTimeout(() => {
      state.connections = state.connections.filter((x) => x.id !== c.id);
      render();
    }, (c.duration || 5) * 1000);
  });
  es.addEventListener("connections_cleared", () => {
    state.connections = [];
    render();
  });
  es.addEventListener("server_log", (e) => {
    state.logs.unshift(JSON.parse(e.data));
    state.logs = state.logs.slice(0, 120);
    render();
  });
  es.addEventListener("logs_cleared", () => {
    state.logs = [];
    render();
  });

  window.addEventListener("resize", renderBeams);
  document.getElementById("agents-scroll").addEventListener("scroll", renderBeams);
  setHUDMode(mode);
})();
