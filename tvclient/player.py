"""Aansturing van mpv via de JSON-IPC-socket."""
import json
import os
import queue
import socket
import subprocess
import threading
import time

from .apps import YTDLP, js_runtime


class Player:
    def __init__(self, cfg, events: queue.Queue, base_dir, terminal_input=False):
        self.cfg = cfg
        self.terminal_input = terminal_input
        self.events = events
        self.sock_path = "/tmp/tvclient-mpv.sock"
        self.base_dir = base_dir
        self.proc = None
        self.sock = None
        self._lock = threading.Lock()
        self._req = 0
        self._pending = {}      # request_id -> eigenschap (voor get)

    def start(self):
        try:
            os.unlink(self.sock_path)
        except FileNotFoundError:
            pass
        args = [
            "mpv",
            "--idle=yes",
            "--force-window=yes",
            "--input-ipc-server=" + self.sock_path,
            "--input-conf=" + os.path.join(self.base_dir, "input.conf"),
            "--input-default-bindings=no",
            "--input-terminal=" + ("yes" if self.terminal_input else "no"),
            "--osd-level=0",
            "--osc=no",
            "--really-quiet",
            "--cache=yes",
            # eerst een kleine voorraad opbouwen, dan pas afspelen: anders bevriest het
            # beeld een paar seconden na het zappen even om bij te vullen
            "--cache-pause-initial=yes",
            "--cache-pause-wait=1.5",
            "--force-seekable=yes",
            "--hr-seek=no",
            "--demuxer-max-bytes=40MiB",
            "--demuxer-max-back-bytes=20MiB",
            "--demuxer-readahead-secs=2",
            "--network-timeout=8",
            # haperende http-stream van tvheadend: zelf opnieuw verbinden
            "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=3",
            "--volume-max=100",
            # YouTube via yt-dlp: H.264 tot 1080p, want dat decodeert de Wyse in hardware
            "--ytdl=yes",
            "--script-opts=ytdl_hook-ytdl_path=" + YTDLP,
            "--ytdl-format=bestvideo[vcodec^=avc1][height<=1080][fps<=30]+bestaudio[acodec^=mp4a]/"
            "bestvideo[vcodec^=avc1][height<=1080]+bestaudio/best[vcodec^=avc1][height<=1080]/best[height<=1080]/best",
            "--ytdl-raw-options=js-runtimes=" + js_runtime(),
            "--background=color",
            "--background-color=#000000",
        ]
        if self.cfg.get("vo_drm", True):
            args += ["--vo=gpu", "--gpu-context=drm"]
        args += self.cfg.get("extra_args", [])
        self.proc = subprocess.Popen(args)
        for _ in range(100):
            if os.path.exists(self.sock_path):
                try:
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    s.connect(self.sock_path)
                    self.sock = s
                    break
                except OSError:
                    pass
            time.sleep(0.1)
        if not self.sock:
            raise RuntimeError("mpv start niet (geen IPC-socket)")
        threading.Thread(target=self._reader, daemon=True).start()
        for i, prop in enumerate(("volume", "mute", "height", "audio-params/channel-count",
                                  "track-list", "aid", "sid", "audio-device-list",
                                  "hwdec-current", "metadata", "video-params", "display-fps"), start=1):
            self.command("observe_property", i, prop)

    def _reader(self):
        buf = b""
        while True:
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                chunk = b""
            if not chunk:
                self.events.put(("mpv-dead", None))
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                ev = msg.get("event")
                rid = msg.get("request_id")
                if rid in self._pending:
                    name = self._pending.pop(rid)
                    self.events.put(("prop", (name, msg.get("data"))))
                    continue
                if ev == "client-message":
                    self.events.put(("key", msg.get("args", [])))
                elif ev:
                    self.events.put(("mpv", msg))

    def get(self, prop):
        """Vraagt een eigenschap op; het antwoord komt als ("prop", (naam, waarde))."""
        with self._lock:
            self._req += 1
            rid = self._req
            self._pending[rid] = prop
            data = json.dumps({"command": ["get_property", prop], "request_id": rid}) + "\n"
            try:
                self.sock.sendall(data.encode())
            except OSError:
                pass

    def seek(self, seconds, mode="relative"):
        self.command("seek", seconds, mode + "+keyframes")

    def cache_mode(self, mode, disk_dir):
        """Buffer voor pauzeren en terugspoelen. Geldt vanaf de volgende zender."""
        sizes = {"off": (40, 20, False), "mem": (300, 300, False),
                 "disk2": (1000, 2000, True), "disk4": (2000, 4000, True)}
        fwd, back, disk = sizes.get(mode, sizes["off"])
        self.set("demuxer-max-bytes", f"{fwd}MiB")
        self.set("demuxer-max-back-bytes", f"{back}MiB")
        self.set("demuxer-readahead-secs", 2 if mode == "off" else 7200)
        self.set("cache-on-disk", disk)
        if disk:
            os.makedirs(disk_dir, exist_ok=True)
            self.set("demuxer-cache-dir", disk_dir)

    def command(self, *args):
        with self._lock:
            self._req += 1
            data = json.dumps({"command": list(args), "request_id": self._req}) + "\n"
            try:
                self.sock.sendall(data.encode())
            except OSError:
                pass

    # -- handige functies --------------------------------------------------
    def play(self, url, opts=None, new_loadfile=True):
        """opts: mpv-opties alleen voor dit bestand ("a=b,c=d"); mpv 0.38+ heeft er een index-argument bij."""
        if not opts:
            self.command("loadfile", url, "replace")
        elif new_loadfile:
            self.command("loadfile", url, "replace", -1, opts)
        else:
            self.command("loadfile", url, "replace", opts)

    def set(self, prop, value):
        self.command("set_property", prop, value)

    def add(self, prop, value):
        self.command("add", prop, value)

    def video_box(self, box):
        """Zet het beeld in een kader (fracties l, t, r, b) of terug op volledig scherm."""
        l, t, r, b = box or (0, 0, 0, 0)
        self.set("video-margin-ratio-left", l)
        self.set("video-margin-ratio-top", t)
        self.set("video-margin-ratio-right", r)
        self.set("video-margin-ratio-bottom", b)

    def overlay(self, path, x, y, w, h, dw=None, dh=None, oid=0):
        if dw and dh and (dw != w or dh != h):
            # mpv 0.38+: de GPU schaalt de laag naar schermformaat
            self.command("overlay-add", oid, x, y, path, 0, "bgra", w, h, w * 4, dw, dh)
        else:
            self.command("overlay-add", oid, x, y, path, 0, "bgra", w, h, w * 4)

    def overlay_part(self, path, x, y, w, h, offset, stride, dw=None, dh=None, oid=0):
        """Een uitsnede van een groter BGRA-bestand tonen (voor animaties: niets opnieuw tekenen)."""
        if dw and dh and (dw != w or dh != h):
            self.command("overlay-add", oid, x, y, path, offset, "bgra", w, h, stride, dw, dh)
        else:
            self.command("overlay-add", oid, x, y, path, offset, "bgra", w, h, stride)

    def overlay_off(self, oid=None):
        for i in ([oid] if oid is not None else range(4)):
            self.command("overlay-remove", i)

    def stop(self):
        if self.proc:
            self.command("quit")
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
