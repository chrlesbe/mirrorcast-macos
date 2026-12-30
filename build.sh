#!/bin/bash
#
# build.sh — compiles MirrorCast, assembles the .app bundle and a DMG installer.
#
# Usage:  ./build.sh            (build app + DMG into dist/)
#         ./build.sh --run      (build, then launch the app)
#
# MirrorCast for macOS · Powered by Greenstein.Design
#
set -euo pipefail

APP_NAME="MirrorCast"
VERSION="1.0.0"
BUNDLE_ID="design.greenstein.mirrorcast"
ROOT="$(cd "$(dirname "$0")" && pwd)"
BUILD="$ROOT/build"
DIST="$ROOT/dist"
APP="$DIST/$APP_NAME.app"

echo "▸ Räume auf"
rm -rf "$BUILD" "$DIST"
mkdir -p "$BUILD" "$APP/Contents/MacOS" "$APP/Contents/Resources"

echo "▸ Kompiliere Swift-Quellen"
swiftc -swift-version 5 -O \
    -target arm64-apple-macos12.0 \
    "$ROOT"/Sources/*.swift \
    -o "$BUILD/$APP_NAME-arm64"

# Build an Intel slice too when the SDK supports it, then create a universal binary.
if swiftc -swift-version 5 -O -target x86_64-apple-macos12.0 \
        "$ROOT"/Sources/*.swift -o "$BUILD/$APP_NAME-x86_64" 2>/dev/null; then
    echo "▸ Erzeuge Universal Binary (Apple Silicon + Intel)"
    lipo -create "$BUILD/$APP_NAME-arm64" "$BUILD/$APP_NAME-x86_64" \
         -output "$APP/Contents/MacOS/$APP_NAME"
else
    echo "▸ Nur Apple Silicon (kein Intel-SDK verfügbar)"
    cp "$BUILD/$APP_NAME-arm64" "$APP/Contents/MacOS/$APP_NAME"
fi
chmod +x "$APP/Contents/MacOS/$APP_NAME"

echo "▸ Erzeuge App-Icon"
swift "$ROOT/tools/make_icon.swift" "$BUILD/AppIcon.iconset" >/dev/null
iconutil -c icns "$BUILD/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"

cp "$ROOT/docs/aide-fr.html" "$APP/Contents/Resources/"

echo "▸ Schreibe Info.plist"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key><string>fr</string>
    <key>CFBundleName</key><string>$APP_NAME</string>
    <key>CFBundleDisplayName</key><string>$APP_NAME</string>
    <key>CFBundleExecutable</key><string>$APP_NAME</string>
    <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundleVersion</key><string>$VERSION</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>LSUIElement</key><true/>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSHumanReadableCopyright</key>
    <string>© 2026 Rene Grebenstein · Greenstein Designagentur · PolyForm Noncommercial 1.0.0</string>
    <key>NSLocalNetworkUsageDescription</key>
    <string>MirrorCast recherche les téléviseurs du réseau local et leur envoie l’image.</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>Nécessaire pour transmettre le son du système (via un périphérique de bouclage comme BlackHole).</string>
</dict>
</plist>
PLIST

echo "▸ Signiere (ad-hoc)"
codesign --force --deep --sign - "$APP" 2>/dev/null || echo "  (Signatur übersprungen)"

echo "▸ Baue DMG"
DMG_ROOT="$BUILD/dmg"
mkdir -p "$DMG_ROOT"
cp -R "$APP" "$DMG_ROOT/"
ln -s /Applications "$DMG_ROOT/Applications"
cp "$ROOT/README.md" "$DMG_ROOT/LISEZMOI.md"
cp "$ROOT/LICENSE.md" "$ROOT/THIRD-PARTY-NOTICES.md" "$DMG_ROOT/"
hdiutil create -volname "$APP_NAME $VERSION" -srcfolder "$DMG_ROOT" \
    -ov -format UDZO "$DIST/$APP_NAME-$VERSION.dmg" >/dev/null

echo "▸ Baue ZIP"
(cd "$DIST" && zip -qry "$APP_NAME-$VERSION.zip" "$APP_NAME.app")

echo
echo "✓ Fertig:"
echo "   $APP"
echo "   $DIST/$APP_NAME-$VERSION.dmg"
echo "   $DIST/$APP_NAME-$VERSION.zip"

if [[ "${1:-}" == "--run" ]]; then
    open "$APP"
fi
