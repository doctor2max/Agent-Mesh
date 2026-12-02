# 🌐 Agent Mesh v5.0 — Floating AI Buddies & Cyber-Glass HUD

نظام خفيف الوزن بدون تبعيات خارجية إلزامية لمراقبة وكلاء وبرامج الذكاء الاصطناعي لحظياً (**Real-Time Telemetry**) عبر **كائنات لطيفة طافية مستقلة لكل برنامج** مصفوفة في أعلى شاشة macOS مع **تنبيهات صوتية هادئة**، بالإضافة إلى لوحة تحكم **Cyber-Glass HUD** كاملة في المتصفح.

**المطور:** Mousa Owayna (Dr.MAX) — *I Know MAX*

<p align="center">
  <img src="assets/ScreenShoot.png" alt="الكائنات الطافية لـ Agent Mesh فوق Microsoft Excel أثناء العمل" width="100%" style="border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.5);">
  <br>
  <em>الكائنات الطافية المستقلة تعمل أعلى الشاشة أثناء انشغالك بتطبيق آخر (مثل Microsoft Excel)</em>
</p>

<p align="center">
  <img src="assets/hud_preview.png" alt="لوحة التحكم الكاملة Agent Mesh v5.0 Cyber-Glass HUD" width="100%" style="border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.5);">
  <br>
  <em>لوحة التحكم الكاملة Cyber-Glass HUD مع أشعة نقل البيانات اللحظية وسجل الأحداث</em>
</p>

---

## ✨ أبرز ميزات الإصدار v5.0

- **🫧 كائن لطيف طافٍ ومستقل لكل برنامج (Top-Bar Floating Buddies):**
  - تظهر فقاعة مستقلة شفافة 100% (بدون نوافذ أو إطارات) لكل برنامج ذكاء اصطناعي مفتوح فعلياً فقط، وتصطف أفقياً بشكل أنيق ومضغوط أعلى الشاشة أسفل شريط القوائم حتى لا تزعجك أثناء العمل.
  - **لا توجد وكلاء وهمية:** أي برنامج لا تفتحه لا يظهر إطلاقاً، وفور إغلاق البرنامج تختفي فقاعته تلقائياً خلال ثانية واحدة.
  - **شفافية ذكية عند الخمول (Ambient Auto-Dim):** تهدأ إضاءة الفقاعة إلى شفافية ناعمة (56%) أثناء استراحة الوكيل حتى لا تشتت انتباهك، وتسطع فوراً عند بدء العمل أو تمرير الفأرة.
  - **نقرة مزدوجة للانتقال للبرنامج + حفظ الأماكن:** انقر مرتين على أي فقاعة لنقلك مباشرة لنافذة ذلك البرنامج، واسحب أي فقاعة لأي مكان وسيحفظ النظام مكانها تلقائياً حتى بعد إعادة التشغيل.
  - **مؤقت زمني مباشر للمهمة:** تعرض الفقاعة عداداً حياً لمدة العمل الجاري (`0:42`) ثم المدة الإجمالية عند الانتهاء (`✓18s`).
  - تتفاعل تعبيرات الكائن وحركاته لحظياً مع 7 حالات: `working` (يعمل)، `thinking` (يفكّر)، `delegating` (يفوّض)، `done` (مكتمل ✓)، `needs_review` (بانتظار موافقتك `!` مع زر `✓ اعتماد` مباشر فوق الفقاعة)، `failed` (خطأ)، `sleeping` (مستريح).
- **🔔 تنبيهات صوتية لطيفة وغير مزعجة (macOS Native Audio):**
  - **عند طلب موافقة أو اختيار (`needs_review`):** صوت `Tink` ناعم يتكرر بهدوء كل 6.5 ثوانٍ حتى تستجيب.
  - **عند الانتهاء الكلي من المهمة (`done`):** صوت `Glass` مبهج لمرة واحدة.
  - **عند حدوث خطأ (`failed`):** تنبيه خفيف `Basso` لمرة واحدة.
  - تحكم كامل من أيقونة **`🫧`** في شريط القوائم العلوي: كتم/تفعيل الصوت (`⌘M`)، تجربة الأصوات (`⌘T`)، صفّ الفقاعات في الأعلى (`⌘A`)، إظهار/إخفاء (`⌘H`)، والنشطين فقط (`⌘F`).
- **🖥️ لوحة Cyber-Glass HUD كاملة (اختيارية في المتصفح):**
  - متاحة على `http://127.0.0.1:5055` مع أشعة نقل بيانات متحركة (SVG Beams)، عدادات قياس لحظية، إضافة وكلاء، وتصفية السجلات.
- **🔌 ربط عالمي تلقائي مع جميع مشاريعك:**
  - يرتبط تلقائياً بـ **Antigravity**، **OpenCode**، **Gemini Desktop (`Gemini.app`)**، **Gemini CLI**، و **Hermes**، بالإضافة لدعم **MCP** و **Claude Code** و **Codex** و **REST API / Python SDK**.

---

## 🚀 التثبيت والتشغيل السريع (macOS)

لا يحتاج المشروع لأي مكتبات بايثون خارجية لتشغيله (يعتمد بالكامل على مكتبات Python القياسية + Swift المدمج في macOS).

### 1. تثبيت الربط العالمي التلقائي (مرة واحدة فقط)
```bash
python3 scripts/install_global.py
```
يقوم هذا الأمر بربط **Antigravity** و **Gemini CLI** و **Hermes** عالمياً على جهازك (مع تفعيل المراقب الأصلي لـ **OpenCode** و **Gemini Desktop**) بحيث يرتبط Agent Mesh تلقائياً بأي مشروع تفتحه مستقبلاً.

