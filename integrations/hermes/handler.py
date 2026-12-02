"""Global Hermes Hook for Agent Mesh v5.0.

Installed at ~/.hermes/hooks/agent-mesh/handler.py.
Fail-open (0.35s timeout): never blocks Hermes if Agent Mesh HUD is offline.
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from typing import Any, Dict

BASE_URL = (
    os.getenv("AGENT_MESH_URL")
    or f"http://127.0.0.1:{os.getenv('AGENT_MESH_PORT', '5055')}"
).rstrip("/")


def _post_sync(path: str, payload: Dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=0.35):
            pass
    except Exception:
        pass


async def _post(path: str, payload: Dict[str, Any]) -> None:
    await asyncio.to_thread(_post_sync, path, payload)


async def handle(event_type: str, context: Dict[str, Any]) -> None:
    ctx = context or {}
    platform = str(ctx.get("platform") or "Hermes").capitalize()
    msg_preview = str(ctx.get("message") or "").strip()
    if len(msg_preview) > 48:
        msg_preview = msg_preview[:48] + "…"

    def upsert(status: str, message: str, progress: int | None = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "id": "hermes",
            "name": "Hermes",
            "role": f"Gateway · {platform}",
            "platform": "Hermes",
            "gender": "core",
            "color": "#a855f7",
            "status": status,
            "message": message,
        }
        if progress is not None:
            body["progress"] = progress
        return body

    if event_type == "gateway:startup":
        await _post("/api/agents", upsert("sleeping", "بوابة Hermes جاهزة"))
    elif event_type == "session:start":
        await _post("/api/agents", upsert("thinking", f"بدء جلسة جديدة ({platform})...", 20))
    elif event_type == "agent:start":
        text = f"تحليل: {msg_preview}" if msg_preview else f"يعمل على طلب ({platform})..."
        await _post("/api/agents", upsert("thinking", text, 30))
    elif event_type == "agent:step":
        await _post("/api/agents", upsert("working", f"تنفيذ خطوة وأدوات ({platform})...", 65))
    elif event_type == "agent:end":
        await _post("/api/agents", upsert("done", f"اكتملت الإجابة ({platform})", 100))
    elif event_type == "session:end":
        await _post("/api/agents", upsert("sleeping", "انتهت الجلسة"))
