/**
 * Global OpenCode v2 Plugin for Agent Mesh v5.0
 *
 * Compatible with OpenCode v1.18+ (@opencode-ai/plugin v2):
 * exports default { id, setup(ctx) }.
 * Tracks real-time LLM activity across ALL providers (Ollama, OpenCode Go,
 * Anthropic, OpenAI, Gemini, DeepSeek, Copilot, OpenRouter, etc.).
 */

const BASE_URL = (
  process.env.AGENT_MESH_URL ||
  `http://127.0.0.1:${process.env.AGENT_MESH_PORT || "5055"}`
).replace(/\/$/, "");

const HOOK_VERSION = 3;

const IGNORED_URL_PATTERN =
  /(127\.0\.0\.1:5055|localhost:5055|posthog|sentry\.io|telemetry|analytics|models\.dev|registry\.npmjs\.org|github\.com\/.*releases)/i;

const ORIG_FETCH = globalThis.__agentMeshOrigFetch || globalThis.fetch.bind(globalThis);
globalThis.__agentMeshOrigFetch = ORIG_FETCH;

async function postMesh(path, body) {
  try {
    await ORIG_FETCH(`${BASE_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(400),
    });
  } catch {
    // Fail-open when Agent Mesh HUD is offline
  }
}

function getProjectName() {
  try {
    const cwd = process.cwd();
    const parts = cwd.replace(/[\\/]+$/, "").split(/[\\/]/);
    return parts[parts.length - 1] || "Workspace";
  } catch {
    return "Workspace";
  }
}

function extractUrl(input) {
  if (typeof input === "string") return input;
  if (input && typeof input.url === "string") return input.url;
  if (input instanceof URL) return input.href;
  return "";
}

function extractMethod(input, init) {
  const m = init?.method || (input && typeof input === "object" ? input.method : "") || "GET";
  return String(m).toUpperCase();
}

function extractModelFromBody(init) {
  try {
    let text = "";
    if (typeof init?.body === "string") {
      text = init.body;
    } else if (init?.body instanceof Uint8Array || ArrayBuffer.isView(init?.body)) {
      text = new TextDecoder().decode(init.body);
    }
    if (text.startsWith("{")) {
      const parsed = JSON.parse(text);
      if (parsed && typeof parsed.model === "string") return parsed.model;
    }
  } catch {
    // Ignore non-JSON bodies
  }
  return "";
}

function isLikelyLlmRequest(url, method) {
  if (!url || IGNORED_URL_PATTERN.test(url)) return false;
  if (method !== "POST") return false;
  // Ignore OpenCode's own internal loopback API (except Ollama 11434 / LMStudio 1234)
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/i.test(url)) {
    return /:(11434|1234|8000|8080)\b/i.test(url);
  }
  return /^https?:\/\//i.test(url);
}

function createObservedFetch(agentId, fallbackModel = "") {
  let inFlight = 0;
  let doneTimer = null;

  const markBusy = (model) => {
    if (doneTimer) {
      clearTimeout(doneTimer);
      doneTimer = null;
    }
    inFlight += 1;
    const m = model || fallbackModel;
    const label = m ? `يعمل عبر ${m}...` : "يعمل الآن ويولّد الكود...";
    postMesh("/api/agents", {
      id: agentId,
      name: "OpenCode",
      role: m || `Project: ${getProjectName()}`,
      platform: "OpenCode",
      gender: "core",
      color: "#10b981",
      status: "working",
      message: label,
      progress: 65,
    });
  };

  const markDone = (model, ok = true, errMsg = "") => {
    inFlight = Math.max(0, inFlight - 1);
    const m = model || fallbackModel;
    if (!ok) {
      postMesh(`/api/agents/${agentId}/status`, {
        status: "failed",
        message: errMsg ? `خطأ: ${errMsg.slice(0, 55)}` : "تعذر الاتصال بالنموذج",
      });
      return;
    }
    if (inFlight === 0) {
      if (doneTimer) clearTimeout(doneTimer);
      doneTimer = setTimeout(() => {
        if (inFlight === 0) {
          postMesh(`/api/agents/${agentId}/status`, {
            status: "done",
            message: m ? `اكتمل (${m})` : "اكتملت المهمة بنجاح",
            progress: 100,
          });
        }
      }, 1500);
    }
  };

  return async function agentMeshObservedFetch(input, init) {
    const url = extractUrl(input);
    const method = extractMethod(input, init);
    if (!isLikelyLlmRequest(url, method)) {
      return ORIG_FETCH(input, init);
    }

    const model = extractModelFromBody(init) || fallbackModel;
    markBusy(model);

    try {
      const resp = await ORIG_FETCH(input, init);
      if (!resp.ok) {
        markDone(model, false, `HTTP ${resp.status}`);
        return resp;
      }

      if (resp.body && typeof resp.body.tee === "function") {
        try {
          const [clientStream, monitorStream] = resp.body.tee();
          (async () => {
            const reader = monitorStream.getReader();
            try {
              while (true) {
                const { done } = await reader.read();
                if (done) break;
              }
              markDone(model, true);
            } catch {
              markDone(model, true);
            }
          })();
          return new Response(clientStream, {
            status: resp.status,
            statusText: resp.statusText,
            headers: resp.headers,
          });
        } catch {
          markDone(model, true);
          return resp;
        }
      }

      markDone(model, true);
      return resp;
    } catch (err) {
      markDone(model, false, String(err?.message || err));
      throw err;
    }
  };
}

function installGlobalFetchObserver(agentId) {
  if (globalThis.__agentMeshFetchHooked === HOOK_VERSION) return;
  globalThis.__agentMeshFetchHooked = HOOK_VERSION;
  globalThis.fetch = createObservedFetch(agentId);
}

export default {
  id: "agent-mesh",
  async setup(ctx) {
    const agentId = "opencode";
    const projectName = getProjectName();

    installGlobalFetchObserver(agentId);

    await postMesh("/api/agents", {
      id: agentId,
      name: "OpenCode",
      role: `Project: ${projectName}`,
      platform: "OpenCode",
      gender: "core",
      color: "#10b981",
      status: "sleeping",
      message: `متصل بـ OpenCode (${projectName})`,
    });

    // Also attach observer directly to AI SDK provider options.fetch
    if (ctx?.aisdk?.sdk) {
      await ctx.aisdk.sdk(async (input) => {
        const modelLabel = input?.model?.name || input?.model?.id || "";
        if (input?.options && typeof input.options === "object") {
          const baseFetch = input.options.fetch || ORIG_FETCH;
          if (!baseFetch.__agentMeshWrapped) {
            const wrapped = createObservedFetch(agentId, modelLabel);
            wrapped.__agentMeshWrapped = true;
            input.options.fetch = wrapped;
          }
        }
      });
    }

    if (ctx?.aisdk?.language) {
      await ctx.aisdk.language(async (input) => {
        const modelLabel = input?.model?.name || input?.model?.id || "";
        if (modelLabel) {
          await postMesh(`/api/agents/${agentId}/status`, {
            status: "thinking",
            message: `تجهيز النموذج ${modelLabel}...`,
            progress: 25,
          });
        }
      });
    }
  },
};
