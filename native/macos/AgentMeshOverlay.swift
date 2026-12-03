import Cocoa
import WebKit

class FloatingPanel: NSPanel {
    override var canBecomeKey: Bool { return true }
    override var canBecomeMain: Bool { return false }
}

struct AgentSummary: Decodable {
    let id: String
    let name: String
    let status: String
    let platform: String?
    let message: String?
}

struct StateResponse: Decodable {
    let agents: [AgentSummary]
}

class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler {
    var statusItem: NSStatusItem!
    var mainMenu: NSMenu!
    var muteMenuItem: NSMenuItem?
    var activeOnlyMenuItem: NSMenuItem?
    var agentMenuItems: [NSMenuItem] = []

    var buddyPanels: [String: FloatingPanel] = [:]
    var orderedIds: [String] = []
    var latestAgents: [String: AgentSummary] = [:]
    var customOrigins: [String: NSPoint] = [:]
    var lastStatuses: [String: String] = [:]
    var pendingDoneTimers: [String: Timer] = [:]
    var lastDoneSoundAt: [String: Date] = [:]

    var syncTimer: Timer?
    var reminderTimer: Timer?
    var allVisible = true
    var activeOnly = false
    var soundEnabled = true
    var needsReviewActive = false
    var offlineStreak = 0
    var port: String = "5055"

    let buddySize = NSSize(width: 138, height: 146)
    let horizontalGap: CGFloat = 8
    let topMargin: CGFloat = 6
    let sideMargin: CGFloat = 14

    private let prefs = UserDefaults.standard
    private let kSoundEnabled = "agentMesh.soundEnabled"
    private let kActiveOnly = "agentMesh.activeOnly"
    private let kCustomOrigins = "agentMesh.customOrigins"

    var baseURL: String { "http://127.0.0.1:\(port)" }

    func applicationDidFinishLaunching(_ notification: Notification) {
        if let p = ProcessInfo.processInfo.environment["AGENT_MESH_PORT"], !p.isEmpty {
            port = p
        }
        loadPreferences()
        setupMenuBar()
        syncAgents()
        syncTimer = Timer.scheduledTimer(withTimeInterval: 1.2, repeats: true) { [weak self] _ in
            self?.syncAgents()
        }
        reminderTimer = Timer.scheduledTimer(withTimeInterval: 6.5, repeats: true) { [weak self] _ in
            guard let self = self, self.needsReviewActive else { return }
            self.playGentleSound(named: "Tink", volume: 0.65)
        }
    }

    func loadPreferences() {
        if prefs.object(forKey: kSoundEnabled) != nil {
            soundEnabled = prefs.bool(forKey: kSoundEnabled)
        }
        if prefs.object(forKey: kActiveOnly) != nil {
            activeOnly = prefs.bool(forKey: kActiveOnly)
        }
        if let saved = prefs.dictionary(forKey: kCustomOrigins) as? [String: [Double]] {
            for (id, coords) in saved where coords.count == 2 {
                customOrigins[id] = NSPoint(x: coords[0], y: coords[1])
            }
        }
    }

    func saveCustomOrigins() {
        var dict: [String: [Double]] = [:]
        for (id, pt) in customOrigins {
            dict[id] = [Double(pt.x), Double(pt.y)]
        }
        prefs.set(dict, forKey: kCustomOrigins)
    }

    func playGentleSound(named name: String, volume: Float) {
        guard soundEnabled else { return }
        let path = "/System/Library/Sounds/\(name).aiff"
        guard FileManager.default.fileExists(atPath: path) else { return }
        DispatchQueue.global(qos: .userInitiated).async {
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/usr/bin/afplay")
            proc.arguments = ["-v", String(format: "%.2f", volume), path]
            try? proc.run()
        }
    }

    func setupMenuBar() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem.button {
            button.title = "🫧"
            button.toolTip = "Agent Mesh v5.0 — Top-Bar Floating AI Buddies"
        }
        mainMenu = NSMenu()
        mainMenu.addItem(NSMenuItem.separator()) // Placeholder above static items for live agent rows

