"""Startscherm in drie stijlen: Klassiek (standaard, extras.py), Live en Rijen.

Live: wat er nu op tv is groot bovenaan, met het echte beeld in een kader, en de acht knoppen
als één rij. Rijen: knoppen als tabjes bovenaan, daaronder rijen met je favoriete zenders,
opnames om verder te kijken en je apps.

Beide stijlen houden de weerwaarschuwing en de andere kamers ("In huis") als eigen rij.
"""
import time

from .apps import APPS
from .extras import HOME_TILES, hm
from .homestyles_ui import LIVE_THUMB
from .settings import HOME_STYLES
FAV_MAX = 12
REC_MAX = 8


def greeting(ts=None):
    h = time.localtime(ts or time.time()).tm_hour
    return "Goedenacht" if h < 6 else "Goedemorgen" if h < 12 else "Goedemiddag" if h < 18 else "Goedenavond"


class HomeStylesMixin:
    def home_style(self):
        s = self.settings["home_style"]
        return s if s in dict(HOME_STYLES) else "klassiek"

    # -- openen ---------------------------------------------------------------------------
    def home_style_opened(self):
        self.hs = {"row": "tiles" if self.home_style() == "live" else "nav", "col": {}}
        if self.home_style() == "live":
            self.hs["col"]["tiles"] = 0
            self._live_box()
        elif self.home_style() == "rijen":
            if self.rec_data.get("done") is None or time.time() - getattr(self, "hs_recs_at", 0) > 300:
                self.hs_recs_at = time.time()
                try:
                    self.refresh_recording_lists()
                except Exception:
                    pass

    def _live_box(self):
        """Live: het tv-beeld in het kader van het startscherm (zoals in de gids)."""
        if self.svc == "tv" and self.player and self.chan(self.current):
            x, y, w, h = LIVE_THUMB
            self.player.video_box((x / 1280, y / 720, (1280 - x - w) / 1280, (720 - y - h) / 720))
            self.boxed = True

    # -- de rijen per stijl -----------------------------------------------------------------
    def _hs_rows(self, t, style=None):
        style = style or self.home_style()       # het voorbeeld in de keuzelijst vraagt om een andere stijl
        cards = self.house_cards() if self.house else []
        warn = self._vm_home_warn(t) is not None
        if style == "live":
            rows = ["hero"]
            if warn:
                rows.append("warn")
            if cards:
                rows.append("house")
            return rows + ["tiles"]
        rows = ["nav"]
        if warn:
            rows.append("warn")
        rows.append("favs")
        if self._hs_recs():
            rows.append("recs")
        if self.settings["home_tips"] and self.tips(t):
            rows.append("tips")                   # tips voor vanavond (tips.py)
        rows.append("apps")
        if cards:
            rows.append("house")
        return rows

    def _hs_len(self, row):
        if row in ("tiles", "nav"):
            return len(HOME_TILES)
        if row == "favs":
            return len(self._hs_favs())
        if row == "recs":
            return len(self._hs_recs())
        if row == "tips":
            return len(self.tips())
        if row == "apps":
            return len(APPS)
        if row == "house":
            return len(self.house_cards()) if self.house else 0
        return 1

    def _hs_favs(self):
        chans = [c for c in self.svc_channels("tv") if c.uuid in self.favs] or self.svc_channels("tv")
        return chans[:FAV_MAX]

    def _hs_recs(self):
        done = self.rec_data.get("done") or []
        going = [r for r in done if self.resume.get(r["uuid"])]
        return (going or done)[:REC_MAX]

    # -- toetsen ----------------------------------------------------------------------------
    def key_home_styled(self, key):
        hs = getattr(self, "hs", None) or {"row": "tiles", "col": {}}
        self.hs = hs
        rows = self._hs_rows(time.time())
        if hs["row"] not in rows:
            hs["row"] = rows[-1] if self.home_style() == "live" else rows[0]
        r = rows.index(hs["row"])
        n = self._hs_len(hs["row"])
        col = min(hs["col"].get(hs["row"], 0), max(0, n - 1))
        if key in ("UP", "DOWN"):
            r2 = r + (1 if key == "DOWN" else -1)
            if 0 <= r2 < len(rows):
                hs["row"] = rows[r2]
        elif key in ("LEFT", "RIGHT") and n:
            hs["col"][hs["row"]] = (col + (1 if key == "RIGHT" else -1)) % n
        elif key == "OK":
            self._home_ok(hs["row"], col)
        elif key == "REC" and hs["row"] == "tips":
            self.tip_rec(col)
        elif key in ("BACK", "HOME"):
            self.close_overlay()
        self.dirty = True

    def _home_ok(self, row, col):
        if row in ("tiles", "nav"):
            action = HOME_TILES[col][1]
            self.close_overlay()
            if action == "TV" and self.svc == "tv":
                return
            self.on_key(action)
        elif row == "hero":
            self.close_overlay()
            if self.svc != "tv":
                self.on_key("TV")
        elif row == "warn":
            self.open_weather()
        elif row == "house":
            self.house_take(col)
        elif row == "favs":
            favs = self._hs_favs()
            if col < len(favs):
                self.close_overlay()
                if self.svc != "tv":
                    self.switch_svc("tv")
                self.tune(favs[col].uuid)
        elif row == "recs":
            recs = self._hs_recs()
            if col < len(recs):
                self.play_recording(recs[col])
        elif row == "tips":
            self.tip_ok(col)
        elif row == "apps":
            self.launch_app(col)

    def launch_app(self, i):
        key = APPS[i][0]
        self.apps_sel = i
        {"youtube": self.open_youtube, "iradio": self.open_iradio, "twitch": self.open_twitch,
         "jellyfin": self.open_jellyfin, "cd": self.open_cd}[key]()

    # -- beeldmodel -------------------------------------------------------------------------
    def _vm_home_styled(self, t, style):
        hs = getattr(self, "hs", None) or {"row": "tiles" if style == "live" else "nav", "col": {}}
        rows = self._hs_rows(t, style)
        if style != self.home_style():
            hs = {"row": "tiles" if style == "live" else "nav", "col": {}}   # voorbeeld: begin bovenaan
        focus = hs["row"] if hs["row"] in rows else (rows[-1] if style == "live" else rows[0])
        sel = {r: min(hs["col"].get(r, 0), max(0, self._hs_len(r) - 1)) for r in rows}
        out = {"style": style, "rows": rows, "focus": focus, "cols": sel, "greeting": greeting(t),
               "day": t}
        cur = self.chan(self.current) if self.svc == "tv" else None
        if cur:
            ib = self._vm_infobar(cur, t)
            out["hero"] = {"uuid": cur.uuid, "num": ib["num"], "name": ib["name"], "now": ib["now"],
                           "next": ib["next"], "after": ib["after"], "boxed": self.boxed}
        else:
            out["hero"] = None
        if style == "rijen":
            favs = []
            for c in self._hs_favs():
                now = self.now_next(c.uuid, t)[0]
                favs.append({"uuid": c.uuid, "num": str(c.number or ""), "name": c.name,
                             "title": now.title if now else "",
                             "pct": (t - now.start) / max(1, now.stop - now.start) if now else None,
                             "left": max(0, round((now.stop - t) / 60)) if now else None,
                             "live": c.uuid == self.current and self.svc == "tv"})
            out["favs"] = favs
            out["favs_title"] = "Nu op je favorieten" if any(c.uuid in self.favs for c in self.svc_channels("tv")) \
                else "Nu op tv"
            recs = []
            for r in self._hs_recs():
                pos = self.resume.get(r["uuid"])
                dur = r.get("duration") or max(1, r.get("stop", 0) - r.get("start", 0))
                recs.append({"title": r["title"], "sub": r.get("subtitle") or r.get("channel", ""),
                             "pct": pos / dur if pos and dur else None,
                             "when": hm(r["start"]) if r.get("start") else ""})
            out["recs"] = recs
            out["recs_title"] = "Verder kijken" if any(self.resume.get(r["uuid"]) for r in self._hs_recs()) \
                else "Nieuwste opnames"
            out["apps"] = [(label, icon) for _k, label, icon, _d in APPS]
            if "tips" in rows:
                out["tips"] = self.tips_vm(t)
        return out
