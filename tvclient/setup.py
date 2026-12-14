"""Welkomstscherm bij de eerste start: tvheadend zoeken en koppelen.

Zoekt op het eigen netwerk (/24) naar poort 9981, of laat je het adres
intypen. Vraagt een gebruikersnaam en wachtwoord als de server die nodig heeft.
"""
import concurrent.futures
import socket
import time

import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

from .keys import TYPE_KEYS
from .keyboards import at as kbd_at, move as kbd_move
from . import taal
from . import wifi
from .settings import ip_address, wifi_status
from .tvh import Tvheadend

EXTRA_TYPE = {"KEY_DOT": ".", "KEY_MINUS": "-", "KEY_SLASH": "/", "KEY_KPDOT": ".", "KEY_SEMICOLON": ":",
              "KEY_EQUAL": "=", "KEY_LEFTBRACE": "[", "KEY_RIGHTBRACE": "]", "KEY_APOSTROPHE": "'",
              "KEY_GRAVE": "`", "KEY_BACKSLASH": "\\", "KEY_COMMA": ","}
# met Shift ingedrukt op een echt toetsenbord (Amerikaanse indeling, zoals bij de meeste Nederlanders)
SHIFT_TYPE = dict(zip([f"KEY_{d}" for d in "1234567890"], "!@#$%^&*()"))
SHIFT_TYPE.update({"KEY_MINUS": "_", "KEY_EQUAL": "+", "KEY_LEFTBRACE": "{", "KEY_RIGHTBRACE": "}",
                   "KEY_SEMICOLON": ":", "KEY_APOSTROPHE": '"', "KEY_GRAVE": "~", "KEY_BACKSLASH": "|",
                   "KEY_COMMA": "<", "KEY_DOT": ">", "KEY_SLASH": "?"})
SHIFTS = ("KEY_LEFTSHIFT", "KEY_RIGHTSHIFT")


