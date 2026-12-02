"""Default agents bootstrap and live multi-agent demo scenario."""

from __future__ import annotations

import threading
import time

from .manager import AgentMeshManager

_demo_lock = threading.Lock()


def initialize_default_agents(mesh: AgentMeshManager) -> None:
    mesh.register_agent(
        "antigravity",
        "Antigravity",
        "Lead AI Orchestrator",
        "Google DeepMind",
        "core",
        "#38bdf8",
    )
    mesh.register_agent(
        "coder",
        "المبرمج الذكي",
        "Code & Architecture",
        "Local / IDE",
        "male",
        "#10b981",
    )
    mesh.register_agent(
        "reviewer",
        "المراجع الأمني",
        "QA & Security Core",
        "Audit Engine",
        "female",
        "#f59e0b",
    )
    mesh.register_agent(
        "noor",
        "نور (Noor)",
        "Visual & UX Lead",
        "Multi-Agent",
        "female",
        "#a855f7",
    )
    mesh.log(
        "النظام جاهز (v5.0) — متصل بواجهة Antigravity و REST API و SSE و MCP",
        "success",
    )


def run_demo_scenario(mesh: AgentMeshManager) -> None:
    """Live multi-agent workflow demonstrating all 7 states & animated transfers."""
    if not _demo_lock.acquire(blocking=False):
        mesh.log("المحاكاة قيد التشغيل بالفعل...", "info")
        return

    try:
        if not mesh.agents:
            initialize_default_agents(mesh)
        mesh.log("بدء محاكاة دورة عمل متكاملة بين الوكلاء...", "info")

        mesh.set_status(
            "antigravity",
            "thinking",
            "تحليل متطلبات المستخدم وتصميم الخطة المعمارية...",
            progress=20,
        )
        time.sleep(1.6)

        mesh.set_status(
            "antigravity",
            "delegating",
            "توزيع مهام التنفيذ على المبرمج الذكي ونور",
            progress=45,
            delegated_to="المبرمج الذكي",
        )
        mesh.connect_visual("antigravity", "coder", "خطة البنية + API Spec", duration=4.5)
        mesh.connect_visual("antigravity", "noor", "مواصفات واجهة HUD", duration=4.5)
        time.sleep(1.1)

        mesh.set_status("coder", "working", "بناء وحدات الخادم والربط اللحظي SSE...", progress=50)
        mesh.set_status("noor", "working", "تصميم الرسوميات والـ SVG Avatars...", progress=55)
        time.sleep(1.6)

        mesh.set_status("coder", "working", "تجهيز خادم MCP وخطافات Antigravity...", progress=88)
        mesh.set_status("noor", "done", "اكتمل تصميم واجهة Cyber-Glass", progress=100)
        time.sleep(1.4)

        mesh.set_status("coder", "done", "اكتمل بناء الكود والاختبارات", progress=100)
        mesh.connect_visual("coder", "reviewer", "حزمة الكود للفحص الأمني", duration=4.5)
        mesh.set_status("reviewer", "working", "فحص الثغرات والأداء والتغطية...", progress=65)
        time.sleep(1.6)

        mesh.set_status(
            "reviewer",
            "needs_review",
            "تنبيه: منفذ API المحلي جاهز — هل تعتمد الإطلاق؟",
            progress=92,
        )
        mesh.connect_visual("reviewer", "antigravity", "تقرير الجودة النهائي", duration=4.5)
        mesh.set_status(
            "antigravity",
            "done",
            "الدورة اكتملت بنجاح وبانتظار اعتمادك",
            progress=100,
        )
    finally:
        _demo_lock.release()
