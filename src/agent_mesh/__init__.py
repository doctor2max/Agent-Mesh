"""Agent Mesh v5.0 — Universal Real-Time AI Agent Visualizer & Desktop HUD."""

from .config import APP_VERSION, HOST, PORT, VALID_STATUSES
from .manager import AgentMeshManager, mesh
from .models import Agent, Connection, LogEntry

__all__ = [
    "APP_VERSION",
    "HOST",
    "PORT",
    "VALID_STATUSES",
    "Agent",
    "Connection",
    "LogEntry",
    "AgentMeshManager",
    "mesh",
]