        mainMenu.addItem(NSMenuItem(title: "إظهار / إخفاء الفقاعات", action: #selector(toggleAllVisibility), keyEquivalent: "h"))
        mainMenu.addItem(NSMenuItem(title: "صفّ الفقاعات في الأعلى (إعادة الضبط)", action: #selector(resetAndArrangeBuddies), keyEquivalent: "a"))

        let activeItem = NSMenuItem(
            title: activeOnly ? "الوضع الحالي: النشطين فقط ✓" : "تبديل: النشطين فقط",
            action: #selector(toggleActiveOnly),
            keyEquivalent: "f"
        )
        activeOnlyMenuItem = activeItem
        mainMenu.addItem(activeItem)

        let muteItem = NSMenuItem(
            title: soundEnabled ? "كتم الأصوات 🔇" : "تفعيل الأصوات 🔊",
            action: #selector(toggleSound),
            keyEquivalent: "m"
        )
        muteMenuItem = muteItem
        mainMenu.addItem(muteItem)
        mainMenu.addItem(NSMenuItem(title: "تجربة الأصوات 🔔", action: #selector(testSounds), keyEquivalent: "t"))
        mainMenu.addItem(NSMenuItem(title: "اختبار إشعار تيليغرام 📲", action: #selector(testTelegram), keyEquivalent: "g"))
        mainMenu.addItem(NSMenuItem.separator())
        mainMenu.addItem(NSMenuItem(title: "تشغيل محاكاة حية ⚡", action: #selector(triggerDemo), keyEquivalent: "d"))
        mainMenu.addItem(NSMenuItem(title: "فتح اللوحة الكاملة في المتصفح", action: #selector(openDashboard), keyEquivalent: "o"))
        mainMenu.addItem(NSMenuItem.separator())
        mainMenu.addItem(NSMenuItem(title: "إغلاق Agent Mesh", action: #selector(quitApp), keyEquivalent: "q"))
        statusItem.menu = mainMenu
        refreshAgentMenuSection([])
    }

    func statusIcon(_ status: String) -> String {
        switch status {
        case "working": return "⚡"
        case "thinking": return "💭"
        case "delegating": return "⇄"
        case "needs_review": return "🔔"
        case "done": return "✅"
        case "failed": return "⚠️"
        default: return "💤"
        }
    }

    func refreshAgentMenuSection(_ agents: [AgentSummary]) {
        for item in agentMenuItems {
            mainMenu.removeItem(item)
        }
        agentMenuItems.removeAll()

        if agents.isEmpty {
            let empty = NSMenuItem(title: "لا توجد برامج مفتوحة حالياً", action: nil, keyEquivalent: "")
            empty.isEnabled = false
            mainMenu.insertItem(empty, at: 0)
            agentMenuItems.append(empty)
            return
        }

        for (idx, a) in agents.enumerated() {
            let icon = statusIcon(a.status)
            let msg = (a.message?.isEmpty == false) ? " — \(a.message!)" : ""
            let truncated = msg.count > 34 ? String(msg.prefix(34)) + "…" : msg
            let item = NSMenuItem(
                title: "\(icon) \(a.name)\(truncated)",
                action: #selector(focusAgentFromMenu(_:)),
                keyEquivalent: ""
            )
            item.representedObject = a.id
            mainMenu.insertItem(item, at: idx)
            agentMenuItems.append(item)
        }
    }

    func updateMenuBarBadge(activeCount: Int, alertCount: Int) {
        guard let button = statusItem.button else { return }
        if alertCount > 0 {
            button.title = "🫧🔔\(alertCount)"
        } else if activeCount > 0 {
            button.title = "🫧⚡\(activeCount)"
        } else {
            button.title = "🫧"
        }
    }

    func syncAgents() {
        guard let url = URL(string: "\(baseURL)/api/state") else { return }
        URLSession.shared.dataTask(with: url) { [weak self] data, _, _ in
            guard let self = self else { return }
            guard let data = data,
                  let decoded = try? JSONDecoder().decode(StateResponse.self, from: data) else {
                DispatchQueue.main.async {
                    self.offlineStreak += 1
                    if self.offlineStreak >= 3 && !self.buddyPanels.isEmpty {
                        self.reconcilePanels(agents: [])
                    }
                }
                return
            }
            DispatchQueue.main.async {
                self.offlineStreak = 0
                self.reconcilePanels(agents: decoded.agents)
            }
        }.resume()
    }

    func reconcilePanels(agents: [AgentSummary]) {
        let validIds = Set(agents.map { $0.id })
        latestAgents = Dictionary(uniqueKeysWithValues: agents.map { ($0.id, $0) })

        var layoutChanged = false
        for (id, panel) in buddyPanels where !validIds.contains(id) {
            panel.orderOut(nil)
            panel.close()
            buddyPanels.removeValue(forKey: id)
            lastStatuses.removeValue(forKey: id)
            pendingDoneTimers[id]?.invalidate()
            pendingDoneTimers.removeValue(forKey: id)
            layoutChanged = true
        }
        orderedIds.removeAll { !validIds.contains($0) }

        var anyNeedsReview = false
        var alertCount = 0
        var activeCount = 0
        let activeStates: Set<String> = ["working", "thinking", "delegating"]

        for agent in agents {
            let prev = lastStatuses[agent.id]
            lastStatuses[agent.id] = agent.status

            if activeStates.contains(agent.status) {
                activeCount += 1
                pendingDoneTimers[agent.id]?.invalidate()
                pendingDoneTimers.removeValue(forKey: agent.id)
            }

            if agent.status == "needs_review" {
                anyNeedsReview = true
                alertCount += 1
                pendingDoneTimers[agent.id]?.invalidate()
                pendingDoneTimers.removeValue(forKey: agent.id)
                if prev != "needs_review" {
                    playGentleSound(named: "Tink", volume: 0.65)
                }
            } else if agent.status == "failed" {
                alertCount += 1
                if prev != "failed" && prev != nil {
                    pendingDoneTimers[agent.id]?.invalidate()
                    pendingDoneTimers.removeValue(forKey: agent.id)
                    playGentleSound(named: "Basso", volume: 0.6)
                }
            } else if agent.status == "done" && prev != nil && activeStates.contains(prev!) {
                pendingDoneTimers[agent.id]?.invalidate()
                let agentId = agent.id
                pendingDoneTimers[agentId] = Timer.scheduledTimer(withTimeInterval: 4.5, repeats: false) { [weak self] _ in
                    guard let self = self else { return }
                    self.pendingDoneTimers.removeValue(forKey: agentId)
                    guard self.lastStatuses[agentId] == "done" else { return }
                    let now = Date()
                    if let lastAt = self.lastDoneSoundAt[agentId], now.timeIntervalSince(lastAt) < 25.0 {
                        return
                    }
                    self.lastDoneSoundAt[agentId] = now
                    self.playGentleSound(named: "Glass", volume: 0.72)
                }
            }

            if buddyPanels[agent.id] == nil {
                let idx = orderedIds.count
                orderedIds.append(agent.id)
                let panel = createBuddyPanel(agentId: agent.id, slotIndex: idx)
                buddyPanels[agent.id] = panel
                layoutChanged = true
            }

            guard let panel = buddyPanels[agent.id] else { continue }
            let isActive = agent.status != "sleeping"
            let shouldShow = allVisible && (!activeOnly || isActive)
            if shouldShow {
                if !panel.isVisible { panel.orderFrontRegardless() }
            } else {
                if panel.isVisible { panel.orderOut(nil) }
            }
        }

        needsReviewActive = anyNeedsReview
        updateMenuBarBadge(activeCount: activeCount, alertCount: alertCount)
        refreshAgentMenuSection(agents)

        if layoutChanged {
            arrangeBuddies(resetCustom: false)
        }
    }

    func frameForSlot(_ index: Int, agentId: String? = nil) -> NSRect {
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        if let id = agentId, let custom = customOrigins[id] {
            let cx = max(screen.minX + 4, min(custom.x, screen.maxX - buddySize.width - 4))
            let cy = max(screen.minY + 4, min(custom.y, screen.maxY - buddySize.height - 4))
            return NSRect(x: cx, y: cy, width: buddySize.width, height: buddySize.height)
        }
        let stepX = buddySize.width + horizontalGap
        let maxPerRow = max(1, Int((screen.width - sideMargin * 2) / stepX))
        let row = index / maxPerRow
        let col = index % maxPerRow
        let x = screen.maxX - sideMargin - buddySize.width - CGFloat(col) * stepX
        let y = screen.maxY - topMargin - buddySize.height - CGFloat(row) * (buddySize.height + 6)
        return NSRect(
            x: max(screen.minX + 8, x),
            y: max(screen.minY + 8, y),
            width: buddySize.width,
            height: buddySize.height
        )
    }

    func createBuddyPanel(agentId: String, slotIndex: Int) -> FloatingPanel {
        let frame = frameForSlot(slotIndex, agentId: agentId)
        let panel = FloatingPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.level = .floating
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true

        let cfg = WKWebViewConfiguration()
        cfg.userContentController.add(self, name: "meshPet")
        let webView = WKWebView(frame: NSRect(origin: .zero, size: buddySize), configuration: cfg)
        webView.autoresizingMask = [.width, .height]
        webView.setValue(false, forKey: "drawsBackground")

        let encodedId = agentId.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? agentId
        if let url = URL(string: "\(baseURL)/pet?agent=\(encodedId)") {
            webView.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10))
        }

        panel.contentView = webView
        if allVisible {
            panel.orderFrontRegardless()
        }
        return panel
    }

    func focusApp(for agentId: String) {
        let lower = agentId.lowercased()
        var candidates: [String] = []
        if lower.contains("antigravity") || lower.hasPrefix("sub_") {
            candidates = ["Antigravity"]
        } else if lower.contains("opencode") {
            candidates = ["OpenCode"]
        } else if lower.contains("gemini_desktop") {
            candidates = ["Gemini"]
        } else {
            candidates = ["iTerm2", "Warp", "Ghostty", "Terminal"]
        }

        let running = NSWorkspace.shared.runningApplications
        for target in candidates {
            if let app = running.first(where: {
                ($0.localizedName ?? "").localizedCaseInsensitiveContains(target)
                    && $0.activationPolicy == .regular
            }) {
                app.activate()
                return
            }
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String,
              let agentId = body["agentId"] as? String else { return }

        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            if action == "startDrag", let panel = self.buddyPanels[agentId], let ev = NSApp.currentEvent {
                panel.performDrag(with: ev)
                self.customOrigins[agentId] = panel.frame.origin
                self.saveCustomOrigins()
            } else if action == "focusApp" {
                self.focusApp(for: agentId)
            }
        }
    }

    @objc func focusAgentFromMenu(_ sender: NSMenuItem) {
        if let agentId = sender.representedObject as? String {
            focusApp(for: agentId)
        }
    }

    @objc func toggleAllVisibility() {
        allVisible.toggle()
        syncAgents()
    }

    @objc func toggleActiveOnly() {
        activeOnly.toggle()
        prefs.set(activeOnly, forKey: kActiveOnly)
        activeOnlyMenuItem?.title = activeOnly ? "الوضع الحالي: النشطين فقط ✓" : "تبديل: النشطين فقط"
        syncAgents()
    }

    @objc func toggleSound() {
        soundEnabled.toggle()
        prefs.set(soundEnabled, forKey: kSoundEnabled)
        muteMenuItem?.title = soundEnabled ? "كتم الأصوات 🔇" : "تفعيل الأصوات 🔊"
        if soundEnabled {
            playGentleSound(named: "Tink", volume: 0.65)
        }
    }

    @objc func testSounds() {
        playGentleSound(named: "Tink", volume: 0.65)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.9) { [weak self] in
            self?.playGentleSound(named: "Glass", volume: 0.72)
        }
    }

    @objc func testTelegram() {
        guard let url = URL(string: "\(baseURL)/api/telegram/test") else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = "{}".data(using: .utf8)
        URLSession.shared.dataTask(with: req) { [weak self] _, resp, _ in
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                DispatchQueue.main.async {
                    self?.playGentleSound(named: "Glass", volume: 0.65)
                }
            }
        }.resume()
    }

    @objc func resetAndArrangeBuddies() {
        customOrigins.removeAll()
        prefs.removeObject(forKey: kCustomOrigins)
        arrangeBuddies(resetCustom: true)
    }

    func arrangeBuddies(resetCustom: Bool) {
        for (idx, id) in orderedIds.enumerated() {
            if !resetCustom && customOrigins[id] != nil { continue }
            guard let panel = buddyPanels[id] else { continue }
            let target = frameForSlot(idx, agentId: resetCustom ? nil : id)
            NSAnimationContext.runAnimationGroup { ctx in
                ctx.duration = 0.22
                ctx.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
                panel.animator().setFrame(target, display: true)
            }
        }
    }

    @objc func triggerDemo() {
        guard let url = URL(string: "\(baseURL)/api/demo") else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = "{}".data(using: .utf8)
        URLSession.shared.dataTask(with: req).resume()
    }

    @objc func openDashboard() {
        if let url = URL(string: baseURL) {
            NSWorkspace.shared.open(url)
        }
    }

    @objc func quitApp() {
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
