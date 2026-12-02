"""Thread-safe state manager and SSE pub/sub broker for Agent Mesh."""

from __future__ import annotations

import json
import queue
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Set

from .config import APP_VERSION, MAX_LOGS, VALID_AVATAR_STYLES, VALID_STATUSES
from .models import Agent, Connection, LogEntry, now_hms


class AgentMeshManager:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.agents: Dict[str, Agent] = {}
        self.connections: List[Connection] = []
        self.logs: List[LogEntry] = []
        self.subscribers: Set[queue.Queue[str]] = set()
        self.started_at: float = time.time()

    # ---------- SSE Pub/Sub ----------
    def subscribe(self) -> queue.Queue[str]:
        q: queue.Queue[str] = queue.Queue(maxsize=250)
        with self.lock:
            self.subscribers.add(q)
        return q

    def unsubscribe(self, q: queue.Queue[str]) -> None:
        with self.lock:
            self.subscribers.discard(q)

    def broadcast(self, event_name: str, payload: Any) -> None:
        frame = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        with self.lock:
            dead: List[queue.Queue[str]] = []
            for q in list(self.subscribers):
                try:
                    q.put_nowait(frame)
                except queue.Full:
                    dead.append(q)
            for q in dead:
                self.subscribers.discard(q)

    # ---------- State Snapshot ----------
    def get_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            now_ts = time.time()
            self.connections = [c for c in self.connections if c.expires_at > now_ts]
            agents_list = [a.to_dict() for a in self.agents.values()]
            active_count = sum(
                1 for a in self.agents.values() if a.status in ("working", "thinking", "delegating")
            )
            alerts_count = sum(
                1 for a in self.agents.values() if a.status in ("needs_review", "failed")
            )
            return {
                "version": APP_VERSION,
                "agents": agents_list,
                "connections": [c.to_dict() for c in self.connections],
                "logs": [entry.to_dict() for entry in self.logs],
                "metrics": {
                    "total": len(agents_list),
                    "active": active_count,
                    "alerts": alerts_count,
                    "subscribers": len(self.subscribers),
                    "uptime_sec": int(now_ts - self.started_at),
                },
                "server_time": now_hms(),
            }

    # ---------- Agent Operations ----------
    def register_agent(
        self,
        agent_id: Optional[str],
        name: str,
        role: str = "AI Agent",
        platform: str = "Custom",
        gender: str = "male",
        color: str = "#38bdf8",
    ) -> Agent:
        with self.lock:
            existing = self.agents.get(str(agent_id)) if agent_id else None
            if existing:
                existing.name = name or existing.name
                existing.role = role or existing.role
                existing.platform = platform or existing.platform
                if gender in VALID_AVATAR_STYLES:
                    existing.gender = gender
                existing.color = color or existing.color
                existing.updated_at = now_hms()
                existing.updated_ts = time.time()
                agent = existing
            else:
                agent = Agent(
                    id=str(agent_id) if agent_id else "",
                    name=name,
                    role=role,
                    platform=platform,
                    gender=gender,
                    color=color,
                )
                self.agents[agent.id] = agent
            payload = agent.to_dict()
        self.broadcast("agent_upsert", payload)
        return agent

    # Backward-compatible alias from Developer Guide v3.5
    def create_agent(
        self,
        name: str,
        role: str = "AI Agent",
        gender: str = "male",
        color: str = "#38bdf8",
        agent_id: Optional[str] = None,
        platform: str = "Custom",
    ) -> Agent:
        return self.register_agent(
            agent_id=agent_id,
            name=name,
            role=role,
            platform=platform,
            gender=gender,
            color=color,
        )

    def remove_agent(self, agent_id: str) -> bool:
        key = str(agent_id)
        with self.lock:
            removed = self.agents.pop(key, None)
            if removed:
                self.connections = [
                    c for c in self.connections if c.source_id != key and c.target_id != key
                ]
        if removed:
            self.broadcast("agent_remove", {"id": key})
            self.log(f"تمت إزالة الوكيل {removed.name}", "info", agent_id=key)
            return True
        return False

    def set_status(
        self,
        agent_id: str,
        status: str,
        message: str = "",
        progress: Optional[int] = None,
        delegated_to: Optional[str] = None,
    ) -> Agent:
        normalized = str(status).lower().strip()
        if normalized not in VALID_STATUSES:
            raise ValueError(
                f"Invalid status '{normalized}'. Valid: {sorted(VALID_STATUSES)}"
            )
        if progress is not None:
            progress = max(0, min(100, int(progress)))

        key = str(agent_id)
        with self.lock:
            agent = self.agents.get(key)
            if not agent:
                agent = self.register_agent(
                    agent_id=key,
                    name=key,
                    role="External Agent",
                    platform="API",
                )
            prev_status = agent.status
            now = time.time()
            active_set = ("working", "thinking", "delegating")
            if normalized in active_set and prev_status not in active_set and agent.task_started_ts is None:
                agent.task_started_ts = now
            elif normalized == "done":
                if prev_status != "done":
                    agent.tasks_completed += 1
                if agent.task_started_ts is not None:
                    agent.last_duration_sec = max(1, int(now - agent.task_started_ts))
                    agent.task_started_ts = None
            elif normalized == "sleeping":
                agent.task_started_ts = None

            agent.status = normalized
            agent.message = message or ""
            agent.progress = progress
            agent.delegated_to = delegated_to
            agent.updated_at = now_hms()
            agent.updated_ts = now
            data = agent.to_dict()

        self.broadcast("agent_update", data)
        if message:
            log_type = (
                "error"
                if normalized == "failed"
                else "warning"
                if normalized == "needs_review"
                else "success"
                if normalized == "done"
                else "info"
            )
            self.log(f"[{agent.name}] {message}", log_type, agent_id=agent.id)
        return agent

    def acknowledge_review(self, agent_id: str) -> Optional[Agent]:
        key = str(agent_id)
        with self.lock:
            agent = self.agents.get(key)
            if not agent:
                return None
            now = time.time()
            if agent.task_started_ts is not None:
                agent.last_duration_sec = max(1, int(now - agent.task_started_ts))
                agent.task_started_ts = None
            agent.status = "done"
            agent.message = "تمت المراجعة والاعتماد بنجاح"
            agent.progress = 100
            agent.delegated_to = None
            agent.tasks_completed += 1
            agent.updated_at = now_hms()
            agent.updated_ts = now
            data = agent.to_dict()
        self.broadcast("agent_update", data)
        self.log(f"تمت مراجعة تنبيه الوكيل {agent.name}", "success", agent_id=agent.id)
        return agent

    def connect_visual(
        self,
        source_id: str,
        target_id: str,
        label: str = "نقل بيانات",
        duration: float = 5.0,
    ) -> Dict[str, Any]:
        src = str(source_id)
        dst = str(target_id)
        with self.lock:
            if src not in self.agents:
                self.register_agent(src, src, "External Agent", "API")
            if dst not in self.agents:
                self.register_agent(dst, dst, "External Agent", "API")
            conn = Connection(
                source_id=src,
                target_id=dst,
                label=label or "نقل بيانات",
                duration=float(duration),
            )
            self.connections.append(conn)
            src_name = self.agents[src].name
            dst_name = self.agents[dst].name
            payload = conn.to_dict(include_duration=True)
        self.broadcast("connection", payload)
        self.log(f"{src_name} ⇄ {dst_name}: {conn.label}", "transfer", agent_id=src)
        return payload

    def log(self, text: str, msg_type: str = "info", agent_id: Optional[str] = None) -> Dict[str, Any]:
        entry = LogEntry(text=text, type=msg_type, agent_id=agent_id)
        with self.lock:
            self.logs.insert(0, entry)
            self.logs = self.logs[:MAX_LOGS]
        payload = entry.to_dict()
        self.broadcast("server_log", payload)
        return payload

    def clear_logs(self) -> None:
        with self.lock:
            self.logs.clear()
        self.broadcast("logs_cleared", {})

    def reset_all(self) -> None:
        with self.lock:
            ids = list(self.agents.keys())
            self.connections.clear()
        for aid in ids:
            self.set_status(aid, "sleeping", "")
        self.broadcast("connections_cleared", {})
        self.log("تمت إعادة جميع الوكلاء إلى وضع الاستعداد", "info")

    @contextmanager
    def task(self, agent_id: str, message: str = "يعمل على مهمة...") -> Iterator[Optional[Agent]]:
        self.set_status(agent_id, "working", message=message)
        try:
            yield self.agents.get(str(agent_id))
        except Exception as exc:
            self.set_status(agent_id, "failed", message=f"خطأ: {exc}")
            raise
        else:
            self.set_status(agent_id, "done", message="اكتملت المهمة بنجاح", progress=100)


mesh = AgentMeshManager()
