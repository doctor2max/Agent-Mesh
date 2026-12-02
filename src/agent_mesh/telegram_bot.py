"""Zero-dependency Telegram Push Notifier + optional interactive bot for Agent Mesh v5.0.

Sends clean Arabic push notifications to Telegram whenever:
  - Any agent needs user intervention / approval (`needs_review`)
  - Any agent completes its FULL task (`done`, debounced 5.0s + 25s cooldown so sub-tasks never spam)
  - Any agent fails (`failed`)

Configure in `.env` (or environment variables):
  TELEGRAM_BOT_TOKEN=123456:ABC...
  TELEGRAM_CHAT_ID=987654321
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import urllib.request
from typing import Any, Dict, Optional

from .config import ROOT_DIR
from .demo import run_demo_scenario
from .manager import AgentMeshManager

ACTIVE_STATES = frozenset({"working", "thinking", "delegating"})


def _load_env_file() -> Dict[str, str]:
    values: Dict[str, str] = {}
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return values
    try:
        with env_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


def _get_config() -> tuple[Optional[str], Optional[str]]:
    env_map = _load_env_file()
    token = os.getenv("TELEGRAM_BOT_TOKEN") or env_map.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or env_map.get("TELEGRAM_CHAT_ID")
    if not token or token == "your_token_here":
        return None, None
    if chat_id == "your_chat_id_here":
        chat_id = None
    return token, chat_id


def send_telegram_message(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def _discover_chat_id(token: str) -> Optional[str]:
    """Fallback: grab the most recent chat_id from getUpdates if TELEGRAM_CHAT_ID is omitted."""
    url = f"https://api.telegram.org/bot{token}/getUpdates?limit=5"
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in reversed(data.get("result") or []):
            msg = item.get("message") or item.get("edited_message") or {}
            cid = (msg.get("chat") or {}).get("id")
            if cid is not None:
                return str(cid)
    except Exception:
        pass
    return None


class TelegramNotifier:
    """Listens to AgentMeshManager events and pushes debounced Telegram alerts."""

    def __init__(self, mesh: AgentMeshManager, token: str, chat_id: Optional[str]) -> None:
        self.mesh = mesh
        self.token = token
        self.chat_id = chat_id
        self._last_status: Dict[str, str] = {}
        self._pending_done: Dict[str, threading.Timer] = {}
        self._last_done_sent: Dict[str, float] = {}
        self._last_review_sent: Dict[str, float] = {}
        self._lock = threading.Lock()

    def _send(self, text: str) -> None:
        cid = self.chat_id or _discover_chat_id(self.token)
        if not cid:
            return
        self.chat_id = cid
        threading.Thread(
            target=send_telegram_message,
            args=(self.token, cid, text),
            daemon=True,
        ).start()

    def _cancel_pending_done(self, agent_id: str) -> None:
        t = self._pending_done.pop(agent_id, None)
        if t:
            t.cancel()

    def _on_agent_event(self, agent: Dict[str, Any]) -> None:
        aid = str(agent.get("id") or "")
        name = str(agent.get("name") or aid)
        status = str(agent.get("status") or "")
        msg = str(agent.get("message") or "").strip()
        if not aid:
            return

        with self._lock:
            prev = self._last_status.get(aid)
            self._last_status[aid] = status

            if status in ACTIVE_STATES:
                self._cancel_pending_done(aid)
                return

            if status == "needs_review" and prev != "needs_review":
                self._cancel_pending_done(aid)
                now = time.time()
                if now - self._last_review_sent.get(aid, 0.0) >= 15.0:
                    self._last_review_sent[aid] = now
                    body = f"🔔 <b>تنبيه تدخل مطلوب — Agent Mesh</b>\n🤖 الوكيل: <b>{name}</b>"
                    if msg:
                        body += f"\n📝 {msg}"
                    self._send(body)
                return

            if status == "done" and prev in ACTIVE_STATES:
                # Confirm full completion after 5.0s (ignores transient sub-task completions)
                self._cancel_pending_done(aid)

                def _fire_done(agent_id: str = aid, agent_name: str = name, agent_msg: str = msg) -> None:
                    with self._lock:
                        self._pending_done.pop(agent_id, None)
                        if self._last_status.get(agent_id) != "done":
                            return
                        now = time.time()
                        if now - self._last_done_sent.get(agent_id, 0.0) < 25.0:
                            return
                        self._last_done_sent[agent_id] = now
                    body = f"✅ <b>اكتملت المهمة الكلية — Agent Mesh</b>\n🤖 الوكيل: <b>{agent_name}</b>"
                    if agent_msg:
                        body += f"\n📝 {agent_msg}"
                    self._send(body)

                timer = threading.Timer(5.0, _fire_done)
                timer.daemon = True
                self._pending_done[aid] = timer
                timer.start()
                return

            if status == "failed" and prev != "failed" and prev is not None:
                self._cancel_pending_done(aid)
                body = f"⚠️ <b>توقف بسبب خطأ — Agent Mesh</b>\n🤖 الوكيل: <b>{name}</b>"
                if msg:
                    body += f"\n📝 {msg}"
                self._send(body)

    def start(self) -> None:
        q = self.mesh.subscribe()

        def _loop() -> None:
            while True:
                try:
                    frame = q.get(timeout=30)
                except queue.Empty:
                    continue
                if not frame.startswith("event: "):
                    continue
                lines = frame.strip().splitlines()
                if len(lines) < 2:
                    continue
                ev = lines[0][len("event: ") :].strip()
                if ev not in ("agent_update", "agent_upsert"):
                    continue
                if not lines[1].startswith("data: "):
                    continue
                try:
                    payload = json.loads(lines[1][len("data: ") :])
                    self._on_agent_event(payload)
                except Exception:
                    pass

        threading.Thread(target=_loop, name="agent-mesh-telegram", daemon=True).start()


def start_optional_telegram_bot(mesh: AgentMeshManager) -> None:
    """Start zero-dependency Telegram push notifier (+ optional telebot commands if installed)."""
    token, chat_id = _get_config()
    if not token:
        return

    notifier = TelegramNotifier(mesh, token, chat_id)
    notifier.start()
    print(f"📲 [Telegram] Push notifications active (chat_id={'auto' if not chat_id else chat_id}).")

    # Optional interactive commands if pyTelegramBotAPI is installed
    try:
        import telebot
        from telebot import types

        bot = telebot.TeleBot(token)

        @bot.message_handler(commands=["start"])
        def send_welcome(message):
            notifier.chat_id = str(message.chat.id)
            markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
            markup.add(
                types.KeyboardButton("حالة الوكلاء 📊"),
                types.KeyboardButton("تشغيل المحاكاة ⚡"),
            )
            bot.reply_to(
                message,
                f"مرحباً! تم ربط إشعارات Agent Mesh v5.0 بهذه المحادثة تلقائياً (Chat ID: {message.chat.id}).",
                reply_markup=markup,
            )

        @bot.message_handler(func=lambda m: m.text == "تشغيل المحاكاة ⚡")
        def handle_demo(message):
            bot.send_message(message.chat.id, "🚀 جاري تشغيل دورة الوكلاء...")
            threading.Thread(target=run_demo_scenario, args=(mesh,), daemon=True).start()

        @bot.message_handler(func=lambda m: m.text == "حالة الوكلاء 📊")
        def handle_status(message):
            snap = mesh.get_snapshot()
            lines = [
                f"• {a['name']}: {a['status']} {('— ' + a['message']) if a['message'] else ''}"
                for a in snap["agents"]
            ]
            bot.send_message(message.chat.id, "\n".join(lines) or "لا يوجد وكلاء نشطون حالياً.")

        threading.Thread(
            target=lambda: bot.infinity_polling(skip_pending=True),
            daemon=True,
        ).start()
        print("🤖 [Telegram] Interactive bot commands listening.")
    except Exception:
        # Push notifications still work via stdlib urllib even without pyTelegramBotAPI
        pass
