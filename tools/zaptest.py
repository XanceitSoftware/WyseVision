#!/usr/bin/env python3
"""Meet wat mpv doet in de eerste seconden na het zappen.

Gebruik (via SSH of Ctrl+Alt+F2, als beheer):
    sudo -u tv python3 /opt/tvclient/tools/zaptest.py
Zap daarna een paar keer met de afstandsbediening. Per zap komt er één
samenvatting; met Ctrl+C stop je. Wysevision zelf merkt hier niets van.

Haperend beeld tijdens het kijken meten:
    sudo -u tv python3 /opt/tvclient/tools/zaptest.py kijk
Elke 10 seconden een regel met weggegooide en te late beelden, plus wat mpv
op dat moment doet (decoder, deinterlacer, beeld- en schermfrequentie).
"""
import json
import socket
import sys
import time

ARGS = [a for a in sys.argv[1:] if a != "kijk"]
WATCH = "kijk" in sys.argv[1:]
SOCK = ARGS[0] if ARGS else "/tmp/tvclient-mpv.sock"
WINDOW = 12.0          # zoveel seconden na het zappen meten
STEP = 0.1
PROPS = ("time-pos", "audio-pts", "avsync", "paused-for-cache", "demuxer-cache-duration",
         "frame-drop-count", "decoder-frame-drop-count", "vo-delayed-frame-count",
         "estimated-frame-number", "pause", "hwdec-current", "video-params/h", "media-title")


class Mpv:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.s.settimeout(0.05)
        self.buf = b""
        self.rid = 0
        self.answers = {}
        self.events = []

    def _pump(self):
        try:
            chunk = self.s.recv(65536)
            if not chunk:
                raise SystemExit("mpv is gestopt")
            self.buf += chunk
        except socket.timeout:
            return
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "request_id" in msg:
                self.answers[msg["request_id"]] = msg.get("data")
            elif "event" in msg:
                self.events.append((time.monotonic(), msg))

    def get_many(self, props):
        ids = {}
        for p in props:
            self.rid += 1
            ids[self.rid] = p
            self.s.sendall((json.dumps({"command": ["get_property", p], "request_id": self.rid}) + "\n").encode())
        end = time.monotonic() + 0.3
        while time.monotonic() < end and not all(i in self.answers for i in ids):
            self._pump()
        return {p: self.answers.pop(i, None) for i, p in ids.items()}

    def take_events(self):
        self._pump()
        ev, self.events = self.events, []
        return ev


def fmt(v, nd=2):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def measure(m, t0):
    rows, restart, freezes, cache_pauses = [], None, [], 0
    last_pos, still_since, was_cache = None, None, False
    while time.monotonic() - t0 < WINDOW:
        for at, ev in m.take_events():
            if ev["event"] == "playback-restart" and restart is None:
                restart = at - t0
            if ev["event"] == "start-file":
                return rows, restart, freezes, cache_pauses, True   # alweer gezapt
        now = time.monotonic() - t0
        v = m.get_many(PROPS)
        rows.append((now, v))
        if v["paused-for-cache"] and not was_cache:
            cache_pauses += 1
        was_cache = bool(v["paused-for-cache"])
        pos = v["time-pos"]
        if restart is not None and pos is not None:
            if last_pos is not None and abs(pos - last_pos) < 0.01:
                still_since = still_since or now
            else:
                if still_since and now - still_since >= 0.3:
                    if not v["pause"]:
                        freezes.append((still_since, now - still_since, v["paused-for-cache"]))
                still_since = None
            last_pos = pos
        time.sleep(STEP)
    if still_since and (time.monotonic() - t0) - still_since >= 0.3:
        freezes.append((still_since, time.monotonic() - t0 - still_since, None))
    return rows, restart, freezes, cache_pauses, False


WPROPS = ("frame-drop-count", "decoder-frame-drop-count", "vo-delayed-frame-count", "mistimed-frame-count",
          "hwdec-current", "video-params/w", "video-params/h", "container-fps", "estimated-vf-fps",
          "display-fps", "deinterlace", "vf", "video-sync", "dscale", "avsync", "demuxer-cache-duration",
          "media-title", "video-out-params/w", "video-out-params/h")


