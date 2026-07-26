//
//  make_icon.swift — draws the MirrorCast app icon and writes an .iconset.
//  Run via: swift tools/make_icon.swift <output-iconset-dir>
//
//  Powered by Greenstein.Design
//

import AppKit
import Foundation

let outputDir = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "AppIcon.iconset"
try? FileManager.default.createDirectory(atPath: outputDir, withIntermediateDirectories: true)

let brandGreen = NSColor(srgbRed: 0.24, green: 0.75, blue: 0.06, alpha: 1)      // #3ec00f
let brightGreen = NSColor(srgbRed: 0.27, green: 1.00, blue: 0.00, alpha: 1)     // #44ff00
let deepInk = NSColor(srgbRed: 0.04, green: 0.05, blue: 0.07, alpha: 1)
let slate = NSColor(srgbRed: 0.11, green: 0.13, blue: 0.16, alpha: 1)

func drawIcon(size: CGFloat) -> NSBitmapImageRep {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size),
                              bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                              colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let s = size / 1024.0   // design canvas is 1024×1024

    // Rounded background with a soft vertical gradient.
    let bgRect = NSRect(x: 60 * s, y: 60 * s, width: 904 * s, height: 904 * s)
    let bg = NSBezierPath(roundedRect: bgRect, xRadius: 200 * s, yRadius: 200 * s)
    NSGradient(colors: [slate, deepInk])?.draw(in: bg, angle: -90)

    // TV body
    let tvRect = NSRect(x: 210 * s, y: 330 * s, width: 604 * s, height: 400 * s)
    let tv = NSBezierPath(roundedRect: tvRect, xRadius: 54 * s, yRadius: 54 * s)
    NSColor(white: 0.98, alpha: 1).setStroke()
    tv.lineWidth = 34 * s
    tv.stroke()

    // Screen fill
    let screenRect = tvRect.insetBy(dx: 58 * s, dy: 58 * s)
    let screen = NSBezierPath(roundedRect: screenRect, xRadius: 26 * s, yRadius: 26 * s)
    NSColor(white: 1, alpha: 0.10).setFill()
    screen.fill()

    // Play glyph — the "cast" action
    let play = NSBezierPath()
    let cx = screenRect.midX - 24 * s, cy = screenRect.midY
    play.move(to: NSPoint(x: cx - 46 * s, y: cy - 74 * s))
    play.line(to: NSPoint(x: cx + 92 * s, y: cy))
    play.line(to: NSPoint(x: cx - 46 * s, y: cy + 74 * s))
    play.close()
    brightGreen.setFill()
    play.fill()

    // Stand
    let stand = NSBezierPath(roundedRect: NSRect(x: 432 * s, y: 250 * s, width: 160 * s, height: 30 * s),
                             xRadius: 15 * s, yRadius: 15 * s)
    NSColor(white: 0.98, alpha: 1).setFill()
    stand.fill()

    // Signal arcs (streaming from the Mac to the TV)
    brandGreen.setStroke()
    for (index, radius) in [120.0, 190.0, 260.0].enumerated() {
        let arc = NSBezierPath()
        arc.appendArc(withCenter: NSPoint(x: 250 * s, y: 760 * s),
                      radius: CGFloat(radius) * s, startAngle: -8, endAngle: 62)
        arc.lineWidth = CGFloat(30 - index * 4) * s
        arc.lineCapStyle = .round
        brightGreen.withAlphaComponent(1.0 - CGFloat(index) * 0.22).setStroke()
        arc.stroke()
    }
    let dot = NSBezierPath(ovalIn: NSRect(x: 224 * s, y: 734 * s, width: 52 * s, height: 52 * s))
    brightGreen.setFill()
    dot.fill()

    NSGraphicsContext.restoreGraphicsState()
    return rep
}

let sizes: [(Int, String)] = [
    (16, "icon_16x16.png"), (32, "icon_16x16@2x.png"),
    (32, "icon_32x32.png"), (64, "icon_32x32@2x.png"),
    (128, "icon_128x128.png"), (256, "icon_128x128@2x.png"),
    (256, "icon_256x256.png"), (512, "icon_256x256@2x.png"),
    (512, "icon_512x512.png"), (1024, "icon_512x512@2x.png"),
]

for (px, name) in sizes {
    let rep = drawIcon(size: CGFloat(px))
    guard let data = rep.representation(using: .png, properties: [:]) else { continue }
    try? data.write(to: URL(fileURLWithPath: "\(outputDir)/\(name)"))
}
print("Icon-Set geschrieben: \(outputDir)")
