"""Afstandsbediening makkelijker maken.

- herkennen: bekende afstandsbedieningen krijgen meteen de goede toetsen (profielen)
- wizard: de belangrijkste knoppen één voor één aanleren, met een plaatje
- knop-eerst ("Wat doet deze knop?"): druk een knop, zie wat hij doet en wijzig het meteen
- waarschuwen als je een knop koppelt die al iets doet
- eenvoudige bediening: alleen de basisknoppen
- toetsen ophalen van een andere Wyse
- telefoon als afstandsbediening (webserver, zie phone.py) en HDMI-CEC (zie cec.py)
"""
import functools
import re
import socket
import time

from .keys import ACTIONS, DEFAULT_MAP

# -- profielen --------------------------------------------------------------------------------
# id, naam, stukjes van de apparaatnaam (kleine letters), afwijkende toetsen
PROFILES = [
    ("flirc", "FLIRC (Kodi-indeling)", ("flirc",),
     {"KEY_R": "REW", "KEY_F": "FF", "KEY_X": "LIVE", "KEY_P": "PLAYPAUSE", "KEY_C": "OPTIONS",
      "KEY_M": "OPTIONS", "KEY_E": "GUIDE", "KEY_I": "INFO", "KEY_ESC": "HOME", "KEY_BACKSPACE": "BACK",
      "KEY_T": "SUBS", "KEY_L": "AUDIO", "KEY_O": "INFO", "KEY_W": "RECORDINGS"}),
    ("mce", "Windows Media Center (MCE)", ("mce", "media center", "ehome", "nuvoton", "ite8713", "ite cir",
                                           "winbond", "fintek"),
     {"KEY_MEDIA": "HOME", "KEY_DVD": "APPS", "KEY_TV": "LIVE", "KEY_NUMERIC_STAR": "OPTIONS",
      "KEY_NUMERIC_POUND": "TELETEXT", "KEY_DELETE": "BACK", "KEY_NEWS": "TELETEXT", "KEY_ZOOM": "OPTIONS"}),
    ("airmouse", "Air-mouse (G20, G10, MX3)", ("g20", "g10", "g30", "air mouse", "airmouse", "air-mouse",
                                               "mx3", "wechip"),
     {"KEY_COMPOSE": "OPTIONS", "KEY_MENU": "OPTIONS", "KEY_CONTEXT_MENU": "OPTIONS", "KEY_HOMEPAGE": "HOME",
      "KEY_BACK": "BACK", "KEY_SEARCH": "SEARCH", "KEY_VOICECOMMAND": "SEARCH"}),
    ("cec", "Tv-afstandsbediening (HDMI-CEC)", ("hdmi-cec",), {}),
]
PROFILE_NAMES = {p[0]: p[1] for p in PROFILES}

# -- wizard -----------------------------------------------------------------------------------
WIZ_STEPS = ["UP", "DOWN", "LEFT", "RIGHT", "OK", "BACK", "CHUP", "CHDN", "VOLUP", "VOLDOWN", "MUTE",
             "GUIDE", "INFO", "REC"]
WIZ_SECONDS = 10

# Zonder deze functies kun je Wysevision moeilijk bedienen: waarschuwen als ze hun laatste knop verliezen
ESSENTIAL = {"UP", "DOWN", "LEFT", "RIGHT", "OK", "BACK", "CHUP", "CHDN", "VOLUP", "VOLDOWN", "MENU", "HOME"}

# -- eenvoudige bediening -----------------------------------------------------------------------
SIMPLE_ACTIONS = {"UP", "DOWN", "LEFT", "RIGHT", "OK", "BACK", "CHUP", "CHDN", "VOLUP", "VOLDOWN", "MUTE",
                  "STANDBY", "MENU", "LIST", "INFO", "GUIDE", "PREV"} | {str(i) for i in range(10)}