def scan_network(port=9981, timeout=0.35):
    """Geeft [(url, info)] van alle tvheadend-servers in het eigen /24-netwerk."""
    ip = ip_address()
    hosts = ["127.0.0.1"]
    if ip.count(".") == 3:
        base = ip.rsplit(".", 1)[0]
        hosts += [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" != ip]

    def probe(host):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
        except OSError:
            return None
        url = f"http://{host}:{port}"
        try:
            r = requests.get(url + "/api/serverinfo", timeout=2)
            if r.status_code == 401:
                return url, {"auth": True, "name": host}
            info = r.json()
            return url, {"auth": False, "name": host, "version": info.get("sw_version", "")}
        except Exception:
            return None

    found = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        for res in pool.map(probe, hosts):
            if res:
                found.append(res)
    return found


def test_server(url, user="", password=""):
    """Geeft (ok, auth_type of foutmelding)."""
    url = url.rstrip("/")
    try:
        r = requests.get(url + "/api/serverinfo", timeout=4)
        if r.ok:
            return True, ""
        if r.status_code != 401:
            return False, f"Server antwoordt met fout {r.status_code}"
        if not user:
            return False, "auth"
        for kind, cls in (("digest", HTTPDigestAuth), ("basic", HTTPBasicAuth)):
            r = requests.get(url + "/api/serverinfo", timeout=4, auth=cls(user, password))
            if r.ok:
                return True, kind
        return False, "Gebruikersnaam of wachtwoord klopt niet"
    except requests.RequestException:
        return False, "Geen tvheadend gevonden op dit adres"




def _check_tmdb(txt):
    from .tmdb import KEY_RE
    key = txt.lower().replace(" ", "")
    if key and not KEY_RE.match(key):
        return None, "Dat lijkt geen TMDB API-sleutel: die is 32 tekens, alleen 0-9 en a-f"
    return key, None


def _check_server(txt):
    from .ntfy import clean_server
    url = clean_server(txt) or "https://ntfy.sh"
    if " " in url or "." not in url.split("://", 1)[1] and "localhost" not in url:
        return None, "Dat lijkt geen adres. Bijvoorbeeld ntfy.sh of ntfy.mijnhuis.nl"
    return url, None


def _check_topics(txt):
    from .ntfy import parse_topics
    import re
    parts = [p for p in re.split(r"[\s,;]+", txt.strip()) if p]
    good = parse_topics(txt)
    if len(good) != len(parts):
        return None, "Een topic mag alleen letters, cijfers, - en _ bevatten"
    return ", ".join(good), None


FIELDS = {
    "tmdb_key": {"title": "TMDB-sleutel", "section": "Programma-info", "check": _check_tmdb,
                 "hint": "De API-sleutel (v3) van themoviedb.org, 32 tekens · leeg laten = wissen"},
    "ntfy_server": {"title": "ntfy-server", "section": "ntfy", "check": _check_server,
                    "hint": "Bijvoorbeeld ntfy.sh of het adres van je eigen server · leeg = ntfy.sh"},
    "ntfy_topics": {"title": "ntfy-topics", "section": "ntfy", "check": _check_topics,
                    "hint": "Een of meer, gescheiden door komma's · bijvoorbeeld deurbel, huis"},
    "ntfy_token": {"title": "Toegangstoken", "section": "ntfy", "check": lambda t: (t.strip(), None),
                   "hint": "Begint meestal met tk_ · leeg laten = geen token"},
    "tmdb_ep_format": {"title": "Notatie seizoen en aflevering", "section": "Programma-info",
                       "check": lambda t: _check_ep_format(t),
                       "hint": "Bijvoorbeeld s{S}.e{E} of Seizoen {S} - Afl. {E} · leeg = automatisch herkennen"},
    "jf_server": {"title": "Jellyfin-server", "section": "Jellyfin", "check": lambda t: _check_jf(t),
                  "hint": "Adres van je server, bijvoorbeeld 192.168.1.10 of jellyfin.mijnhuis.nl:8096",
                  "after": "jf_after_server", "back": "jf_field_back"},
    "jf_user": {"title": "Jellyfin: naam", "section": "Jellyfin", "check": lambda t: (t.strip(), None)
                if t.strip() else (None, "Vul je gebruikersnaam in"),
                "hint": "Je gebruikersnaam op de Jellyfin-server", "after": "jf_after_user", "back": "jf_field_back"},
    "jf_pass": {"title": "Jellyfin: wachtwoord", "section": "Jellyfin", "check": lambda t: (t, None),
                "hint": "Wordt niet bewaard: de Wyse krijgt er een eigen sleutel voor", "store": False,
                "secret": True, "after": "jf_after_pass", "back": "jf_field_back"},
    "theme_name": {"title": "Naam van je thema", "section": "Weergave",
                   "check": lambda t: (t.strip()[:24], None) if t.strip() else (None, "Geef je thema een naam"),
                   "hint": "Bijvoorbeeld Avond of Ons thema · hoogstens 24 tekens", "store": False,
                   "initial": "te_name_initial", "after": "te_after_name", "back": "te_field_back"},
}


def _check_ep_format(txt):
    from .tmdb import template_regex
    t = txt.strip()
    if t and not template_regex(t):
        return None, "Zet er precies één {S} (seizoen) en één {E} (aflevering) in, bijvoorbeeld s{S}.e{E}"
    return t, None


def _check_jf(txt):
    from .jellyfin import clean_server
    url = clean_server(txt)
    if not url or " " in url:
        return None, "Dat lijkt geen adres. Bijvoorbeeld 192.168.1.10"
    return url, None


# een groet per taal, in die taal zelf (welkomstscherm en de taalkeuze in Instellingen)
WELCOME = {"nl": "Welkom bij Wysevision", "en": "Welcome to Wysevision", "fy": "Wolkom by Wysevision",
           "de": "Willkommen bei Wysevision"}

class SetupMixin:
    def need_setup(self):
        return not (self.tvh_config().get("url") or "").strip()

    def tvh_config(self):
        """Config van tvheadend: config.toml, aangevuld met wat in het welkomstscherm is gekozen."""
        tv = dict(self.cfg.get("tvheadend", {}))
        st = self.settings
        if st["tvh_url"]:
            tv["url"] = st["tvh_url"]
            tv["username"] = st["tvh_user"]
            tv["password"] = st["tvh_pass"]
            tv["auth"] = st["tvh_auth"] or tv.get("auth", "digest")
        tv.setdefault("url", "")
        return tv

    def open_setup(self, first=False):
        self.close_overlay()
        self.overlay = "setup"
        self.booting = False
        self.su = {"step": "scan", "first": first, "found": None, "sel": 0, "url": "", "user": "",
                   "pass": "", "text": "", "shift": False, "kx": 0, "ky": 1, "msg": "", "busy": False}
        if first:                       # eerste start: eerst de taal, dan de server zoeken
            self.su["step"] = "lang"
            self.setup_usb_probe()      # zit er een stick met een back-up in? dan bieden we die aan
            self.su["sel"] = [c for c, _ in taal.LANGS].index(taal.language())
            return
        self.start_scan()

    def start_scan(self):
        self.su.update(step="scan", found=None, sel=0, msg="", busy=True)
        self._bg(scan_network, "setup-scan")

    def setup_items(self):
        su = self.su
        items = []
        for url, info in su["found"] or []:
            sub = "wachtwoord nodig" if info.get("auth") else ("tvheadend " + info.get("version", "")).strip()
            items.append({"label": url.replace("http://", ""), "sub": sub, "action": ("pick", url)})
        items.append({"label": "Opnieuw zoeken", "sub": "", "action": ("rescan", None)})
        if wifi.cached_has_wifi():
            items.append({"label": "Wifi instellen", "sub": wifi_status() or "", "action": ("wifi", None)})
        items.append({"label": "Adres zelf invullen", "sub": "bijvoorbeeld 192.168.1.10", "action": ("manual", None)})
        if not su["first"]:
            items.append({"label": "Annuleren", "sub": "huidige server houden", "action": ("cancel", None)})
        return items

    def lang_items(self):
        return [{"label": name, "sub": WELCOME[code], "action": ("lang", code)} for code, name in taal.LANGS]

    # -- naam van dit apparaat (kamer) --
    def room_items(self):
        from .devname import ROOMS
        items = [{"label": r, "sub": "wysevision-" + r.lower(), "action": ("room", r)} for r in ROOMS]
        items.append({"label": "Eigen naam…", "sub": "zelf typen", "action": ("roomtype", None)})
        items.append({"label": "Overslaan", "sub": "blijft wysevision; later te wijzigen in Instellingen → Systeem",
                      "action": ("room", "")})
        return items

    def open_devname_input(self):
        """Vanuit Instellingen: eigen naam typen met het schermtoetsenbord."""
        self.close_overlay()
        self.overlay = "setup"
        self.su = {"step": "roomname", "first": False, "found": [], "sel": 0, "url": "", "user": "",
                   "pass": "", "text": self.settings["device_name"], "shift": True, "kx": 0, "ky": 1,
                   "msg": "", "busy": False, "from_settings": True}
        self.dirty = True

    def open_tmdb_key_input(self):
        self.open_field_input("tmdb_key")

    def open_field_input(self, name):
        """Vanuit Instellingen een tekst invullen (schermtoetsenbord, toetsenbord of telefoon)."""
        self.close_overlay()
        self.overlay = "setup"
        self.su = {"step": "field", "field": name, "first": False, "found": [], "sel": 0, "url": "", "user": "",
                   "pass": "", "text": (getattr(self, FIELDS[name]["initial"])() if FIELDS[name].get("initial")
                                        else "" if FIELDS[name].get("store") is False else str(self.settings[name])),
                   "shift": False, "kx": 0, "ky": 1,
                   "msg": "", "busy": False, "from_settings": True}
        self.dirty = True

    def field_done(self, name, txt):
        """Controleren en bewaren. Geeft een foutmelding terug, of None als het goed is."""
        spec = FIELDS[name]
        value, err = spec["check"](txt)
        if err:
            return err
        if spec.get("store") is False:
            pass                                      # bijvoorbeeld een wachtwoord: niet bewaren
        elif name.startswith("ntfy"):
            self.ntfy_set(name, value)
        else:
            self.change_setting(name, value)
        self.close_overlay()
        if spec.get("after"):
            getattr(self, spec["after"])(value)
            return None
        self.open_settings_at(spec["section"])
        if name == "tmdb_key" and value:
            self.tmdb_test()
        return None

    def open_settings_at(self, section):
        self.open_settings()
        names = [m[0] for m in self.menu()]
        if section in names:
            self.set_sec, self.set_focus = names.index(section), "items"

    def finish_room(self, label):
        su = self.su
        if label is not None:
            self.set_device_name(label)
        if su.pop("after", None) == "restart":       # na een teruggezette back-up
            self.flash("Klaar", "Wysevision start opnieuw met je oude instellingen", color=self.painter_accent(),
                       seconds=4)
            self.restart_at = time.time() + 3        # even tijd voor de nieuwe netwerknaam
            return
        done = su.pop("done", None)
        if done:
            self.setup_done(*done)
        else:
            self.close_overlay()

    def set_device_name(self, label):
        label = (label or "").strip()[:40]
        self.settings.set("device_name", label)
        from . import spotify as sp
        if self.settings["spotify_name"] == "Wysevision" or self.settings["spotify_name"].startswith("Wysevision "):
            name = ("Wysevision " + label) if label else "Wysevision"
            self.settings.set("spotify_name", name)
            self._bg(lambda: sp.set_device_name(name), "spname")
        from . import airplay as apl
        if apl.installed() and (self.settings["airplay_name"] == "Wysevision"
                                or self.settings["airplay_name"].startswith("Wysevision ")):
            apname = ("Wysevision " + label) if label else "Wysevision"
            self.settings.set("airplay_name", apname)
            self._bg(lambda: apl.set_device_name(apname), "apname")
        from .devname import apply
        self._bg(lambda: apply(label), "devname")
        self.dirty = True

    def setup_input(self, step, preset=""):
        self.su.update(step=step, text=preset, kx=0, ky=1, msg=self.su.get("msg", ""), typed=False, sym=False)

    def setup_try(self):
        su = self.su
        su["busy"] = True
        su["msg"] = "Verbinden…"
        url, user, pw = su["url"], su["user"], su["pass"]
        self._bg(lambda: (url, user, pw) + test_server(url, user, pw), "setup-test")

    def setup_done(self, url, user, pw, auth):
        st = self.settings
        st.set("tvh_url", url)
        st.set("tvh_user", user)
        st.set("tvh_pass", pw)
        st.set("tvh_auth", auth or "")
        self.tvh = Tvheadend(self.tvh_config())
        if self.icons:
            self.icons.tvh = self.tvh
        self.channels, self.epg, self.current = [], {}, None
        self.overlay = None
        self.booting = True
        self.boot_started = time.time()
        self.refresh_all()
        self.toast = None
        self.dirty = True

    def setup_type(self, ch):
        su = self.su
        if ch == "⇧":
            su["shift"] = not su["shift"]
        elif ch in ("#+=", "ABC"):                  # leestekens en speciale tekens, en weer terug
            su["sym"] = not su.get("sym", False)
            su["ky"] = len(self.kbd_rows("setup", su["sym"])) - 1
        elif ch == "SPATIE":
            if len(su["text"]) < 120:
                su["text"] += " "
        elif ch == "←":
            su["text"] = su["text"][:-1]
        elif ch == "WIS":
            su["text"] = ""
        elif ch == "KLAAR":
            self.setup_submit()
        elif len(su["text"]) < 120:
            su["text"] += ch.upper() if su["shift"] and ch.isalpha() else ch
            if su["step"] == "roomname" and ch.isalpha():
                su["shift"] = False          # alleen de eerste letter een hoofdletter
        self.dirty = True

    def setup_submit(self):
        su = self.su
        txt = su["text"].strip()
        if su["step"] == "manual":
            if not txt:
                return
            url = txt if txt.startswith("http") else "http://" + txt
            if url.count(":") < 2:
                url += ":9981"
            su["url"], su["user"], su["pass"] = url.rstrip("/"), "", ""
            self.setup_try()
        elif su["step"] == "user":
            su["user"] = txt
            self.setup_input("pass")
        elif su["step"] == "pass":
            su["pass"] = su["text"]
            self.setup_try()
        elif su["step"] == "roomname":
            if txt:
                self.finish_room(txt)
        elif su["step"] == "field":
            err = self.field_done(su["field"], txt)
            if err:
                su["msg"] = err
                self.dirty = True

    def setup_raw(self, name):
        """Typen op een echt toetsenbord in de invulstappen."""
        su = getattr(self, "su", None)
        if self.overlay != "setup" or not su or su["step"] not in ("manual", "user", "pass", "field"):
            return False
        if name in ("KEY_ENTER", "KEY_KPENTER") and su.get("typed"):
            self.setup_submit()          # Enter op een echt toetsenbord = bevestigen
            return True
        if name in SHIFTS:
            su["kshift"] = True          # Shift op een echt toetsenbord: loslaten zet hem weer uit
            return True
        if su.get("kshift") and name in SHIFT_TYPE:
            su["typed"] = True
            self.setup_type(SHIFT_TYPE[name])
            return True
        if name in EXTRA_TYPE:
            su["typed"] = True
            self.setup_type(EXTRA_TYPE[name])
            return True
        if name == "KEY_BACKSPACE":
            self.setup_type("←")
            return True
        if name in TYPE_KEYS and name != "KEY_SPACE":
            su["typed"] = True
            ch = TYPE_KEYS[name]
            self.setup_type(ch if su["shift"] or su.get("kshift") else ch.lower())
            return True
        return False

    def setup_raw_up(self, name):
        su = getattr(self, "su", None)
        if name in SHIFTS and su:
            su["kshift"] = False

    def key_setup(self, key):
        su = self.su
        if su["busy"] and key != "BACK":
            return
        if su["step"] == "lang":
            items = self.lang_items()
            if key in ("UP", "DOWN"):
                su["sel"] = (su["sel"] + (1 if key == "DOWN" else -1)) % len(items)
                self.settings.set("language", items[su["sel"]]["action"][1])    # meteen zien
                taal.set_language(self.settings["language"])
                # Duits: het Duitse toetsenbord erbij (en terug als je verder bladert)
                kb = self.settings["keyboard"]
                if self.settings["language"] == "de" and kb == "qwerty":
                    self.settings.set("keyboard", "qwertz")
                elif self.settings["language"] != "de" and kb == "qwertz":
                    self.settings.set("keyboard", "qwerty")
            elif key == "OK":
                if su.get("usb"):
                    su.update(step="restore", sel=0, msg="")
                else:
                    self.start_scan()
            return
        if su["step"] == "restore":
            return self.key_setup_restore(key)
        if su["step"] == "room":
            items = self.room_items()
            if key in ("UP", "DOWN"):
                su["sel"] = (su["sel"] + (1 if key == "DOWN" else -1)) % len(items)
            elif key == "OK":
                act, val = items[su["sel"]]["action"]
                if act == "roomtype":
                    self.setup_input("roomname")
                    su["shift"] = True
                else:
                    self.finish_room(val)
            return
        if su["step"] == "scan":
            items = self.setup_items()
            if key in ("UP", "DOWN"):
                su["sel"] = (su["sel"] + (1 if key == "DOWN" else -1)) % len(items)
            elif key == "OK":
                act, val = items[su["sel"]]["action"]
                if act == "pick":
                    su["url"], su["user"], su["pass"] = val, "", ""
                    self.setup_try()
                elif act == "rescan":
                    self.start_scan()
                elif act == "manual":
                    su["msg"] = ""
                    self.setup_input("manual")
                elif act == "wifi":
                    self.open_wifi(return_to="setup")
                elif act == "cancel":
                    self.close_overlay()
            elif key == "BACK" and not su["first"]:
                self.close_overlay()
            return
        rows = self.kbd_rows("setup", self.su.get("sym", False))
        su["ky"] = min(su["ky"], len(rows) - 1)
        if key in ("UP", "DOWN", "LEFT", "RIGHT"):
            su["typed"] = False          # weer met de pijltjes bezig
            su["kx"], su["ky"] = kbd_move(rows, su["kx"], su["ky"], key)
        elif key == "OK":
            self.setup_type(kbd_at(rows, su["kx"], su["ky"]))
        elif key.isdigit():
            self.setup_type(key)
        elif key == "BACK" and su["step"] == "field":
            self.close_overlay()
            spec = FIELDS[su["field"]]
            if spec.get("back"):
                getattr(self, spec["back"])()
            else:
                self.open_settings_at(spec["section"])
        elif key == "BACK" and su["step"] == "roomname":
            if su.get("from_settings"):
                self.close_overlay()
            else:
                su["step"] = "room"
        elif key == "BACK":
            su["msg"] = ""
            su["step"] = "scan" if su["step"] != "pass" else "user"
            if su["step"] == "user":
                su["text"] = su["user"]

    def handle_setup(self, kind, data):
        su = getattr(self, "su", None)
        if kind == "setup-scan":
            if su:
                su["found"], su["busy"], su["sel"] = data, False, 0
                su["msg"] = "" if data else "Geen tvheadend gevonden op je netwerk"
                if not data and ip_address() == "geen netwerk":
                    su["msg"] = ("Geen netwerk. Sluit een kabel aan of kies Wifi instellen" if wifi.cached_has_wifi()
                                 else "Geen netwerk. Sluit een netwerkkabel aan")
        elif kind == "setup-scan-error":
            if su:
                su["found"], su["busy"] = [], False
                su["msg"] = "Zoeken lukte niet. Vul het adres zelf in."
        elif kind == "setup-test":
            url, user, pw, ok, info = data
            su["busy"] = False
            if ok and su["first"] and not self.settings["device_name"]:
                su["done"] = (url, user, pw, info)      # eerst nog de kamer vragen
                su.update(step="room", sel=0, msg="")
            elif ok:
                self.setup_done(url, user, pw, info)
            elif info == "auth":
                su["msg"] = "Deze server vraagt om een gebruikersnaam en wachtwoord"
                self.setup_input("user")
            else:
                su["msg"] = info
                if su["step"] == "pass":
                    self.setup_input("pass")
        elif kind == "devname":
            ok, msg = data
            if ok:
                self.flash("Naam ingesteld", f"Dit apparaat heet nu {msg}", seconds=3.5)
            else:
                self.flash("Naam wijzigen lukte niet", msg, seconds=4)
            return True
        elif kind in ("devname-error", "spname", "spname-error", "apname", "apname-error"):
            return True
        elif kind == "setup-test-error":
            su["busy"] = False
            su["msg"] = str(data)[:80]
        else:
            return False
        self.dirty = True
        return True

    def _vm_setup(self):
        su = self.su
        vm = {"step": su["step"], "first": su["first"], "msg": su["msg"], "busy": su["busy"]}
        if su["step"] == "lang":
            vm["items"], vm["sel"] = self.lang_items(), su["sel"]
            vm["title"] = "Taal"
            vm["text"] = "Taal van de menu's"
            vm["lang"] = taal.language()
        elif su["step"] == "restore":
            vm["items"], vm["sel"] = self.setup_restore_items(), su["sel"]
            vm["title"] = "Back-up gevonden"
            vm["text"] = f"Op je USB-stick ({su['usb'][0]}) staat een back-up. Terugzetten, of opnieuw instellen?"
        elif su["step"] == "room":
            vm["items"], vm["sel"] = self.room_items(), su["sel"]
            vm["title"] = "In welke kamer staat deze Wyse?"
            vm["text"] = "Zo kun je meerdere Wyses in huis uit elkaar houden (inloggen, WinSCP, apps)"
        elif su["step"] == "scan":
            vm["items"] = self.setup_items() if su["found"] is not None else []
            vm["sel"] = su["sel"]
            vm["title"] = "Tvheadend zoeken"
            vm["text"] = ("Zoeken op je netwerk…" if su["found"] is None else
                          "Kies je tvheadend-server")
        else:
            titles = {"manual": "Adres van tvheadend", "user": "Gebruikersnaam", "pass": "Wachtwoord",
                      "roomname": "Naam van dit apparaat"}
            texts = {"manual": "IP-adres of naam, bijvoorbeeld 192.168.1.10",
                     "user": "Zoals ingesteld in tvheadend",
                     "pass": "Wordt alleen op deze Wyse bewaard",
                     "roomname": "Bijvoorbeeld Studio of Kamer Anna · wordt wysevision-…"}
            if su["step"] == "field":
                spec = FIELDS[su["field"]]
                vm["title"], vm["text"] = spec["title"], spec["hint"]
            else:
                vm["title"], vm["text"] = titles[su["step"]], texts[su["step"]]
            secret = su["step"] == "pass" or (su["step"] == "field" and FIELDS[su["field"]].get("secret"))
            shown = "•" * len(su["text"]) if secret else su["text"]
            vm["input"] = shown
            vm["keyboard"] = [[k.upper() if su["shift"] and len(k) == 1 and k.isalpha() else k for k in row]
                              for row in self.kbd_rows("setup", su.get("sym", False))]
            vm["kx"], vm["ky"], vm["shift"] = su["kx"], su["ky"], su["shift"]
        return vm
