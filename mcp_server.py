#!/usr/bin/env python3
"""Backward-compatible entrypoint for Agent Mesh v5.0 MCP stdio server."""

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent_mesh.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
