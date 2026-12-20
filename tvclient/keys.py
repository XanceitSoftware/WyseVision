"""Invoer van toetsenborden en USB-afstandsbedieningen via evdev.

Elke USB-afstandsbediening (ook IR-ontvangers zoals FLIRC of een MCE-ontvanger
en air-mice) verschijnt in Linux als invoerapparaat. We lezen die direct, zodat
ook mediatoetsen als Volume, Gids, Kanaal +/- en de gekleurde toetsen werken.
Apparaten die je later insteekt worden vanzelf gevonden.
"""
import os
import select
import threading
import time

ACTIONS = [
    ("UP", "Omhoog"), ("DOWN", "Omlaag"), ("LEFT", "Links"), ("RIGHT", "Rechts"),
    ("OK", "OK"), ("BACK", "Terug"), ("CHUP", "Zender +"), ("CHDN", "Zender −"),
    ("VOLUP", "Volume +"), ("VOLDOWN", "Volume −"), ("MUTE", "Geluid uit"),
    ("GUIDE", "Gids"), ("LIST", "Zenderlijst"), ("INFO", "Info"), ("MENU", "Instellingen"),
    ("TVRADIO", "Tv / radio wisselen"), ("REC", "Opnemen"), ("FAV", "Favoriet"),
    ("AUDIO", "Audiospoor"), ("SUBS", "Ondertiteling"), ("STANDBY", "Stand-by"),
    ("HOME", "Startmenu"), ("PLAYPAUSE", "Pauze / afspelen"), ("REW", "Terugspoelen"),
    ("FF", "Vooruitspoelen"), ("LIVE", "Naar live / stop"), ("RECORDINGS", "Opnames"),
    ("TELETEXT", "Teletekst"), ("SEARCH", "Zoeken"), ("REMIND", "Herinnering"),
    ("SERIES", "Serie opnemen"), ("RECSTOP", "Opname stoppen"), ("POWER", "Aan/uit-menu"), ("APPS", "Apps"), ("OPTIONS", "Snelmenu (opties)"),
] + [(str(i), f"Cijfer {i}") for i in range(10)]

