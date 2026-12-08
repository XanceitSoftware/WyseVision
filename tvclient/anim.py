"""Menu-animaties: panelen schuiven in en uit beeld, schermen vervagen.

Zuinig opgezet voor de Atom:
- het onderdeel dat in- of uitkomt wordt één keer apart getekend en op een eigen
  mpv-laag gezet; schuiven is daarna alleen een nieuwe positie (via offset/stride
  in hetzelfde bestand), er wordt niets opnieuw getekend;
- vervagen (alleen stand "vol") rekent per stapje alleen de alfa van dat onderdeel om;
- alles loopt op de klok: haalt de Wyse een stapje niet, dan springt hij verder
  en staat het eindbeeld er gewoon op tijd;
- een toetsdruk die het scherm verandert, breekt de animatie meteen af.
"""
import time

from PIL import Image

from .ui import to_bgra_premultiplied

ANIM_OID = 3                 # lagen 0..2 zijn het gewone menu, deze ligt erboven
SPEED = {"rustig": 1.5, "normaal": 1.0, "vlot": 0.65}
COMMON = ("clock", "logos", "numbers", "logo_accent")

# schermvullende onderdelen: komen op met een kleine beweging omhoog (en vervagen bij "vol")
FULL = ("standby", "settings", "guide", "home", "apps", "youtube", "iradio", "recordings", "search",
        "pinfo", "power", "spotify", "radio", "wifi", "evpop", "twitch", "tslogin")
# panelen die vanaf een rand schuiven: richting waar ze vandaan komen
EDGE = {"quick": "right", "mrec": "right", "list": "left", "infobar": "bottom", "notices": "right", "volume": "right"}
ORDER = FULL + ("quick", "mrec", "list", "infobar", "notices", "volume")
NOT_OUT = ("standby", "radio", "spotify")   # bij weggaan hiervan begint er iets nieuws: niet uitfaden


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_in(p):
    return p ** 3


