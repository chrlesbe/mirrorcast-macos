# Third-Party Notices & Attribution

MirrorCast for macOS ships **no third-party source code or binaries**. The
application is written from scratch in Swift against Apple's own frameworks.
Everything listed below is either (a) a tool the user installs separately and
that MirrorCast merely invokes as an external process, (b) an Apple framework,
or (c) an open industry specification MirrorCast implements.

This document exists so that every component and inspiration is properly
credited and no rights are infringed. If you believe something is missing or
misattributed, please open an issue — it will be corrected promptly.

---

## 1. Tools invoked at runtime (installed by the user, not bundled)

### FFmpeg
- **Project:** https://ffmpeg.org
- **Source:** https://github.com/FFmpeg/FFmpeg
- **Licence:** LGPL-2.1-or-later; some builds/configurations are GPL-2.0-or-later —
  see https://ffmpeg.org/legal.html
- **Use in MirrorCast:** MirrorCast locates an ffmpeg executable that the user
  installed (e.g. via Homebrew) and launches it as a **separate process**,
  communicating only through the command line and a stdout pipe. No FFmpeg code
  is copied, linked, statically or dynamically, into MirrorCast, and no FFmpeg
  binary is redistributed with it.
- **Trademark:** FFmpeg is a trademark of Fabrice Bellard, originator of the
  FFmpeg project.

### BlackHole (optional)
- **Project / Source:** https://github.com/ExistentialAudio/BlackHole
- **Author:** Existential Audio Inc.
- **Licence:** GPL-3.0 — https://github.com/ExistentialAudio/BlackHole/blob/master/LICENSE
- **Use in MirrorCast:** Optional. If the user installs this audio loopback
  driver, MirrorCast detects it by name in the ffmpeg device listing and uses it
  as an audio input so system sound can be streamed to the TV. The driver is not
  bundled or redistributed.

### Homebrew (recommended installation path)
- **Project:** https://brew.sh
- **Licence:** BSD-2-Clause — https://github.com/Homebrew/brew/blob/master/LICENSE.txt
- **Use in MirrorCast:** Referenced in documentation and in-app help text as the
  recommended way to install FFmpeg and BlackHole. Not bundled.

---

## 2. Apple frameworks (system-provided)

- **AppKit**, **Foundation**, **CoreGraphics**, **Darwin/BSD sockets** —
  https://developer.apple.com/documentation/
- Used under the terms of the Apple SDK / macOS licence agreements. These
  frameworks ship with macOS and are not redistributed by this project.
- macOS, AppKit and AirPlay are trademarks of Apple Inc.

---

## 3. Open specifications implemented

- **UPnP Device Architecture** and **UPnP AV / AVTransport:1–3** —
  Open Connectivity Foundation,
  https://openconnectivity.org/developer/specifications/upnp-resources/upnp/
  MirrorCast implements SSDP discovery (`M-SEARCH`) and the AVTransport actions
  `SetAVTransportURI`, `Play`, `Stop`, `GetTransportInfo` from these public
  specifications.
- **DLNA guidelines** — the `contentFeatures.dlna.org` / `protocolInfo` profile
  flags (e.g. `MPEG_PS_PAL`, `MPEG_TS_SD_EU_T`) follow the DLNA media format
  profile names. See
  https://en.wikipedia.org/wiki/Digital_Living_Network_Alliance
- **HTTP/1.1 Range requests** — RFC 7233, https://www.rfc-editor.org/rfc/rfc7233
- **SSDP** — https://datatracker.ietf.org/doc/html/draft-cai-ssdp-v1-03

---

## 4. Documentation & research references (no code used)

The encoder profiles in this project were derived empirically and cross-checked
against publicly documented renderer behaviour. **No source code from these
projects was copied, translated or derived** — they were consulted purely as
documentation about which containers and codecs specific TV models accept.

- **Universal Media Server** — renderer configuration files, notably
  `Philips-PFL.conf`
  https://github.com/UniversalMediaServer/UniversalMediaServer
  (GPL-2.0; consulted as documentation only)
- **Serviio community forums** — field reports on Philips DLNA quirks
  https://forum.serviio.org
- **MiniDLNA / ReadyMedia** — used during development as an independent
  reference server to verify TV behaviour
  https://sourceforge.net/projects/minidlna/ (GPL-2.0; not bundled)

---

## 5. Trademarks

Miracast and Wi-Fi are trademarks of the Wi-Fi Alliance. AirPlay, Mac, MacBook
and macOS are trademarks of Apple Inc. Chromecast and Google TV are trademarks
of Google LLC. Philips is a trademark of Koninklijke Philips N.V. Samsung,
Sony/Bravia, LG, Panasonic, Toshiba, Sharp, Grundig and Medion are trademarks of
their respective owners. DLNA is a trademark of the Digital Living Network
Alliance.

MirrorCast is an independent, noncommercial project. It is not affiliated with,
endorsed by, sponsored by or certified by any of the above. Brand names are used
solely to describe compatibility, as permitted by nominative fair use.

---

## 6. MirrorCast itself

Copyright © 2026 Rene Grebenstein · Greenstein Designagentur
https://greenstein.design · https://renegrebenstein.de

Licensed under the **PolyForm Noncommercial License 1.0.0** — see
[LICENSE.md](LICENSE.md).
