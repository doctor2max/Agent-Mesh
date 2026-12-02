---
name: agent-mesh
description: >-
  Control and stream real-time multi-agent telemetry to the Agent Mesh v5.0
  Cyber-Glass HUD and macOS floating bubble via MCP, REST API, or Python SDK.
---

# Agent Mesh v5.0 Integration Skill

Use this skill when the user wants to visualize live AI agent states, subagent delegations, or data transfers on the Agent Mesh HUD (`http://127.0.0.1:5055`).

## Automatic Telemetry (Lifecycle Hooks)

This workspace includes `.agents/hooks.json` wired to `integrations/antigravity/hook_bridge.py`. Whenever the Agent Mesh server is running (`python3 app.py` or `./start_bubble.sh`), Antigravity automatically updates its card on the HUD across `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, and `Stop` — including live transfer beams when delegating to subagents.

## Manual Control via REST API

- Health check: `GET http://127.0.0.1:5055/api/health`
- Register agent: `POST http://127.0.0.1:5055/api/agents`
  `{"id":"analyst","name":"محلل البيانات","role":"Data Core","platform":"Antigravity","gender":"core","color":"#38bdf8"}`
- Update status: `POST http://127.0.0.1:5055/api/agents/<id>/status`
  `{"status":"working","message":"تحليل النتائج...","progress":70}`
- Animate data transfer: `POST http://127.0.0.1:5055/api/connect`
  `{"from":"antigravity","to":"analyst","label":"حزمة البيانات","duration":5}`
- Acknowledge alert: `POST http://127.0.0.1:5055/api/agents/<id>/ack`

## Manual Control via MCP Server

Configure `mcp_server.py` in `~/.gemini/config/mcp_config.json` (see `integrations/antigravity/mcp_config.example.json`) to expose:
`mesh_register_agent`, `mesh_set_status`, `mesh_transfer_data`, `mesh_log`, `mesh_get_state`, and `mesh_remove_agent`.
