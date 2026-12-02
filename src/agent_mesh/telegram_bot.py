"""Zero-dependency Two-Way Telegram Push Notifier & Remote Controller for Agent Mesh.

Features (100% Python stdlib — no external packages required):
  - Instant push alerts on `needs_review` with an Inline `[✓ اعتماد المراجعة]` button!
  - Debounced full-task completion alerts (`done` after 5.0s + 25s cooldown) with elapsed duration.
  - Error alerts (`failed`).
  - Built-in two-way remote commands from Telegram (`/start`, `/status`, `حالة الوكلاء 📊`,
    `اعتماد التنبيهات ✓`) and inline button callbacks so you can monitor & approve from your phone!
"""

from __future__ import annotations

import html
import json
import os
import queue
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

from .config import ROOT_DIR
from .demo import run_demo_scenario
from .manager import AgentMeshManager

ACTIVE_STATES = frozenset({"working", "thinking", "delegating"})
STATUS_ICONS = {
    "working": "⚡",
    "thinking": "💭",
    "delegating": "⇄",
    "needs_review": "🔔",
    "done": "✅",
    "failed": "⚠️",
    "sleeping": "💤",
}

_active_notifier: Optional["TelegramNotifier"] = None


def _format_duration(seconds: Optional[int]) -> str:
    if not seconds or seconds <= 0:
        return ""
    if seconds < 60:
        return f"{seconds} ثانية"
    mins, secs = divmod(seconds, 60)
    if mins < 60:
        return f"{mins}د {secs}ث" if secs else f"{mins} دقيقة"
    hrs, mins = divmod(mins, 60)
    return f"{hrs}س {mins}د"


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


def _save_chat_id_to_env(chat_id: str) -> None:
    env_path = ROOT_DIR / ".env"
    try:
        existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
        if "TELEGRAM_CHAT_ID=" in existing:
            lines = []
            for line in existing.splitlines():
                if line.strip().startswith("TELEGRAM_CHAT_ID="):
                    lines.append(f"TELEGRAM_CHAT_ID={chat_id}")
                else:
                    lines.append(line)
            env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        else:
            with env_path.open("a", encoding="utf-8") as f:
                f.write(f"TELEGRAM_CHAT_ID={chat_id}\n")
    except OSError:
        pass


def _get_config() -> tuple[Optional[str], Optional[str]]:
    env_map = _load_env_file()
    token = os.getenv("TELEGRAM_BOT_TOKEN") or env_map.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or env_map.get("TELEGRAM_CHAT_ID")
    if not token or token == "your_token_here":
        return None, None
    if chat_id == "your_chat_id_here":
        chat_id = None
    return token, chat_id


def _tg_api(token: str, method: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 8.0) -> Optional[Dict[str, Any]]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def send_telegram_message(
    token: str,
    chat_id: str,
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
) -> bool:
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    res = _tg_api(token, "sendMessage", payload, timeout=5.0)
    return bool(res and res.get("ok"))


def _discover_chat_id(token: str) -> Optional[str]:
    res = _tg_api(token, "getUpdates?limit=5", None, timeout=4.0)
    if not res:
        return None
    for item in reversed(res.get("result") or []):
        msg = item.get("message") or item.get("edited_message") or {}
        cid = (msg.get("chat") or {}).get("id")
        if cid is not None:
            return str(cid)
    return None


