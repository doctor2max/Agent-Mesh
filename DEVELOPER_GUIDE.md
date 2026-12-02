# دليل المطور والربط مع البرامج — Agent Mesh v5.0

يشرح هذا الدليل كيفية ربط **Agent Mesh v5.0** مع أي أداة برمجة أو وكيل ذكاء اصطناعي (مثل **Claude Code**، **OpenAI Codex CLI**، **Cursor**، **Windsurf**، أو أي سكربت خاص بك) عبر **4 طرق قياسية**.

---

## 1. الربط عبر بروتوكول MCP (يعمل مع أغلب البرامج الحديثة)

يدعم Agent Mesh خادم **MCP عبر `stdio`** ([mcp_server.py](mcp_server.py)) يوفّر 6 أدوات جاهزة:
- `mesh_register_agent`
- `mesh_set_status`
- `mesh_transfer_data`
- `mesh_log`
- `mesh_get_state`
- `mesh_remove_agent`

أضف الإعداد التالي إلى ملف MCP الخاص بـ **Claude Code** أو **Cursor** أو **Windsurf** أو **Antigravity** أو **Cline**:
```json
{
  "mcpServers": {
    "agent-mesh": {
      "command": "python3",
      "args": ["/ABSOLUTE/PATH/TO/Agent-Mesh/mcp_server.py"],
      "env": {
        "AGENT_MESH_PORT": "5055"
      }
    }
  }
}
```

---

## 2. الربط عبر خطافات دورة الحياة (Lifecycle Hooks)

### أ) Claude Code (`~/.claude/settings.json`)
يدعم Claude Code خطافات `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Notification`, `Stop`, `SessionEnd` بصيغة JSON عبر `stdin`/`stdout` مشابهة تماماً لـ [integrations/gemini_cli/hook_bridge.py](integrations/gemini_cli/hook_bridge.py):
```json
{
  "hooks": {
    "PreToolUse": [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python3 /ABSOLUTE/PATH/TO/claude_hook.py" }] }],
    "Notification": [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python3 /ABSOLUTE/PATH/TO/claude_hook.py" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "python3 /ABSOLUTE/PATH/TO/claude_hook.py" }] }]
  }
}
```

### ب) OpenAI Codex CLI (`~/.codex/config.toml`)
يمكنك ربط Codex CLI عبر خيار `notify`:
```toml
notify = ["python3", "/ABSOLUTE/PATH/TO/codex_hook.py"]
```

### ج) التثبيت التلقائي للبرامج المدمجة
لتثبيت خطافات **Antigravity** و **Gemini CLI** و **Hermes** عالمياً بضغطة واحدة:
```bash
python3 scripts/install_global.py
```

---

## 3. الربط عبر المراقب المحلي (`src/agent_mesh/watchers.py`)

للتطبيقات التي لا تدعم Hooks (مثل **OpenCode Desktop** و **Gemini Desktop**)، أضف دالة `_poll_<app>()` داخل `LocalAppWatchers` في `src/agent_mesh/watchers.py`:
1. تحقق من تشغيل التطبيق باستخدام `_is_process_running(...)` واستثنِ عمليات الخلفية مثل `crashpad`.
2. إن لم يكن التطبيق مفتوحاً، استدعِ `self._remove_if_present("<agent_id>")` لتختفي فقاعته فوراً.
3. اقرأ الحالة (للقراءة فقط) من سجل التطبيق أو قاعدته المحلية واستدعِ `self._emit_if_changed(...)`.

---

## 4. الربط عبر Python SDK أو REST API

### عبر Python SDK (`AgentMeshClient`)
```python
import sys
sys.path.insert(0, "src")
from agent_mesh.client import AgentMeshClient

client = AgentMeshClient("http://127.0.0.1:5055")

client.register_agent(
    agent_id="my_bot",
    name="مساعدي الذكي",
    role="Custom Agent",
    platform="Python SDK",
    gender="core",      # core | male | female
    color="#38bdf8",
)

with client.task("my_bot", "جاري معالجة المهمة..."):
    client.connect("antigravity", "my_bot", label="حزمة البيانات", duration=5)
```

### نقاط اتصال REST API

| المسار | الطريقة | الوصف |
| :--- | :--- | :--- |
| `/api/health` | `GET` | فحص حالة الخادم والإصدار |
| `/api/state` | `GET` | جلب لقطة كاملة للوكلاء والاتصالات والسجلات والمقاييس |
| `/events` | `GET` | تدفق الأحداث اللحظي (Server-Sent Events) |
| `/pet?agent=<id>` | `GET` | واجهة الكائن اللطيف الطافي الشفاف لوكيل محدد |
| `/api/agents` | `POST` | تسجيل أو تحديث وكيل |
| `/api/agents/<id>/status` | `POST` | تحديث الحالة (`sleeping`, `working`, `thinking`, `delegating`, `done`, `needs_review`, `failed`) |
| `/api/agents/<id>/ack` | `POST` | اعتماد تنبيه `needs_review` وتحويل الحالة إلى `done` |
| `/api/agents/<id>` | `DELETE` | إزالة وكيل وإخفاء فقاعته فوراً |
| `/api/connect` | `POST` | رسم شعاع نقل بيانات متحرك بين وكيلين |
| `/api/log` | `POST` | إضافة سجل جديد |
| `/api/logs/clear` | `POST` | مسح السجل اللحظي |
| `/api/demo` | `POST` | تشغيل دورة المحاكاة الحية |
| `/api/reset` | `POST` | إعادة جميع الوكلاء لحالة الاستعداد |
