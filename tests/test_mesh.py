"""Comprehensive automated tests for Agent Mesh v5.0 (API, SSE, SDK, MCP, Hooks)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))
sys.path.insert(0, str(ROOT_DIR / "integrations" / "antigravity"))

from agent_mesh.client import AgentMeshClient
from agent_mesh.manager import AgentMeshManager
from agent_mesh.mcp_server import handle_request
from agent_mesh.server import create_server
from agent_mesh.telegram_bot import TelegramNotifier, _format_duration
import hook_bridge


class AgentMeshEndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = AgentMeshManager()
        self.server = create_server("127.0.0.1", 0, self.manager)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = AgentMeshClient(self.base_url)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_static_assets_and_health(self) -> None:
        health = self.client.health()
        self.assertIsNotNone(health)
        self.assertEqual(health["status"], "ok")

        for path in ("/", "/pet", "/css/styles.css", "/js/avatars.js", "/js/app.js"):
            with urllib.request.urlopen(f"{self.base_url}{path}", timeout=2) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 50)

    def test_sdk_lifecycle_and_transfers(self) -> None:
        self.client.register_agent("ag1", "Antigravity", "Orchestrator", "DeepMind", "core", "#38bdf8")
        self.client.register_agent("ag2", "المحلل", "Analyst", "SDK", "female", "#10b981")

        with self.client.task("ag1", "تنفيذ مهمة تجريبية"):
            self.client.connect("ag1", "ag2", label="حزمة بيانات", duration=4.0)

        snap = self.client.state()
        self.assertEqual(snap["metrics"]["total"], 2)
        ag1 = next(a for a in snap["agents"] if a["id"] == "ag1")
        self.assertEqual(ag1["status"], "done")
        self.assertEqual(ag1["tasks_completed"], 1)
        self.assertEqual(len(snap["connections"]), 1)

        self.client.set_status("ag2", "needs_review", "مطلوب اعتماد")
        self.client.ack("ag2")
        snap2 = self.client.state()
        ag2 = next(a for a in snap2["agents"] if a["id"] == "ag2")
        self.assertEqual(ag2["status"], "done")

    def test_sse_stream_pushes_snapshot_and_updates(self) -> None:
        req = urllib.request.Request(f"{self.base_url}/events")
        with urllib.request.urlopen(req, timeout=3) as resp:
            first_line = resp.readline().decode("utf-8").strip()
            self.assertEqual(first_line, "event: snapshot")
            data_line = resp.readline().decode("utf-8").strip()
            self.assertTrue(data_line.startswith("data: "))
            _blank = resp.readline()

            self.client.register_agent("sse_agent", "SSE Agent")
            ev_line = resp.readline().decode("utf-8").strip()
            self.assertEqual(ev_line, "event: agent_upsert")

    def test_mcp_protocol_tools(self) -> None:
        init_res = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, self.client)
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "agent-mesh-hud")

        list_res = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.client)
        tool_names = {t["name"] for t in list_res["result"]["tools"]}
        self.assertIn("mesh_register_agent", tool_names)
        self.assertIn("mesh_transfer_data", tool_names)
        self.assertIn("mesh_get_state", tool_names)

        reg_res = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "mesh_register_agent",
                    "arguments": {"id": "mcp_bot", "name": "MCP Bot", "gender": "core"},
                },
            },
            self.client,
        )
        self.assertFalse(reg_res["result"]["isError"])

        state_res = handle_request(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "mesh_get_state", "arguments": {}}},
            self.client,
        )
        payload = json.loads(state_res["result"]["content"][0]["text"])
        self.assertTrue(any(a["id"] == "mcp_bot" for a in payload["agents"]))

    def test_antigravity_hook_bridge(self) -> None:
        out_start = hook_bridge.process_hook({"hookEventName": "SessionStart"}, self.client)
        self.assertEqual(out_start, {"injectSteps": []})

        out_pre = hook_bridge.process_hook(
            {
                "hookEventName": "PreToolUse",
                "toolCall": {
                    "name": "invoke_subagent",
                    "args": {"Role": "Browser Verifier", "TypeName": "browser"},
                },
            },
            self.client,
        )
        self.assertEqual(out_pre, {"decision": "allow"})

        snap = self.client.state()
        ids = {a["id"] for a in snap["agents"]}
        self.assertIn("antigravity", ids)
        self.assertIn("sub_browser_verifier", ids)
        self.assertEqual(len(snap["connections"]), 1)

        out_stop = hook_bridge.process_hook(
            {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL"},
            self.client,
        )
        self.assertEqual(out_stop, {"decision": "stop"})
        ag = next(a for a in self.client.state()["agents"] if a["id"] == "antigravity")
        self.assertEqual(ag["status"], "done")

    def test_task_timer_and_telegram_formatter(self) -> None:
        self.client.register_agent("timer_bot", "Timer Bot", "Project: Demo")
        self.client.set_status("timer_bot", "working", "جاري البناء...")
        snap_active = self.client.state()
        bot_active = next(a for a in snap_active["agents"] if a["id"] == "timer_bot")
        self.assertIsNotNone(bot_active["task_started_ts"])

        notifier = TelegramNotifier(self.manager, "dummy_token", "12345")
        report = notifier._format_status_report()
        self.assertIn("Timer Bot", report)
        self.assertIn("جاري البناء", report)

        self.client.set_status("timer_bot", "done", "انتهى البناء")
        snap_done = self.client.state()
        bot_done = next(a for a in snap_done["agents"] if a["id"] == "timer_bot")
        self.assertIsNone(bot_done["task_started_ts"])
        self.assertGreaterEqual(bot_done["last_duration_sec"], 1)
        self.assertEqual(_format_duration(75), "1د 15ث")


if __name__ == "__main__":
    unittest.main()
