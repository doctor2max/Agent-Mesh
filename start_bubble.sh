#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${AGENT_MESH_PORT:-5055}"
SRC_SWIFT="$DIR/native/macos/AgentMeshOverlay.swift"
BIN="$DIR/native/macos/AgentMeshHUD"

if [[ ! -f "$BIN" || "$SRC_SWIFT" -nt "$BIN" ]]; then
  echo "⚙️  Compiling native macOS floating bubble (v5.0)..."
  swiftc -O -framework Cocoa -framework WebKit "$SRC_SWIFT" -o "$BIN"
fi

SERVER_PID=""
if ! lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  AGENT_MESH_PORT="$PORT" python3 "$DIR/app.py" &
  SERVER_PID=$!
  sleep 0.8
fi

trap '[[ -n "$SERVER_PID" ]] && kill "$SERVER_PID" 2>/dev/null || true' EXIT INT TERM
echo "🫧 الفقاعة الطافية (Agent Mesh v5.0) تعمل الآن أعلى يمين الشاشة!"
AGENT_MESH_PORT="$PORT" "$BIN"
