"""Model Context Protocol (MCP) stdio server for Agent Mesh v5.0."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, Optional

from .client import AgentMeshClient
from .config import APP_VERSION

TOOLS = [
    {
        "name": "mesh_register_agent",
        "description": "Register or update a virtual AI agent on the floating Agent Mesh HUD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Unique agent identifier"},
                "name": {"type": "string", "description": "Display name shown on card"},
                "role": {"type": "string", "description": "Agent specialty/role"},
                "platform": {"type": "string", "description": "Origin platform (e.g. Antigravity, MCP)"},
                "gender": {"type": "string", "enum": ["male", "female", "core"]},
                "color": {"type": "string", "description": "Hex accent color (e.g. #38bdf8)"},
            },
            "required": ["id", "name"],
        },
    },
    {
        "name": "mesh_set_status",
        "description": "Update an AI agent live status, message, and progress on the Agent Mesh HUD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string"},
                "status": {
                    "type": "string",
                    "enum": [
                        "sleeping",
                        "working",
                        "thinking",
                        "delegating",
                        "done",
                        "needs_review",
                        "failed",
                    ],
                },
                "message": {"type": "string"},
                "progress": {"type": "integer", "minimum": 0, "maximum": 100},
                "delegated_to": {"type": "string"},
            },
            "required": ["agent_id", "status"],
        },
    },
    {
        "name": "mesh_transfer_data",
        "description": "Animate a glowing live data-transfer beam between two agents on the HUD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_agent": {"type": "string"},
                "to_agent": {"type": "string"},
                "label": {"type": "string"},
                "duration": {"type": "number"},
            },
            "required": ["from_agent", "to_agent"],
        },
    },
    {
        "name": "mesh_log",
        "description": "Push a structured log message into the Agent Mesh live terminal panel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "type": {
                    "type": "string",
                    "enum": ["info", "success", "warning", "error", "transfer"],
                },
                "agent_id": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "mesh_get_state",
        "description": "Inspect the current live snapshot of all agents, transfers, and metrics.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "mesh_remove_agent",
        "description": "Remove an agent card from the Agent Mesh HUD.",
        "inputSchema": {
            "type": "object",
            "properties": {"agent_id": {"type": "string"}},
            "required": ["agent_id"],
        },
    },
]


def handle_request(req: Dict[str, Any], client: AgentMeshClient) -> Optional[Dict[str, Any]]:
    rid = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "agent-mesh-hud", "version": APP_VERSION},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "mesh_register_agent":
            res = client.register_agent(
                agent_id=args["id"],
                name=args["name"],
                role=args.get("role", "AI Agent"),
                platform=args.get("platform", "MCP"),
                gender=args.get("gender", "core"),
                color=args.get("color", "#38bdf8"),
            )
        elif name == "mesh_set_status":
            res = client.set_status(
                agent_id=args["agent_id"],
                status=args["status"],
                message=args.get("message", ""),
                progress=args.get("progress"),
                delegated_to=args.get("delegated_to"),
            )
        elif name == "mesh_transfer_data":
            res = client.connect(
                from_agent=args["from_agent"],
                to_agent=args["to_agent"],
                label=args.get("label", "إرسال بيانات"),
                duration=float(args.get("duration", 5.0)),
            )
        elif name == "mesh_log":
            res = client.log(
                text=args["text"],
                msg_type=args.get("type", "info"),
                agent_id=args.get("agent_id"),
            )
        elif name == "mesh_get_state":
            res = client.state()
            if res is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(res, ensure_ascii=False, indent=2),
                            }
                        ]
                    },
                }
        elif name == "mesh_remove_agent":
            res = client.remove_agent(args["agent_id"])
        else:
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"},
            }

        txt = (
            f"Updated Agent Mesh HUD ({name})."
            if res is not None
            else f"Agent Mesh server unreachable at {client.base_url}"
        )
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"content": [{"type": "text", "text": txt}], "isError": res is None},
        }

    if rid is not None:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def main() -> None:
    client = AgentMeshClient()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle_request(json.loads(line), client)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            sys.stdout.write(
                json.dumps(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}},
                    ensure_ascii=False,
                )
                + "\n"
            )
            sys.stdout.flush()


if __name__ == "__main__":
    main()
