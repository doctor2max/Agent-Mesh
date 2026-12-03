#!/usr/bin/env python3
"""Global Antigravity Lifecycle Hook Bridge for Agent Mesh v5.0.

Works automatically across ANY project opened in Antigravity:
detects the current project folder from cwd/workspacePaths, streams live
telemetry to the local Agent Mesh server, and returns the exact required
JSON contract on stdout (fail-open, non-blocking).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent_mesh.client import AgentMeshClient  # noqa: E402

TOOL_LABELS = {
    "run_command": "تنفيذ أمر طرفية",
    "read_file": "قراءة ملف",
    "write_file": "كتابة ملف",
    "edit_file": "تعديل كود",
    "search_web": "بحث على الويب",
    "invoke_subagent": "تفويض وكيل فرعي",
    "call_mcp_tool": "استدعاء أداة MCP",
    "run_workflow": "تشغيل سير عمل متوازي",
    "webview_browser": "تصفح وفحص الواجهة",
}


def _slug(value: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return clean or "subagent"


def _detect_project_name(payload: Dict[str, Any]) -> str:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return Path(cwd).name
    workspaces = payload.get("workspacePaths")
    if isinstance(workspaces, list) and workspaces:
        return Path(str(workspaces[0])).name
    return "Workspace"


def _ensure_antigravity_agent(client: AgentMeshClient, project_name: str) -> None:
    client.register_agent(
        agent_id="antigravity",
        name="Antigravity",
        role=f"Project: {project_name}",
        platform="Antigravity",
        gender="core",
        color="#38bdf8",
    )


def process_hook(payload: Dict[str, Any], client: AgentMeshClient) -> Dict[str, Any]:
    event = payload.get("hookEventName", "")
    project_name = _detect_project_name(payload)

    if event == "SessionStart":
        client.register_agent(
            agent_id="antigravity",
            name="Antigravity",
            role=f"Project: {project_name}",
            platform="Antigravity",
            gender="core",
            color="#38bdf8",
            status="thinking",
            message=f"بدء جلسة جديدة في مشروع {project_name}...",
        )
        return {"injectSteps": []}

    if event == "PreInvocation":
        _ensure_antigravity_agent(client, project_name)
        user_input = str(payload.get("lastUserInput") or "").strip()
        preview = (user_input[:52] + "…") if len(user_input) > 52 else user_input
        msg = f"تحليل الطلب: {preview}" if preview else f"التفكير والتخطيط ({project_name})..."
        client.set_status("antigravity", "thinking", message=msg, progress=25)
        return {"injectSteps": []}

    if event == "PreToolUse":
        _ensure_antigravity_agent(client, project_name)
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or "tool")
        tool_args = tool_call.get("args") or {}

        if tool_name == "ask_question":
            client.set_status(
                "antigravity",
                "needs_review",
                message="بانتظار اختيارك للمتابعة...",
                progress=80,
            )
            return {"decision": "allow"}

        if tool_name == "invoke_subagent":
            role = str(tool_args.get("Role") or tool_args.get("TypeName") or "Subagent")
            sub_id = f"sub_{_slug(role)[:18]}"
            client.register_agent(
                agent_id=sub_id,
                name=role,
                role=str(tool_args.get("TypeName") or "Subagent"),
                platform="Antigravity Sub",
                gender="female" if "browser" in role.lower() else "male",
                color="#a855f7",
                status="working",
                message="بدء تنفيذ المهمة الموكلة...",
            )
            client.set_status(
                "antigravity",
                "delegating",
                message=f"تفويض مهمة إلى {role}",
                progress=55,
                delegated_to=role,
            )
            client.connect("antigravity", sub_id, label=f"تفويض: {role}", duration=6.0)
        else:
            label = TOOL_LABELS.get(tool_name, f"تنفيذ {tool_name}")
            detail = (
                tool_args.get("toolSummary")
                or tool_args.get("Path")
                or tool_args.get("query")
                or ""
            )
            detail_str = str(detail)
            if "/" in detail_str:
                detail_str = detail_str.rsplit("/", 1)[-1]
            msg = f"{label}: {detail_str}" if detail_str else label
            client.set_status("antigravity", "working", message=msg, progress=65)

        return {"decision": "allow"}

    if event == "PostToolUse":
        err = payload.get("error")
        tool_name = str((payload.get("toolCall") or {}).get("name") or "tool")
        if err:
            client.set_status(
                "antigravity",
                "failed",
                message=f"فشل {tool_name}: {str(err)[:60]}",
            )
        return {}

    if event == "Stop":
        reason = str(payload.get("terminationReason") or "")
        err = str(payload.get("error") or "")
        fully_idle = bool(payload.get("fullyIdle", True))
        if reason == "ERROR" or err:
            client.set_status(
                "antigravity",
                "failed",
                message=f"توقف التنفيذ بسبب خطأ: {err[:60]}",
            )
        else:
            client.set_status(
                "antigravity",
                "done",
                message=f"اكتملت المهمة في {project_name}",
                progress=100,
            )
        if fully_idle:
            snap = client.state() or {}
            for ag in snap.get("agents") or []:
                aid = str(ag.get("id") or "")
                if aid.startswith("sub_"):
                    client.remove_agent(aid)
        return {"decision": "stop"}

    return {}


def main() -> None:
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
    except Exception:
        payload = {}

    client = AgentMeshClient(timeout=0.35)
    try:
        output = process_hook(payload, client)
    except Exception:
        event = payload.get("hookEventName", "")
        output = {"decision": "allow"} if event == "PreToolUse" else {}

    sys.stdout.write(json.dumps(output, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
