//
//  main.swift — entry point. MirrorCast lives in the menu bar (LSUIElement).
//
//  MirrorCast for macOS · Powered by Greenstein.Design
//

import AppKit

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
