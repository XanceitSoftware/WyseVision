"""Het wifi-scherm: netwerken zoeken, wachtwoord typen, verbinden en vergeten."""
from . import wifi
from .keyboards import at as kbd_at, layout as kbd_layout, move as kbd_move
from .keys import TYPE_KEYS

WIFI_ROWS = 7
EXTRA_TYPE = {"KEY_DOT": ".", "KEY_MINUS": "-", "KEY_SLASH": "/", "KEY_KPDOT": ".", "KEY_SEMICOLON": ";",
              "KEY_COMMA": ",", "KEY_EQUAL": "=", "KEY_APOSTROPHE": "'"}


class WifiMixin:
    def open_wifi(self, return_to=None):
        self.close_overlay()
        self.overlay = "wifi"
        self.wf = {"step": "list", "nets": None, "sel": 0, "top": 0, "ssid": "", "text": "", "kx": 0, "ky": 1,
                   "shift": False, "sym": False, "msg": "", "busy": True, "return_to": return_to,
                   "confirm": None, "known": set(), "device": None}
        self.wifi_rescan()

    def wifi_rescan(self):
        self.wf.update(busy=True, msg="Netwerken zoeken…")
        self._bg(lambda: (wifi.wifi_device(), wifi.scan(), wifi.known(), wifi.status()["text"]), "wifi-scan")

    def wifi_items(self):
        wf = self.wf
        items = []
        for n in wf["nets"] or []:
            items.append({"kind": "net", "net": n})
        items.append({"kind": "rescan"})
        return items

    def wifi_close(self):
        back = self.wf.get("return_to")
        self.close_overlay()
        if back == "setup":
            self.open_setup(first=getattr(self, "su", {}).get("first", False))
        elif back == "settings":
            self.open_settings()

    def wifi_kbd(self):
        return kbd_layout("wifi", self.settings["keyboard"], sym=self.wf["sym"])

    def wifi_type(self, ch):
        wf = self.wf
        if ch == "⇧":
            wf["shift"] = not wf["shift"]
        elif ch in ("#+=", "ABC"):
            wf["sym"] = not wf["sym"]
        elif ch == "SPATIE":
            wf["text"] += " "
        elif ch == "←":
            wf["text"] = wf["text"][:-1]
        elif ch == "WIS":
            wf["text"] = ""
        elif ch == "VERBIND":
            self.wifi_connect(wf["ssid"], wf["text"])
        elif len(wf["text"]) < 63:
            wf["text"] += ch.upper() if wf["shift"] and ch.isalpha() else ch
            if wf["shift"] and ch.isalpha():
                wf["shift"] = False           # zoals op een telefoon: één hoofdletter
        self.dirty = True

    def wifi_connect(self, ssid, password=None):
        wf = self.wf
        if password is not None and 0 < len(password) < 8:
            wf["msg"] = "Een wifi-wachtwoord heeft minstens 8 tekens"
            return
        wf.update(busy=True, msg=f"Verbinden met {ssid}…")
        self._bg(lambda: (ssid,) + wifi.connect(ssid, password or None), "wifi-connect")

    def wifi_raw(self, name):
        """Typen op een echt toetsenbord in het wachtwoordveld."""
        if self.overlay != "wifi" or self.wf["step"] != "pass":
            return False
        wf = self.wf
        if name == "KEY_BACKSPACE":
            self.wifi_type("←")
            return True
        if name in ("KEY_ENTER", "KEY_KPENTER") and wf.get("typed"):
            self.wifi_type("VERBIND")
            return True
        if name in ("KEY_LEFTSHIFT", "KEY_RIGHTSHIFT", "KEY_CAPSLOCK"):
            wf["shift"] = not wf["shift"]
            return True
        ch = EXTRA_TYPE.get(name) or TYPE_KEYS.get(name)
        if ch:
            wf["typed"] = True
            ch = ch.lower() if ch.isalpha() else ch
            self.wifi_type(ch)
            return True
        return False

    def key_wifi(self, key):
        wf = self.wf
        if wf["step"] == "pass":
            rows = self.wifi_kbd()
            wf["ky"] = min(wf["ky"], len(rows) - 1)
            if wf["busy"]:
                return
            if key in ("UP", "DOWN", "LEFT", "RIGHT"):
                wf["typed"] = False
                wf["kx"], wf["ky"] = kbd_move(rows, wf["kx"], wf["ky"], key)
            elif key == "OK":
                self.wifi_type(kbd_at(rows, wf["kx"], wf["ky"]))
            elif key.isdigit():
                self.wifi_type(key)
            elif key == "BACK":
                wf.update(step="list", msg="", text="")
            return
        items = self.wifi_items()
        n = len(items)
        if key in ("UP", "DOWN") and n:
            wf["sel"] = (wf["sel"] + (1 if key == "DOWN" else -1)) % n
            wf["confirm"] = None
        elif key == "OK" and n and not wf["busy"]:
            it = items[wf["sel"]]
            if it["kind"] == "rescan":
                self.wifi_rescan()
                return
            net = it["net"]
            if net["in_use"]:
                wf["msg"] = f"Je bent al verbonden met {net['ssid']}"
            elif net["ssid"] in wf["known"] or not net["secure"]:
                self.wifi_connect(net["ssid"])
            else:
                wf.update(step="pass", ssid=net["ssid"], text="", kx=0, ky=1, shift=False, sym=False, msg="")
        elif key in ("DELETE", "REC") and n:
            it = items[wf["sel"]]
            if it["kind"] == "net" and it["net"]["ssid"] in wf["known"]:
                ssid = it["net"]["ssid"]
                if wf["confirm"] != ssid:
                    wf["confirm"] = ssid
                    wf["msg"] = f"Nog een keer rood om {ssid} te vergeten"
                    return
                wf["confirm"] = None
                ok, msg = wifi.forget(ssid)
                wf["msg"] = msg
                self.wifi_rescan()
        elif key in ("BACK", "MENU"):
            self.wifi_close()
            return
        sel = wf["sel"]
        if sel < wf["top"]:
            wf["top"] = sel
        elif sel >= wf["top"] + WIFI_ROWS:
            wf["top"] = sel - WIFI_ROWS + 1

    def handle_wifi(self, kind, data):
        wf = getattr(self, "wf", None)
        if kind == "wifi-scan":
            if wf:
                dev, nets, known, status = data
                wf.update(device=dev, nets=nets, known=known, busy=False, sel=min(wf["sel"], len(nets)),
                          status=status)
                if not dev:
                    wf["msg"] = "Geen wifi gevonden. Sluit een USB-wifistick aan en zoek opnieuw."
                elif not nets:
                    wf["msg"] = "Geen netwerken gevonden"
                elif wf["msg"].startswith("Netwerken zoeken"):
                    wf["msg"] = ""
        elif kind == "wifi-scan-error":
            if wf:
                wf.update(busy=False, nets=[], msg="Zoeken lukt niet: " + str(data)[:80])
        elif kind == "wifi-connect":
            ssid, ok, msg = data
            if not wf:
                return True
            wf["busy"] = False
            if ok:
                self.flash(msg, "Het netwerk wordt onthouden", color=self.painter_accent(), seconds=4)
                if wf.get("return_to") == "setup":
                    self.wifi_close()           # welkomstscherm zoekt meteen opnieuw naar tvheadend
                    return True
                wf.update(step="list", text="", msg=msg)
                self.wifi_rescan()
                wf["msg"] = msg
            else:
                wf["msg"] = msg
                if wf["step"] == "list" and "Wachtwoord" in msg:
                    wf.update(step="pass", ssid=ssid, text="", kx=0, ky=1)
        elif kind == "wifi-connect-error":
            if wf:
                wf.update(busy=False, msg="Verbinden mislukt: " + str(data)[:80])
        else:
            return False
        self.dirty = True
        return True

    def _vm_wifi(self):
        wf = self.wf
        vm = {"step": wf["step"], "msg": wf["msg"], "busy": wf["busy"], "ssid": wf["ssid"]}
        if wf["step"] == "pass":
            rows = self.wifi_kbd()
            vm["keyboard"] = [[k.upper() if wf["shift"] and len(k) == 1 and k.isalpha() else k for k in row]
                              for row in rows]
            vm.update(text=wf["text"], kx=wf["kx"], ky=wf["ky"], shift=wf["shift"])
            return vm
        rows = []
        items = self.wifi_items()
        for i, it in enumerate(items[wf["top"]:wf["top"] + WIFI_ROWS], start=wf["top"]):
            if it["kind"] == "rescan":
                rows.append({"label": "Opnieuw zoeken", "sub": "", "sel": i == wf["sel"], "signal": None})
                continue
            n = it["net"]
            sub = "verbonden" if n["in_use"] else ("opgeslagen" if n["ssid"] in wf["known"] else "")
            rows.append({"label": n["ssid"], "sub": sub, "sel": i == wf["sel"], "signal": n["signal"],
                         "lock": n["secure"], "band": n["band"], "in_use": n["in_use"]})
        vm["rows"] = rows
        vm["status"] = wf.get("status", "")
        cur = items[wf["sel"]] if items and wf["sel"] < len(items) else None
        known = cur and cur["kind"] == "net" and cur["net"]["ssid"] in wf["known"]
        vm["hint"] = "▲ ▼  kiezen   ·   OK  verbinden" + ("   ·   ● rood  vergeten" if known else "") + \
                     "   ·   Terug  sluiten"
        return vm
