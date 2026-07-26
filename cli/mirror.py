#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MirrorCast CLI — free Mac screen mirroring to DLNA smart TVs.
DLNA) TVs that support neither AirPlay, Chromecast nor Miracast-from-macOS.

Pipeline:
  screen (AVFoundation) -> ffmpeg live encoder -> ring buffer ->
  built-in HTTP server (disguises the live stream as a huge, finite file) ->
  UPnP/DLNA AVTransport push to the TV.

Hard-earned compatibility tricks baked in (see README):
  * MPEG-PS ("DVD style") with MPEG-2 + AC3 — the codec path these TVs
    actually decode via DLNA, regardless of what GetProtocolInfo claims.
  * The fake file size MUST stay below 2^31 bytes — many TV firmwares do
    signed 32-bit math on Content-Length and reject anything larger.
  * Small bounded Range probes (e.g. "last 368 bytes") must be answered
    with exactly that many bytes, or the TV declares the file unsupported.
  * Every new connection gets a multi-MB burst from the ring buffer so the
    TV's probing phase is fed instantly.

Usage:
  python3 mirror.py                     # discover TV, start mirroring
  python3 mirror.py --tv 192.168.1.50   # skip discovery, use this IP
  python3 mirror.py --profile mkv       # try another format profile
  python3 mirror.py --audio auto|none|N # sound: BlackHole autodetect / off / device index
  python3 mirror.py list                # list all DLNA renderers in the network
  python3 mirror.py stop | status       # control the remembered TV
Stop mirroring with Ctrl+C.

