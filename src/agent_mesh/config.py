"""Centralized configuration and constants for Agent Mesh."""

from __future__ import annotations

import os
from pathlib import Path

APP_VERSION = "5.0.0"

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PACKAGE_DIR.parent.parent
WEB_DIR = ROOT_DIR / "web"
ASSETS_DIR = ROOT_DIR / "assets"

HOST = os.getenv("AGENT_MESH_HOST", "127.0.0.1")
PORT = int(os.getenv("AGENT_MESH_PORT", "5055"))
MAX_LOGS = int(os.getenv("AGENT_MESH_MAX_LOGS", "120"))

VALID_STATUSES = frozenset(
    {
        "sleeping",
        "working",
        "thinking",
        "delegating",
        "done",
        "needs_review",
        "failed",
    }
)

VALID_AVATAR_STYLES = frozenset({"male", "female", "core"})

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
