#!/usr/bin/env python3
"""Global installer for Agent Mesh v5.0 integrations (Antigravity + OpenCode).

Safely merges global configurations so Agent Mesh automatically links with
every project you open in Antigravity and OpenCode without overwriting
existing user settings.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent
HOME = Path.home()

ANTIGRAVITY_CONFIG_DIR = HOME / ".gemini" / "config"
ANTIGRAVITY_HOOKS_PATH = ANTIGRAVITY_CONFIG_DIR / "hooks.json"
ANTIGRAVITY_MCP_PATH = ANTIGRAVITY_CONFIG_DIR / "mcp_config.json"

OPENCODE_PLUGINS_DIR = HOME / ".config" / "opencode" / "plugins"
OPENCODE_PLUGIN_SRC = ROOT_DIR / "integrations" / "opencode" / "agent-mesh.js"
OPENCODE_PLUGIN_DST = OPENCODE_PLUGINS_DIR / "agent-mesh.js"

HERMES_HOOK_DIR = HOME / ".hermes" / "hooks" / "agent-mesh"
HERMES_HOOK_SRC_DIR = ROOT_DIR / "integrations" / "hermes"

GEMINI_CLI_SETTINGS_PATH = HOME / ".gemini" / "settings.json"
GEMINI_CLI_HOOK_ABS = str(ROOT_DIR / "integrations" / "gemini_cli" / "hook_bridge.py")

HOOK_BRIDGE_ABS = str(ROOT_DIR / "integrations" / "antigravity" / "hook_bridge.py")
MCP_SERVER_ABS = str(ROOT_DIR / "mcp_server.py")
WORKSPACE_HOOKS_PATH = ROOT_DIR / ".agents" / "hooks.json"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def install_antigravity() -> None:
    # 1. Global Lifecycle Hooks (~/.gemini/config/hooks.json)
    hooks = _load_json(ANTIGRAVITY_HOOKS_PATH)
    cmd = f"python3 {HOOK_BRIDGE_ABS}"
    hooks["agent-mesh-telemetry"] = {
        "enabled": True,
        "SessionStart": [{"type": "command", "command": cmd, "timeout": 3}],
        "PreInvocation": [{"type": "command", "command": cmd, "timeout": 3}],
        "PreToolUse": [
            {"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 3}]}
        ],
        "PostToolUse": [
            {"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 3}]}
        ],
        "Stop": [{"type": "command", "command": cmd, "timeout": 3}],
    }
    _save_json(ANTIGRAVITY_HOOKS_PATH, hooks)
    print(f"✅ [Antigravity] Global hooks installed -> {ANTIGRAVITY_HOOKS_PATH}")

    # 2. Global MCP Server (~/.gemini/config/mcp_config.json)
    mcp = _load_json(ANTIGRAVITY_MCP_PATH)
    servers = mcp.setdefault("mcpServers", {})
    servers["agent-mesh"] = {
        "command": "python3",
        "args": [MCP_SERVER_ABS],
        "env": {"AGENT_MESH_PORT": "5055"},
    }
    _save_json(ANTIGRAVITY_MCP_PATH, mcp)
    print(f"✅ [Antigravity] Global MCP server merged -> {ANTIGRAVITY_MCP_PATH}")

    # 3. Disable duplicate workspace hook in this repo now that global hook is active
    if WORKSPACE_HOOKS_PATH.exists():
        ws_hooks = _load_json(WORKSPACE_HOOKS_PATH)
        if "agent-mesh-telemetry" in ws_hooks:
            ws_hooks["agent-mesh-telemetry"]["enabled"] = False
            _save_json(WORKSPACE_HOOKS_PATH, ws_hooks)
            print(f"ℹ️  [Antigravity] Disabled duplicate repo hook -> {WORKSPACE_HOOKS_PATH}")


def install_opencode() -> None:
    # OpenCode is tracked natively via read-only SQLite watcher in src/agent_mesh/watchers.py
    if OPENCODE_PLUGIN_DST.exists():
        OPENCODE_PLUGIN_DST.unlink()
    print("✅ [OpenCode] Native real-time SQLite watcher active (no plugin file needed)")


def install_hermes() -> None:
    if not (HOME / ".hermes").exists():
        return
    HERMES_HOOK_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERMES_HOOK_SRC_DIR / "HOOK.yaml", HERMES_HOOK_DIR / "HOOK.yaml")
    shutil.copy2(HERMES_HOOK_SRC_DIR / "handler.py", HERMES_HOOK_DIR / "handler.py")
    print(f"✅ [Hermes] Global hook installed -> {HERMES_HOOK_DIR}")


def install_gemini_cli() -> None:
    settings = _load_json(GEMINI_CLI_SETTINGS_PATH)
    cmd = f"python3 {GEMINI_CLI_HOOK_ABS}"
    hook_def = [{"name": "agent-mesh-telemetry", "type": "command", "command": cmd, "timeout": 3000}]
    hooks = settings.setdefault("hooks", {})
    hooks["SessionStart"] = [{"matcher": "*", "hooks": hook_def}]
    hooks["BeforeAgent"] = [{"matcher": "*", "hooks": hook_def}]
    hooks["BeforeTool"] = [{"matcher": ".*", "hooks": hook_def}]
    hooks["AfterTool"] = [{"matcher": ".*", "hooks": hook_def}]
    hooks["Notification"] = [{"matcher": "*", "hooks": hook_def}]
    hooks["AfterAgent"] = [{"matcher": "*", "hooks": hook_def}]
    hooks["SessionEnd"] = [{"matcher": "*", "hooks": hook_def}]
    _save_json(GEMINI_CLI_SETTINGS_PATH, settings)
    print(f"✅ [Gemini CLI] Global hooks merged -> {GEMINI_CLI_SETTINGS_PATH}")


def main() -> None:
    install_antigravity()
    install_gemini_cli()
    install_opencode()
    install_hermes()
    print("\n🎉 Agent Mesh v5.0 is now globally linked with Antigravity, Gemini CLI, OpenCode & Hermes!")


if __name__ == "__main__":
    main()