class AnimMixin:
    anim = None
    bright = None            # helderheidsovergang van het beeld (na stand-by)

    # -- instellingen --
    def anim_level(self):
        if getattr(self, "booting", False) or getattr(self, "overlay", None) == "setup":
            return "uit"
        try:
            return self.settings["animations"]
        except KeyError:
            return "vol"

    def anim_mult(self):
        try:
            return SPEED.get(self.settings["anim_speed"], 1.0)
        except KeyError:
            return 1.0

    def anim_active(self):
        return self.anim is not None or self.bright is not None

    # -- plannen --
    def anim_plan(self, prev, vm):
        """Welk onderdeel komt erbij of verdwijnt? Geeft (soort, naam) of None."""
        level = self.anim_level()
        if level == "uit" or prev is None:
            return None
        for name in ORDER:
            if vm.get(name) and not prev.get(name):
                if name == "standby" and level != "vol":
                    continue
                if name in FULL or name in EDGE:
                    return ("in", name)
        for name in ORDER:
            if prev.get(name) and not vm.get(name) and name not in NOT_OUT:
                if name in EDGE or (name in FULL and level == "vol"):
                    return ("out", name)
        return None

    def anim_start(self, kind, name, prev, vm):
        """Toont de basis (zonder het bewegende onderdeel) en zet het onderdeel apart klaar."""
        level = self.anim_level()
        t_start = time.time()
        src = vm if kind == "in" else prev
        part_vm = {k: src[k] for k in COMMON if k in src}
        part_vm[name] = src[name]
        if kind == "in":
            base_vm = {k: v for k, v in vm.items() if k != name}
        else:
            base_vm = vm
        self._present(self.painter.render(base_vm))
        img = self.painter.render(part_vm)
        if img is None:
            return False
        box = img.getbbox()
        if not box:
            return False
        img = img.crop(box)
        W, H = self.painter.W, self.painter.H
        unit = W / 1280
        fade = level == "vol" and name in FULL
        if name in FULL:
            dx, dy, dur = 0, round(26 * unit), 0.20
            if name == "standby":
                dy, dur = 0, 0.45
        else:
            side = EDGE[name]
            dx = {"right": W - box[0], "left": -box[2]}.get(side, 0)
            dy = H - box[1] if side == "bottom" else 0
            dur = 0.24 if kind == "in" else 0.20
        a = {"kind": kind, "name": name, "img": img, "box": box, "dx": dx, "dy": dy, "fade": fade,
             "dur": dur * self.anim_mult(), "flip": 0, "vm": vm, "alpha": img.getchannel("A") if fade else None}
        if not fade:
            a["path"] = "/dev/shm/tvclient-anim.bgra"
            with open(a["path"], "wb") as f:
                f.write(to_bgra_premultiplied(img))
        if time.time() - t_start > 0.18:
            # tekenen duurde te lang: geen animatie, meteen het eindbeeld
            if kind == "in":
                self._present(self.painter.render(vm))
            return False
        a["t0"] = time.time()
        self.anim = a
        self.anim_frame(a["t0"])
        return True

    # -- afspelen --
    def anim_frame(self, t):
        a = self.anim
        if not a:
            return
        p = min(1.0, (t - a["t0"]) / max(0.01, a["dur"]))
        if a["kind"] == "in":
            e = ease_out(p)
            off, alpha = 1 - e, e
        else:
            e = ease_in(p)
            off, alpha = e, 1 - e
        if p >= 1.0:
            self.anim_finish()
            return
        img, (x0, y0, x1, y1) = a["img"], a["box"]
        w, h = img.width, img.height
        x, y = x0 + round(a["dx"] * off), y0 + round(a["dy"] * off)
        W, H = self.painter.W, self.painter.H
        cl, ct = max(0, -x), max(0, -y)
        cr, cb = max(0, x + w - W), max(0, y + h - H)
        vw, vh = w - cl - cr, h - ct - cb
        if vw <= 0 or vh <= 0:
            self.player.overlay_off(ANIM_OID)
            return
        path = a.get("path")
        if a["fade"]:
            a["flip"] ^= 1
            path = f"/dev/shm/tvclient-anim-{a['flip']}.bgra"
            lut = [int(v * alpha) for v in range(256)]
            faded = img.copy()
            faded.putalpha(a["alpha"].point(lut))
            with open(path, "wb") as f:
                f.write(to_bgra_premultiplied(faded))
        stride = w * 4
        offset = ct * stride + cl * 4
        k = self.screen[0] / W
        if abs(k - 1) < 1e-3:
            self.player.overlay_part(path, x + cl, y + ct, vw, vh, offset, stride, oid=ANIM_OID)
        else:
            self.player.overlay_part(path, round((x + cl) * k), round((y + ct) * k), vw, vh, offset, stride,
                                     round(vw * k), round(vh * k), oid=ANIM_OID)

    def anim_finish(self):
        a, self.anim = self.anim, None
        if not a:
            return
        if a["kind"] == "in":
            self._present(self.painter.render(a["vm"]))   # eerst het complete beeld, dan de losse laag weg
        self.player.overlay_off(ANIM_OID)

    def anim_cancel(self):
        if self.anim:
            self.anim = None
            self.player.overlay_off(ANIM_OID)

    # -- helderheid van het beeld (na stand-by langzaam aan) --
    def bright_prepare(self):
        if self.anim_level() != "vol" or not self.player:
            return
        self.player.set("brightness", -100)
        self.bright = {"t0": None, "deadline": time.time() + 8}

    def bright_go(self):
        if self.bright and self.bright["t0"] is None:
            self.bright["t0"] = time.time()

    def bright_tick(self, t):
        b = self.bright
        if not b:
            return
        if b["t0"] is None:
            if t > b["deadline"]:              # nooit zwart blijven hangen
                self.bright = None
                self.player.set("brightness", 0)
            return
        p = min(1.0, (t - b["t0"]) / (0.6 * self.anim_mult()))
        self.player.set("brightness", round(-100 * (1 - ease_out(p))))
        if p >= 1.0:
            self.bright = None

    def bright_reset(self):
        if self.bright:
            self.bright = None
            if self.player:
                self.player.set("brightness", 0)

    def anim_tick(self, t):
        if self.anim:
            self.anim_frame(t)
        self.bright_tick(t)
        due = getattr(self, "standby_stop_at", None)
        if due and t >= due:
            self.standby_stop_at = None
            if self.standby and self.player:
                self.player.command("stop")
