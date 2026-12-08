"""HDMI-CEC: de afstandsbediening van de tv zelf gebruiken.

De Wyse 3040 heeft zelf geen CEC op zijn HDMI- of DisplayPort-uitgang. Met een USB-CEC-adapter
(bijvoorbeeld van Pulse-Eight) tussen Wyse en tv kan het wel. We draaien dan `cec-client`
(pakket cec-utils) en lezen uit zijn verkeer welke knoppen er op de tv-afstandsbediening worden
ingedrukt. Die gaan als gewone toetsen ("CEC_UP", ...) naar de app, zodat leren, lang indrukken en
de wizard er ook mee werken.
"""
import re
import shutil
import subprocess
import threading
import time

DEVICE = "HDMI-CEC"

# CEC "User Control" codes (CEC 1.4, tabel 27) -> toetsnaam
CODES = {
    0x00: "CEC_OK", 0x01: "CEC_UP", 0x02: "CEC_DOWN", 0x03: "CEC_LEFT", 0x04: "CEC_RIGHT",
    0x09: "CEC_ROOT_MENU", 0x0A: "CEC_SETUP_MENU", 0x0B: "CEC_CONTENTS_MENU", 0x0C: "CEC_FAVORITE_MENU",
    0x0D: "CEC_EXIT", 0x91: "CEC_RETURN",
    0x30: "CEC_CHANNEL_UP", 0x31: "CEC_CHANNEL_DOWN", 0x32: "CEC_PREVIOUS_CHANNEL",
    0x35: "CEC_INFO", 0x41: "CEC_VOLUME_UP", 0x42: "CEC_VOLUME_DOWN", 0x43: "CEC_MUTE",
    0x44: "CEC_PLAY", 0x45: "CEC_STOP", 0x46: "CEC_PAUSE", 0x47: "CEC_RECORD",
    0x48: "CEC_REWIND", 0x49: "CEC_FAST_FORWARD", 0x4B: "CEC_FORWARD", 0x4C: "CEC_BACKWARD",
    0x51: "CEC_SUBTITLE", 0x53: "CEC_EPG", 0x40: "CEC_POWER", 0x6B: "CEC_POWER",
    0x71: "CEC_BLUE", 0x72: "CEC_RED", 0x73: "CEC_GREEN", 0x74: "CEC_YELLOW", 0x76: "CEC_DATA",
}
for _i in range(10):
    CODES[0x20 + _i] = f"CEC_{_i}"

# Standaardfuncties voor tv-knoppen (komen in keys.DEFAULT_MAP)
DEFAULTS = {
    "CEC_OK": "OK", "CEC_UP": "UP", "CEC_DOWN": "DOWN", "CEC_LEFT": "LEFT", "CEC_RIGHT": "RIGHT",
    "CEC_EXIT": "BACK", "CEC_RETURN": "BACK", "CEC_ROOT_MENU": "HOME", "CEC_SETUP_MENU": "MENU",
    "CEC_CONTENTS_MENU": "LIST", "CEC_FAVORITE_MENU": "FAV",
    "CEC_CHANNEL_UP": "CHUP", "CEC_CHANNEL_DOWN": "CHDN", "CEC_PREVIOUS_CHANNEL": "PREV",
    "CEC_INFO": "INFO", "CEC_VOLUME_UP": "VOLUP", "CEC_VOLUME_DOWN": "VOLDOWN", "CEC_MUTE": "MUTE",
    "CEC_PLAY": "PLAYPAUSE", "CEC_PAUSE": "PLAYPAUSE", "CEC_STOP": "LIVE", "CEC_RECORD": "REC",
    "CEC_REWIND": "REW", "CEC_FAST_FORWARD": "FF", "CEC_BACKWARD": "REW", "CEC_FORWARD": "FF",
    "CEC_SUBTITLE": "SUBS", "CEC_EPG": "GUIDE", "CEC_POWER": "STANDBY", "CEC_DATA": "TELETEXT",
    "CEC_RED": "REC", "CEC_GREEN": "FAV", "CEC_YELLOW": "AUDIO", "CEC_BLUE": "TVRADIO",
}
DEFAULTS.update({f"CEC_{i}": str(i) for i in range(10)})

# cec-client -d 8 toont het verkeer, bijvoorbeeld "TRAFFIC: [  4021]  >> 01:44:01"
_PRESS = re.compile(r">>\s*([0-9a-f]{2}):44:([0-9a-f]{2})", re.I)
_RELEASE = re.compile(r">>\s*([0-9a-f]{2}):45\b", re.I)
_STANDBY = re.compile(r">>\s*0([0-9a-f]):36\b", re.I)


def available():
    return shutil.which("cec-client") is not None


def parse_line(line):
    """Eén regel van cec-client -> ("press", naam) | ("release", None) | ("standby", None) | None."""
    m = _PRESS.search(line)
    if m:
        code = int(m.group(2), 16)
        return ("press", CODES.get(code, f"CEC_{code:02X}"))
    if _RELEASE.search(line):
        return ("release", None)
    if _STANDBY.search(line):
        return ("standby", None)
    return None


class CecReader:
    """Draait cec-client en stuurt ("rawkey", (naam, "HDMI-CEC", False)) en ("rawkey-up", naam)."""

    def __init__(self, events, name="Wysevision"):
        self.events = events
        self.name = name
        self.proc = None
        self.status = "uit"
        self.stopped = False
        self.down = None
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except OSError:
                pass

    def _adapter(self):
        try:
            out = subprocess.run(["cec-client", "-l"], capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.TimeoutExpired):
            return False
        m = re.search(r"Found devices:\s*(\d+)", out)
        return bool(m and int(m.group(1)) > 0)

    def _run(self):
        if not available():
            self.status = "cec-client ontbreekt"
            return
        tries = 0
        while not self.stopped:
            if not self._adapter():
                self.status = "geen adapter gevonden"
                time.sleep(30)            # misschien wordt hij later ingestoken
                continue
            self.status = "verbonden"
            try:
                self.proc = subprocess.Popen(["cec-client", "-t", "p", "-o", self.name, "-d", "8"],
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=subprocess.DEVNULL, text=True, bufsize=1)
            except OSError as exc:
                self.status = str(exc)[:60]
                return
            for line in self.proc.stdout:
                if self.stopped:
                    break
                ev = parse_line(line)
                if not ev:
                    continue
                kind, name = ev
                if kind == "press":
                    if self.down and self.down != name:
                        self.events.put(("rawkey-up", self.down))
                    self.events.put(("rawkey", (name, DEVICE, self.down == name)))
                    self.down = name
                elif kind == "release" and self.down:
                    self.events.put(("rawkey-up", self.down))
                    self.down = None
                elif kind == "standby":
                    self.events.put(("cec-standby", None))
            if self.stopped:
                break
            self.status = "verbinding verbroken"
            tries += 1
            time.sleep(min(60, 5 * tries))
