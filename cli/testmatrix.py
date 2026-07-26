#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Format-Testmatrix: Findet heraus, welches Video-Format DEIN Fernseher per
DLNA-Push wirklich abspielt.

Erzeugt beim ersten Lauf synthetische 30-Sekunden-Testclips (Farbmuster +
Sinuston, via ffmpeg — keine eigenen Medien nötig) und pusht sie nacheinander
an den TV. Du schaust auf den Fernseher und beantwortest pro Variante, ob ein
BEWEGTBILD lief. Das Ergebnis landet in results.md; das beste Profil wird in
config.json gespeichert und von mirror.py automatisch benutzt.

Nutzung:
  python3 testmatrix.py                 # interaktiv (empfohlen)
  python3 testmatrix.py --auto          # ohne Rückfragen, nur Statusprotokoll
  python3 testmatrix.py --only v1       # einzelne Variante
  python3 testmatrix.py --tv 192.168.1.50
"""
import argparse
import http.server
import os
import re
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from mirror import (PROFILES, describe, load_config, local_ip, save_config,
                    soap, ssdp_search)

BASE = os.path.dirname(os.path.abspath(__file__))
VDIR = os.path.join(BASE, "variants")
PORT = 8791

#            key    Datei                     MIME                       DLNA-PN                          Profil    Beschreibung
MATRIX = [
    ("v1",  "v1_ps_mpeg2_ac3.mpg",   "video/mpeg",               "DLNA.ORG_PN=MPEG_PS_PAL;",     "ps",        "MPEG-PS, MPEG-2 + AC3 (Philips-PFL-Empfehlung)"),
    ("v2",  "v2_ps_mpeg2_mp2.mpg",   "video/mpeg",               "DLNA.ORG_PN=MPEG_PS_PAL;",     "ps-mp2",    "MPEG-PS, MPEG-2 + MP2"),
    ("v3",  "v3_m2ts_mpeg2_ac3.m2ts","video/vnd.dlna.mpeg-tts",  "DLNA.ORG_PN=MPEG_TS_SD_EU_T;", "m2ts",      "M2TS (192-Byte-Pakete), MPEG-2 + AC3"),
    ("v4",  "v4_mp4_h264_aac.mp4",   "video/h264",               "",                              None,        "MP4, H.264 + AAC, MIME video/h264"),
    ("v4b", "v4_mp4_h264_aac.mp4",   "video/mp4",                "DLNA.ORG_PN=AVC_MP4_MP_SD_AAC_MULT5;", None, "MP4 wie v4, MIME video/mp4"),
    ("v5",  "v5_avi_xvid_mp3.avi",   "video/x-msvideo",          "",                              None,        "AVI, Xvid + MP3 (DivX-Erbe)"),
    ("v6",  "v6_mkv_h264_ac3.mkv",   "video/x-matroska",         "",                              "mkv",       "MKV, H.264 + AC3"),
    ("v7",  "v7_m2ts_h264_ac3.m2ts", "video/vnd.dlna.mpeg-tts",  "",                              "m2ts-h264", "M2TS, H.264 + AC3"),
]

SRC = ("testsrc2=size=1280x720:rate=25,drawtext=text='%{pts\\:hms}'"
       ":fontsize=64:fontcolor=white:x=40:y=40")
AUD = "sine=frequency=440:sample_rate=48000"


def build_variants():
    os.makedirs(VDIR, exist_ok=True)
    recipes = {
        "v1_ps_mpeg2_ac3.mpg":    ["-vf", "scale=720:576,setdar=16/9", "-c:v", "mpeg2video",
                                   "-b:v", "5M", "-g", "15", "-c:a", "ac3", "-b:a", "192k",
                                   "-f", "vob"],
        "v2_ps_mpeg2_mp2.mpg":    ["-vf", "scale=720:576,setdar=16/9", "-c:v", "mpeg2video",
                                   "-b:v", "5M", "-g", "15", "-c:a", "mp2", "-b:a", "192k",
                                   "-f", "vob"],
        "v3_m2ts_mpeg2_ac3.m2ts": ["-vf", "scale=720:576,setdar=16/9", "-c:v", "mpeg2video",
                                   "-b:v", "5M", "-g", "15", "-c:a", "ac3", "-b:a", "192k",
                                   "-mpegts_m2ts_mode", "1", "-f", "mpegts"],
        "v4_mp4_h264_aac.mp4":    ["-c:v", "libx264", "-profile:v", "main", "-b:v", "3500k",
                                   "-g", "50", "-c:a", "aac", "-b:a", "160k",
                                   "-movflags", "+faststart", "-f", "mp4"],
        "v5_avi_xvid_mp3.avi":    ["-vf", "scale=1024:576", "-c:v", "mpeg4", "-vtag", "XVID",
                                   "-b:v", "4M", "-g", "25", "-c:a", "libmp3lame",
                                   "-b:a", "192k", "-f", "avi"],
        "v6_mkv_h264_ac3.mkv":    ["-c:v", "libx264", "-profile:v", "high", "-b:v", "3500k",
                                   "-g", "50", "-c:a", "ac3", "-b:a", "192k", "-f", "matroska"],
        "v7_m2ts_h264_ac3.m2ts":  ["-c:v", "libx264", "-profile:v", "high", "-b:v", "3500k",
                                   "-g", "50", "-c:a", "ac3", "-b:a", "192k",
                                   "-mpegts_m2ts_mode", "1", "-f", "mpegts"],
    }
    for fname, opts in recipes.items():
        path = os.path.join(VDIR, fname)
        if os.path.exists(path):
            continue
        print(f"Erzeuge {fname} ...", flush=True)
        cmd = (["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", SRC, "-f", "lavfi", "-i", AUD,
                "-map", "0:v", "-map", "1:a", "-t", "30",
                "-r", "25", "-pix_fmt", "yuv420p",
                "-ar", "48000", "-ac", "2"] + opts + [path])
        subprocess.run(cmd, check=True)


CUR = {"file": None, "mime": None, "flags": None, "bytes": 0}


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, f, *a):
        print(f"    [http] {self.command} Range={self.headers.get('Range')}", flush=True)

    def _send(self, head_only=False):
        path, mime, flags = CUR["file"], CUR["mime"], CUR["flags"]
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d+)-(\d*)", rng)
            if m:
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("transferMode.dlna.org", "Streaming")
        self.send_header("contentFeatures.dlna.org", f"http-get:*:{mime}:{flags}")
        self.end_headers()
        if head_only:
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    c = f.read(min(65536, left))
                    if not c:
                        break
                    self.wfile.write(c)
                    left -= len(c)
                    CUR["bytes"] += len(c)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_GET(self):
        self._send()

    def do_HEAD(self):
        self._send(head_only=True)


class Srv(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def run_variant(ctrl, stype, my_ip, key, fname, mime, pn, desc, secs, interactive):
    path = os.path.join(VDIR, fname)
    size = os.path.getsize(path)
    flags = pn + "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01500000000000000000000000000000"
    CUR.update(file=path, mime=mime, flags=flags, bytes=0)
    url = f"http://{my_ip}:{PORT}/{fname}"
    didl = (f'<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            f'<item id="0" parentID="-1" restricted="1"><dc:title>Test {key}</dc:title>'
            f'<upnp:class>object.item.videoItem</upnp:class>'
            f'<res protocolInfo="http-get:*:{mime}:{flags}" size="{size}" '
            f'duration="0:00:30.000">{url}</res></item></DIDL-Lite>')
    print(f"\n=== {key}: {desc}", flush=True)
    try:
        soap(ctrl, stype, "Stop")
    except Exception:
        pass
    time.sleep(1.5)
    try:
        soap(ctrl, stype, "SetAVTransportURI",
             f"<CurrentURI>{esc(url)}</CurrentURI><CurrentURIMetaData>{esc(didl)}</CurrentURIMetaData>")
        soap(ctrl, stype, "Play", "<Speed>1</Speed>")
    except Exception as e:
        print(f"    Fehler: {e}", flush=True)
        return {"key": key, "desc": desc, "verdict": f"Fehler: {e}"}
    states = []
    for i in range(secs // 2):
        time.sleep(2)
        try:
            ti = soap(ctrl, stype, "GetTransportInfo")
            st = re.search(r"<CurrentTransportState>([^<]*)", ti)
            pi = soap(ctrl, stype, "GetPositionInfo")
            rt = re.search(r"<RelTime>([^<]*)", pi)
            s = f"{st.group(1) if st else '?'}@{rt.group(1) if rt else '?'}"
        except Exception as e:
            s = f"Fehler:{type(e).__name__}"
        states.append(s)
        print(f"    {i*2+2:3d}s {s}  ({CUR['bytes']//1024} KiB geliefert)", flush=True)
    verdict = "auto: " + ",".join(states[-3:])
    if interactive:
        try:
            ans = input(f"    >>> Lief {key} als BEWEGTBILD (mit Ton)? [j/n/t]: ").strip().lower()
            verdict = {"j": "FUNKTIONIERT", "t": "TEILWEISE"}.get(ans, "läuft nicht")
        except EOFError:
            pass
    try:
        soap(ctrl, stype, "Stop")
    except Exception:
        pass
    return {"key": key, "desc": desc, "verdict": verdict}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--only", default=None)
    ap.add_argument("--secs", type=int, default=40)
    ap.add_argument("--tv", default=None)
    args = ap.parse_args()

    build_variants()

    print("Suche Fernseher ...", flush=True)
    cfg = load_config()
    target = None
    for _ in range(30):
        devices = ssdp_search()
        if args.tv:
            target = next(((u, v) for u, v in devices.items() if v[0] == args.tv), None)
        elif cfg.get("uuid") in devices:
            target = (cfg["uuid"], devices[cfg["uuid"]])
        elif len(devices) == 1:
            target = next(iter(devices.items()))
        elif len(devices) > 1:
            print("Mehrere Geräte — bitte --tv <IP> angeben:")
            for u, (ip, loc) in devices.items():
                try:
                    n, _, _ = describe(loc)
                except Exception:
                    n = "?"
                print(f"  {ip}  {n}")
            sys.exit(1)
        if target:
            break
        time.sleep(4)
    if not target:
        sys.exit("Kein Fernseher gefunden.")
    uid, (tv_ip, loc) = target
    name, ctrl, stype = describe(loc)
    if not ctrl:
        sys.exit(f"{name} hat keinen AVTransport-Dienst.")
    print(f"TV: {name} @ {tv_ip}", flush=True)
    my_ip = local_ip(tv_ip)

    srv = Srv(("0.0.0.0", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    results = []
    for key, fname, mime, pn, profile, desc in MATRIX:
        if args.only and key != args.only:
            continue
        r = run_variant(ctrl, stype, my_ip, key, fname, mime, pn, desc,
                        args.secs, not args.auto)
        r["profile"] = profile
        results.append(r)
        if r["verdict"] == "FUNKTIONIERT" and profile:
            cfg.update(uuid=uid, profile=profile)
            save_config(cfg)
            print(f"    -> Profil '{profile}' in config.json gespeichert!", flush=True)

    out = ["# Testmatrix-Ergebnisse", "", f"TV: {name} ({tv_ip}) — {time.strftime('%Y-%m-%d %H:%M')}", ""]
    for r in results:
        out.append(f"- **{r['key']}** ({r['desc']}): {r['verdict']}")
    md = "\n".join(out)
    with open(os.path.join(BASE, "results.md"), "w") as f:
        f.write(md + "\n")
    print("\n" + md + "\n\nGespeichert in results.md", flush=True)


if __name__ == "__main__":
    main()