DEFAULT_MAP = {
    "KEY_UP": "UP", "KEY_DOWN": "DOWN", "KEY_LEFT": "LEFT", "KEY_RIGHT": "RIGHT",
    "KEY_ENTER": "OK", "KEY_KPENTER": "OK", "KEY_OK": "OK", "KEY_SELECT": "OK",
    "KEY_ESC": "BACK", "KEY_BACKSPACE": "BACK", "KEY_BACK": "BACK", "KEY_EXIT": "BACK",
    "KEY_PAGEUP": "CHUP", "KEY_CHANNELUP": "CHUP", "KEY_PAGEDOWN": "CHDN", "KEY_CHANNELDOWN": "CHDN",
    "KEY_VOLUMEUP": "VOLUP", "KEY_EQUAL": "VOLUP", "KEY_KPPLUS": "VOLUP",
    "KEY_VOLUMEDOWN": "VOLDOWN", "KEY_MINUS": "VOLDOWN", "KEY_KPMINUS": "VOLDOWN",
    "KEY_MUTE": "MUTE", "KEY_M": "MUTE",
    "KEY_G": "GUIDE", "KEY_EPG": "GUIDE", "KEY_PROGRAM": "GUIDE",
    "KEY_L": "LIST", "KEY_LIST": "LIST",
    "KEY_I": "INFO", "KEY_INFO": "INFO",
    "KEY_S": "MENU", "KEY_SETUP": "MENU", "KEY_OPTION": "OPTIONS", "KEY_Q": "OPTIONS",
    "KEY_H": "HOME", "KEY_HOME": "HOME", "KEY_HOMEPAGE": "HOME", "KEY_MENU": "HOME",
    "KEY_COMPOSE": "HOME", "KEY_CONTEXT_MENU": "HOME",
    "KEY_SPACE": "PLAYPAUSE", "KEY_PLAYPAUSE": "PLAYPAUSE", "KEY_PLAY": "PLAYPAUSE",
    "KEY_PAUSE": "PLAYPAUSE", "KEY_PLAYCD": "PLAYPAUSE", "KEY_PAUSECD": "PLAYPAUSE",
    "KEY_REWIND": "REW", "KEY_COMMA": "REW", "KEY_PREVIOUSSONG": "REW",
    "KEY_FASTFORWARD": "FF", "KEY_DOT": "FF", "KEY_NEXTSONG": "FF",
    "KEY_STOP": "LIVE", "KEY_STOPCD": "LIVE", "KEY_END": "LIVE",
    "KEY_V": "RECORDINGS", "KEY_PVR": "RECORDINGS", "KEY_VIDEO": "RECORDINGS",
    "KEY_X": "TELETEXT", "KEY_TEXT": "TELETEXT",
    "KEY_Z": "SEARCH", "KEY_SEARCH": "SEARCH", "KEY_FIND": "SEARCH",
    "KEY_N": "REMIND", "KEY_E": "SERIES",
    "KEY_T": "TVRADIO", "KEY_TV": "TV", "KEY_RADIO": "RADIO", "KEY_BLUE": "TVRADIO",
    "KEY_R": "REC", "KEY_RECORD": "REC", "KEY_RED": "REC",
    "KEY_F": "FAV", "KEY_FAVORITES": "FAV", "KEY_BOOKMARKS": "FAV", "KEY_GREEN": "FAV",
    "KEY_A": "AUDIO", "KEY_AUDIO": "AUDIO", "KEY_LANGUAGE": "AUDIO", "KEY_YELLOW": "AUDIO",
    "KEY_SUBTITLE": "SUBS", "KEY_O": "SUBS",
    "KEY_POWER": "STANDBY", "KEY_SLEEP": "STANDBY", "KEY_P": "STANDBY",
}
from .cec import DEFAULTS as _CEC_DEFAULTS  # noqa: E402
DEFAULT_MAP.update(_CEC_DEFAULTS)
for _i in range(10):
    DEFAULT_MAP[f"KEY_{_i}"] = str(_i)
    DEFAULT_MAP[f"KEY_KP{_i}"] = str(_i)
    DEFAULT_MAP[f"KEY_NUMERIC_{_i}"] = str(_i)

# Toetsen die mogen herhalen als je ze vasthoudt
REPEATABLE = {"UP", "DOWN", "LEFT", "RIGHT", "VOLUP", "VOLDOWN", "CHUP", "CHDN", "REW", "FF"}

# Gekleurde toetsen hangen af van het scherm (zoals bij een gewone ontvanger)
COLOR_KEYS = {"KEY_RED": 0, "KEY_GREEN": 1, "KEY_YELLOW": 2, "KEY_BLUE": 3}
COLOR_CONTEXT = {
    "iradio": [None, "FAV", None, "SEARCH"],
    "wifi": ["DELETE", None, None, None],
    "youtube": ["REC", "FAV", None, "SEARCH"],
    "jellyfin": ["REC", "JF_SORT", "JF_PLAYED", "SEARCH"],
    "cd": ["CD_EJECT", "CD_SHUFFLE", "CD_REPEAT", None],
    "themes": ["DELETE", "TH_EDIT", "TH_NEW", None],
    "twitch": [None, "FAV", None, "SEARCH"],
    "guide": ["REC", "REMIND", "SERIES", "SEARCH"],
    "search": ["REC", "REMIND", "SERIES", None],
    "recordings": ["DELETE", "REC_SORT", "REC_UNSEEN", "REC_KIND"],
}

