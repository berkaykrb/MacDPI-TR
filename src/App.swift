import Cocoa
import Darwin

struct CommandResult {
    let code: Int32
    let output: String
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    let statusLabel = NSTextField(labelWithString: L("Durum kontrol ediliyor…"))
    let detailLabel = NSTextField(wrappingLabelWithString: "")
    let messageLabel = NSTextField(wrappingLabelWithString: "")
    let spinner = NSProgressIndicator()
    let profiles = NSPopUpButton(frame: .zero, pullsDown: false)
    let languages = NSPopUpButton(frame: .zero, pullsDown: false)
    let subtitleLabel = NSTextField(labelWithString: "")
    let noteLabel = NSTextField(wrappingLabelWithString: "")
    let footLabel = NSTextField(labelWithString: "")
    let logsButton = NSButton(title: "", target: nil, action: nil)
    let startButton = NSButton(title: L("Başlat"), target: nil, action: nil)
    let stopButton = NSButton(title: L("Durdur"), target: nil, action: nil)
    let syncButton = NSButton(title: L("Durumu eşitle"), target: nil, action: nil)
    let repairButton = NSButton(title: L("Ağ ayarlarını onar"), target: nil, action: nil)
    let testButton = NSButton(title: L("Erişimi test et"), target: nil, action: nil)
    let reconnectCheckbox = NSButton(checkboxWithTitle: L("Bağlantı koptuğunda otomatik yeniden bağlan"), target: nil, action: nil)
    let reconnectHint = NSTextField(wrappingLabelWithString: "")
    var reconnectAcknowledgement: (value: Bool, deadline: Date)?
    var reconnectSettingInFlight = false
    var reconnectNotice = ""
    var model = ConnectionModel()
    var timer: Timer?
    var testRunning = false
    var pendingQuit = false
    let resources = Bundle.main.resourceURL!
    let profileKeys = ["strong", "standard", "sni"]

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        let menu = NSMenu()
        let item = NSMenuItem()
        menu.addItem(item)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: L("MacDPI TR'den Çık"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = appMenu
        NSApp.mainMenu = menu

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 600, height: 660),
                          styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "MacDPI TR"
        window.center()
        let root = NSStackView()
        root.orientation = .vertical
        root.alignment = .leading
        root.spacing = 16
        root.translatesAutoresizingMaskIntoConstraints = false
        window.contentView!.addSubview(root)
        NSLayoutConstraint.activate([
            root.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor, constant: 30),
            root.trailingAnchor.constraint(equalTo: window.contentView!.trailingAnchor, constant: -30),
            root.topAnchor.constraint(equalTo: window.contentView!.topAnchor, constant: 26)
        ])
        let title = NSTextField(labelWithString: "MacDPI TR")
        title.font = .systemFont(ofSize: 30, weight: .bold)
        languages.addItems(withTitles: ["English", "Türkçe"])
        languages.selectItem(at: AppLanguage.current == "tr" ? 1 : 0)
        languages.target = self
        languages.action = #selector(languageChanged)
        let spacer = NSView()
        let header = NSStackView(views: [title, spacer, languages])
        header.spacing = 20
        root.addArrangedSubview(header)
        header.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true
        let subtitle = subtitleLabel
        subtitle.stringValue = L("Türkiye · Discord & Roblox")
        subtitle.font = .systemFont(ofSize: 15, weight: .medium)
        subtitle.textColor = .secondaryLabelColor
        root.addArrangedSubview(subtitle)
        let separator = NSBox()
        separator.boxType = .separator
        root.addArrangedSubview(separator)
        separator.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true

        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        statusLabel.font = .systemFont(ofSize: 20, weight: .semibold)
        let statusRow = NSStackView(views: [spinner, statusLabel])
        statusRow.spacing = 10
        root.addArrangedSubview(statusRow)
        detailLabel.font = .systemFont(ofSize: 12)
        detailLabel.textColor = .secondaryLabelColor
        root.addArrangedSubview(detailLabel)
        detailLabel.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true
        messageLabel.font = .systemFont(ofSize: 12)
        messageLabel.textColor = .systemOrange
        root.addArrangedSubview(messageLabel)
        messageLabel.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true

        profiles.addItems(withTitles: [L("Önerilen — 1 bayt TLS + Google DoH"), L("Dengeli — 8 bayt TLS + Cloudflare DoH"), L("Alternatif SNI — Google DoH")])
        root.addArrangedSubview(profiles)
        profiles.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true
        for (button, action) in [(startButton, #selector(start)), (stopButton, #selector(stop)), (syncButton, #selector(syncStatus))] {
            button.target = self
            button.action = action
            button.bezelStyle = .rounded
            button.controlSize = .large
        }
        startButton.keyEquivalent = "\r"
        let row = NSStackView(views: [startButton, stopButton, syncButton])
        row.spacing = 10
        root.addArrangedSubview(row)

        reconnectCheckbox.target = self
        reconnectCheckbox.action = #selector(reconnectSettingChanged)
        reconnectCheckbox.state = UserDefaults.standard.bool(forKey: "autoReconnect") ? .on : .off
        reconnectCheckbox.toolTip = L("Pencere kapalıyken de yeniden dener. Durdur düğmesi yeniden bağlanmayı iptal eder.")
        root.addArrangedSubview(reconnectCheckbox)
        reconnectHint.font = .systemFont(ofSize: 11)
        reconnectHint.textColor = .secondaryLabelColor
        root.addArrangedSubview(reconnectHint)
        reconnectHint.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true

        let note = noteLabel
        note.stringValue =
            L("Bağlantı arka planda çalışır. Başlatırken macOS yönetici izni isteyebilir. Terminal penceresi açılmaz.\n\n") +
            L("Bağlandıktan sonra Discord ve Roblox'u yeniden aç. Bitirince Durdur'a bas; önceki ağ ayarların geri yüklenir.\n\n") +
            L("TUN modu deneyseldir. VPN değildir ve IP adresini gizlemez. Ağ değiştirirken önce bağlantıyı durdur.")
        note.font = .systemFont(ofSize: 12)
        note.textColor = .secondaryLabelColor
        root.addArrangedSubview(note)
        note.widthAnchor.constraint(equalTo: root.widthAnchor).isActive = true

        testButton.target = self
        testButton.action = #selector(test)
        repairButton.target = self
        repairButton.action = #selector(repair)
        logsButton.title = L("Günlükler")
        logsButton.target = self
        logsButton.action = #selector(logs)
        let tools = NSStackView(views: [testButton, repairButton, logsButton])
        tools.spacing = 8
        root.addArrangedSubview(tools)
        let foot = footLabel
        foot.stringValue = L("Sürüm 1.4.0 · SpoofDPI 1.7.0 · Apple Silicon")
        foot.font = .systemFont(ofSize: 10)
        foot.textColor = .tertiaryLabelColor
        root.addArrangedSubview(foot)
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.refresh() }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    static func shellQuote(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }
    static func appleScriptString(_ value: String) -> String {
        value.replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "\\r")
    }

    func runCommand(_ arguments: [String], privileged: Bool, completion: @escaping (CommandResult) -> Void) {
        let controller = resources.appendingPathComponent("controller.py").path
        let arguments = arguments + ["--language", AppLanguage.current]
        DispatchQueue.global(qos: .userInitiated).async {
            let p = Process()
            let pipe = Pipe()
            if privileged {
                let command = (["/usr/bin/python3", controller] + arguments).map(Self.shellQuote).joined(separator: " ")
                let script = "do shell script \"\(Self.appleScriptString(command))\" with administrator privileges"
                p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
                p.arguments = ["-e", script]
            } else {
                p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
                p.arguments = [controller] + arguments
            }
            p.standardOutput = pipe
            p.standardError = pipe
            p.standardInput = FileHandle.nullDevice
            let result: CommandResult
            do {
                try p.run()
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                p.waitUntilExit()
                result = CommandResult(code: p.terminationStatus, output: String(decoding: data, as: UTF8.self))
            } catch {
                result = CommandResult(code: 1, output: error.localizedDescription)
            }
            DispatchQueue.main.async { completion(result) }
        }
    }

    func operation(_ action: String, extra: [String] = [], privileged: Bool) {
        guard model.pendingAction == nil else { return }
        model.begin(action, authorized: privileged)
        render()
        executeOperation(action, extra: extra, privileged: privileged)
    }

    func executeOperation(_ action: String, extra: [String], privileged: Bool) {
        runCommand([action] + extra, privileged: privileged) { [weak self] result in
            guard let self = self else { return }
            // The old Terminal session has no IPC socket. Upgrade/repair actions
            // use the normal macOS authorization sheet only when it is needed.
            if result.code == 77 && !privileged {
                self.model.begin(action, authorized: true)
                self.render()
                self.executeOperation(action, extra: extra, privileged: true)
                return
            }
            let error: String?
            if result.code == 0 { error = nil }
            else if result.output.contains("(-128)") { error = L("Yönetici izni iptal edildi. Bağlantı durumu değişmedi.") }
            else { error = result.output.trimmingCharacters(in: .whitespacesAndNewlines) }
            self.model.finish(StatusReader.read(), error: error)
            self.render()
            if self.pendingQuit {
                let stopped = result.code == 0 && self.model.phase == .idle
                self.pendingQuit = false
                NSApp.reply(toApplicationShouldTerminate: stopped)
            }
        }
    }

    @objc func start() {
        guard model.canStart else { return }
        reconnectNotice = ""
        operation("start", extra: ["--profile", profileKeys[profiles.indexOfSelectedItem], "--owner-uid", String(getuid()),
            "--auto-reconnect", reconnectCheckbox.state == .on ? "on" : "off"], privileged: true)
    }
    @objc func stop() {
        guard model.canStop else { return }
        operation("stop", privileged: false)
    }
    @objc func syncStatus() { operation("sync", privileged: true) }
    @objc func repair() {
        guard model.canRepair else { return }
        operation("recover", privileged: true)
    }
    @objc func logs() {
        runCommand(["logs"], privileged: false) { [weak self] result in
            guard let self = self else { return }
            if result.code == 77 {
                self.runCommand(["logs"], privileged: true) { result in self.showText(L("Günlükler"), result.output) }
            } else {
                self.showText(L("Günlükler"), result.output)
            }
        }
    }
    @objc func test() {
        guard !testRunning else { return }
        testRunning = true
        testButton.title = L("Test ediliyor…")
        render()
        let script = resources.appendingPathComponent("diagnostics.py").path
        let language = AppLanguage.current
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let p = Process()
            let pipe = Pipe()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
            p.arguments = [script, "--language", language]
            p.standardOutput = pipe
            p.standardError = pipe
            p.standardInput = FileHandle.nullDevice
            var output: String
            do {
                try p.run()
                output = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                p.waitUntilExit()
            } catch { output = error.localizedDescription }
            let text = output
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.testRunning = false
                self.testButton.title = L("Erişimi test et")
                self.render()
                self.showText(L("Erişim testi"), text)
            }
        }
    }

    func showText(_ title: String, _ text: String) {
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 670, height: 420), styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        panel.title = title
        let scroll = NSScrollView(frame: panel.contentView!.bounds)
        scroll.autoresizingMask = [.width, .height]
        scroll.hasVerticalScroller = true
        let view = NSTextView(frame: scroll.bounds)
        view.isEditable = false
        view.isSelectable = true
        view.font = .monospacedSystemFont(ofSize: 12, weight: .regular)
        view.textContainerInset = NSSize(width: 16, height: 16)
        view.autoresizingMask = [.width]
        view.isVerticallyResizable = true
        view.textContainer?.widthTracksTextView = true
        view.string = text
        scroll.documentView = view
        panel.contentView!.addSubview(scroll)
        panel.center()
        panel.isReleasedWhenClosed = false
        // Retain utility windows independently of the main connection window.
        panels.append(panel)
        panel.makeKeyAndOrderFront(nil)
    }
    var panels: [NSPanel] = []

    func refresh() {
        let snapshot = StatusReader.read()
        model.receive(snapshot)
        let active = ["connected", "reconnecting"].contains(snapshot.phase)
        if let acknowledgement = reconnectAcknowledgement {
            if snapshot.auto_reconnect == acknowledgement.value {
                reconnectAcknowledgement = nil
                reconnectSettingInFlight = false
            } else if Date() >= acknowledgement.deadline {
                reconnectAcknowledgement = nil
                reconnectSettingInFlight = false
                reconnectNotice = "Ayar bir sonraki bağlantıda uygulanacak."
            }
        } else if active, !reconnectSettingInFlight, reconnectNotice.isEmpty, let enabled = snapshot.auto_reconnect {
            reconnectCheckbox.state = enabled ? .on : .off
            UserDefaults.standard.set(enabled, forKey: "autoReconnect")
        }
        if active && snapshot.auto_reconnect == nil && reconnectCheckbox.state == .on {
            reconnectNotice = "Ayar bir sonraki bağlantıda uygulanacak."
        }
        render()
    }

    @objc func reconnectSettingChanged() {
        let enabled = reconnectCheckbox.state == .on
        UserDefaults.standard.set(enabled, forKey: "autoReconnect")
        reconnectNotice = ""
        guard [.connected, .reconnecting].contains(model.phase) else { render(); return }
        guard model.backend.capabilities?.contains("auto_reconnect") == true else {
            reconnectNotice = "Ayar bir sonraki bağlantıda uygulanacak."
            render()
            return
        }
        reconnectSettingInFlight = true
        render()
        runCommand(["configure", "--auto-reconnect", enabled ? "on" : "off"], privileged: false) { [weak self] result in
            guard let self = self else { return }
            if result.code == 0 {
                self.reconnectAcknowledgement = (enabled, Date().addingTimeInterval(5))
            } else {
                self.reconnectSettingInFlight = false
                self.reconnectNotice = "Ayar bir sonraki bağlantıda uygulanacak."
            }
            self.refresh()
        }
    }
    func render() {
        let title: String
        let detail: String
        switch model.phase {
        case .idle:
            title = L("Bağlantı kapalı")
            detail = L("Önerilen profille Başlat'a bas. Bağlantı arka planda çalışacak.")
        case .authorizing:
            title = L("Yönetici izni bekleniyor…")
            detail = L("macOS izin penceresini tamamla. Parolan uygulamaya kaydedilmez.")
        case .starting:
            title = L("Bağlanıyor…")
            detail = L("Ağ bağlantısı ve şifreli DNS hazırlanıyor.")
        case .connected:
            title = L("● Bağlantı açık")
            detail = "\(L(model.backend.profile ?? "")) · \(model.backend.service ?? "")\n" +
                ((model.backend.legacy == true || model.backend.schema == nil)
                    ? L("Mevcut oturum algılandı. Sonraki başlatmada Terminal açılmayacak.")
                    : L("Arka planda çalışıyor. Durdur ile önceki ağ ayarlarına dönebilirsin."))
        case .reconnecting:
            title = L("Yeniden bağlanıyor…")
            let seconds = max(0, Int(ceil((model.backend.retry_at ?? Date().timeIntervalSince1970) - Date().timeIntervalSince1970)))
            detail = String(format: L("Deneme %d · %d saniye sonra. İptal etmek için Durdur'a bas."), model.backend.retry_attempt ?? 1, seconds)
        case .stopping:
            title = L("Durduruluyor…")
            detail = L("Önceki ağ ayarların geri yükleniyor.")
        case .repairing:
            title = L("Ağ ayarları onarılıyor…")
            detail = L("Önceki oturumdan kalan ayarlar kontrol ediliyor.")
        case .unknown:
            title = L("Bağlantı durumu eşitlenmeli")
            detail = L("Mevcut bağlantının durumunu güvenli biçimde kontrol et.")
        case .failed:
            title = L("İşlem tamamlanamadı")
            detail = L("Aşağıdaki bilgiyi kontrol edip yeniden deneyebilirsin.")
        case .recoveryRequired:
            title = L("Ağ ayarları kontrol edilmeli")
            detail = L("Yeniden bağlanmadan önce Ağ ayarlarını onar düğmesini kullan.")
        }
        statusLabel.stringValue = title
        statusLabel.textColor = model.phase == .connected ? .systemGreen : (.labelColor)
        detailLabel.stringValue = detail
        messageLabel.stringValue = L(model.message)
        messageLabel.textColor = [.failed, .unknown, .recoveryRequired].contains(model.phase) ? .systemOrange : .secondaryLabelColor
        messageLabel.isHidden = model.message.isEmpty
        if model.isBusy { spinner.startAnimation(nil) } else { spinner.stopAnimation(nil) }
        startButton.isEnabled = model.canStart
        stopButton.isEnabled = model.canStop
        profiles.isEnabled = model.canStart
        syncButton.isHidden = model.phase != .unknown
        syncButton.isEnabled = model.pendingAction == nil
        repairButton.isEnabled = model.canRepair
        testButton.isEnabled = !testRunning && !model.isBusy
        reconnectCheckbox.isEnabled = !reconnectSettingInFlight && model.pendingAction == nil &&
            ![.authorizing, .starting, .stopping, .repairing].contains(model.phase)
        reconnectHint.stringValue = reconnectNotice.isEmpty
            ? L("Pencere kapalıyken de yeniden dener. Durdur düğmesi yeniden bağlanmayı iptal eder.")
            : L(reconnectNotice)
    }

    @objc func languageChanged() {
        AppLanguage.current = languages.indexOfSelectedItem == 1 ? "tr" : "en"
        UserDefaults.standard.set(AppLanguage.current, forKey: "appLanguage")
        startButton.title = L("Başlat")
        stopButton.title = L("Durdur")
        syncButton.title = L("Durumu eşitle")
        repairButton.title = L("Ağ ayarlarını onar")
        testButton.title = L(testRunning ? L("Test ediliyor…") : L("Erişimi test et"))
        logsButton.title = L("Günlükler")
        subtitleLabel.stringValue = L("Türkiye · Discord & Roblox")
        footLabel.stringValue = L("Sürüm 1.4.0 · SpoofDPI 1.7.0 · Apple Silicon")
        reconnectCheckbox.title = L("Bağlantı koptuğunda otomatik yeniden bağlan")
        reconnectCheckbox.toolTip = L("Pencere kapalıyken de yeniden dener. Durdur düğmesi yeniden bağlanmayı iptal eder.")
        noteLabel.stringValue = L("Bağlantı arka planda çalışır. Başlatırken macOS yönetici izni isteyebilir. Terminal penceresi açılmaz.\n\n") +
            L("Bağlandıktan sonra Discord ve Roblox'u yeniden aç. Bitirince Durdur'a bas; önceki ağ ayarların geri yüklenir.\n\n") +
            L("TUN modu deneyseldir. VPN değildir ve IP adresini gizlemez. Ağ değiştirirken önce bağlantıyı durdur.")
        let selected = max(0, profiles.indexOfSelectedItem)
        profiles.removeAllItems()
        profiles.addItems(withTitles: [L("Önerilen — 1 bayt TLS + Google DoH"), L("Dengeli — 8 bayt TLS + Cloudflare DoH"), L("Alternatif SNI — Google DoH")])
        profiles.selectItem(at: selected)
        NSApp.mainMenu?.items.first?.submenu?.items.first?.title = L("MacDPI TR'den Çık")
        render()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if model.pendingAction != nil || (model.isBusy && model.phase != .reconnecting) { return .terminateCancel }
        if [.connected, .reconnecting].contains(model.phase) {
            let alert = NSAlert()
            alert.messageText = L("Bağlantıyı kapatarak çıkılsın mı?")
            alert.informativeText = L("Arka planda sürdür seçeneği bağlantıyı açık tutar. Uygulamayı yeniden açınca yönetmeye devam edebilirsin.")
            alert.addButton(withTitle: L("Bağlantıyı kapat ve çık"))
            alert.addButton(withTitle: L("Arka planda sürdür"))
            alert.addButton(withTitle: L("Vazgeç"))
            switch alert.runModal() {
            case .alertFirstButtonReturn:
                pendingQuit = true
                stop()
                return .terminateLater
            case .alertSecondButtonReturn: return .terminateNow
            default: return .terminateCancel
            }
        }
        return .terminateNow
    }
}
