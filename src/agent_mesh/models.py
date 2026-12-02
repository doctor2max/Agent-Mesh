"""Data models for Agent Mesh entities."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

from .config import VALID_AVATAR_STYLES


def now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


@dataclass
class Agent:
    name: str
    role: str = "AI Agent"
    platform: str = "Custom"
    gender: str = "male"
    color: str = "#38bdf8"
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    status: str = "sleeping"
    message: str = ""
    progress: Optional[int] = None
    delegated_to: Optional[str] = None
    tasks_completed: int = 0
    task_started_ts: Optional[float] = None
    last_duration_sec: Optional[int] = None
    updated_at: str = field(default_factory=now_hms)
    updated_ts: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        self.id = str(self.id) if self.id else str(uuid.uuid4())[:8]
        if self.gender not in VALID_AVATAR_STYLES:
            self.gender = "male"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "platform": self.platform,
            "gender": self.gender,
            "color": self.color,
            "status": self.status,
            "message": self.message,
            "progress": self.progress,
            "delegated_to": self.delegated_to,
            "tasks_completed": self.tasks_completed,
            "task_started_ts": self.task_started_ts,
            "last_duration_sec": self.last_duration_sec,
            "updated_at": self.updated_at,
            "updated_ts": self.updated_ts,
        }


@dataclass
class Connection:
    source_id: str
    target_id: str
    label: str = "نقل بيانات"
    duration: float = 5.0
    id: str = field(default_factory=lambda: f"conn-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}")
    expires_at: float = field(default=0.0)

    def __post_init__(self) -> None:
        if self.expires_at <= 0.0:
            self.expires_at = time.time() + float(self.duration)

    def to_dict(self, include_duration: bool = False) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "id": self.id,
            "from": self.source_id,
            "to": self.target_id,
            "label": self.label,
        }
        if include_duration:
            payload["duration"] = self.duration
        return payload


@dataclass
class LogEntry:
    text: str
    type: str = "info"
    agent_id: Optional[str] = None
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    time: str = field(default_factory=now_hms)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "type": self.type,
            "agent_id": self.agent_id,
            "time": self.time,
        }
