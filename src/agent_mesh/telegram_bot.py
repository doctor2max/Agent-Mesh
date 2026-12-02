"""Optional Telegram Bot controller for Agent Mesh."""

from __future__ import annotations

import os
import threading

from .config import ROOT_DIR
from .demo import run_demo_scenario
from .manager import AgentMeshManager


def _load_token() -> str | None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if token:
        return token
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        with env_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("TELEGRAM_BOT_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def start_optional_telegram_bot(mesh: AgentMeshManager) -> None:
    """Start Telegram Bot only if pyTelegramBotAPI and a valid token exist."""
    token = _load_token()
    if not token or token == "your_token_here":
        return

    try:
        import telebot
        from telebot import types

        bot = telebot.TeleBot(token)

        @bot.message_handler(commands=["start"])
        def send_welcome(message):
            markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
            markup.add(
                types.KeyboardButton("تشغيل المحاكاة ⚡"),
                types.KeyboardButton("حالة الوكلاء 📊"),
            )
            bot.reply_to(
                message,
                "مرحباً! نظام Agent Mesh v5.0 يعمل ومتصل بالفقاعة الطافية.",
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
            bot.send_message(message.chat.id, "\n".join(lines) or "لا يوجد وكلاء حالياً.")

        threading.Thread(
            target=lambda: bot.infinity_polling(skip_pending=True),
            daemon=True,
        ).start()
        print("🤖 [Telegram] Bot connected and listening.")
    except Exception as exc:
        print(f"ℹ️ [Telegram] Skipped ({exc})")
