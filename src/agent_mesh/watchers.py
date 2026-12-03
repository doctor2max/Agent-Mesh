"""Real-time read-only local watchers for OpenCode and Hermes.

Automatically detects running local AI tools (OpenCode, Hermes), streams
their true live state (thinking / working / done / sleeping / failed) into
AgentMeshManager, and removes their floating buddy when the app is not active.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .manager import AgentMeshManager

OPENCODE_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
HERMES_DB = Path.home() / ".hermes" / "state.db"
HERMES_HEARTBEAT = Path.home() / ".hermes" / "state" / "gateway.heartbeat"
GEMINI_DESKTOP_LOGS = Path.home() / "Library" / "Caches" / "com.google.GeminiMacOS" / "Logs"
CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


def _is_process_running(pattern: str, exclude: Tuple[str, ...] = ()) -> bool:
    try:
        out = subprocess.check_output(
            ["pgrep", "-if", pattern],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.0,
        )
        pids = [line.strip() for line in out.splitlines() if line.strip()]
        if not pids:
            return False
        ps_out = subprocess.check_output(
            ["ps", "-p", ",".join(pids), "-o", "command="],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.0,
        )
        for line in ps_out.splitlines():
            low = line.lower()
            if any(ex.lower() in low for ex in exclude):
                continue
            return True
        return False
    except Exception:
        return False


def _open_ro(db_path: Path) -> Optional[sqlite3.Connection]:
    if not db_path.exists():
        return None
    try:
        return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
    except Exception:
        return None


def _short_dir(path_str: Optional[str]) -> str:
    if not path_str:
        return "OpenCode"
    return Path(path_str.rstrip("/")).name or "OpenCode"


class LocalAppWatchers:
    def __init__(self, manager: AgentMeshManager, interval: float = 0.9) -> None:
        self.manager = manager
        self.interval = interval
        self._stop = threading.Event()
        self._last_state: Dict[str, Tuple[str, str, str]] = {}

    def start(self) -> None:
        t = threading.Thread(target=self._loop, name="agent-mesh-watchers", daemon=True)
        t.start()

    def stop(self) -> None:
        self._stop.set()

    def _emit_if_changed(
        self,
        agent_id: str,
        name: str,
        role: str,
        platform: str,
        color: str,
        status: str,
        message: str,
        progress: Optional[int] = None,
    ) -> None:
        sig = (status, message, role)
        if self._last_state.get(agent_id) == sig and agent_id in self.manager.agents:
            return
        self._last_state[agent_id] = sig
        self.manager.register_agent(
            agent_id=agent_id,
            name=name,
            role=role,
            platform=platform,
            gender="core",
            color=color,
        )
        self.manager.set_status(
            agent_id=agent_id,
            status=status,
            message=message,
            progress=progress,
        )

    def _remove_if_present(self, agent_id: str) -> None:
        self._last_state.pop(agent_id, None)
        if agent_id in self.manager.agents:
            self.manager.remove_agent(agent_id)

    # ---------- OpenCode Watcher ----------
    def _poll_opencode(self) -> None:
        # Match only the actual OpenCode desktop app or interactive CLI, ignoring
        # lingering background crashpad_handler and opencode-pty daemons.
        running = _is_process_running(
            "OpenCode.app/Contents/MacOS/OpenCode|/opencode($| )",
            exclude=("crashpad", "opencode-pty", "opencode-cli serve", "Agent-Mesh"),
        )
        if not running:
            self._remove_if_present("opencode")
            return

        conn = _open_ro(OPENCODE_DB)
        if conn is None:
            self._emit_if_changed(
                "opencode", "OpenCode", "OpenCode", "OpenCode", "#10b981",
                "sleeping", "متصل بـ OpenCode",
            )
            return

        try:
            part_row = conn.execute(
                "SELECT message_id, session_id, type, time_updated, data "
                "FROM session_part ORDER BY time_updated DESC LIMIT 1"
            ).fetchone()
            msg_row = conn.execute(
                "SELECT id, session_id, type, time_updated, data "
                "FROM session_message ORDER BY time_updated DESC LIMIT 1"
            ).fetchone()

            if not msg_row:
                self._emit_if_changed(
                    "opencode", "OpenCode", "OpenCode", "OpenCode", "#10b981",
                    "sleeping", "متصل وجاهز",
                )
                return

            msg_id, ses_id, msg_type, msg_updated_ms, msg_data_raw = msg_row
            msg_data: Dict[str, Any] = json.loads(msg_data_raw) if msg_data_raw else {}

            project_name = "OpenCode"
            try:
                srow = conn.execute(
                    "SELECT directory FROM session WHERE id = ? LIMIT 1", (ses_id,)
                ).fetchone()
                if srow and srow[0]:
                    project_name = _short_dir(srow[0])
            except Exception:
                pass

            model_info = msg_data.get("model") or {}
            model_id = (
                model_info.get("id")
                if isinstance(model_info, dict)
                else str(model_info or "")
            )
            role_label = f"{model_id} · {project_name}" if model_id else f"Project: {project_name}"

            now_ms = time.time() * 1000.0
            part_type = ""
            part_updated_ms = 0
            part_data: Dict[str, Any] = {}
            if part_row and part_row[1] == ses_id:
                _, _, part_type, part_updated_ms, part_data_raw = part_row
                part_data = json.loads(part_data_raw) if part_data_raw else {}

            latest_ms = max(int(msg_updated_ms or 0), int(part_updated_ms or 0))
            age_sec = max(0.0, (now_ms - latest_ms) / 1000.0)

            time_meta = msg_data.get("time") or {}
            completed = bool(time_meta.get("completed"))
            finish_reason = str(msg_data.get("finish") or msg_data.get("finishReason") or "").lower()
            is_tool_loop = finish_reason in ("tool-calls", "tool_calls") or part_type == "tool"
            has_error = bool(msg_data.get("error"))

            if has_error and age_sec < 20:
                status, message, progress = "failed", "حدث خطأ أثناء التنفيذ", None
            elif part_type in ("question", "permission") and age_sec < 120:
                status, message, progress = "needs_review", f"بانتظار موافقتك ({project_name})", 85
            elif (
                part_type == "tool"
                and isinstance(part_data.get("state"), dict)
                and part_data["state"].get("status") in ("pending", "waiting", "permission")
                and age_sec < 120
            ):
                tool_name = str(part_data.get("tool") or part_data.get("name") or "صلاحية")
                status, message, progress = "needs_review", f"موافقة مطلوبة: {tool_name}", 85
            elif (not completed and age_sec < 90) or (is_tool_loop and age_sec < 12.0) or (age_sec < 5.0 and part_type != "step-finish"):
                if msg_type == "user":
                    status, message, progress = "thinking", f"تحليل طلبك ({project_name})...", 25
                elif part_type == "reasoning":
                    status, message, progress = "thinking", f"يفكّر ({model_id or project_name})...", 40
                elif part_type == "tool":
                    tool_name = str(part_data.get("tool") or part_data.get("name") or "أداة")
                    status, message, progress = "working", f"تنفيذ أداة: {tool_name}", 65
                elif part_type == "text":
                    status, message, progress = "working", f"يكتب الإجابة ({model_id or project_name})...", 80
                else:
                    status, message, progress = "working", f"يعمل الآن ({model_id or project_name})...", 60
            elif completed and not is_tool_loop and age_sec < 30:
                status, message, progress = "done", f"اكتملت المهمة ({project_name})", 100
            else:
                status, message, progress = "sleeping", f"جاهز · {project_name}", None

            self._emit_if_changed(
                "opencode", "OpenCode", role_label, "OpenCode", "#10b981",
                status, message, progress,
            )
        except Exception:
            pass
        finally:
            conn.close()

    # ---------- Hermes Watcher ----------
    def _poll_hermes(self) -> None:
        # Interactive Hermes CLI/TUI (excluding background gateway daemon & opengame node)
        cli_alive = _is_process_running(
            "hermes_cli|hermes-agent|/bin/hermes",
            exclude=("gateway run", "opengame", "Agent-Mesh"),
        )

        conn = _open_ro(HERMES_DB)
        row = None
        if conn is not None:
            try:
                row = conn.execute(
                    "SELECT session_id, role, tool_name, timestamp, finish_reason "
                    "FROM messages ORDER BY id DESC LIMIT 1"
                ).fetchone()
            except Exception:
                row = None
            finally:
                conn.close()

        age_sec = max(0.0, time.time() - float(row[3] or 0)) if row else 9999.0
        recently_active = age_sec < 45.0

        # Show Hermes ONLY when interactive CLI/TUI is open OR gateway actively processed a message recently
        if not (cli_alive or recently_active):
            self._remove_if_present("hermes")
            return

        if not row:
            self._emit_if_changed(
                "hermes", "Hermes", "Hermes Agent", "Hermes", "#a855f7",
                "sleeping", "Hermes متصل وجاهز",
            )
            return

        ses_id, role, tool_name, ts, finish_reason = row

        if role == "user" and age_sec < 60:
            status, message, progress = "thinking", "تحليل رسالتك...", 30
        elif (role == "tool" or finish_reason == "tool_calls") and age_sec < 60:
            lbl = f"تنفيذ أداة: {tool_name}" if tool_name else "تنفيذ خطوات وأدوات..."
            status, message, progress = "working", lbl, 65
        elif role == "assistant" and not finish_reason and age_sec < 60:
            status, message, progress = "working", "يكتب الإجابة الآن...", 80
        elif role == "assistant" and finish_reason == "stop" and age_sec < 25:
            status, message, progress = "done", "اكتملت الإجابة بنجاح", 100
        else:
            status, message, progress = "sleeping", "Hermes متصل وجاهز", None

        self._emit_if_changed(
            "hermes", "Hermes", "Hermes Agent", "Hermes", "#a855f7",
            status, message, progress,
        )

    def _poll_antigravity(self) -> None:
        # Match ONLY the main Antigravity.app binary — ignore lingering background
        # 'Antigravity Helper' sidecars (device-hub, compose-preview) and crashpad.
        running = _is_process_running(
            "Antigravity.app/Contents/MacOS/Antigravity$",
            exclude=("Antigravity Helper", "crashpad", "sidecar_sdk", "Agent-Mesh"),
        )
        with self.manager.lock:
            ag_ids = [
                aid
                for aid, ag in self.manager.agents.items()
                if aid == "antigravity"
                or aid.startswith("sub_")
                or "antigravity" in (ag.platform or "").lower()
            ]
        if not running:
            for aid in ag_ids:
                self._remove_if_present(aid)
            return

        # Auto-retire temporary subagent bubbles once parent Antigravity is idle/done
        now = time.time()
        parent = self.manager.agents.get("antigravity")
        parent_idle = parent is None or parent.status in ("done", "sleeping")
        for aid in ag_ids:
            if not aid.startswith("sub_"):
                continue
            sub = self.manager.agents.get(aid)
            if not sub:
                continue
            age = now - float(sub.updated_ts or 0)
            if (sub.status in ("done", "sleeping", "failed") and age > 15.0) or (
                parent_idle and age > 45.0
            ):
                self._remove_if_present(aid)

    def _poll_gemini_cli(self) -> None:
        if "gemini_cli" not in self.manager.agents:
            return
        running = _is_process_running("gemini-cli|/bin/gemini", exclude=("Agent-Mesh", "Antigravity"))
        if not running:
            self._remove_if_present("gemini_cli")

    # ---------- Gemini Desktop (Gemini.app) Watcher ----------
    def _poll_gemini_desktop(self) -> None:
        running = _is_process_running(
            "Gemini.app/Contents/MacOS/Gemini",
            exclude=("crashpad", "GeminiAppLauncher", "Agent-Mesh"),
        )
        if not running:
            self._remove_if_present("gemini_desktop")
            return

        status, message, progress = "sleeping", "Gemini Desktop جاهز", None
        try:
            if GEMINI_DESKTOP_LOGS.exists():
                logs = sorted(
                    GEMINI_DESKTOP_LOGS.glob("diagnostic*.log"),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                if logs:
                    latest = logs[0]
                    with latest.open("rb") as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - 6144))
                        tail = f.read().decode("utf-8", errors="ignore")

                    now_dt = datetime.now()
                    active_age = 9999.0
                    done_age = 9999.0
                    active_label = "يعمل على الرد..."

                    for line in reversed(tail.splitlines()):
                        m = re.match(r"^(\d{8}-\d{6})\.\d+", line)
                        if not m:
                            continue
                        try:
                            ts = datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
                        except ValueError:
                            continue
                        age = max(0.0, (now_dt - ts).total_seconds())
                        if age > 40:
                            break
                        if "removePollingConversation" in line:
                            done_age = min(done_age, age)
                        elif "VideoGenerationPollingServiceImpl" in line or "DownloadGeneratedImage" in line:
                            active_age = min(active_age, age)
                            active_label = "توليد وسائط وصور..."
                        elif (
                            "processSignal" in line
                            or "handleRefreshConversationSignal" in line
                            or "ListConversationTurns" in line
                            or "Stream" in line
                        ):
                            active_age = min(active_age, age)
                            active_label = "يولّد الرد في Gemini..."

                    if active_age < 6.0 and (done_age > active_age):
                        status, message, progress = "working", active_label, 65
                    elif done_age < 20.0 or (6.0 <= active_age < 20.0):
                        status, message, progress = "done", "اكتمل الرد في Gemini", 100
        except Exception:
            pass

        self._emit_if_changed(
            "gemini_desktop",
            "Gemini",
            "Gemini Desktop",
            "Gemini.app",
            "#4f46e5",
            status,
            message,
            progress,
        )

    # ---------- Claude Code CLI Watcher ----------
    def _poll_claude_code(self) -> None:
        running = _is_process_running(
            "/claude($| )|claude-code",
            exclude=("crashpad", "Claude.app", "Agent-Mesh"),
        )
        if not running:
            self._remove_if_present("claude_code")
            return

        status, message, progress = "sleeping", "Claude Code جاهز", None
        role_label = "Claude Code"
        try:
            if CLAUDE_PROJECTS_DIR.exists():
                jsonl_files = sorted(
                    CLAUDE_PROJECTS_DIR.glob("*/*.jsonl"),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                if jsonl_files:
                    latest = jsonl_files[0]
                    age = max(0.0, time.time() - latest.stat().st_mtime)
                    proj_slug = latest.parent.name.split("-")[-1] or "Project"
                    role_label = f"Project: {proj_slug}"
                    with latest.open("rb") as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - 4096))
                        lines = f.read().decode("utf-8", errors="ignore").strip().splitlines()
                    if lines:
                        last_obj = json.loads(lines[-1])
                        msg_type = str(last_obj.get("type") or "")
                        if age < 6.0:
                            if msg_type == "user":
                                status, message, progress = "thinking", "تحليل الطلب...", 30
                            else:
                                status, message, progress = "working", "يعمل ويكتب الكود...", 65
                        elif age < 22.0:
                            status, message, progress = "done", "اكتملت المهمة بنجاح", 100
        except Exception:
            pass

        self._emit_if_changed(
            "claude_code",
            "Claude Code",
            role_label,
            "Anthropic CLI",
            "#f97316",
            status,
            message,
            progress,
        )

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._poll_opencode()
            self._poll_hermes()
            self._poll_antigravity()
            self._poll_gemini_cli()
            self._poll_gemini_desktop()
            self._poll_claude_code()
            self._stop.wait(self.interval)
