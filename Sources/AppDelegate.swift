//
//  AppDelegate.swift — menu bar UI for MirrorCast.
//
//  MirrorCast for macOS · https://github.com/greensteindesign/mirrorcast-macos
//  Powered by Greenstein.Design (https://greenstein.design)
//  by Rene Grebenstein (https://renegrebenstein.de)
//

import AppKit
import CoreGraphics

let kAppName = "MirrorCast"
let kAppVersion = "1.0.0"
let kSiteAgency = "https://greenstein.design"
let kSiteAuthor = "https://renegrebenstein.de"
let kRepo = "https://github.com/greensteindesign/mirrorcast-macos"

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {

    private var statusItem: NSStatusItem!
    private let engine = MirrorEngine()

    private var devices: [DLNADevice] = []
    private var selectedDevice: DLNADevice?
    private var profile: MirrorProfile = MirrorProfile.by(id: UserDefaults.standard.string(forKey: "profile") ?? "ps")
    private var captureAudio = UserDefaults.standard.object(forKey: "captureAudio") as? Bool ?? true
    private var statusText = "Prêt"
    private var scanning = false
    private var lastScan = Date.distantPast

    /// Keeps the device list current: every time the menu opens we re-scan the
    /// network in the background (throttled), so newly switched-on TVs appear
    /// without the user having to do anything.
    func menuWillOpen(_ menu: NSMenu) {
        if !scanning && Date().timeIntervalSince(lastScan) > 12 { rescan() }
    }

    // MARK: - Lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.image = Self.menuBarIcon(active: false)
        statusItem.button?.toolTip = "\(kAppName) \(kAppVersion)"

        engine.onState = { [weak self] state in self?.apply(state) }
        engine.onLog = { _ in }

        rebuildMenu()

        if ProcessInfo.processInfo.environment["MIRRORCAST_SELFTEST"] == "1" {
            CGRequestScreenCaptureAccess()
            engine.startSelfTest(profile: profile, captureAudio: captureAudio)
            return
        }
        rescan()

        if let saved = UserDefaults.standard.string(forKey: "deviceUUID"), !saved.isEmpty {
            statusText = "Recherche du dernier téléviseur utilisé…"
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        engine.stop()
    }

    // MARK: - State

    private func apply(_ state: MirrorState) {
        switch state {
        case .idle:
            statusText = "Prêt"
            statusItem.button?.image = Self.menuBarIcon(active: false)
        case .preparing(let info):
            statusText = info
            statusItem.button?.image = Self.menuBarIcon(active: false)
        case .mirroring(let name):
            statusText = "Diffusion sur \(name)"
            statusItem.button?.image = Self.menuBarIcon(active: true)
        case .failed(let message):
            statusText = "Erreur"
            statusItem.button?.image = Self.menuBarIcon(active: false)
            alert(title: "Échec de la recopie d’écran", message: message, style: .warning)
        }
        rebuildMenu()
    }

    // MARK: - Menu

    private func rebuildMenu() {
        let menu = NSMenu()
        menu.autoenablesItems = false

        let status = NSMenuItem(title: statusText, action: nil, keyEquivalent: "")
        status.isEnabled = false
        menu.addItem(status)
        menu.addItem(.separator())

        let toggle = NSMenuItem(title: engine.isRunning ? "Arrêter la recopie" : "Démarrer la recopie",
                                action: #selector(toggleMirroring), keyEquivalent: "m")
        toggle.target = self
        toggle.isEnabled = engine.isRunning || selectedDevice != nil
        menu.addItem(toggle)
        menu.addItem(.separator())

        // Devices
        let deviceItem = NSMenuItem(title: "Téléviseur", action: nil, keyEquivalent: "")
        let deviceMenu = NSMenu()
        if scanning && devices.isEmpty {
            let searching = NSMenuItem(title: "Recherche en cours…", action: nil, keyEquivalent: "")
            searching.isEnabled = false
            deviceMenu.addItem(searching)
        } else if devices.isEmpty {
            let none = NSMenuItem(title: "Aucun appareil trouvé", action: nil, keyEquivalent: "")
            none.isEnabled = false
            deviceMenu.addItem(none)
        }
        for device in devices {
            let item = NSMenuItem(title: "\(device.name) — \(device.ip)",
                                  action: #selector(selectDevice(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = device.uuid
            item.state = (device.uuid == selectedDevice?.uuid) ? .on : .off
            deviceMenu.addItem(item)
        }
        deviceMenu.addItem(.separator())
        let rescanItem = NSMenuItem(title: "Relancer la recherche", action: #selector(rescanAction), keyEquivalent: "r")
        rescanItem.target = self
        deviceMenu.addItem(rescanItem)
        deviceItem.submenu = deviceMenu
        menu.addItem(deviceItem)

        // Quality
        let qualityItem = NSMenuItem(title: "Qualité / Format", action: nil, keyEquivalent: "")
        let qualityMenu = NSMenu()
        for p in MirrorProfile.all {
            let item = NSMenuItem(title: p.title, action: #selector(selectProfile(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = p.id
            item.state = (p.id == profile.id) ? .on : .off
            item.toolTip = p.detail
            qualityMenu.addItem(item)
        }
        qualityItem.submenu = qualityMenu
        menu.addItem(qualityItem)

        // Sound
        let soundItem = NSMenuItem(title: "Son", action: nil, keyEquivalent: "")
        let soundMenu = NSMenu()
        let enable = NSMenuItem(title: "Transmettre le son", action: #selector(toggleAudio), keyEquivalent: "")
        enable.target = self
        enable.state = captureAudio ? .on : .off
        soundMenu.addItem(enable)
        let installed = MirrorEngine.hasLoopbackAudio
        let statusLine = NSMenuItem(title: installed ? "BlackHole détecté ✓" : "BlackHole non installé",
                                    action: nil, keyEquivalent: "")
        statusLine.isEnabled = false
        soundMenu.addItem(statusLine)
        soundMenu.addItem(.separator())
        let howto = NSMenuItem(title: "Configurer le son…", action: #selector(showAudioHelp), keyEquivalent: "")
        howto.target = self
        soundMenu.addItem(howto)
        let soundPrefs = NSMenuItem(title: "Ouvrir les réglages du son", action: #selector(openSoundSettings), keyEquivalent: "")
        soundPrefs.target = self
        soundMenu.addItem(soundPrefs)
        soundItem.submenu = soundMenu
        menu.addItem(soundItem)

        menu.addItem(.separator())

        if MirrorEngine.findFFmpeg() == nil {
            let missing = NSMenuItem(title: "⚠︎ Installer ffmpeg…", action: #selector(showFFmpegHelp), keyEquivalent: "")
            missing.target = self
            menu.addItem(missing)
        }
        let help = NSMenuItem(title: "Aide et dépannage", action: #selector(openHelp), keyEquivalent: "")
        help.target = self
        menu.addItem(help)
        let about = NSMenuItem(title: "À propos de \(kAppName)", action: #selector(showAbout), keyEquivalent: "")
        about.target = self
        menu.addItem(about)

        menu.addItem(.separator())
        let quit = NSMenuItem(title: "Quitter \(kAppName)", action: #selector(quit), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)

        menu.delegate = self
        statusItem.menu = menu
    }

    // MARK: - Actions

    @objc private func toggleMirroring() {
        if engine.isRunning {
            engine.stop()
            return
        }
        guard let device = selectedDevice else {
            alert(title: "Aucun téléviseur sélectionné",
                  message: "Choisis d’abord un appareil dans le menu « Téléviseur ». "
                           + "Vérifie que la TV est allumée et connectée au même réseau Wi-Fi.",
                  style: .informational)
            return
        }
        guard MirrorEngine.findFFmpeg() != nil else { showFFmpegHelp(); return }
        CGRequestScreenCaptureAccess()
        engine.start(device: device, profile: profile, captureAudio: captureAudio)
    }

    @objc private func selectDevice(_ sender: NSMenuItem) {
        guard let uuid = sender.representedObject as? String,
              let device = devices.first(where: { $0.uuid == uuid }) else { return }
        selectedDevice = device
        UserDefaults.standard.set(uuid, forKey: "deviceUUID")
        rebuildMenu()
    }

    @objc private func selectProfile(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String else { return }
        profile = MirrorProfile.by(id: id)
        UserDefaults.standard.set(id, forKey: "profile")
        rebuildMenu()
        if engine.isRunning {
            engine.stop()
            if let device = selectedDevice {
                engine.start(device: device, profile: profile, captureAudio: captureAudio)
            }
        }
    }

    @objc private func toggleAudio() {
        captureAudio.toggle()
        UserDefaults.standard.set(captureAudio, forKey: "captureAudio")
        if captureAudio && !MirrorEngine.hasLoopbackAudio { showAudioHelp() }
        rebuildMenu()
    }

    @objc private func rescanAction() { rescan() }

    private func rescan() {
        scanning = true
        lastScan = Date()
        rebuildMenu()
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let found = SSDP.discover(timeout: 4).map { SSDP.describe($0) }
                .sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
            DispatchQueue.main.async {
                guard let self else { return }
                self.scanning = false
                self.devices = found
                let saved = UserDefaults.standard.string(forKey: "deviceUUID")
                if let keep = found.first(where: { $0.uuid == saved }) {
                    self.selectedDevice = keep
                } else if self.selectedDevice == nil, found.count == 1 {
                    self.selectedDevice = found[0]
                    UserDefaults.standard.set(found[0].uuid, forKey: "deviceUUID")
                }
                if !self.engine.isRunning {
                    self.statusText = found.isEmpty ? "Aucun téléviseur trouvé" : "Prêt"
                }
                self.rebuildMenu()
                // Optional autostart (used for testing and unattended setups):
                //   MIRRORCAST_AUTOSTART=1 open -a MirrorCast
                if ProcessInfo.processInfo.environment["MIRRORCAST_AUTOSTART"] == "1",
                   !self.engine.isRunning, self.selectedDevice != nil {
                    self.toggleMirroring()
                }
            }
        }
    }

    @objc private func showAudioHelp() {
        let a = NSAlert()
        a.messageText = "Envoyer le son sur le téléviseur"
        a.informativeText = """
        MirrorCast ne peut pas capturer directement le son du Mac. Il faut pour cela \
        le pilote gratuit et open source BlackHole :

        1. Installer :  brew install blackhole-2ch
           (ou télécharger l’installateur sur existential.audio)
        2. Réglages Système › Son › Sortie → choisir « BlackHole 2ch ».
        3. Dans MirrorCast, activer « Transmettre le son » et démarrer la recopie.

        Le Mac devient alors muet : le son sort du téléviseur et le volume se règle \
        avec la télécommande de la TV. L’image et le son restent synchronisés, car \
        ils sont transmis dans le même flux.
        """
        a.addButton(withTitle: "Télécharger BlackHole")
        a.addButton(withTitle: "Fermer")
        if a.runModal() == .alertFirstButtonReturn {
            NSWorkspace.shared.open(URL(string: "https://existential.audio/blackhole/")!)
        }
    }

    @objc private func showFFmpegHelp() {
        let a = NSAlert()
        a.messageText = "ffmpeg est nécessaire"
        a.informativeText = """
        MirrorCast utilise ffmpeg pour encoder l’écran. Pour des raisons de licence, \
        ffmpeg n’est pas fourni avec l’app.

        Installation dans le Terminal :
            brew install ffmpeg

        Relance ensuite MirrorCast.
        """
        a.addButton(withTitle: "Ouvrir ffmpeg.org")
        a.addButton(withTitle: "Fermer")
        if a.runModal() == .alertFirstButtonReturn {
            NSWorkspace.shared.open(URL(string: "https://ffmpeg.org/download.html")!)
        }
    }

    @objc private func openSoundSettings() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.sound")!)
    }

    /// Opens the bundled French guide, or the project page if it is missing.
    @objc private func openHelp() {
        NSWorkspace.shared.open(Bundle.main.url(forResource: "aide-fr", withExtension: "html")
                                ?? URL(string: kRepo)!)
    }

    @objc private func showAbout() {
        let a = NSAlert()
        a.messageText = "\(kAppName) \(kAppVersion)"
        a.informativeText = """
        Recopie d’écran gratuite de macOS vers les téléviseurs DLNA : \
        la solution native pour diffuser depuis un Mac à la manière de Miracast, \
        sans AirPlay, Chromecast ni matériel supplémentaire.

        Powered by Greenstein.Design
        par Rene Grebenstein

        Licence : PolyForm Noncommercial 1.0.0
        Utilise ffmpeg (à installer séparément) et, en option, BlackHole.
        """
        a.addButton(withTitle: "greenstein.design")
        a.addButton(withTitle: "renegrebenstein.de")
        a.addButton(withTitle: "GitHub")
        a.addButton(withTitle: "Fermer")
        switch a.runModal() {
        case .alertFirstButtonReturn: NSWorkspace.shared.open(URL(string: kSiteAgency)!)
        case .alertSecondButtonReturn: NSWorkspace.shared.open(URL(string: kSiteAuthor)!)
        case .alertThirdButtonReturn: NSWorkspace.shared.open(URL(string: kRepo)!)
        default: break
        }
    }

    @objc private func quit() { NSApp.terminate(nil) }

    private func alert(title: String, message: String, style: NSAlert.Style) {
        let a = NSAlert()
        a.messageText = title
        a.informativeText = message
        a.alertStyle = style
        a.addButton(withTitle: "OK")
        a.runModal()
    }

    // MARK: - Menu bar icon (drawn in code, template style)

    private static func menuBarIcon(active: Bool) -> NSImage {
        let size = NSSize(width: 18, height: 16)
        let image = NSImage(size: size, flipped: false) { _ in
            let body = NSBezierPath(roundedRect: NSRect(x: 0.5, y: 3.5, width: 17, height: 11),
                                    xRadius: 2, yRadius: 2)
            body.lineWidth = 1.4
            NSColor.black.setStroke()
            body.stroke()
            // stand
            let stand = NSBezierPath()
            stand.move(to: NSPoint(x: 6, y: 2)); stand.line(to: NSPoint(x: 12, y: 2))
            stand.lineWidth = 1.4
            stand.stroke()
            if active {
                NSBezierPath(roundedRect: NSRect(x: 3, y: 6, width: 12, height: 6),
                             xRadius: 1, yRadius: 1).fill()
            } else {
                let play = NSBezierPath()
                play.move(to: NSPoint(x: 7.5, y: 6)); play.line(to: NSPoint(x: 12, y: 9))
                play.line(to: NSPoint(x: 7.5, y: 12)); play.close()
                play.lineWidth = 1.3
                play.stroke()
            }
            return true
        }
        image.isTemplate = true
        return image
    }
}
