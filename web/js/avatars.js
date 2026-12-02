/* Rich Animated SVG Avatars for Agent Mesh v5.0 */
window.AgentAvatars = (function () {
  function escapeXml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function statusOverlay(status, accent, icon) {
    if (status === "working") {
      return `
        <g class="av-work">
          <rect x="20" y="64" width="60" height="22" rx="5" fill="#071326" stroke="${accent}" stroke-width="1.5"/>
          <rect x="26" y="70" width="24" height="2.6" rx="1.3" fill="${accent}">
            <animate attributeName="width" values="14;32;22;36;14" dur="1.4s" repeatCount="indefinite"/>
          </rect>
          <rect x="26" y="76" width="38" height="2.2" rx="1.1" fill="#38bdf8" opacity="0.7"/>
          <circle cx="72" cy="72" r="2.2" fill="#34d399">
            <animate attributeName="opacity" values="1;0.2;1" dur="0.7s" repeatCount="indefinite"/>
          </circle>
        </g>`;
    }
    if (status === "thinking") {
      return `
        <g>
          <circle cx="80" cy="20" r="4" fill="${accent}" opacity="0.85">
            <animate attributeName="cy" values="22;16;22" dur="1.6s" repeatCount="indefinite"/>
          </circle>
          <circle cx="88" cy="12" r="2.6" fill="#a78bfa" opacity="0.75">
            <animate attributeName="cy" values="14;9;14" dur="1.9s" repeatCount="indefinite"/>
          </circle>
          <circle cx="73" cy="27" r="2.2" fill="#e0f2fe" opacity="0.7"/>
        </g>`;
    }
    if (status === "delegating") {
      return `
        <g>
          <path d="M76 26 Q86 20 82 10" fill="none" stroke="${accent}" stroke-width="1.8" stroke-linecap="round">
            <animate attributeName="opacity" values="0.2;1;0.2" dur="1s" repeatCount="indefinite"/>
          </path>
          <path d="M81 30 Q94 21 89 8" fill="none" stroke="#38bdf8" stroke-width="1.4" stroke-linecap="round">
            <animate attributeName="opacity" values="0.1;0.9;0.1" dur="1s" begin="0.3s" repeatCount="indefinite"/>
          </path>
        </g>`;
    }
    if (status === "sleeping") {
      return `
        <text x="76" y="22" font-size="11" font-weight="700" fill="#818cf8" opacity="0.85">Z
          <animate attributeName="y" values="24;16;24" dur="2.6s" repeatCount="indefinite"/>
          <animate attributeName="opacity" values="0.3;0.95;0.3" dur="2.6s" repeatCount="indefinite"/>
        </text>
        <text x="84" y="14" font-size="8.5" font-weight="700" fill="#a78bfa" opacity="0.7">z
          <animate attributeName="y" values="16;10;16" dur="2.6s" begin="0.5s" repeatCount="indefinite"/>
        </text>`;
    }
    return `
      <g>
        <circle cx="80" cy="18" r="11" fill="${accent}2a" stroke="${accent}" stroke-width="1.5"/>
        <text x="80" y="22" font-size="11" fill="#fff" text-anchor="middle">${escapeXml(icon)}</text>
      </g>`;
  }

  function renderCoreAvatar(agent, meta) {
    const c = agent.color || "#38bdf8";
    const sc = meta.c;
    const active = ["working", "thinking", "delegating"].includes(agent.status);
    return `
      <svg width="92" height="90" viewBox="0 0 100 92">
        <defs>
          <radialGradient id="coreGrad-${escapeXml(agent.id)}" cx="40%" cy="35%" r="65%">
            <stop offset="0%" stop-color="#f8fafc"/>
            <stop offset="35%" stop-color="${c}"/>
            <stop offset="100%" stop-color="#0f172a"/>
          </radialGradient>
        </defs>
        <g class="${active ? "av-float" : ""}">
          <ellipse cx="50" cy="44" rx="34" ry="13" fill="none" stroke="${sc}" stroke-width="1.4" opacity="0.55" transform="rotate(-22 50 44)"/>
          <ellipse cx="50" cy="44" rx="34" ry="13" fill="none" stroke="${c}" stroke-width="1.4" opacity="0.65" transform="rotate(22 50 44)"/>
          <g class="${active ? "av-spin" : ""}">
            <circle cx="82" cy="36" r="3.2" fill="${sc}"/>
            <circle cx="18" cy="52" r="2.6" fill="#a78bfa"/>
          </g>
          <circle cx="50" cy="44" r="21" fill="${sc}22" class="${active ? "av-pulse" : ""}"/>
          <circle cx="50" cy="44" r="17" fill="url(#coreGrad-${escapeXml(agent.id)})" stroke="${sc}" stroke-width="1.6"/>
          <path d="M42 44 L48 38 L58 44 L48 50 Z" fill="#ffffff" opacity="0.9"/>
        </g>
        ${statusOverlay(agent.status, sc, meta.i)}
      </svg>`;
  }

  function renderHumanoidAvatar(agent, meta) {
    const st = agent.status || "sleeping";
    const c = agent.color || "#6366f1";
    const sc = meta.c;
    const isFemale = agent.gender === "female";
    const hair = isFemale ? "#1e1b4b" : "#172554";
    const skin = "#fde2b8";
    const active = ["working", "thinking", "delegating"].includes(st);

    const longHair = isFemale
      ? `<path d="M25 22 Q15 42 19 62 Q23 68 30 64 Z" fill="${hair}"/>
         <path d="M75 22 Q85 42 81 62 Q77 68 70 64 Z" fill="${hair}"/>`
      : "";

    const eyes =
      st === "sleeping"
        ? `<path d="M37 36 Q42 32 47 36" stroke="#78350f" stroke-width="2" stroke-linecap="round" fill="none"/>
           <path d="M53 36 Q58 32 63 36" stroke="#78350f" stroke-width="2" stroke-linecap="round" fill="none"/>`
        : `<rect x="33" y="29" width="34" height="10" rx="5" fill="#0f172a" opacity="0.88" stroke="${sc}" stroke-width="1.2"/>
           <circle cx="42" cy="34" r="2.6" fill="${sc}"/>
           <circle cx="58" cy="34" r="2.6" fill="${sc}"/>
           <path d="M44 44 Q50 48 56 44" stroke="#b45309" stroke-width="1.8" stroke-linecap="round" fill="none"/>`;

    return `
      <svg width="92" height="90" viewBox="0 0 100 92">
        <g class="${active ? "av-float" : ""}">
          <circle cx="50" cy="40" r="30" fill="${sc}14" stroke="${sc}44" stroke-width="1" stroke-dasharray="4 4"/>
          ${longHair}
          <rect x="32" y="52" width="36" height="28" rx="13" fill="${c}" stroke="rgba(255,255,255,0.18)" stroke-width="1"/>
          <path d="M44 52 L50 61 L56 52" fill="#0f172a" opacity="0.45"/>
          <ellipse cx="50" cy="27" rx="22" ry="19" fill="${hair}"/>
          <circle cx="50" cy="35" r="17.5" fill="${skin}"/>
          <path d="M32 30 Q36 16 50 16 Q64 16 68 30 Q60 22 50 22 Q40 22 32 30 Z" fill="${hair}"/>
          ${eyes}
        </g>
        ${statusOverlay(st, sc, meta.i)}
      </svg>`;
  }

  function render(agent, meta) {
    if (agent.gender === "core") {
      return renderCoreAvatar(agent, meta);
    }
    return renderHumanoidAvatar(agent, meta);
  }

  return { render };
})();
