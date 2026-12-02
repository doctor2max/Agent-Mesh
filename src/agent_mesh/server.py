"""HTTP REST API, Static Web Server, and SSE Event Stream for Agent Mesh."""

from __future__ import annotations

import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import unquote, urlparse

from .config import APP_VERSION, CONTENT_TYPES, HOST, PORT, WEB_DIR
from .demo import initialize_default_agents, run_demo_scenario
from .manager import AgentMeshManager, mesh as default_mesh
from .telegram_bot import send_test_telegram, start_optional_telegram_bot
from .watchers import LocalAppWatchers


def create_handler(manager: AgentMeshManager):
    """Factory binding a specific AgentMeshManager instance to the HTTP handler."""

    class MeshRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, rel_path: str) -> bool:
            target = (WEB_DIR / rel_path.lstrip("/")).resolve()
            try:
                target.relative_to(WEB_DIR.resolve())
            except ValueError:
                return False
            if not target.is_file():
                return False
            content = target.read_bytes()
            ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
            self.send_response(200)
            self._send_cors_headers()
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return True

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                if not self._send_static("index.html"):
                    self._send_json({"error": "web/index.html not found"}, 404)
                return

            if path in ("/pet", "/pet.html"):
                if not self._send_static("pet.html"):
                    self._send_json({"error": "web/pet.html not found"}, 404)
                return

            if path.startswith(("/css/", "/js/", "/assets/")):
                if self._send_static(path):
                    return
                self._send_json({"error": "Asset not found"}, 404)
                return

            if path == "/api/state":
                self._send_json(manager.get_snapshot())
                return

            if path == "/api/health":
                self._send_json(
                    {
                        "status": "ok",
                        "version": APP_VERSION,
                        "agents": len(manager.agents),
                    }
                )
                return

            if path == "/events":
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()

                q = manager.subscribe()
                try:
                    snapshot = manager.get_snapshot()
                    init_frame = (
                        f"event: snapshot\ndata: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                    )
                    self.wfile.write(init_frame.encode("utf-8"))
                    self.wfile.flush()

                    while True:
                        try:
                            frame = q.get(timeout=15)
                            self.wfile.write(frame.encode("utf-8"))
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": heartbeat\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    manager.unsubscribe(q)
                return

            self._send_json({"error": "Not found"}, 404)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json({"error": f"Invalid JSON: {exc}"}, 400)
                return

            if path == "/api/agents":
                agent = manager.register_agent(
                    agent_id=body.get("id") or body.get("agent_id"),
                    name=body.get("name", "وكيل جديد"),
                    role=body.get("role", "AI Agent"),
                    platform=body.get("platform", "External"),
                    gender=body.get("gender", "male"),
                    color=body.get("color", "#38bdf8"),
                )
                if body.get("status"):
                    try:
                        manager.set_status(
                            agent.id,
                            body["status"],
                            message=body.get("message", ""),
                            progress=body.get("progress"),
                            delegated_to=body.get("delegated_to"),
                        )
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, 400)
                        return
                self._send_json({"ok": True, "agent": agent.to_dict()}, 201)
                return

            if path.startswith("/api/agents/") and path.endswith("/status"):
                agent_id = unquote(path[len("/api/agents/") : -len("/status")].strip("/"))
                try:
                    agent = manager.set_status(
                        agent_id=agent_id,
                        status=body.get("status", "working"),
                        message=body.get("message", ""),
                        progress=body.get("progress"),
                        delegated_to=body.get("delegated_to"),
                    )
                    self._send_json({"ok": True, "agent": agent.to_dict()})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path.startswith("/api/agents/") and path.endswith("/ack"):
                agent_id = unquote(path[len("/api/agents/") : -len("/ack")].strip("/"))
                agent = manager.acknowledge_review(agent_id)
                if not agent:
                    self._send_json({"error": "Agent not found"}, 404)
                    return
                self._send_json({"ok": True, "agent": agent.to_dict()})
                return

            if path == "/api/connect":
                src = body.get("from") or body.get("source_id")
                dst = body.get("to") or body.get("target_id")
                if not src or not dst:
                    self._send_json(
                        {"error": "Both 'from' and 'to' agent IDs are required"}, 400
                    )
                    return
                conn = manager.connect_visual(
                    source_id=src,
                    target_id=dst,
                    label=body.get("label") or body.get("message") or "نقل بيانات",
                    duration=float(body.get("duration", 5.0)),
                )
                self._send_json({"ok": True, "connection": conn})
                return

            if path == "/api/log":
                entry = manager.log(
                    text=body.get("text", ""),
                    msg_type=body.get("type", "info"),
                    agent_id=body.get("agent_id"),
                )
                self._send_json({"ok": True, "log": entry})
                return

            if path == "/api/logs/clear":
                manager.clear_logs()
                self._send_json({"ok": True})
                return

            if path == "/api/demo":
                threading.Thread(target=run_demo_scenario, args=(manager,), daemon=True).start()
                self._send_json({"ok": True, "message": "Demo started"})
                return

            if path == "/api/reset":
                manager.reset_all()
                self._send_json({"ok": True})
                return

            if path == "/api/telegram/test":
                res = send_test_telegram(manager)
                self._send_json(res, 200 if res.get("ok") else 400)
                return

            self._send_json({"error": "Not found"}, 404)

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/agents/"):
                agent_id = unquote(path[len("/api/agents/") :].strip("/"))
                if manager.remove_agent(agent_id):
                    self._send_json({"ok": True})
                else:
                    self._send_json({"error": "Agent not found"}, 404)
                return
            self._send_json({"error": "Not found"}, 404)

    return MeshRequestHandler


def create_server(
    host: str = HOST,
    port: int = PORT,
    manager: AgentMeshManager = default_mesh,
) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), create_handler(manager))


def main() -> None:
    default_mesh.log(
        f"النظام جاهز (v{APP_VERSION}) — مراقبة تلقائية لـ Antigravity و OpenCode و Hermes",
        "success",
    )
    watchers = LocalAppWatchers(default_mesh)
    watchers.start()
    start_optional_telegram_bot(default_mesh)
    server = create_server(HOST, PORT, default_mesh)
    print(f"\n🌐 [Agent Mesh v{APP_VERSION}] Running at http://{HOST}:{PORT}")
    print(f"📡 [API] POST http://{HOST}:{PORT}/api/agents/<id>/status")
    print(f"🔄 [SSE] GET  http://{HOST}:{PORT}/events\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Shutting down Agent Mesh...")
        server.shutdown()


if __name__ == "__main__":
    main()
