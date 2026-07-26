# Changelog

All notable changes to MirrorCast for macOS.

## [1.0.0] — 2026-07-27

First public release. A native macOS menu-bar app that mirrors your Mac screen
and system audio to DLNA/UPnP smart TVs — the practical alternative to Miracast
on macOS, and a lifeline for TVs that support neither AirPlay nor Chromecast.

### Added
- **Native menu-bar app** written in Swift/AppKit — no Python, no runtime
  dependencies beyond ffmpeg.
- **Automatic TV discovery** via SSDP; the device list refreshes every time the
  menu is opened, so newly powered-on TVs appear on their own. Any discovered
  renderer can be selected freely; the choice is remembered.
- **Five format profiles** (MPEG-PS/MPEG-2 + AC3 or MP2, M2TS, H.264 MKV,
  H.264 M2TS) switchable at runtime for different TV generations.
- **System audio support** through the optional BlackHole loopback driver,
  muxed into the same container so picture and sound stay in sync.
- **Byte-addressed ring buffer** with a ~20 MiB head start: reconnecting players
  resume at the exact byte offset instead of receiving duplicated data.
- **File-disguise HTTP server**: `Content-Length`, `Accept-Ranges`, DLNA
  `contentFeatures` flags, and exact answers to bounded range probes.
- **Watchdog** that re-pushes the stream when the TV drops the session.
- **Self-test mode** (`MIRRORCAST_SELFTEST=1`) that runs capture, encoding and
  the HTTP server without a TV — useful for debugging and CI.
- **Universal binary** (Apple Silicon + Intel), DMG and ZIP artifacts, generated
  app icon, ad-hoc signature.
- **Command-line implementation** in `cli/` plus a format test matrix for
  identifying which container a given TV accepts.
- Documentation: SEO-focused README, `docs/HOW-IT-WORKS.md` field report and
  complete third-party attribution.

### Known limitations
- Latency of roughly 20–25 seconds by design (buffer cushion); not suitable for
  gaming or precise pointer work.
- Default profile renders at 720×576 — the resolution these MPEG-2 decoders
  reliably accept. HD profiles are available for newer sets.
- One TV at a time.
- DRM-protected video is blanked by macOS during screen capture.
