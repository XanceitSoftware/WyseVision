"""Tekenen van de signaalsterkte: streepjes en het paneel. Wordt aan Painter toegevoegd (zie ui.py)."""
from . import ui as U

GOOD = (108, 188, 117, 255)


class SignalScreens:
    def signal_bars(self, x, bottom, n, col, h=14):
        """Vier streepjes, de eerste n gevuld; linksonder op (x, bottom)."""
        for i in range(4):
            bh = 4 + i * (h - 4) / 3
            self.rect(x + i * 6, bottom - bh, 4, bh, col if i < n else U.LINE, r=1)

    def _sig_color(self, lv):
        if lv is None:
            return self.accent
        return GOOD if lv >= 3 else U.SIGNAL_WEAK if lv == 2 else U.REC

    def draw_signal(self, v):
        x, y, w, h = 760, 60, 472, 600
        self.rect(x, y, w, h, U.BG + (240,), r=22)
        self.text(x + 32, y + 32, "Signaal", 30, 700)
        self.text(x + 32, y + 76, v["name"], 15, 600, U.TEXT2, maxw=w - 64)
        if not v["ready"]:
            self.text(x + w / 2, y + h / 2, "Signaal wordt gemeten…", 18, 500, U.TEXT2, anchor="mm")
            self.text(x + w / 2, y + h - 32, "OK of Terug  sluiten   ·   ▲ ▼  andere zender", 13, 400, U.TEXT3,
                      anchor="mm")
            return
        self.rect(x + w - 74, y + 44, 8, 8, GOOD, r=4)
        self.text(x + w - 32, y + 48, "live", 13, 600, GOOD, anchor="rm")
        self.text(x + 32, y + 98, v["where"], 13, 400, U.TEXT3, maxw=w - 64)
        col = self._sig_color(v["level"])
        self.rect(x + 32, y + 128, w - 64, 70, U.CELL, r=14)
        if v["level"] is not None:
            self.signal_bars(x + 52, y + 178, v["level"], col, h=24)
            tx = x + 90
        else:
            tx = x + 52
        self.text(tx, y + 144, v["verdict"], 22, 700, col)
        self.text(tx, y + 172, v["desc"], 13, 400, U.TEXT2, maxw=x + w - 44 - tx)
        yy = y + 222
        for label, val, frac in v["rows"]:
            self.text(x + 32, yy, label, 15, 400, U.TEXT2)
            self.text(x + w - 32, yy, val, 15, 600, anchor="ra")
            self.rect(x + 32, yy + 26, w - 64, 8, U.LINE, r=4)
            if frac > 0:
                self.rect(x + 32, yy + 26, max(8, (w - 64) * min(1.0, frac)), 8,
                          self.accent if label == "Bitrate" else col, r=4)
            yy += 58
        self.text(x + 32, yy, "Fouten (laatste minuut)", 15, 400, U.TEXT2)
        self.text(x + w - 32, yy, str(v["errors"]), 15, 600, U.REC if v["errors"] else U.TEXT, anchor="ra")
        self.text(x + 32, yy + 24, v["detail"], 12, 400, U.TEXT3, maxw=w - 64)
        hist = v["hist"]
        gy = yy + 58
        if len(hist) >= 2 and gy + 96 < y + h - 40:
            gh = min(84, y + h - 60 - gy - 22)
            self.text(x + 32, gy, "Sterkte, afgelopen 2 minuten", 12, 400, U.TEXT3)
            gy += 20
            self.rect(x + 32, gy, w - 64, gh, U.CELL, r=8)
            n = len(hist)
            pts = [(self.S(x + 40 + i * (w - 80) / (max(n, 60) - 1)), self.S(gy + gh - 6 - (gh - 12) * s / 100))
                   for i, s in enumerate(hist)]
            self.d.line(pts, fill=col, width=max(1, self.S(2)))
        self.text(x + w / 2, y + h - 30, "OK of Terug  sluiten   ·   ▲ ▼  andere zender", 13, 400, U.TEXT3,
                  anchor="mm")
