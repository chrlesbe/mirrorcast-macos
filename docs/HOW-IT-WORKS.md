# How MirrorCast works

A field report from making a 2016 Philips TV — a set that supports neither
AirPlay nor Chromecast, talking to a Mac that supports no Miracast — display a
live Mac screen with synchronised audio.

## The pipeline

```
┌────────────┐   ┌──────────────┐   ┌──────────────┐   ┌───────────────┐   ┌────┐
│ Screen +   │──▶│ ffmpeg live  │──▶│ byte-indexed │──▶│ HTTP server   │──▶│ TV │
│ BlackHole  │   │ encoder      │   │ ring buffer  │   │ (fake "file") │   │    │
└────────────┘   └──────────────┘   └──────────────┘   └───────────────┘   └────┘
                                                              ▲
                                          UPnP AVTransport ────┘
                                          SetAVTransportURI + Play
```

1. **Discovery** — an SSDP `M-SEARCH` for `MediaRenderer:1` finds every DLNA TV
   on the LAN; the device description XML yields the AVTransport control URL.
2. **Capture & encode** — ffmpeg grabs the screen via AVFoundation and encodes
   in real time. Audio comes from a loopback device (BlackHole) so it travels
   inside the *same* container, which is what keeps A/V in sync at the TV.
3. **Buffer** — output is chunked into a ring buffer indexed by absolute byte
   offset.
4. **Serve** — a tiny HTTP server answers the TV's requests, pretending the
   endless stream is one large file.
5. **Control** — the app pushes the URL to the TV via `SetAVTransportURI` + `Play`
   and watches `GetTransportInfo`, re-pushing if the TV drops the session.

## The seven obstacles (and what fixes them)

### 1. The TV lies about its capabilities
`GetProtocolInfo` returns a long list including many `MPEG_TS_*` profiles. Push
a live MPEG-TS stream and the set answers **"file not supported"**. What works is
**MPEG-PS** — the DVD-era program stream with MPEG-2 video and AC3 audio
(`ffmpeg -f vob`). This matches the renderer profile that Universal Media Server
ships for Philips PFL sets, and the Serviio community reached the same
conclusion years ago.

### 2. Live streams are refused; files are accepted
The player is a *file* player. Chunked transfer without a length is rejected
outright. The server therefore advertises `Content-Length`, `Accept-Ranges:
bytes` and a plausible `duration` in the DIDL metadata — the stream simply never
reaches its advertised end.

### 3. The 2 GiB cliff
Advertising a ~3.9 GB file produced this request:

```
GET /screen.mpg  Range: bytes=0-18446744072564584319
```

That is `2^64 - 1_899_999_999` — an unsigned wrap of a **signed 32-bit
underflow**. The firmware computes with 32-bit integers. Keeping the advertised
size below 2³¹ (1.9 GB) makes the same TV request `bytes=0-1899999999` and play
happily.

### 4. Bounded probes must be answered exactly
Before committing, the player asks for a few hundred bytes near the end of the
"file". Streaming live data there confuses it. MirrorCast answers any bounded
range ≤ 4 MiB with *exactly* that many bytes, padded with an MPEG padding packet
(`0x000001BE`) when necessary.

### 5. Reconnects must resume byte-exactly
These players disconnect and reconnect several times per session, each time
asking for a specific offset. The first implementation always served "the newest
data", which meant the TV received bytes it had already played: playback raced
ahead of real time and the audio crackled — exactly the symptom that took the
longest to diagnose. The ring buffer is therefore indexed by absolute byte
offset, the server maps the TV's file offsets onto hub offsets per session, and
a request for bytes that do not exist yet simply **blocks until the encoder has
produced them** instead of falling back to a burst.

### 6. The TV barely buffers
Left to real time, any Wi-Fi hiccup becomes a visible stall. MirrorCast pre-fills
~20 MiB (≈20 s at 8 Mbit/s) *before* handing the URL to the TV and keeps that
lead as a cushion. This is the source of the visible latency — and the reason
playback stays smooth. Bild and Ton stay in sync regardless, because both are
delayed identically inside one container.

### 7. A quiet desktop stalls the audio
AVFoundation only delivers frames when the screen actually changes. With the
default muxer interleaving, a still desktop also holds back audio packets, which
the TV hears as dropouts. `-max_interleave_delta 500000 -flush_packets 1` keeps
the muxer honest, and a constant-bitrate video track (`-minrate = -maxrate`)
gives the TV the steady data rate its buffer model expects.

## Debugging toolkit

The Python implementation in [`../cli/`](../cli/) mirrors this architecture and is
useful when adding support for a new TV:

```bash
python3 cli/mirror.py list          # which renderers are on the network?
python3 cli/testmatrix.py           # push 8 format variants, note what plays
python3 cli/mirror.py --profile m2ts
```

`testmatrix.py` generates synthetic clips with ffmpeg (colour bars + a sine
tone), pushes each variant, logs the `GetTransportInfo` state machine and stores
the winner. `TRANSITIONING` forever means the TV never decoded; a jump to
`PLAYING` with a moving `RelTime` means success.

## Known limits

- **Latency ≈ 20–25 s** by design (see obstacle 6). Fine for video, useless for
  gaming. Reduce `burstBytes` in `StreamHub.swift` if your TV tolerates it.
- **720×576 in the default profile.** That is what these MPEG-2 decoders reliably
  accept. Newer sets can use the H.264 720p profiles.
- **One TV at a time.**
- **No DRM-protected content** — macOS blanks protected video in screen capture.