MODIFIERS = ("SHIFT", "CTRL", "ALT", "META", "CAPSLOCK", "TAB", "NUMLOCK", "FN", "BTN_")
# Gewone toetsenbordtoetsen tellen niet mee voor "wizard aanbieden": die drukt iemand ook zomaar in
KEYBOARD_ONLY = re.compile(r"^KEY_([A-Z0-9]|F\d+|KP\w+|SEMICOLON|APOSTROPHE|GRAVE|BACKSLASH|SLASH|COMMA|DOT|"
                           r"LEFTBRACE|RIGHTBRACE|INSERT|DELETE|SYSRQ|SCROLLLOCK|102ND|EQUAL|MINUS|PAUSE|PRINT)$", re.I)

LABELS = dict(ACTIONS)
LABELS["PREV"] = "Vorige zender"
LABELS["NONE"] = "Niets"


def label(action):
    return LABELS.get(action, action or "–")


def key_label(name):
    return (name or "–").replace("KEY_", "").replace("CEC_", "Tv: ").replace("_", " ")


@functools.lru_cache(maxsize=64)
def detect_profile(device_name):
    n = (device_name or "").lower()
    for pid, _name, pats, _map in PROFILES:
        if any(p in n for p in pats):
            return pid
    return ""


class RemoteMixin:
    def _init_remote(self):
        self.kt = None                  # "Wat doet deze knop?"
        self.wz = None                  # wizard
        self.picker = None              # algemene keuzelijst
        self.learn_confirm = None       # dubbel gebruik bevestigen
        self.unknown_keys = []          # tijden van onbekende toetsen (wizard aanbieden)
        self.remote_seen = {}           # apparaatnaam -> profiel-id
        self.last_key_dev = ""
        self.phone = None
        self.phone_seen = False
        self.cec = None
        self.wyses = None
        self.simple_hold = None         # (toets, tijd): Terug 5 s vasthouden in eenvoudige bediening

    # == toets -> functie ========================================================================
    def profile_for(self, dev):
        mode = self.settings["remote_profile"]
        if mode == "none":
            return ""
        if mode != "auto":
            return mode
        return detect_profile(dev)

    def resolve(self, name, dev=None):
        """(functie, bron) voor een toets: geleerd, profiel of standaard."""
        learned = self.settings["keys"]
        if name in learned:
            return learned[name], "geleerd"
        pid = self.profile_for(dev if dev is not None else self.last_key_dev)
        if pid:
            pmap = next((p[3] for p in PROFILES if p[0] == pid), {})
            if name in pmap:
                return pmap[name], PROFILE_NAMES.get(pid, pid)
        if name in DEFAULT_MAP:
            return DEFAULT_MAP[name], "standaard"
        return None, ""

    def action_of(self, name, dev=None):
        act = self.resolve(name, dev)[0]
        return None if act == "NONE" else act

    def keys_with(self, action, dev=None):
        """Alle toetsen die nu deze functie hebben (geleerd + profiel + standaard)."""
        return list(self._key_table(dev).get(action, []))

    def _key_table(self, dev=None):
        """functie -> gesorteerde toetsen, één keer uitgerekend per combinatie van geleerde
        toetsen en profiel. Het instellingenmenu vraagt dit voor elke regel bij elk beeld op."""
        learned = self.settings["keys"]
        pid = self.profile_for(dev if dev is not None else self.last_key_dev)
        sig = (pid, tuple(sorted(learned.items())))
        cache = getattr(self, "_ktab", None)
        if cache and cache[0] == sig:
            return cache[1]
        pmap = next((p[3] for p in PROFILES if p[0] == pid), {}) if pid else {}
        table = {}
        for n in sorted(set(learned) | set(DEFAULT_MAP) | set(pmap)):
            act = learned.get(n) if n in learned else pmap.get(n, DEFAULT_MAP.get(n))
            if act and act != "NONE":
                table.setdefault(act, []).append(n)
        self._ktab = (sig, table)
        return table

    def note_device(self, dev):
        """Eerste toets van een apparaat: herkende afstandsbediening melden."""
        self.last_key_dev = dev or ""
        if not dev or dev in self.remote_seen:
            return
        pid = detect_profile(dev)
        self.remote_seen[dev] = pid
        if pid and self.settings["remote_profile"] == "auto" and self.overlay != "setup":
            self.flash("Afstandsbediening herkend", PROFILE_NAMES[pid], color=self.painter_accent(), seconds=4)

    def arrow_mode(self):
        return "zappen" if self.settings["simple_mode"] else self.settings["arrows"]

    def simple_blocks(self, action):
        if not self.settings["simple_mode"] or action in SIMPLE_ACTIONS:
            return False
        self.flash("Deze knop doet niets in Eenvoudige bediening",
                   "Uitzetten: Instellingen → Bediening", seconds=3)
        return True

    def save_key(self, name, action):
        """action None = terug naar standaard; "NONE" = knop uitzetten."""
        keys = dict(self.settings["keys"])
        if action is None:
            keys.pop(name, None)
        else:
            keys[name] = action
        self.settings.set("keys", keys)
        self.dirty = True

    def orphans_if(self, name, new_action):
        """Welke belangrijke functie houdt geen knop meer over als `name` iets anders gaat doen?"""
        old = self.action_of(name)
        if not old or old == new_action or old not in ESSENTIAL:
            return None
        others = [k for k in self.keys_with(old) if k != name and not k.startswith("KEY_KP")]
        return None if others else old

    # == invoer onderscheppen (vóór de gewone afhandeling) ======================================
    def remote_raw(self, name, dev, repeat):
        """Geeft True als de toets hier is afgehandeld."""
        if dev:
            self.note_device(dev)
        if self.settings["simple_mode"] and not repeat and self.overlay is None \
                and self.action_of(name, dev) == "BACK":
            self.simple_hold = (name, time.time())
        if self.learn_confirm:
            if not repeat:
                self.learn_confirm_key(name)
            return True
        if self.settings["simple_mode"] and name in ("KEY_RED", "KEY_GREEN", "KEY_YELLOW", "KEY_BLUE") \
                and self.overlay not in ("settings", "picker", "keytest", "remotewiz"):
            if not repeat:
                self.simple_blocks("REC")       # kleurknoppen: zelfde melding als andere geblokkeerde knoppen
            return True
        if self.overlay == "keytest":
            if not repeat:
                self.kt_press(name, dev)
            return True
        if self.overlay == "remotewiz":
            if not repeat:
                self.wz_press(name)
            return True
        return False

    def remote_raw_up(self, name):
        if self.simple_hold and self.simple_hold[0] == name:
            self.simple_hold = None
        if self.overlay == "keytest" and self.kt:
            self.kt["down"] = None
            return True
        return self.overlay == "remotewiz"

    def remote_unknown(self, name, repeat):
        """Een toets zonder functie. Drie keer binnen 20 s: de wizard aanbieden."""
        if repeat or any(m in name for m in MODIFIERS) or KEYBOARD_ONLY.match(name) \
                or self.overlay in ("setup", "wifi", "remotewiz", "search", "youtube", "twitch", "iradio"):
            return
        if self.overlay == "settings" or self.learning:
            return
        t = time.time()
        self.unknown_keys = [x for x in self.unknown_keys if t - x < 20] + [t]
        if len(self.unknown_keys) >= 3:
            self.unknown_keys = []
            self.open_remotewiz(reason="Wysevision kent een paar van je knoppen nog niet.")

    # == leren met waarschuwing (3) ===========================================================
    def learn_key(self, name):
        """Toets ingedrukt terwijl Instellingen op een knop wacht."""
        new = self.learning
        old = self.action_of(name)
        if old and old != new:
            self.learn_confirm = {"key": name, "new": new, "old": old, "orphan": self.orphans_if(name, new),
                                  "t": time.time()}
            self.learning = None
            self.dirty = True
            return
        self.save_key(name, new)
        self.flash(f"{key_label(name)} is nu ‘{label(new)}’", color=self.painter_accent())
        self.learning = None

    def learn_confirm_key(self, name):
        lc = self.learn_confirm
        act = self.action_of(name)
        if act == "OK" or name in ("KEY_ENTER", "KEY_KPENTER", "KEY_OK"):
            self.learn_confirm = None
            self.save_key(lc["key"], lc["new"])
            self.flash(f"{key_label(lc['key'])} is nu ‘{label(lc['new'])}’", color=self.painter_accent())
        elif act == "BACK" or name in ("KEY_ESC", "KEY_BACKSPACE", "KEY_BACK"):
            self.learn_confirm = None
            self.flash("Niets veranderd", f"{key_label(lc['key'])} blijft ‘{label(lc['old'])}’")
        self.dirty = True

    def _vm_keyconfirm(self):
        lc = self.learn_confirm
        return {"key": key_label(lc["key"]), "old": label(lc["old"]), "new": label(lc["new"]),
                "orphan": label(lc["orphan"]) if lc["orphan"] else ""}

    # == knop-eerst: "Wat doet deze knop?" (1) ================================================
    def remote_exit(self, back):
        self.close_overlay()
        if back == "settings":
            self.overlay = "settings"           # terug waar je vandaan kwam

    def open_keytest(self):
        back = self.overlay
        self.close_overlay()
        self.overlay = "keytest"
        self.kt = {"back": back, "shown": None, "dev": "", "prev": None, "down": None, "down_t": 0, "fired": False,
                   "hist": [], "t": time.time(), "opened": time.time()}
        self.dirty = True

    def kt_press(self, name, dev):
        kt = self.kt
        kt["prev"], kt["shown"], kt["dev"] = kt["shown"], name, dev or kt["dev"]
        kt["down"], kt["down_t"], kt["fired"] = name, time.time(), False
        kt["t"] = time.time()
        kt["hist"] = ([name] + [h for h in kt["hist"] if h != name])[:6]
        self.dirty = True

    def kt_tick(self, t):
        kt = self.kt
        if self.overlay != "keytest" or not kt:
            return
        if t - kt["t"] > 90:                       # niemand meer bezig
            self.remote_exit(kt["back"])
            return
        if kt["down"] and not kt["fired"] and t - kt["down_t"] >= 1.0:
            kt["fired"] = True
            act = self.action_of(kt["down"], kt["dev"])
            if act == "BACK":
                self.remote_exit(kt["back"])
                self.flash("Klaar met knoppen testen")
            elif act == "OK":
                target = kt["prev"] or kt["down"]
                kt["shown"] = target
                self.kt_pick(target)

    def kt_pick(self, name):
        cur, src = self.resolve(name, self.kt["dev"])
        default = DEFAULT_MAP.get(name)
        items = [("__keep", "Zo laten", f"Nu: {label(cur)}" if cur else "Doet nu niets"),
                 ("__default", "Standaard", f"Standaardfunctie: {label(default)}" if default
                  else "Geen standaardfunctie: de knop doet dan niets"),
                 ("NONE", "Niets", "Deze knop uitzetten")]
        items += [(a, lbl, "") for a, lbl in ACTIONS]
        sel = next((i for i, it in enumerate(items) if it[0] == cur), 0)

        def apply(val):
            if val == "__keep":
                return
            if val == "__default":
                self.save_key(name, None)
                self.flash(f"{key_label(name)} doet weer het standaardwerk", label(default) if default else "niets")
                return
            orphan = self.orphans_if(name, val)
            self.save_key(name, val)
            self.flash(f"{key_label(name)} is nu ‘{label(val)}’",
                       f"Let op: ‘{label(orphan)}’ heeft nu geen knop meer" if orphan else "",
                       color=self.painter_accent(), seconds=4 if orphan else 3)
        self.open_picker(f"Functie voor {key_label(name)}", "Kies wat deze knop moet doen", items, apply,
                         back="keytest", sel=sel)

    def set_key_dedupe(self, mode):
        self.change_setting("key_dedupe", mode)
        if self.keyreader is not None:
            self.keyreader.filter.set_mode(mode)

    def _vm_keytest(self):
        kt = self.kt
        name = kt["shown"]
        out = {"key": key_label(name) if name else "", "dev": kt["dev"] or "", "hist": [key_label(h) for h in kt["hist"][1:]]}
        d = (getattr(self, "key_drops", None) or [None])[0]
        if d and d["t"] >= kt.get("opened", 0) and time.time() - d["t"] < 15:
            out["dropped"] = f"Dubbel tegengehouden: {key_label(d['name'])} · {d['why']} ({d['ms']} ms)"
        if name:
            act, src = self.resolve(name, kt["dev"])
            out["action"] = label(act) if act and act != "NONE" else "Doet niets"
            out["source"] = {"geleerd": "Zelf ingesteld", "standaard": "Standaard", "": ""}.get(src, "Profiel: " + src)
            long_act = self.long_for(act) if act and act != "NONE" and self.settings["long_press"] else ""
            out["long"] = long_label(long_act)
            out["holding"] = bool(kt["down"]) and not kt["fired"] and act in ("OK", "BACK")
            out["hold_frac"] = min(1.0, (time.time() - kt["down_t"]) / 1.0) if out["holding"] else 0
        return out

    # == algemene keuzelijst ===================================================================
    def open_picker(self, title, sub, items, on_pick, back=None, sel=0):
        self.picker = {"title": title, "sub": sub, "items": items, "sel": sel, "on_pick": on_pick, "back": back}
        self.overlay = "picker"
        self.dirty = True

    def key_picker(self, key):
        p = self.picker
        n = len(p["items"])
        if key in ("UP", "DOWN"):
            p["sel"] = (p["sel"] + (1 if key == "DOWN" else -1)) % n
        elif key in ("CHUP", "CHDN"):
            p["sel"] = max(0, min(n - 1, p["sel"] + (8 if key == "CHDN" else -8)))
        elif key == "OK":
            val = p["items"][p["sel"]][0]
            self.picker_close()
            p["on_pick"](val)
        elif key in ("BACK", "HOME"):
            self.picker_close()
        self.dirty = True

    def picker_close(self):
        back = self.picker.get("back") if self.picker else None
        self.picker = None
        self.overlay = back
        if back == "keytest" and self.kt:
            self.kt["t"] = time.time()
        self.dirty = True

    def _vm_picker(self):
        p = self.picker
        return {"title": p["title"], "sub": p["sub"], "items": [(lbl, desc) for _v, lbl, desc in p["items"]],
                "sel": p["sel"], "fonts": p.get("fonts"), "preview": False}

    # == wizard (2) =============================================================================
    def open_remotewiz(self, reason=""):
        back = self.overlay if self.overlay == "settings" else None
        self.close_overlay()
        self.overlay = "remotewiz"
        self.wz = {"back": back, "step": -1, "got": {}, "skipped": [], "deadline": None, "reason": reason, "msg": "",
                   "done": False}
        self.dirty = True

    def wz_press(self, name):
        wz = self.wz
        if wz["done"]:
            got_ok = wz["got"].get("OK")
            got_back = wz["got"].get("BACK")
            if name == got_ok or (not got_ok and self.action_of(name) == "OK"):
                self.wz_save()
            elif name == got_back or (not got_back and self.action_of(name) == "BACK"):
                self.remote_exit(wz["back"])
                self.flash("Niets veranderd", "De knoppen blijven zoals ze waren")
            return
        if wz["step"] < 0:                          # "druk op een knop om te beginnen"
            if self.action_of(name) == "BACK":
                self.remote_exit(wz["back"])
                self.flash("Niets veranderd", "De knoppen blijven zoals ze waren")
                return
            self.wz_next()
            return
        act = WIZ_STEPS[wz["step"]]
        taken = next((a for a, k in wz["got"].items() if k == name), None)
        if taken:
            wz["msg"] = f"Die knop is al ‘{label(taken)}’. Kies een andere."
            wz["deadline"] = time.time() + WIZ_SECONDS
            self.dirty = True
            return
        wz["got"][act] = name
        wz["msg"] = ""
        self.wz_next()

    def wz_next(self):
        wz = self.wz
        wz["step"] += 1
        if wz["step"] >= len(WIZ_STEPS):
            wz["done"] = True
            wz["deadline"] = None
        else:
            wz["deadline"] = time.time() + WIZ_SECONDS
        self.dirty = True

    def wz_tick(self, t):
        wz = self.wz
        if self.overlay != "remotewiz" or not wz:
            return
        if wz["deadline"] and t >= wz["deadline"]:
            wz["skipped"].append(WIZ_STEPS[wz["step"]])
            wz["msg"] = ""
            self.wz_next()
        elif wz["deadline"] and int(t * 4) != getattr(self, "_wz_q", 0):
            self._wz_q = int(t * 4)
            self.dirty = True                       # aftellen bijwerken

    def wz_save(self):
        keys = dict(self.settings["keys"])
        for act, name in self.wz["got"].items():
            keys[name] = act
        self.settings.set("keys", keys)
        n = len(self.wz["got"])
        self.remote_exit(self.wz["back"])
        self.flash(f"{n} knoppen ingesteld" if n != 1 else "1 knop ingesteld",
                   "Wijzigen kan altijd in Instellingen → Bediening", color=self.painter_accent(), seconds=4)

    def _vm_remotewiz(self, t):
        wz = self.wz
        out = {"step": wz["step"], "total": len(WIZ_STEPS), "reason": wz["reason"], "msg": wz["msg"],
               "done": wz["done"]}
        if 0 <= wz["step"] < len(WIZ_STEPS):
            act = WIZ_STEPS[wz["step"]]
            out["action"] = act
            out["label"] = label(act)
            out["left"] = max(0, int((wz["deadline"] or t) - t + 0.99))
            out["frac"] = max(0.0, min(1.0, ((wz["deadline"] or t) - t) / WIZ_SECONDS))
        if wz["done"]:
            out["got"] = [(label(a), key_label(wz["got"][a])) for a in WIZ_STEPS if a in wz["got"]]
            out["skipped"] = [label(a) for a in wz["skipped"]]
        out["have"] = sorted(wz["got"])
        return out

    # == toetsen van een andere Wyse (5) =======================================================
    def keys_export(self):
        st = self.settings
        return {"name": socket.gethostname(), "keys": st["keys"], "long_keys": st["long_keys"],
                "long_press": st["long_press"], "long_press_time": st["long_press_time"],
                "remote_profile": st["remote_profile"]}

    def find_wyses(self):
        from .phone import discover
        self.flash("Andere Wyses zoeken…", seconds=2)
        self._bg(lambda: discover(own_name=socket.gethostname()), "wyses")

    def keys_import(self, data):
        n = 0
        if isinstance(data.get("keys"), dict):
            keys = {str(k): str(v) for k, v in data["keys"].items()}
            self.settings.set("keys", keys)
            n = len(keys)
        for k in ("long_keys", "long_press", "long_press_time", "remote_profile"):
            if k in data:
                self.settings.set(k, data[k])
        return n

    # == telefoon (7) ===========================================================================
    def phone_token(self):
        tok = self.settings["phone_token"]
        if not tok:
            from .phone import new_token
            tok = new_token()
            self.settings.set("phone_token", tok)
        return tok

    def phone_apply(self):
        """Webserver starten of stoppen volgens de instelling."""
        on = self.settings["phone_remote"]
        if on and not (self.phone and self.phone.running):
            from .phone import PhoneServer
            self.phone = PhoneServer(self.events, self.phone_state, self.keys_export, self.phone_token(),
                                     name=socket.gethostname(), logo=self.phone_logo, guide=self.phone_guide)
            if not self.phone.start():
                self.flash("Webserver start niet", self.phone.error)
        elif not on and self.phone:
            self.phone.stop()
            self.phone = None

    def phone_new_token(self):
        from .phone import new_token
        self.settings.set("phone_token", new_token())
        if self.phone:
            self.phone.token = self.settings["phone_token"]
        self.flash("Nieuwe koppelcode", "Gekoppelde telefoons moeten de QR-code opnieuw scannen",
                   color=self.painter_accent(), seconds=4)

    def phone_state(self):
        """Wat de telefoon te zien krijgt (draait in de webserver-thread: alleen lezen)."""
        now = ""
        c = self.chan(self.current) if self.current else None
        if self.rec_play:
            now = "Opname: " + str(self.rec_play.get("title", ""))
        elif c:
            ev = self.now_next(c.uuid)[0]
            now = f"{c.number} {c.name}" + (f" · {ev.title}" if ev else "")
        chans = []
        for ch in list(self.channels):
            if getattr(ch, "radio", False) != (self.svc == "radio"):
                continue
            ev = self.now_next(ch.uuid)[0]
            chans.append({"uuid": ch.uuid, "name": ch.name, "number": ch.number, "now": ev.title if ev else ""})
        return {"now": now, "uuid": c.uuid if (c and not self.rec_play) else "", "standby": self.standby,
                "channels": chans}

    def phone_guide(self, uuid):
        """De gids van één zender voor de telefoon: wat nu loopt en alles wat nog komt."""
        from .extras import day_label, hm
        c = self.chan(uuid)
        if not c:
            return None
        t = time.time()
        rec_now = c.name in self.rec_channels or c.uuid in self.rec_channels
        out = []
        for e in list(self.epg.get(uuid, [])):
            if e.stop <= t - 3 * 3600:              # wat al lang voorbij is, laten we weg
                continue
            now = e.start <= t < e.stop
            out.append({"id": e.id, "start": e.start, "title": e.title, "sub": e.subtitle or e.episode,
                        "text": e.text, "day": day_label(e.start).capitalize(), "time": hm(e.start), "end": hm(e.stop),
                        "now": now, "past": e.stop <= t,
                        "frac": round((t - e.start) / max(1, e.stop - e.start), 3) if now else 0,
                        "rec": e.id in self.planned or (now and rec_now),
                        "remind": str(e.id) in self.reminders})
        return {"channel": {"uuid": c.uuid, "name": c.name, "number": c.number}, "events": out}

    def phone_do(self, what, uuid, event_id):
        """Een knop in de gids op de telefoon: kijken, opnemen, serie of herinnering."""
        ev = next((e for e in self.epg.get(uuid, []) if e.id == event_id), None)
        if what == "watch":
            if self.standby:
                self.leave_standby()
            if self.chan(uuid):
                if self.overlay:
                    self.close_overlay()
                self.tune(uuid)
            return
        if not ev:
            return
        if what == "rec":
            self.record(ev)
        elif what == "series":
            self.record_series(ev)
        elif what == "remind":
            self.toggle_reminder(ev)

    def phone_logo(self, uuid):
        """Zenderlogo als PNG voor de telefoon (uit de logo-cache van de Wyse); None als er (nog) geen is."""
        cache = self.__dict__.setdefault("_phone_logos", {})
        if uuid in cache:
            return cache[uuid]
        icons = self.icons or (getattr(self.painter, "icons", None) if self.painter else None)
        if not icons or not self.chan(uuid):
            return None
        img = icons.get(uuid, 160, 80)
        if img is None:
            return None                        # wordt misschien nog opgehaald: niet onthouden
        import io
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        cache[uuid] = buf.getvalue()
        return cache[uuid]

    def handle_phone(self, data):
        kind = data[0]
        if kind == "hello":
            if not self.phone_seen:
                self.phone_seen = True
                self.flash("Telefoon verbonden", "Je kunt Wysevision nu ook met je telefoon bedienen",
                           color=self.painter_accent())
            return
        self.last_input = time.time()
        if kind == "key":
            k = data[1]
            if k in ("RED", "GREEN", "YELLOW", "BLUE"):
                self.on_raw_key("KEY_" + k)
            else:
                self.on_key(k)
        elif kind == "zap":
            if self.standby:
                self.leave_standby()
            if self.chan(data[1]):
                if self.overlay:
                    self.close_overlay()
                self.tune(data[1])
        elif kind == "text":
            self.phone_text(data[1], data[2])
        elif kind == "do":
            self.phone_do(*data[1:])
        self.dirty = True

    def phone_text(self, text, submit):
        ov = self.overlay
        su = getattr(self, "su", None)
        if ov == "setup" and su and su.get("step") in ("manual", "user", "pass", "roomname", "field"):
            su["text"] = text[:120]                     # invulveld op het scherm: telefoon typt mee
            if submit:
                self.setup_submit()
            self.dirty = True
            return
        if ov == "youtube" and self.yt.get("kbd") is not None:
            self.yt["query"] = text.lower()[:60]
            self.yt["typed"] = True
            if submit:
                self.yt_run_search()
        elif ov == "recordings":
            self.rv_phone_text(text, submit)
        elif ov == "jellyfin" and self.jf["view"] != "login":
            self.jf_phone_text(text, submit)
        elif ov == "twitch":
            self.tw["query"] = text.lower()
            if submit:
                self.tw_search()
        elif ov == "iradio":
            self.ir["query"] = text.lower()[:40]
            self.ir["typed"] = True
            if submit:
                self.ir_search()
        else:
            if ov != "search":
                self.open_search()
            self.s_text = text[:30]
            self.s_due = time.time() + (0.1 if submit else 0.7) if len(self.s_text.strip()) >= 2 else None
            if len(self.s_text.strip()) < 2:
                self.s_results = None

    def open_phoneqr(self):
        if not (self.phone and self.phone.running):
            self.change_setting("phone_remote", True)
        if not (self.phone and self.phone.running):
            return
        from .onderweg import qr_image
        url = self.phone.url()
        if self.painter:
            self.painter.phone_qr = qr_image(url)
        self.close_overlay()
        self.overlay = "phoneqr"
        self.dirty = True

    def key_phoneqr(self, key):
        if key in ("OK", "BACK", "HOME"):
            self.close_overlay()

    def _vm_phoneqr(self):
        return {"url": self.phone.url(with_token=False) if self.phone else "", "qr": True,
                "name": socket.gethostname()}

    # == HDMI-CEC (8) ===========================================================================
    def cec_apply(self):
        on = self.settings["cec"]
        if on and not self.cec:
            from .cec import CecReader, available
            if available():
                self.cec = CecReader(self.events)
        elif not on and self.cec:
            self.cec.stop()
            self.cec = None

    def cec_status(self):
        from .cec import available
        if not self.settings["cec"]:
            return "uit"
        if not available():
            return "cec-utils niet geïnstalleerd"
        return self.cec.status if self.cec else "start…"

    # == gebeurtenissen en tik ==================================================================
    def handle_remote(self, kind, data):
        if kind == "phone":
            self.handle_phone(data)
            return True
        if kind == "cec-standby":
            if not self.standby and self.settings["cec_standby"]:
                self.enter_standby()
            return True
        if kind == "wyses":
            self.wyses = data
            if not data:
                self.flash("Geen andere Wyse gevonden",
                           "Zet daar Telefoon als afstandsbediening aan; die Wyse moet op hetzelfde netwerk zitten",
                           seconds=5)
                return True
            items = [(w["ip"], w["name"], w["ip"]) for w in data]

            def pick(ip):
                w = next(x for x in data if x["ip"] == ip)
                from .phone import fetch_keys
                self.flash(f"Toetsen ophalen van {w['name']}…", seconds=2)
                self._bg(lambda: (w["name"], fetch_keys(w["ip"], w["port"])), "keys-in")
            self.open_picker("Toetsen ophalen", "Van welke Wyse wil je de toetsindeling overnemen?", items, pick,
                             back="settings")
            return True
        if kind == "wyses-error":
            self.flash("Zoeken lukt niet", str(data)[:80])
            return True
        if kind == "keys-in":
            name, payload = data
            n = self.keys_import(payload if isinstance(payload, dict) else {})
            self.flash(f"Toetsen overgenomen van {name}", f"{n} zelf ingestelde knoppen",
                       color=self.painter_accent(), seconds=4)
            return True
        if kind == "keys-in-error":
            self.flash("Ophalen mislukt", str(data)[:80])
            return True
        return False

    def remote_tick(self, t):
        if self.simple_hold and t - self.simple_hold[1] >= 5:
            self.simple_hold = None             # nooduitgang: ook zonder Instellingen-knop eruit kunnen
            self.open_settings()
            names = [m[0] for m in self.menu()]
            if "Afstandsbediening" in names:
                self.set_sec = names.index("Afstandsbediening")
            self.flash("Instellingen geopend", "Hier zet je Eenvoudige bediening uit", color=self.painter_accent())
        self.kt_tick(t)
        self.wz_tick(t)
        if self.overlay == "keytest" and self.kt and self.kt["down"] and not self.kt["fired"]:
            self.dirty = True                       # balkje "vasthouden" bijwerken


def long_label(act):
    if not act:
        return ""
    try:
        from .longpress import LONG_ACTIONS
        return dict(LONG_ACTIONS).get(act, act)
    except ImportError:
        return act