Requires: macOS, Python 3.9+, ffmpeg (brew install ffmpeg).
Optional sound: BlackHole 2ch (brew install blackhole-2ch).
"""

import argparse
import http.server
import json
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
STREAM_PORT = 8790

# Many TV firmwares compute file sizes in signed 32-bit integers.
# Anything >= 2^31 overflows and gets rejected as "file not supported".
FAKE_SIZE = 1_900_000_000
FAKE_DURATION = "0:36:00.000"   # coherent with ~7 Mbit/s; watchdog re-pushes after

CHUNK = 65536
RING_CHUNKS = 768               # 48 MiB ring buffer
BURST_CHUNKS = 320              # 20 MiB initial burst = ~20 s permanent TV cushion

PROFILES = {
    # Proven on Philips xxPFSxxxx (2016, non-Android). Start here.
    "ps":        {"mime": "video/mpeg", "pn": "DLNA.ORG_PN=MPEG_PS_PAL;", "ext": "mpg",
                  "v": ["-vf", "scale=720:576,setdar=16/9,format=yuv420p", "-r", "25",
                        "-c:v", "mpeg2video", "-b:v", "4500k", "-minrate", "4500k",
                        "-maxrate", "4500k", "-bufsize", "1600k", "-g", "15"],
                  "a": ["-c:a", "ac3", "-b:a", "192k", "-ar", "48000", "-ac", "2"],
                  "mux": ["-max_interleave_delta", "500000", "-flush_packets", "1",
                          "-muxrate", "8000000", "-f", "vob"]},
    "ps-mp2":    {"mime": "video/mpeg", "pn": "DLNA.ORG_PN=MPEG_PS_PAL;", "ext": "mpg",
                  "v": ["-vf", "scale=720:576,setdar=16/9,format=yuv420p", "-r", "25",
                        "-c:v", "mpeg2video", "-b:v", "4500k", "-minrate", "4500k",
                        "-maxrate", "4500k", "-bufsize", "1600k", "-g", "15"],
                  "a": ["-c:a", "mp2", "-b:a", "192k", "-ar", "48000", "-ac", "2"],
                  "mux": ["-max_interleave_delta", "500000", "-flush_packets", "1",
                          "-muxrate", "8000000", "-f", "vob"]},
    "m2ts":      {"mime": "video/vnd.dlna.mpeg-tts", "pn": "DLNA.ORG_PN=MPEG_TS_SD_EU_T;", "ext": "m2ts",
                  "v": ["-vf", "scale=720:576,setdar=16/9,format=yuv420p", "-r", "25",
                        "-c:v", "mpeg2video", "-b:v", "4500k", "-maxrate", "5M",
                        "-bufsize", "1800k", "-g", "15"],
                  "a": ["-c:a", "ac3", "-b:a", "192k", "-ar", "48000", "-ac", "2"],
                  "mux": ["-mpegts_m2ts_mode", "1", "-f", "mpegts"]},
    "mkv":       {"mime": "video/x-matroska", "pn": "", "ext": "mkv",
                  "v": ["-vf", "scale=-2:720,format=yuv420p", "-r", "25",
                        "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
                        "-preset", "ultrafast", "-tune", "zerolatency",
                        "-b:v", "3500k", "-maxrate", "4M", "-bufsize", "6M", "-g", "50"],
                  "a": ["-c:a", "ac3", "-b:a", "192k", "-ar", "48000", "-ac", "2"],
                  "mux": ["-f", "matroska"]},
    "m2ts-h264": {"mime": "video/vnd.dlna.mpeg-tts", "pn": "", "ext": "m2ts",
                  "v": ["-vf", "scale=-2:720,format=yuv420p", "-r", "25",
                        "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
                        "-preset", "ultrafast", "-tune", "zerolatency",
                        "-b:v", "3500k", "-maxrate", "4M", "-bufsize", "6M", "-g", "50"],
                  "a": ["-c:a", "ac3", "-b:a", "192k", "-ar", "48000", "-ac", "2"],
                  "mux": ["-mpegts_m2ts_mode", "1", "-f", "mpegts"]},
}


# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------

def load_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Discovery — any DLNA MediaRenderer in the local network
# ----------------------------------------------------------------------------

def ssdp_search(timeout=3.0):
    """Returns {uuid: (ip, location)} for all MediaRenderers that answer."""
    msg = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
           'MAN: "ssdp:discover"\r\nMX: 2\r\n'
           'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n').encode()
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(msg, ("239.255.255.250", 1900))
        while True:
            data, addr = s.recvfrom(4096)
            loc = re.search(rb"(?im)^LOCATION:\s*(\S+)", data)
            uid = re.search(rb"uuid:([0-9a-fA-F-]+)", data)
            if loc and uid:
                found[uid.group(1).decode().lower()] = (addr[0], loc.group(1).decode())
    except socket.timeout:
        pass
    finally:
        s.close()
    return found


def describe(location):
    """Fetches a device description; returns (friendly_name, control_url, service_type)."""
    xml_data = urllib.request.urlopen(location, timeout=6).read()
    root = ET.fromstring(xml_data)
    ns = {"d": "urn:schemas-upnp-org:device-1-0"}
    base = re.match(r"(https?://[^/]+)", location).group(1)
    name = root.findtext(".//d:friendlyName", "?", ns)
    for svc in root.iter("{urn:schemas-upnp-org:device-1-0}service"):
        stype = svc.findtext("d:serviceType", "", ns)
        if "AVTransport" in stype:
            ctrl = svc.findtext("d:controlURL", "", ns)
            if not ctrl.startswith("http"):
                ctrl = base + (ctrl if ctrl.startswith("/") else "/" + ctrl)
            return name, ctrl, stype
    return name, None, None


def pick_renderer(args, cfg):
    """Chooses the target TV: --tv IP > remembered uuid > single renderer."""
    for attempt in range(60):
        devices = ssdp_search()
        if args.tv:
            for uid, (ip, loc) in devices.items():
                if ip == args.tv:
                    return uid, ip, loc
        elif cfg.get("uuid") in devices:
            uid = cfg["uuid"]
            return uid, devices[uid][0], devices[uid][1]
        elif len(devices) == 1:
            uid = next(iter(devices))
            return uid, devices[uid][0], devices[uid][1]
        elif len(devices) > 1 and attempt == 0:
            print("Mehrere DLNA-Geräte gefunden — bitte eins per --tv <IP> wählen:")
            for uid, (ip, loc) in devices.items():
                try:
                    name, _, _ = describe(loc)
                except Exception:
                    name = "?"
                print(f"  {ip}  {name}")
            if not args.wait:
                sys.exit(1)
        print("Suche Fernseher ... (einschalten & gleiches WLAN?)", flush=True)
        time.sleep(4)
    sys.exit("Kein DLNA-Renderer gefunden.")


def local_ip(peer):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect((peer, 9))
    ip = s.getsockname()[0]
    s.close()
    return ip


# ----------------------------------------------------------------------------
# SOAP / AVTransport
# ----------------------------------------------------------------------------

def soap(ctrl, stype, action, extra=""):
    env = f'''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
<s:Body><u:{action} xmlns:u="{stype}"><InstanceID>0</InstanceID>{extra}</u:{action}></s:Body></s:Envelope>'''
    req = urllib.request.Request(ctrl, data=env.encode(), headers={
        "Content-Type": 'text/xml; charset="utf-8"',
        "SOAPAction": f'"{stype}#{action}"'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        m = re.search(r"<errorCode>(\d+)</errorCode>", body)
        raise RuntimeError(f"UPnP {action}: HTTP {e.code}"
                           + (f" Code {m.group(1)}" if m else "")) from None


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def tv_play(ctrl, stype, url, mime, flags):
    SESSION["base"] = None   # new push = fresh byte mapping for the TV
    didl = (f'<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            f'<item id="0" parentID="-1" restricted="1"><dc:title>Mac Bildschirm</dc:title>'
            f'<upnp:class>object.item.videoItem</upnp:class>'
            f'<res protocolInfo="http-get:*:{mime}:{flags}" size="{FAKE_SIZE}" '
            f'duration="{FAKE_DURATION}">{url}</res></item></DIDL-Lite>')
    try:
        soap(ctrl, stype, "Stop")
        time.sleep(1)
    except Exception:
        pass
    soap(ctrl, stype, "SetAVTransportURI",
         f"<CurrentURI>{esc(url)}</CurrentURI><CurrentURIMetaData>{esc(didl)}</CurrentURIMetaData>")
    soap(ctrl, stype, "Play", "<Speed>1</Speed>")


def tv_state(ctrl, stype):
    m = re.search(r"<CurrentTransportState>([^<]*)", soap(ctrl, stype, "GetTransportInfo"))
    return m.group(1) if m else "?"


# ----------------------------------------------------------------------------
# Capture + ring buffer
# ----------------------------------------------------------------------------

def list_avf_devices():
    try:
        return subprocess.run(["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                              capture_output=True, text=True, timeout=15).stderr
    except Exception:
        return ""


def detect_screen_index():
    m = re.search(r"\[(\d+)\]\s+Capture screen 0", list_avf_devices())
    return m.group(1) if m else "0"


def detect_audio_index():
    out = list_avf_devices()
    audio = out.split("audio devices:")[-1] if "audio devices:" in out else ""
    m = re.search(r"\[(\d+)\]\s+.*BlackHole", audio)
    return m.group(1) if m else None


def ffmpeg_cmd(profile, screen_idx, audio_idx):
    p = PROFILES[profile]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning",
           "-f", "avfoundation", "-capture_cursor", "1", "-framerate", "25",
           "-i", f"{screen_idx}:{audio_idx if audio_idx is not None else 'none'}"]
    cmd += p["v"]
    cmd += (p["a"] if audio_idx is not None else ["-an"])
    cmd += p["mux"] + ["pipe:1"]
    return cmd


class StreamHub:
    """One persistent encoder feeding a byte-addressed ring buffer.

    Reconnecting clients resume at the exact byte offset they request —
    duplicated content makes picky TV players fast-forward and glitch.
    Requests for not-yet-produced bytes block until the encoder catches up;
    only unknown/stale positions fall back to the burst."""

    def __init__(self, profile, screen_idx, audio_idx):
        self.cfg = (profile, screen_idx, audio_idx)
        self.ring = deque()          # list of (absolute_byte_offset, chunk)
        self.total = 0               # total bytes produced so far
        self.cond = threading.Condition()
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        while True:
            proc = subprocess.Popen(ffmpeg_cmd(*self.cfg),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            print("  [ffmpeg] Encoder gestartet", flush=True)
            while True:
                chunk = proc.stdout.read(CHUNK)
                if not chunk:
                    break
                with self.cond:
                    self.ring.append((self.total, chunk))
                    self.total += len(chunk)
                    while len(self.ring) > RING_CHUNKS:
                        self.ring.popleft()
                    self.cond.notify_all()
            print("  [ffmpeg] Encoder endete — Neustart in 2s "
                  "(Bildschirmaufnahme-Berechtigung erteilt?)", flush=True)
            time.sleep(2)

    def reader(self, want_byte=None, on_base=None):
        with self.cond:
            oldest = self.ring[0][0] if self.ring else self.total
            if want_byte is None:
                pos = max(oldest, self.total - BURST_CHUNKS * CHUNK)
                if on_base:
                    on_base(pos)
            elif want_byte < oldest:
                pos = oldest
            else:
                pos = want_byte   # Zukunft: Leseschleife wartet auf Produktion
        while True:
            with self.cond:
                while self.total <= pos:
                    self.cond.wait(timeout=10)
                oldest = self.ring[0][0] if self.ring else self.total
                if pos < oldest:
                    pos = oldest
                out = []
                for off, c in self.ring:
                    if off + len(c) > pos:
                        out.append(c[pos - off:] if off < pos else c)
                pos = self.total
            for c in out:
                yield c


HUB = None
ACTIVE = {"mime": "video/mpeg", "flags": ""}
SESSION = {"base": None}   # hub byte that corresponds to the TV's file offset 0


class StreamHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"  [http] {self.address_string()} {fmt % args}", flush=True)

    def _parse_range(self):
        rng = self.headers.get("Range")
        if not rng:
            return 0, None
        m = re.match(r"bytes=(\d+)-(\d*)", rng)
        if not m:
            return 0, None
        return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)

    def _headers(self, start, end):
        if self.headers.get("Range"):
            eff_end = end if end is not None else FAKE_SIZE - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{eff_end}/{FAKE_SIZE}")
            self.send_header("Content-Length", str(eff_end - start + 1))
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(FAKE_SIZE))
        self.send_header("Content-Type", ACTIVE["mime"])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("transferMode.dlna.org", "Streaming")
        self.send_header("contentFeatures.dlna.org",
                         f"http-get:*:{ACTIVE['mime']}:{ACTIVE['flags']}")
        self.end_headers()

    def do_HEAD(self):
        start, end = self._parse_range()
        self._headers(start, end)

    def do_GET(self):
        start, end = self._parse_range()
        self._headers(start, end)
        if end is not None and (end - start + 1) <= 4 * 1024 * 1024:
            # Bounded probe (e.g. tail check): answer with exactly n bytes.
            n = end - start + 1
            with HUB.cond:
                data = b"".join(c for _, c in HUB.ring)
            if len(data) >= n:
                payload = data[-n:]
            else:
                pad = b"\x00\x00\x01\xbe" + (n - len(data)).to_bytes(2, "big")
                payload = (pad + b"\xff" * max(0, n - len(data) - 6) + data)[:n]
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        want = None
        if SESSION["base"] is not None:
            want = SESSION["base"] + start
        try:
            for chunk in HUB.reader(want_byte=want,
                                    on_base=lambda p: SESSION.__setitem__("base", p - start)):
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            print("  [http] Client getrennt", flush=True)


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    cfg = load_config()
    ap = argparse.ArgumentParser(description="Mac -> DLNA-TV Bildschirmspiegelung")
    ap.add_argument("command", nargs="?", default="mirror",
                    choices=["mirror", "stop", "status", "list"])
    ap.add_argument("--tv", default=None, help="IP des Fernsehers (sonst: automatische Suche)")
    ap.add_argument("--profile", default=cfg.get("profile", "ps"), choices=list(PROFILES))
    ap.add_argument("--audio", default="auto", help="'auto' (BlackHole), 'none' oder Geräteindex")
    ap.add_argument("--port", type=int, default=STREAM_PORT)
    ap.add_argument("--screen", default=None, help="AVFoundation-Index des Bildschirms")
    ap.add_argument("--no-wait", dest="wait", action="store_false",
                    help="nicht auf den TV warten")
    args = ap.parse_args()

    if args.command == "list":
        devices = ssdp_search()
        if not devices:
            print("Keine DLNA-Renderer gefunden.")
        for uid, (ip, loc) in devices.items():
            try:
                name, _, _ = describe(loc)
            except Exception:
                name = "?"
            print(f"{ip}  {name}  uuid:{uid}")
        return

    if not shutil.which("ffmpeg") and args.command == "mirror":
        sys.exit("ffmpeg fehlt: brew install ffmpeg")

    uid, tv_ip, location = pick_renderer(args, cfg)
    name, ctrl, stype = describe(location)
    if not ctrl:
        sys.exit(f"{name} bietet keinen AVTransport-Dienst an.")
    print(f"Gefunden: {name} @ {tv_ip}", flush=True)
    cfg.update(uuid=uid, profile=args.profile)
    save_config(cfg)

    if args.command == "status":
        print("Status:", tv_state(ctrl, stype))
        return
    if args.command == "stop":
        soap(ctrl, stype, "Stop")
        print("Gestoppt.")
        return

    prof = PROFILES[args.profile]
    ACTIVE["mime"] = prof["mime"]
    ACTIVE["flags"] = (prof["pn"] + "DLNA.ORG_OP=01;DLNA.ORG_CI=0;"
                       "DLNA.ORG_FLAGS=01500000000000000000000000000000")

    screen = args.screen or detect_screen_index()
    if args.audio == "auto":
        audio = detect_audio_index()
        if audio is None:
            print("Kein BlackHole-Audiogerät -> Stream ohne Ton.", flush=True)
            print("Ton nachrüsten: brew install blackhole-2ch (siehe README)", flush=True)
    elif args.audio == "none":
        audio = None
    else:
        audio = args.audio

    my_ip = local_ip(tv_ip)
    print(f"Profil: {args.profile} | Bildschirm: {screen} | Audio: {audio or 'aus'}", flush=True)

    global HUB
    HUB = StreamHub(args.profile, screen, audio)
    target = BURST_CHUNKS * CHUNK
    print(f"Fülle Puffer vor ({target // 1024 // 1024} MiB ≈ 20s) ...", flush=True)
    for _ in range(60):
        time.sleep(1)
        if HUB.total >= target:
            break
    print(f"Puffer: {HUB.total // 1024 // 1024} MiB", flush=True)

    srv = ThreadingHTTPServer(("0.0.0.0", args.port), StreamHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://{my_ip}:{args.port}/screen.{prof['ext']}"
    print(f"Stream-URL: {url}", flush=True)
    tv_play(ctrl, stype, url, ACTIVE["mime"], ACTIVE["flags"])
    print("\nSpiegelung läuft — beenden mit Strg+C.\n", flush=True)

    def cleanup(*_):
        print("\nBeende ...", flush=True)
        try:
            soap(ctrl, stype, "Stop")
        except Exception:
            pass
        srv.shutdown()
        os._exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    fails = 0
    while True:
        time.sleep(5)
        try:
            st = tv_state(ctrl, stype)
            if st == "STOPPED":
                fails += 1
                if fails > 8:
                    print("  [tv] TV verweigert dauerhaft — anderes --profile testen "
                          "oder testmatrix.py laufen lassen.", flush=True)
                    cleanup()
                print("  [tv] Neustart der Wiedergabe ...", flush=True)
                tv_play(ctrl, stype, url, ACTIVE["mime"], ACTIVE["flags"])
            elif st == "PLAYING":
                fails = 0
        except Exception as e:
            print(f"  [tv] {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
