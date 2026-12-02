"""Zero-dependency Python SDK and CLI client for Agent Mesh."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional


class AgentMeshClient:
    """Lightweight HTTP client to drive Agent Mesh HUD from any Python agent or script."""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 2.0) -> None:
        port = os.getenv("AGENT_MESH_PORT", "5055")
        url = base_url or os.getenv("AGENT_MESH_URL") or f"http://127.0.0.1:{port}"
        self.base_url = url.rstrip("/")
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        data = (
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
            if payload is not None
            else None
        )
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return None

    def health(self) -> Optional[Dict[str, Any]]:
        return self._request("GET", "/api/health")

    def state(self) -> Optional[Dict[str, Any]]:
        return self._request("GET", "/api/state")

    def register_agent(
        self,
        agent_id: str,
        name: str,
        role: str = "AI Agent",
        platform: str = "Python SDK",
        gender: str = "male",
        color: str = "#38bdf8",
        status: Optional[str] = None,
        message: str = "",
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "id": agent_id,
            "name": name,
            "role": role,
            "platform": platform,
            "gender": gender,
            "color": color,
        }
        if status:
            payload["status"] = status
            payload["message"] = message
        return self._request("POST", "/api/agents", payload)

    def remove_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        return self._request("DELETE", f"/api/agents/{urllib.parse.quote(agent_id, safe='')}")

    def set_status(
        self,
        agent_id: str,
        status: str,
        message: str = "",
        progress: Optional[int] = None,
        delegated_to: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {"status": status, "message": message}
        if progress is not None:
            payload["progress"] = progress
        if delegated_to is not None:
            payload["delegated_to"] = delegated_to
        return self._request(
            "POST",
            f"/api/agents/{urllib.parse.quote(agent_id, safe='')}/status",
            payload,
        )

    def ack(self, agent_id: str) -> Optional[Dict[str, Any]]:
        return self._request(
            "POST",
            f"/api/agents/{urllib.parse.quote(agent_id, safe='')}/ack",
            {},
        )

    def connect(
        self,
        from_agent: str,
        to_agent: str,
        label: str = "نقل بيانات",
        duration: float = 5.0,
    ) -> Optional[Dict[str, Any]]:
        return self._request(
            "POST",
            "/api/connect",
            {
                "from": from_agent,
                "to": to_agent,
                "label": label,
                "duration": duration,
            },
        )

    def log(
        self,
        text: str,
        msg_type: str = "info",
        agent_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        return self._request(
            "POST",
            "/api/log",
            {"text": text, "type": msg_type, "agent_id": agent_id},
        )

    @contextmanager
    def task(self, agent_id: str, message: str = "يعمل على مهمة...") -> Iterator[None]:
        self.set_status(agent_id, "working", message=message)
        try:
            yield
        except Exception as exc:
            self.set_status(agent_id, "failed", message=f"خطأ: {exc}")
            raise
        else:
            self.set_status(agent_id, "done", message="اكتملت المهمة بنجاح", progress=100)
