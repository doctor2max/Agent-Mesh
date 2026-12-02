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
}

struct StateResponse: Decodable {
    let agents: [AgentSummary]
}

class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler {
    var statusItem: NSStatusItem!
    var muteMenuItem: NSMenuItem?
    var buddyPanels: [String: FloatingPanel] = [:]
    var orderedIds: [String] = []
    var lastStatuses: [String: String] = [:]
    var pendingDoneTimers: [String: Timer] = [:]
    var lastDoneSoundAt: [String: Date] = [:]
    var syncTimer: Timer?
    var reminderTimer: Timer?
    var allVisible = true
    var activeOnly = false
    var soundEnabled = true
    var needsReviewActive = false
    var port: String = "5055"

    // Compact size for sleek top-row horizontal strip
    let buddySize = NSSize(width: 138, height: 146)
    let horizontalGap: CGFloat = 8
    let topMargin: CGFloat = 6
    let sideMargin: CGFloat = 14

    var baseURL: String { "http://127.0.0.1:\(port)" }

    func applicationDidFinishLaunching(_ notification: Notification) {
        if let p = ProcessInfo.processInfo.environment["AGENT_MESH_PORT"], !p.isEmpty {
            port = p
        }
        setupMenuBar()
        syncAgents()
        syncTimer = Timer.scheduledTimer(withTimeInterval: 1.2, repeats: true) { [weak self] _ in
            self?.syncAgents()
        }
        // Gentle repeating chime every 6.5s ONLY while an agent needs user approval/input
        reminderTimer = Timer.scheduledTimer(withTimeInterval: 6.5, repeats: true) { [weak self] _ in
            guard let self = self, self.needsReviewActive else { return }
            self.playGentleSound(named: "Tink", volume: 0.65)
        }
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
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "إظهار / إخفاء الفقاعات", action: #selector(toggleAllVisibility), keyEquivalent: "h"))
        menu.addItem(NSMenuItem(title: "صفّ الفقاعات في الأعلى", action: #selector(arrangeBuddies), keyEquivalent: "a"))
        menu.addItem(NSMenuItem(title: "تبديل: الكل / النشطين فقط", action: #selector(toggleActiveOnly), keyEquivalent: "f"))
        let muteItem = NSMenuItem(title: "كتم الأصوات 🔇", action: #selector(toggleSound), keyEquivalent: "m")
        muteMenuItem = muteItem
        menu.addItem(muteItem)
        menu.addItem(NSMenuItem(title: "تجربة الأصوات 🔔", action: #selector(testSounds), keyEquivalent: "t"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "تشغيل محاكاة حية ⚡", action: #selector(triggerDemo), keyEquivalent: "d"))
        menu.addItem(NSMenuItem(title: "فتح اللوحة الكاملة في المتصفح", action: #selector(openDashboard), keyEquivalent: "o"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "إغلاق Agent Mesh", action: #selector(quitApp), keyEquivalent: "q"))
        statusItem.menu = menu
    }

    func syncAgents() {
        guard let url = URL(string: "\(baseURL)/api/state") else { return }
        URLSession.shared.dataTask(with: url) { [weak self] data, _, _ in
            guard let self = self, let data = data,
                  let decoded = try? JSONDecoder().decode(StateResponse.self, from: data) else {
                return
            }
            DispatchQueue.main.async {
                self.reconcilePanels(agents: decoded.agents)
            }
        }.resume()
    }

    func reconcilePanels(agents: [AgentSummary]) {
        let validIds = Set(agents.map { $0.id })

        // Close panels for removed agents
        var layoutChanged = false
        for (id, panel) in buddyPanels where !validIds.contains(id) {
            panel.orderOut(nil)
            panel.close()
            buddyPanels.removeValue(forKey: id)
            lastStatuses.removeValue(forKey: id)
            layoutChanged = true
        }
        orderedIds.removeAll { !validIds.contains($0) }

        var anyNeedsReview = false
        let activeStates: Set<String> = ["working", "thinking", "delegating"]

        for agent in agents {
            let prev = lastStatuses[agent.id]
            lastStatuses[agent.id] = agent.status

            // If agent resumed active work, cancel any pending sub-task completion chime
            if activeStates.contains(agent.status) {
                pendingDoneTimers[agent.id]?.invalidate()
                pendingDoneTimers.removeValue(forKey: agent.id)
            }

            if agent.status == "needs_review" {
                anyNeedsReview = true
                pendingDoneTimers[agent.id]?.invalidate()
                pendingDoneTimers.removeValue(forKey: agent.id)
                if prev != "needs_review" {
                    playGentleSound(named: "Tink", volume: 0.65)
                }
            } else if agent.status == "done" && prev != nil && activeStates.contains(prev!) {
                // Debounce 4.5s + 25s cooldown so sub-task steps never chime — only TRUE full completion!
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
            } else if agent.status == "failed" && prev != "failed" && prev != nil {
                pendingDoneTimers[agent.id]?.invalidate()
                pendingDoneTimers.removeValue(forKey: agent.id)
                playGentleSound(named: "Basso", volume: 0.6)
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
        if layoutChanged {
            arrangeBuddies()
        }
    }

    /// Arranges all buddies in a neat horizontal row along the top edge of the screen
    func frameForSlot(_ index: Int) -> NSRect {
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let stepX = buddySize.width + horizontalGap
        let maxPerRow = max(1, Int((screen.width - sideMargin * 2) / stepX))
        let row = index / maxPerRow
        let col = index % maxPerRow
        // Align along top-right going left so it stays unobtrusive under the menu bar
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
        let frame = frameForSlot(slotIndex)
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

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String,
              let agentId = body["agentId"] as? String else { return }

        DispatchQueue.main.async { [weak self] in
            guard let self = self, let panel = self.buddyPanels[agentId] else { return }
            if action == "startDrag", let ev = NSApp.currentEvent {
                panel.performDrag(with: ev)
            }
        }
    }

    @objc func toggleAllVisibility() {
        allVisible.toggle()
        syncAgents()
    }

    @objc func toggleActiveOnly() {
        activeOnly.toggle()
        syncAgents()
    }

    @objc func toggleSound() {
        soundEnabled.toggle()
        muteMenuItem?.title = soundEnabled ? "كتم الأصوات 🔇" : "تفعيل الأصوات 🔊"
        if soundEnabled {
            playGentleSound(named: "Tink", volume: 0.65)
        }
    }

    @objc func testSounds() {
        playGentleSound(named: "Tink", volume: 0.65)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.9) { [weak self] in
            self?.playGentleSound(named: "Glass", volume: 0.75)
        }
    }

    @objc func arrangeBuddies() {
        for (idx, id) in orderedIds.enumerated() {
            guard let panel = buddyPanels[id] else { continue }
            let target = frameForSlot(idx)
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