### 2. تشغيل السيرفر والكائنات الطافية في أعلى الشاشة
```bash
./start_bubble.sh
```
أو لتشغيل السيرفر ولوحة الويب فقط (`http://127.0.0.1:5055`):
```bash
python3 app.py
```

### 3. تفعيل إشعارات تيليغرام الفورية (Telegram Push Notifications)
بدون الحاجة لتثبيت أي مكتبات إضافية، أنشئ ملف `.env` في جذر المشروع (انظر [.env.example](.env.example)):
```env
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_CHAT_ID=your_numeric_chat_id
```
- **تنبيه تدخل فوري (`needs_review`):** يصلك إشعار تيليغرام فوري مرفق بزر تفاعلي **`[✓ اعتماد المراجعة عن بُعد]`** لاعتماد التنبيه من هاتفك مباشرة!
- **إشعار انتهاء المهمة الكلية (`done`):** يصلك إشعار واحد فقط بعد التأكد من الانتهاء الكلي مع اسم المشروع والمدة المستغرقة.
- **تحكم ثنائي الاتجاه من الهاتف:** أرسل `/status` أو اضغط زر **`حالة الوكلاء 📊`** في تيليغرام لمعرفة حالة كل البرامج المفتوحة على جهازك عن بُعد.
- *ملاحظة:* إن تركت `TELEGRAM_CHAT_ID` فارغاً وأرسلت أي رسالة لبوتك، يكتشف Agent Mesh رقم محادثتك تلقائياً!

### 4. تشغيل الاختبارات الآلية
```bash
python3 -m unittest discover -s tests -v
```

---

## 🤖 جدول التكاملات المدعومة وطريقة الربط

| البرنامج / الوكيل | آلية الربط | الظهور والاختفاء التلقائي |
| :--- | :--- | :--- |
| **Antigravity** | خطافات عالمية (`~/.gemini/config/hooks.json`) + MCP | تلقائي في كل مشروع + رسم تفويضات الوكلاء الفرعيين + تنبيه `ask_question` |
| **OpenCode** | مراقب SQLite أصلي للقراءة فقط (`opencode.db`) في `watchers.py` | يظهر عند فتح `OpenCode.app` ويختفي فور إغلاقه (`⌘Q`) مع رصد `reasoning` / `tool` / `permission` |
| **Gemini Desktop** | مراقب أصلي لـ `/Applications/Gemini.app` وسجلّه المحلي | يظهر فور فتح `Gemini.app` ويختفي فور إغلاقه (`⌘Q`) |
| **Gemini CLI** | خطافات عالمية في `~/.gemini/settings.json` | تلقائي عبر `SessionStart`, `BeforeTool`, `Notification`, `AfterAgent`, `SessionEnd` |
| **Hermes (هرمز)** | مراقب `state.db` + خطافات `~/.hermes/hooks/agent-mesh/` | يظهر عند فتح Hermes التفاعلي أو نشاط الرسائل ويختفي عند الخمول/الإغلاق |
| **Claude Code / Codex / Cursor** | عبر **Hooks** أو **MCP Server** (`mcp_server.py`) | راجع التفاصيل الكاملة في [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) |

---

## 📂 هيكلية المشروع

```text
Agent-Mesh/
├── src/agent_mesh/                # الحزمة البرمجية الأساسية (Zero-dependency Python)
│   ├── config.py                  # الإعدادات والثوابت
│   ├── models.py                  # نماذج البيانات (Agent, Connection, LogEntry)
│   ├── manager.py                 # إدارة الحالة الآمنة للخيوط وبث SSE
│   ├── server.py                  # خادم HTTP و REST API و SSE وملفات الويب
│   ├── watchers.py                # المراقب المحلي الأصلي (OpenCode, Gemini Desktop, Hermes...)
│   ├── client.py                  # مكتبة Python SDK خفيفة
│   ├── mcp_server.py              # خادم MCP عبر stdio (6 أدوات)
│   ├── demo.py                    # سيناريو المحاكاة الحية
│   └── telegram_bot.py            # تكامل اختياري مع بوت تيليجرام
├── web/                           # الواجهة الرسومية
│   ├── pet.html                   # واجهة الكائن اللطيف الطافي الشفاف لكل وكيل
│   ├── index.html                 # لوحة التحكم الكاملة Cyber-Glass HUD
│   ├── css/styles.css
│   └── js/{avatars.js, app.js}
├── native/macos/                  # تطبيق macOS الطافي الأصلي (Swift + Cocoa + WebKit + afplay)
│   └── AgentMeshOverlay.swift
├── integrations/                  # جسور التكامل الجاهزة
│   ├── antigravity/               # hook_bridge.py + mcp_config.example.json
│   ├── gemini_cli/                # hook_bridge.py
│   ├── hermes/                    # HOOK.yaml + handler.py
│   └── opencode/                  # مرجع إضافة OpenCode v2
├── scripts/
│   └── install_global.py          # أداة التثبيت العالمي بضغطة واحدة
├── tests/test_mesh.py             # اختبارات آلية شاملة
├── assets/                        # الصور التوضيحية
├── app.py                         # نقطة تشغيل الخادم
├── mcp_server.py                  # نقطة تشغيل خادم MCP
└── start_bubble.sh                # بناء وتشغيل الخادم + الفقاعات الطافية على macOS
```

---

## 👨‍💻 المطور
**Mousa Owayna (Dr.MAX)** — *AI & Software Development Specialist*  
> جزء من سلسلة أدوات الأكاديمية التعليمية **"I Know MAX"**.