def watch(m):
    print("Kijkmeting: elke 10 s een regel (Ctrl+C om te stoppen).\n")
    prev, shown = None, None
    while True:
        v = m.get_many(WPROPS)
        key = (v["media-title"], v["video-params/h"], v["hwdec-current"], json.dumps(v["vf"]), v["deinterlace"],
               v["display-fps"], v["dscale"])
        if key != shown:
            shown = key
            vf = ",".join(f["name"] + ("=" + ":".join(f"{k}={x}" for k, x in (f.get("params") or {}).items())
                                       if f.get("params") else "") for f in (v["vf"] or [])) or "-"
            print(f"── {(v['media-title'] or '')[:40]}")
            print(f"   bron {fmt(v['video-params/w'])}x{fmt(v['video-params/h'])} @ {fmt(v['container-fps'])} fps"
                  f"  → scherm {fmt(v['video-out-params/w'])}x{fmt(v['video-out-params/h'])}"
                  f" @ {fmt(v['display-fps'])} Hz")
            print(f"   hwdec={fmt(v['hwdec-current'])}  deinterlace={fmt(v['deinterlace'])}  vf={vf}"
                  f"  dscale={fmt(v['dscale'])}  sync={fmt(v['video-sync'])}")
        cur = {k: v[k] or 0 for k in ("frame-drop-count", "decoder-frame-drop-count",
                                       "vo-delayed-frame-count", "mistimed-frame-count")}
        if prev is not None:
            d = {k: cur[k] - prev[k] for k in cur}
            if min(d.values()) < 0:          # nieuwe zender: tellers opnieuw
                d = cur
            print(f"   {time.strftime('%H:%M:%S')}  uitvoer {fmt(v['estimated-vf-fps'], 1)} fps  "
                  f"weg: scherm {d['frame-drop-count']}, decoder {d['decoder-frame-drop-count']}  "
                  f"te laat {d['vo-delayed-frame-count']}  scheef {d['mistimed-frame-count']}  "
                  f"buf {fmt(v['demuxer-cache-duration'], 1)} s")
        prev = cur
        time.sleep(10)


def main():
    try:
        m = Mpv(SOCK)
    except OSError as e:
        sys.exit(f"Kan mpv niet bereiken op {SOCK}: {e}\n(Start met: sudo -u tv python3 {sys.argv[0]})")
    if WATCH:
        return watch(m)
    print("Klaar. Zap nu met de afstandsbediening (Ctrl+C om te stoppen).\n")
    n = 0
    pending = None
    while True:
        if pending is None:
            for at, ev in m.take_events():
                if ev["event"] == "start-file":
                    pending = at
            if pending is None:
                time.sleep(0.05)
                continue
        t0, pending = pending, None
        n += 1
        rows, restart, freezes, pauses, again = measure(m, t0)
        last = rows[-1][1] if rows else {}
        title = (last.get("media-title") or "")[:40]
        print(f"── Zap {n}  {title}")
        print(f"   eerste beeld na  {fmt(restart)} s   hwdec={fmt(last.get('hwdec-current'))}  "
              f"{fmt(last.get('video-params/h'))}p")
        print(f"   wachten op buffer: {pauses}x   weggegooide frames: decoder "
              f"{fmt(last.get('decoder-frame-drop-count'))}, scherm {fmt(last.get('frame-drop-count'))}, "
              f"te laat {fmt(last.get('vo-delayed-frame-count'))}")
        if freezes:
            for start, dur, cache in freezes:
                why = "buffer leeg" if cache else "buffer niet leeg"
                print(f"   STILSTAND op {start:.1f} s, {dur:.1f} s lang ({why})")
        else:
            print("   geen stilstand gemeten")
        # verloop van buffer en beeld/geluid-verschil, elke halve seconde
        line = []
        for now, v in rows[::5]:
            line.append(f"{now:4.1f}s buf {fmt(v['demuxer-cache-duration'],1)} av {fmt(v['avsync'],2)}")
        for i in range(0, len(line), 4):
            print("   " + " | ".join(line[i:i + 4]))
        print()
        if again:
            pending = time.monotonic()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
