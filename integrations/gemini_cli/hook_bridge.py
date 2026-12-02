#!/usr/bin/env python3
"""Global Gemini CLI Lifecycle Hook Bridge for Agent Mesh v5.0.

Wired in ~/.gemini/settings.json under "hooks":
  SessionStart, BeforeAgent, BeforeTool, AfterTool, Notification, AfterAgent, SessionEnd.
Strictly outputs valid JSON ({}) on stdout and never blocks Gemini CLI (0.35s fail-open).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent_mesh.client import AgentMeshClient  # noqa: E402

AGENT_ID = "gemini_cli"


def _project_name(payload: Dict[str, Any]) -> str:
    cwd = payload.get("cwd") or ""
    if isinstance(cwd, str) and cwd.strip():
        return Path(cwd).name or "Gemini"
    return "Gemini"


def process_event(payload: Dict[str, Any], client: AgentMeshClient) -> None:
    event = str(payload.get("hook_event_name") or payload.get("hookEventName") or "")
    proj = _project_name(payload)

    def upsert(status: str, message: str, progress: int | None = None) -> None:
        client.register_agent(
            agent_id=AGENT_ID,
            name="Gemini CLI",
            role=f"Project: {proj}",
            platform="Gemini CLI",
            gender="core",
            color="#6366f1",
            status=status,
            message=message,
        )
        if progress is not None:
            client.set_status(AGENT_ID, status, message=message, progress=progress)

    if event == "SessionStart":
        upsert("sleeping", f"متصل بمشروع {proj}")
    elif event == "BeforeAgent":
        prompt = str(payload.get("prompt") or "").strip()
        preview = (prompt[:44] + "…") if len(prompt) > 44 else prompt
        msg = f"تحليل: {preview}" if preview else f"جاري التفكير ({proj})..."
        upsert("thinking", msg, 25)
    elif event == "BeforeTool":
        tool = str(payload.get("tool_name") or payload.get("toolName") or "أداة")
        upsert("working", f"تنفيذ أداة: {tool}", 65)
    elif event == "AfterTool":
        err = payload.get("error")
        if err:
            upsert("failed", f"خطأ: {str(err)[:55]}")
        else:
            upsert("thinking", f"معالجة النتيجة ({proj})...", 80)
    elif event == "Notification":
        note = str(payload.get("message") or payload.get("notification_type") or "بانتظار موافقتك...")
        upsert("needs_review", note[:60], 85)
    elif event == "AfterAgent":
        upsert("done", f"اكتملت المهمة ({proj})", 100)
    elif event == "SessionEnd":
        client.remove_agent(AGENT_ID)


def main() -> None:
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
    except Exception:
        payload = {}

    client = AgentMeshClient(timeout=0.35)
    try:
        process_event(payload, client)
    except Exception:
        pass

    # Gemini CLI requires clean JSON on stdout
    sys.stdout.write("{}\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
