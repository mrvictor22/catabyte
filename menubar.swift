// Catabyte.app — barra de menú + servicio + permisos.
// Arranca `catabyte.py daemon` como proceso hijo: así macOS le atribuye a Catabyte.app
// (y no a python) los accesos al disco, y los diálogos de permiso salen a su nombre.
// Se arma, firma e instala con install.sh.
import AppKit
import ServiceManagement
import UserNotifications

let home = NSHomeDirectory()
let dataDir = ProcessInfo.processInfo.environment["CATABYTE_HOME"] ?? (home + "/.catabyte")
let fdaSettings = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles")!
let notifSettings = URL(string: "x-apple.systempreferences:com.apple.preference.notifications")!

func hasFullDiskAccess() -> Bool {
    // Rutas que macOS solo deja leer con Acceso total al disco. Ojo: la TCC.db por usuario
    // (~/Library/Application Support/com.apple.TCC) ya no existe en macOS 27; no usarla.
    let fd = open("/Library/Application Support/com.apple.TCC/TCC.db", O_RDONLY)
    if fd >= 0 { close(fd); return true }
    return [home + "/Library/Safari", home + "/Library/Mail"].contains {
        (try? FileManager.default.contentsOfDirectory(atPath: $0)) != nil
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    var item: NSStatusItem!
    var port = 7878
    var daemon: Process?
    var quitting = false
    var fda = hasFullDiskAccess()
    var lastNotified = Date().timeIntervalSince1970
    var window: NSWindow?
    let defaults = UserDefaults.standard
    let infoItem = NSMenuItem(title: "Catabyte", action: nil, keyEquivalent: "")
    let fdaItem = NSMenuItem(title: "⚠︎ Falta Acceso total al disco…", action: #selector(showPermissions), keyEquivalent: "")
    let notifItem = NSMenuItem(title: "⚠︎ Notificaciones desactivadas…", action: #selector(openNotifSettings), keyEquivalent: "")
    let loginItem = NSMenuItem(title: "Abrir al iniciar sesión", action: #selector(toggleLogin), keyEquivalent: "")

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let img = Bundle.main.image(forResource: "menubar") {  // plantilla: macOS la tiñe claro/oscuro
            img.isTemplate = true
            img.size = NSSize(width: 18, height: 18)
            item.button?.image = img
            item.button?.imagePosition = .imageLeading
        }
        let menu = NSMenu()
        infoItem.isEnabled = false
        menu.addItem(infoItem)
        for i in [fdaItem, notifItem] { i.target = self; i.isHidden = true; menu.addItem(i) }
        menu.addItem(NSMenuItem.separator())
        addItem(menu, "Abrir panel", #selector(openPanel), "o")
        addItem(menu, "Limpiar…", #selector(openClean), "")
        addItem(menu, "Escanear ahora", #selector(scanNow), "")
        loginItem.target = self
        menu.addItem(loginItem)
        menu.addItem(NSMenuItem.separator())
        addItem(menu, "Salir de Catabyte", #selector(quitApp), "q")
        item.menu = menu

        if !defaults.bool(forKey: "loginRegistered") {
            try? SMAppService.mainApp.register()
            defaults.set(true, forKey: "loginRegistered")
        }
        let center = UNUserNotificationCenter.current()
        center.delegate = self
        center.requestAuthorization(options: [.alert, .sound]) { _, _ in
            DispatchQueue.main.async { self.refresh() }
        }
        startDaemon()
        // macOS suele aplicar el permiso recién al reabrir la app: re-escanear también en ese caso
        if fda && !defaults.bool(forKey: "hadFDA") { fdaGranted(restart: false) }
        defaults.set(fda, forKey: "hadFDA")
        refresh()
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.tick() }
        if !fda && !defaults.bool(forKey: "noAskFDA") {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.showPermissions() }
        }
    }

    func addItem(_ menu: NSMenu, _ title: String, _ action: Selector, _ key: String) {
        let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
        i.target = self
        menu.addItem(i)
    }

    func applicationWillTerminate(_ notification: Notification) {
        quitting = true
        daemon?.terminate()
    }

    // ---- servicio (catabyte.py daemon) ----
    func startDaemon() {
        guard !quitting, let script = Bundle.main.path(forResource: "catabyte", ofType: "py") else { return }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = [script, "daemon"]
        var env = ProcessInfo.processInfo.environment
        env["CATABYTE_APP"] = "1"
        p.environment = env
        p.qualityOfService = .background  // CPU e I/O de baja prioridad, como el LaunchAgent
        let logPath = dataDir + "/daemon.log"
        try? FileManager.default.createDirectory(atPath: dataDir, withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: logPath) {
            FileManager.default.createFile(atPath: logPath, contents: nil)
        }
        if let h = FileHandle(forWritingAtPath: logPath) {
            h.seekToEndOfFile()
            p.standardOutput = h
            p.standardError = h
        }
        p.terminationHandler = { [weak self] _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 5) { self?.startDaemon() }
        }
        do { try p.run(); daemon = p } catch { NSLog("Catabyte: no pude arrancar el servicio: \(error)") }
    }

    func post(_ path: String) {
        guard let url = URL(string: "http://127.0.0.1:\(port)\(path)") else { return }
        var r = URLRequest(url: url)
        r.httpMethod = "POST"
        r.setValue("1", forHTTPHeaderField: "X-Catabyte")
        URLSession.shared.dataTask(with: r).resume()
    }

    func tick() {
        refresh()
        pollAlerts()
        if !fda { checkFDA() }
    }

    // ---- barra de menú ----
    func refresh() {
        var title = "Catabyte …"
        var color: NSColor? = nil
        var info = "Esperando al servicio de Catabyte"
        if let data = FileManager.default.contents(atPath: dataDir + "/status.json"),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let free = (obj["free"] as? NSNumber)?.doubleValue,
           let total = (obj["total"] as? NSNumber)?.doubleValue, total > 0 {
            if let p = (obj["port"] as? NSNumber)?.intValue { port = p }
            let level = obj["level"] as? String ?? "ok"
            let gb = free / 1_000_000_000
            let mark = level == "crit" ? "■ " : (level == "warn" ? "▲ " : "")
            title = String(format: "%@%.0f GB", mark, gb)
            if level == "crit" { color = NSColor.systemRed }
            else if level == "warn" { color = NSColor.systemOrange }
            let scanning = (obj["scanning"] as? Bool) == true ? " · escaneando…" : ""
            info = String(format: "%.1f GB libres de %.0f GB (%.0f %%)%@",
                          gb, total / 1_000_000_000, 100 * free / total, scanning)
        }
        var attrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium)
        ]
        if let c = color { attrs[.foregroundColor] = c }
        item.button?.attributedTitle = NSAttributedString(string: title, attributes: attrs)
        infoItem.title = info
        fdaItem.isHidden = fda
        loginItem.state = SMAppService.mainApp.status == .enabled ? .on : .off
        UNUserNotificationCenter.current().getNotificationSettings { s in
            DispatchQueue.main.async { self.notifItem.isHidden = s.authorizationStatus != .denied }
        }
    }

    @objc func openPanel() {
        if let url = URL(string: "http://127.0.0.1:\(port)") { NSWorkspace.shared.open(url) }
    }

    @objc func openClean() {
        if let url = URL(string: "http://127.0.0.1:\(port)/#limpiar") { NSWorkspace.shared.open(url) }
    }

    @objc func scanNow() { post("/api/scan") }

    @objc func toggleLogin() {
        let s = SMAppService.mainApp
        if s.status == .enabled { try? s.unregister() } else { try? s.register() }
        if s.status == .requiresApproval { SMAppService.openSystemSettingsLoginItems() }
        refresh()
    }

    @objc func openNotifSettings() { NSWorkspace.shared.open(notifSettings) }

    @objc func quitApp() { NSApp.terminate(nil) }

    // ---- notificaciones: el servicio las encola, la app las muestra ----
    func pollAlerts() {
        guard let url = URL(string: "http://127.0.0.1:\(port)/api/pending?since=\(lastNotified)") else { return }
        URLSession.shared.dataTask(with: url) { data, _, _ in
            guard let data = data,
                  let arr = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else { return }
            DispatchQueue.main.async {
                for a in arr {
                    let ts = (a["ts"] as? NSNumber)?.doubleValue ?? 0
                    if ts <= self.lastNotified { continue }
                    self.lastNotified = ts
                    self.show(a["title"] as? String ?? "", a["body"] as? String ?? "")
                }
            }
        }.resume()
    }

    func show(_ title: String, _ body: String) {
        let c = UNMutableNotificationContent()
        c.title = "Catabyte"
        c.subtitle = title
        c.body = body
        c.sound = .default
        UNUserNotificationCenter.current().add(
            UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        openPanel()
        completionHandler()
    }

    // ---- Acceso total al disco: macOS no lo pregunta, así que lo pedimos nosotros ----
    func checkFDA() {
        guard hasFullDiskAccess() else { return }
        fda = true
        fdaGranted(restart: true)
    }

    func fdaGranted(restart: Bool) {
        defaults.set(true, forKey: "hadFDA")
        window?.close()
        show("Acceso total al disco activado", "Vuelvo a escanear para medir lo que faltaba.")
        if restart { daemon?.terminate() }  // terminationHandler lo vuelve a arrancar en 5 s
        DispatchQueue.main.asyncAfter(deadline: .now() + 12) { self.post("/api/scan") }
        refresh()
    }

    @objc func relaunch() {
        // el sh sobrevive al cierre de la app y la vuelve a abrir
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", "sleep 1; /usr/bin/open \"$0\"", Bundle.main.bundlePath]
        try? p.run()
        NSApp.terminate(nil)
    }

    @objc func showPermissions() {
        if window == nil {
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 300),
                             styleMask: [.titled, .closable], backing: .buffered, defer: false)
            w.title = "Permisos de Catabyte"
            w.isReleasedWhenClosed = false
            let title = NSTextField(labelWithString: "Catabyte necesita Acceso total al disco")
            title.font = .boldSystemFont(ofSize: 15)
            let body = NSTextField(wrappingLabelWithString:
                "Sin ese permiso macOS no deja medir carpetas como Mail, Mensajes, Safari, Fotos o los datos " +
                "de otras apps, y su tamaño termina en «Sistema y otros». Catabyte solo mide tamaños: no lee el " +
                "contenido de los archivos ni borra nada.\n\n" +
                "1. Tocá «Abrir Ajustes».\n" +
                "2. Activá Catabyte en la lista. Si no aparece, tocá + y elegí Catabyte en Aplicaciones " +
                "(o arrastrala desde «Mostrar en Finder»).\n\n" +
                "3. Volvé acá y tocá «Ya lo activé»: Catabyte se reabre (macOS aplica el permiso recién " +
                "ahí) y vuelve a escanear sola.")
            body.preferredMaxLayoutWidth = 440
            let later = NSButton(title: "No volver a preguntar", target: self, action: #selector(noAskFDA))
            let reveal = NSButton(title: "Mostrar en Finder", target: self, action: #selector(revealApp))
            let open = NSButton(title: "Abrir Ajustes", target: self, action: #selector(openFDASettings))
            open.keyEquivalent = "\r"
            let done = NSButton(title: "Ya lo activé", target: self, action: #selector(relaunch))
            let buttons = NSStackView(views: [later, reveal, done, open])
            let stack = NSStackView(views: [title, body, buttons])
            stack.orientation = .vertical
            stack.alignment = .leading
            stack.spacing = 14
            stack.edgeInsets = NSEdgeInsets(top: 20, left: 20, bottom: 20, right: 20)
            w.contentView = stack
            w.setContentSize(stack.fittingSize)
            w.center()
            window = w
        }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }

    @objc func openFDASettings() { NSWorkspace.shared.open(fdaSettings) }

    @objc func revealApp() { NSWorkspace.shared.activateFileViewerSelecting([Bundle.main.bundleURL]) }

    @objc func noAskFDA() {
        defaults.set(true, forKey: "noAskFDA")
        window?.close()
    }
}

if CommandLine.arguments.contains("--unregister") {  // lo usa uninstall.sh
    try? SMAppService.mainApp.unregister()
    exit(0)
}
let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