class TelegramNotifier:
    """Listens to AgentMeshManager events and provides two-way Telegram control."""

    def __init__(self, mesh: AgentMeshManager, token: str, chat_id: Optional[str]) -> None:
        self.mesh = mesh
        self.token = token
        self.chat_id = chat_id
        self._last_status: Dict[str, str] = {}
        self._pending_done: Dict[str, threading.Timer] = {}
        self._last_done_sent: Dict[str, float] = {}
        self._last_review_sent: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._update_offset: int = 0

    def _send(self, text: str, reply_markup: Optional[Dict[str, Any]] = None) -> bool:
        cid = self.chat_id or _discover_chat_id(self.token)
        if not cid:
            return False
        if not self.chat_id:
            self.chat_id = cid
            _save_chat_id_to_env(cid)
        return send_telegram_message(self.token, cid, text, reply_markup=reply_markup)

    def _send_async(self, text: str, reply_markup: Optional[Dict[str, Any]] = None) -> None:
        threading.Thread(
            target=self._send,
            args=(text, reply_markup),
            daemon=True,
        ).start()

    def _cancel_pending_done(self, agent_id: str) -> None:
        t = self._pending_done.pop(agent_id, None)
        if t:
            t.cancel()

    def _on_agent_event(self, agent: Dict[str, Any]) -> None:
        aid = str(agent.get("id") or "")
        name = html.escape(str(agent.get("name") or aid))
        role = html.escape(str(agent.get("role") or ""))
        status = str(agent.get("status") or "")
        msg = html.escape(str(agent.get("message") or "").strip())
        duration_sec = agent.get("last_duration_sec")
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
                    if role:
                        body += f"\n📂 {role}"
                    if msg:
                        body += f"\n📝 {msg}"
                    inline_kb = {
                        "inline_keyboard": [
                            [{"text": "✓ اعتماد المراجعة عن بُعد", "callback_data": f"ack:{aid}"}]
                        ]
                    }
                    self._send_async(body, reply_markup=inline_kb)
                return

            if status == "done" and prev in ACTIVE_STATES:
                self._cancel_pending_done(aid)

                def _fire_done(
                    agent_id: str = aid,
                    agent_name: str = name,
                    agent_role: str = role,
                    agent_msg: str = msg,
                    dur: Optional[int] = duration_sec,
                ) -> None:
                    with self._lock:
                        self._pending_done.pop(agent_id, None)
                        if self._last_status.get(agent_id) != "done":
                            return
                        now = time.time()
                        if now - self._last_done_sent.get(agent_id, 0.0) < 25.0:
                            return
                        self._last_done_sent[agent_id] = now
                    body = f"✅ <b>اكتملت المهمة الكلية — Agent Mesh</b>\n🤖 الوكيل: <b>{agent_name}</b>"
                    if agent_role:
                        body += f"\n📂 {agent_role}"
                    if agent_msg:
                        body += f"\n📝 {agent_msg}"
                    dur_txt = _format_duration(dur)
                    if dur_txt:
                        body += f"\n⏱ المدة: {dur_txt}"
                    self._send_async(body)

                timer = threading.Timer(5.0, _fire_done)
                timer.daemon = True
                self._pending_done[aid] = timer
                timer.start()
                return

            if status == "failed" and prev != "failed" and prev is not None:
                self._cancel_pending_done(aid)
                body = f"⚠️ <b>توقف بسبب خطأ — Agent Mesh</b>\n🤖 الوكيل: <b>{name}</b>"
                if role:
                    body += f"\n📂 {role}"
                if msg:
                    body += f"\n📝 {msg}"
                self._send_async(body)

    def _format_status_report(self) -> str:
        snap = self.mesh.get_snapshot()
        agents = snap.get("agents") or []
        if not agents:
            return "🫧 <b>Agent Mesh v5.0</b>\nلا توجد برامج ذكاء اصطناعي مفتوحة حالياً."
        lines = [f"🫧 <b>حالة الوكلاء الحية ({len(agents)})</b>\n"]
        for a in agents:
            st = a.get("status", "sleeping")
            icon = STATUS_ICONS.get(st, "•")
            nm = html.escape(str(a.get("name", "")))
            rl = html.escape(str(a.get("role", "")))
            ms = html.escape(str(a.get("message") or st))
            lines.append(f"{icon} <b>{nm}</b> ({rl})\n   └ {ms}")
        return "\n".join(lines)

    def _poll_updates_loop(self) -> None:
        # Advance offset past old updates on boot so we don't replay stale commands
        init = _tg_api(self.token, "getUpdates?limit=10", None, timeout=5.0)
        if init and init.get("result"):
            for item in init["result"]:
                self._update_offset = max(self._update_offset, int(item["update_id"]) + 1)
                msg = item.get("message") or {}
                cid = (msg.get("chat") or {}).get("id")
                if cid is not None and not self.chat_id:
                    self.chat_id = str(cid)
                    _save_chat_id_to_env(self.chat_id)

        reply_kb = {
            "keyboard": [
                [{"text": "حالة الوكلاء 📊"}, {"text": "اعتماد التنبيهات ✓"}],
                [{"text": "تشغيل المحاكاة ⚡"}],
            ],
            "resize_keyboard": True,
        }

        while True:
            query = f"getUpdates?timeout=20&offset={self._update_offset}"
            res = _tg_api(self.token, query, None, timeout=26.0)
            if not res or not res.get("ok"):
                time.sleep(3.0)
                continue

            for item in res.get("result") or []:
                self._update_offset = max(self._update_offset, int(item["update_id"]) + 1)

                # Handle inline button callback (e.g. ack:<agent_id>)
                cb = item.get("callback_query")
                if cb:
                    cb_id = cb.get("id")
                    data = str(cb.get("data") or "")
                    cid = str(((cb.get("message") or {}).get("chat") or {}).get("id") or "")
                    if data.startswith("ack:"):
                        target_id = data.split(":", 1)[1]
                        acked = self.mesh.acknowledge_review(target_id)
                        toast = f"تم اعتماد {acked.name} بنجاح ✓" if acked else "تمت المراجعة مسبقاً"
                        _tg_api(self.token, "answerCallbackQuery", {"callback_query_id": cb_id, "text": toast})
                        if cid and acked:
                            send_telegram_message(self.token, cid, f"✅ تم اعتماد مراجعة <b>{html.escape(acked.name)}</b> عن بُعد.")
                    continue

                msg = item.get("message")
                if not msg:
                    continue
                cid = str((msg.get("chat") or {}).get("id") or "")
                text = str(msg.get("text") or "").strip()
                if not cid or not text:
                    continue

                if not self.chat_id:
                    self.chat_id = cid
                    _save_chat_id_to_env(cid)

                if text.startswith("/start") or text in ("مرحبا", "اهلا", "أهلا"):
                    send_telegram_message(
                        self.token,
                        cid,
                        "🫧 <b>مرحباً بك في Agent Mesh v5.0!</b>\n"
                        "يمكنك متابعة الوكلاء واعتماد التنبيهات من هاتفك مباشرة عبر الأزرار أدناه:",
                        reply_markup=reply_kb,
                    )
                elif text.startswith("/status") or "حالة" in text:
                    send_telegram_message(self.token, cid, self._format_status_report(), reply_markup=reply_kb)
                elif "اعتماد" in text or text.startswith("/ack"):
                    snap = self.mesh.get_snapshot()
                    acked_names = []
                    for a in snap.get("agents") or []:
                        if a.get("status") in ("needs_review", "failed"):
                            res_ag = self.mesh.acknowledge_review(a["id"])
                            if res_ag:
                                acked_names.append(res_ag.name)
                    reply = (
                        f"✅ تم اعتماد: {', '.join(acked_names)}"
                        if acked_names
                        else "👌 لا توجد تنبيهات معلّقة حالياً."
                    )
                    send_telegram_message(self.token, cid, reply, reply_markup=reply_kb)
                elif "تشغيل المحاكاة" in text or text.startswith("/demo"):
                    send_telegram_message(self.token, cid, "🚀 جاري تشغيل دورة المحاكاة الحية...", reply_markup=reply_kb)
                    threading.Thread(target=run_demo_scenario, args=(self.mesh,), daemon=True).start()

    def start(self) -> None:
        q = self.mesh.subscribe()

        def _sse_loop() -> None:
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

        threading.Thread(target=_sse_loop, name="agent-mesh-telegram-push", daemon=True).start()
        threading.Thread(target=self._poll_updates_loop, name="agent-mesh-telegram-poll", daemon=True).start()


def send_test_telegram(mesh: AgentMeshManager) -> Dict[str, Any]:
    global _active_notifier
    token, chat_id = _get_config()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN غير مضبوط في .env"}
    cid = (_active_notifier.chat_id if _active_notifier else None) or chat_id or _discover_chat_id(token)
    if not cid:
        return {"ok": False, "error": "أرسل /start للبوت أولاً لاكتشاف رقم محادثتك"}
    ok = send_telegram_message(
        token,
        cid,
        f"🫧 <b>اختبار إشعار حي — Agent Mesh v5.0</b>\n"
        f"✅ الربط يعمل بنجاح! عدد الوكلاء المتصلين الآن: <b>{len(mesh.agents)}</b>",
    )
    return {"ok": ok, "chat_id": cid}


def start_optional_telegram_bot(mesh: AgentMeshManager) -> None:
    """Start zero-dependency two-way Telegram push & remote control."""
    global _active_notifier
    token, chat_id = _get_config()
    if not token:
        return

    _active_notifier = TelegramNotifier(mesh, token, chat_id)
    _active_notifier.start()
    print(f"📲 [Telegram] Two-way push & remote control active (chat_id={'auto' if not chat_id else chat_id}).")