# Letters voor typen in het zoekscherm
TYPE_KEYS = {f"KEY_{c}": c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
TYPE_KEYS.update({f"KEY_KP{i}": str(i) for i in range(10)})
TYPE_KEYS["KEY_SPACE"] = " "


class KeyFilter:
    """Houdt dubbele toetsen tegen voordat ze de app bereiken.

    Drie oorzaken die we tegenkomen bij afstandsbedieningen:
      * stuiteren: dezelfde toets gaat binnen een paar honderdsten van een seconde los en weer in;
      * twee ingangen: één druk komt binnen via twee apparaten van dezelfde ontvanger;
      * te vroege herhaling: Linux herhaalt een toets al na 0,25 s, een iets langere druk telde dubbel.
    Normaal houdt alleen tegen wat een mens niet kan: los en weer in binnen 20 ms, of dezelfde toets via
    een tweede ingang binnen 50 ms. Snel tikken (40 ms tussen loslaten en indrukken) en vasthouden om te
    bladeren werken zoals altijd. Sterk is ruimer en laat herhalingen pas na 0,35 s toe.
    Een druk die tegengehouden wordt, neemt zijn herhalingen en loslaten mee.

    Stuiteren wordt samengevoegd: het loslaten wacht heel even (de stuiterduur, 20 ms). Komt dezelfde toets
    binnen die tijd weer, dan was het één druk die nog steeds ingedrukt is. Zo blijft lang indrukken werken
    bij afstandsbedieningen die aan het begin van een druk even los en weer in gaan.
    """
    MODES = {"uit": None, "normaal": (0.02, 0.05, 0.0), "sterk": (0.045, 0.12, 0.35)}

    def __init__(self, mode="normaal"):
        self.cfg = None
        self.set_mode(mode)
        self.down = {}            # (apparaat, toets) -> tijd van indrukken
        self.up = {}              # (apparaat, toets) -> tijd van loslaten
        self.last = {}            # toets -> (apparaat, tijd) van de laatste doorgelaten druk
        self.dropped = set()
        self.pending = {}         # (apparaat, toets) -> tijd van een loslaten dat nog even wacht

    def set_mode(self, mode):
        self.cfg = self.MODES.get(mode, self.MODES["normaal"])

    def check(self, dev, name, value, now):
        """(doorlaten, reden, ms). value: 1 indrukken, 2 herhaling, 0 loslaten."""
        k = (dev, name)
        if value == 0:
            if k in self.dropped:
                self.dropped.discard(k)
                return False, "", 0
            self.up[k] = now
            if self.cfg is not None and self.cfg[0] > 0:
                self.pending[k] = now             # even wachten: misschien stuitert hij (zie due())
                return False, "later", 0
            return True, "", 0
        if value == 1 and k in self.pending:
            since_up = now - self.pending.pop(k)
            if self.cfg is not None and since_up < self.cfg[0]:
                # los en meteen weer in: één druk die nog loopt. Geen nieuwe druk, geen loslaten.
                return False, "stuiteren", int(since_up * 1000)
            self.up[k] = now - since_up           # (komt niet voor: feed() laat eerst los wat klaar is)
        if value == 2 and k in self.dropped:      # herhaling van een tegengehouden druk
            return False, "", 0
        if value == 1:
            self.dropped.discard(k)               # een nieuwe druk begint altijd schoon
        if self.cfg is None:
            if value == 1:
                self.down[k] = now
            return True, "", 0
        chatter, cross, rep = self.cfg
        if value == 2:
            return (not rep or now - self.down.get(k, -99) >= rep), "", 0
        since_up = now - self.up.get(k, -99)
        if since_up < chatter:
            self.dropped.add(k)
            return False, "stuiteren", int(since_up * 1000)
        prev = self.last.get(name)
        if prev and prev[0] != dev and now - prev[1] < cross:
            self.dropped.add(k)
            return False, "tweede ingang", int((now - prev[1]) * 1000)
        self.down[k] = now
        self.last[name] = (dev, now)
        return True, "", 0

    def due(self, now):
        """Toetsen waarvan het loslaten lang genoeg gewacht heeft: nu echt loslaten."""
        wait = self.cfg[0] if self.cfg else 0
        out = [k for k, t in self.pending.items() if now - t >= wait]
        for k in out:
            del self.pending[k]
        return [name for _, name in out]

    def next_due(self, now):
        """Seconden tot het volgende wachtende loslaten, of None."""
        if not self.pending:
            return None
        wait = self.cfg[0] if self.cfg else 0
        return max(0.0, min(self.pending.values()) + wait - now)

    def feed(self, dev, name, value, now):
        """Eén toetsgebeurtenis door het filter. Geeft een lijst van wat de app moet krijgen:
        ("down", naam, herhaling), ("up", naam) of ("dropped", naam, reden, ms)."""
        out = [("up", n) for n in self.due(now)]          # eerst wat al lang genoeg wachtte
        ok, why, ms = self.check(dev, name, value, now)
        if ok:
            out.append(("down", name, value == 2) if value else ("up", name))
        elif why and why != "later":
            out.append(("dropped", name, why, ms))
        return out


class KeyReader:
    """Leest alle toetsapparaten en stuurt ("rawkey", (naam, apparaat, herhaling)) naar de app."""

    def __init__(self, events):
        import evdev  # python3-evdev
        self.evdev = evdev
        self.events = events
        self.devices = {}     # pad -> InputDevice
        self.ctrl = False
        self.filter = KeyFilter()
        threading.Thread(target=self._run, daemon=True).start()

    def names(self):
        return sorted({d.name for d in list(self.devices.values())})

    def _scan(self):
        ecodes = self.evdev.ecodes
        for path in self.evdev.list_devices():
            if path in self.devices:
                continue
            try:
                dev = self.evdev.InputDevice(path)
                keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
                # alleen apparaten met echte toetsen (geen losse muis/touchpad)
                if keys & {ecodes.KEY_ENTER, ecodes.KEY_UP, ecodes.KEY_VOLUMEUP, ecodes.KEY_OK,
                           ecodes.KEY_POWER, ecodes.KEY_PLAYPAUSE, ecodes.KEY_1}:
                    self.devices[path] = dev
                else:
                    dev.close()
            except OSError:
                pass

    def _run(self):
        ecodes = self.evdev.ecodes
        last_scan = 0
        while True:
            if time.time() - last_scan > 3:
                self._scan()
                last_scan = time.time()
            fds = {d.fd: (p, d) for p, d in list(self.devices.items())}
            if not fds:
                time.sleep(1)
                continue
            wait = self.filter.next_due(time.monotonic())
            try:
                ready, _, _ = select.select(list(fds), [], [], 1.0 if wait is None else min(1.0, wait + 0.001))
            except (OSError, ValueError):
                ready = []
            for name in self.filter.due(time.monotonic()):
                self.events.put(("rawkey-up", name))
            for fd in ready:
                path, dev = fds[fd]
                try:
                    for ev in dev.read():
                        if ev.type != ecodes.EV_KEY:
                            continue
                        name = ecodes.KEY.get(ev.code, ecodes.BTN.get(ev.code, f"KEY_{ev.code}"))
                        if isinstance(name, (list, tuple)):    # code met meerdere namen
                            name = next((n for n in name if n in DEFAULT_MAP), name[-1])
                        if name in ("KEY_LEFTCTRL", "KEY_RIGHTCTRL"):
                            self.ctrl = ev.value != 0
                            continue
                        if self.ctrl and name == "KEY_Q" and ev.value == 1:
                            self.events.put(("quit", None))
                            continue
                        for out in self.filter.feed(path, name, ev.value, time.monotonic()):
                            if out[0] == "down":
                                self.events.put(("rawkey", (out[1], dev.name, out[2])))
                            elif out[0] == "up":
                                self.events.put(("rawkey-up", out[1]))
                            else:
                                self.events.put(("rawkey-dropped", (out[1], dev.name, out[2], out[3])))
                except OSError:      # apparaat losgekoppeld
                    try:
                        dev.close()
                    except OSError:
                        pass
                    self.devices.pop(path, None)


def device_available():
    try:
        import evdev  # noqa: F401
        return os.path.isdir("/dev/input") and bool(os.listdir("/dev/input"))
    except Exception:
        return False
