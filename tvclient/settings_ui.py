"""Tekenen van de instellingen in tabbladen (settingsview.py) en van Wat is er nieuw (changelog.py)."""
import math

from . import ui as U

L, R = 64, 1216
ROW_H, HEAD_H, TOP, BOTTOM = 50, 34, 168, 644


def _mix(a, b, f):
    return tuple(int(a[i] * f + b[i] * (1 - f)) for i in range(3)) + (255,)


class SettingsScreens:
    # -- pictogrammen van de tabbladen ---------------------------------------------------
    def tab_icon(self, kind, cx, cy, k, col):
        d, S = self.d, self.S
        lw = max(2, S(2.2 * k))

        def P(a, b):
            return (S(cx + a * k), S(cy + b * k))

        def C(a, b, r, fill=False):
            box = [S(cx + (a - r) * k), S(cy + (b - r) * k), S(cx + (a + r) * k), S(cy + (b + r) * k)]
            d.ellipse(box, fill=col if fill else None, outline=None if fill else col, width=lw)

        def Rr(a, b, c, e, r=3):
            d.rounded_rectangle([P(a, b), P(c, e)], radius=S(r * k), outline=col, width=lw)
        if kind == "uiterlijk":
            C(0, 0, 11)
            for a, b in ((-5, -4), (2, -6), (6, 1)):
                C(a, b, 2, True)
        elif kind == "beeld":
            Rr(-12, -8, 12, 7)
            d.line([P(-5, 11), P(5, 11)], fill=col, width=lw)
        elif kind == "geluid":
            d.line([P(-11, -4), P(-6, -4), P(0, -10), P(0, 10), P(-6, 4), P(-11, 4), P(-11, -4)], fill=col,
                   width=lw, joint="curve")
            d.arc([P(0, -8), P(10, 8)], -60, 60, fill=col, width=lw)
        elif kind == "kijken":
            Rr(-12, -9, 12, 9)
            d.polygon([P(-3, -5), P(5, 0), P(-3, 5)], fill=col)
        elif kind == "afstand":
            Rr(-5, -12, 5, 12, 4)
            C(0, -6, 2.4, True)
            for b in (1, 6):
                C(-2, b, 1, True)
                C(2, b, 1, True)
        elif kind == "apps":
            for a in (-7, 3):
                for b in (-7, 3):
                    Rr(a, b, a + 5, b + 5, 1.5)
        elif kind == "meldingen":
            d.line([P(-8, 5), P(-8, -2), P(-5, -8), P(0, -10), P(5, -8), P(8, -2), P(8, 5), P(10, 7), P(-10, 7),
                    P(-8, 5)], fill=col, width=lw, joint="curve")
            C(0, 10, 2, True)
        elif kind == "verbinding":
            for r in (11, 7):
                d.arc([P(-r, -r + 5), P(r, r + 5)], 220, 320, fill=col, width=lw)
            C(0, 6, 1.8, True)
        else:
            C(0, 0, 4)
            for i in range(8):
                a = i * math.pi / 4
                d.line([P(math.cos(a) * 7, math.sin(a) * 7), P(math.cos(a) * 11, math.sin(a) * 11)], fill=col,
                       width=lw)
            C(0, 0, 8)

    def _hair(self):
        return _mix(U.TEXT, U.BG, 0.09)

    # -- instellingen ---------------------------------------------------------------------
    def draw_settings(self, st, clock):
        self.rect(0, 0, 1280, 720, U.BG + (248,))
        hair = self._hair()
        title = st["sub"] or "Instellingen"
        self.text(L, 36, title, 24, 700)
        if st["sub"]:
            self.text(L + self.width(title, 24, 700) + 16, 42, f"Instellingen › {st['tabs'][st['tab']][1]}", 15, 500,
                      U.TEXT3)
        if clock:
            self.text(R, 40, clock, 18, 600, U.TEXT2, anchor="ra")
        tabs = st["tabs"]
        if not st["sub"] and tabs:
            tw = (R - L) / len(tabs)
            for i, (k, t) in enumerate(tabs):
                x = L + i * tw
                on = i == st["tab"]
                if on and st["focus"] == "tabs":
                    self.rect(x + 4, 90, tw - 8, 44, U.ROW_SEL, r=10)
                wl = min(self.width(t, 15, 600), tw - 44)
                cx = x + tw / 2 - (wl + 26) / 2
                self.tab_icon(k, cx + 9, 112, 0.62, self.accent if on else U.TEXT3)
                self.text(cx + 26, 112, t, 15, 600 if on else 500, U.TEXT if on else U.TEXT3, anchor="lm",
                          maxw=tw - 44)
                if on:
                    self.rect(x + 14, 140, tw - 28, 3, self.accent, r=1.5)
        self.rect(L, 104 if st["sub"] else 143, R - L, 1, hair)
        # regels
        dim = st["focus"] == "tabs" and not st["sub"]
        x, w = L, 680
        top = 124 if st["sub"] else TOP
        y = top
        rows = st["rows"]
        i = st["top"]
        while i < len(rows):
            r = rows[i]
            h = HEAD_H if r["kind"] == "head" else ROW_H
            if y + h > BOTTOM + 6:
                break
            if r["kind"] == "head":
                self.text(x + 16, y + 18, U.tr(r["label"]).upper(), 11, 700, U.TEXT3)
                y += h
                i += 1
                continue
            self._settings_row(r, x, y, w, dim, hair)
            y += h
            i += 1
        if st["top"] > 0:
            self.text(x + w / 2, top - 12, "▲", 10, 600, U.TEXT3, anchor="mm")
        if i < len(rows):
            self.text(x + w / 2, BOTTOM + 12, "▼", 10, 600, U.TEXT3, anchor="mm")
        if st["side"]:
            self._settings_side(st["side"], top)
        # onderbalk
        self.rect(L, 664, R - L, 1, hair)
        cur = next((r for r in rows if r.get("sel")), None)
        back = "Terug  vorige" if st["sub"] else "Terug  tabbladen"
        if dim:
            hint = ["◀ ▶  tabblad", "▼  instellingen", "Terug  sluiten"]
        elif cur and cur["kind"] == "choice" and cur["toggle"] is None:
            hint = ["▲ ▼  kiezen", "◀ ▶  wijzigen", "OK  volgende", back]
        elif cur and cur["kind"] == "choice":
            hint = ["▲ ▼  kiezen", "OK  aan of uit", back]
        elif cur and cur["kind"] == "learn":
            hint = ["▲ ▼  kiezen", "OK  nieuwe toets inleren", back]
        elif cur and cur["kind"] == "info":
            hint = ["▲ ▼  kiezen", back]
        else:
            hint = ["▲ ▼  kiezen", "OK  openen", back]
        hint = "   ·   ".join(hint)
        self.text(L, 684, hint, 13, 500, U.TEXT3)

    def _settings_row(self, r, x, y, w, dim, hair):
        on = r["sel"]
        muted = r["kind"] == "info"
        if on:
            self.rect(x, y, w, 46, U.ROW_SEL, r=8)
            self.rect(x, y + 10, 3, 26, self.accent, r=1.5)
        else:
            self.rect(x + 16, y + 47, w - 32, 1, hair)
        lc = U.TEXT3 if dim else (U.TEXT2 if muted else U.TEXT)
        val = r["value"]
        vc = self.accent if (on or r["busy"]) and not muted else (U.TEXT3 if dim or muted else U.TEXT2)
        right = x + w - 16
        if r["toggle"] is not None:
            tx = right - 40
            sw_on = r["toggle"]
            self.rect(tx, y + 12, 40, 22, self.accent if sw_on else U.CHIP, r=11)
            kx = tx + (21 if sw_on else 3)
            self.d.ellipse([self.S(kx), self.S(y + 15), self.S(kx + 16), self.S(y + 31)],
                           fill=U.ON_ACCENT if sw_on else U.TEXT2)
            vw = 40
        elif r["kind"] == "open":
            self.text(right, y + 23, "›", 22, 500, vc, anchor="rm")
            vw = 22
            if val:
                self.text(right - 22, y + 23, val, 15, 500, vc, anchor="rm", maxw=220)
                vw += min(self.width(val, 15, 500), 220) + 8
        elif r["kind"] == "choice" and on:
            tw = min(self.width(val, 15, 600), 260)
            self.text(right, y + 23, "▶", 11, 600, self.accent, anchor="rm")
            self.text(right - 18, y + 23, val, 15, 600, self.accent, anchor="rm", maxw=260)
            self.text(right - 30 - tw, y + 23, "◀", 11, 600, self.accent, anchor="rm")
            vw = tw + 44
        else:
            vw = min(self.width(val, 15, 500), 300) if val else 0
            if val:
                self.text(right, y + 23, val, 15, 500, vc, anchor="rm", maxw=300)
        self.text(x + 16, y + 23, r["label"], 17, 600 if on else 500, lc, anchor="lm", maxw=w - 48 - vw)

    def _title_lines(self, x, y, s, w):
        lines = self.wrap_lines(s, 19, w, 2, 700)
        for i, ln in enumerate(lines):
            self.text(x, y + i * 26, ln, 19, 700)
        return y + 26 * len(lines) + 12

    def _settings_side(self, sd, top=TOP):
        x, y, w, h = 792, top, 424, BOTTOM - top
        self.rect(x, y, w, h, U.CELL, r=14)
        yy = self._title_lines(x + 28, y + 26, sd["title"], w - 56)
        if sd.get("desc"):
            for line in self.wrap_lines(sd["desc"], 15, w - 56, 8):
                self.text(x + 28, yy, line, 15, 400, U.TEXT2)
                yy += 24
        if sd.get("facts"):
            yy += 14
            self.rect(x + 28, yy, w - 56, 1, self._hair())
            yy += 18
            for a, b in sd["facts"]:
                aw = self.width(a, 14, 500)
                self.text(x + 28, yy, a, 14, 500, U.TEXT3)
                self.text(x + w - 28, yy, b, 14, 600, U.TEXT2, anchor="ra", maxw=w - 76 - aw)
                yy += 28

    # -- wat is er nieuw ------------------------------------------------------------------
    def draw_whatsnew(self, v, clock):
        self.rect(0, 0, 1280, 720, U.BG + (250,))
        hair = self._hair()
        self.text(L, 36, "Wat is er nieuw", 24, 700)
        if clock:
            self.text(R, 40, clock, 18, 600, U.TEXT2, anchor="ra")
        self.text(L, 76, v["sub"], 14, 500, U.TEXT3)
        self.rect(L, 104, R - L, 1, hair)
        # alles opmeten, dan zo schuiven dat de gekozen regel in beeld is
        blocks, y, sel_y = [], 0, 0
        for vi, ver in enumerate(v["versions"]):
            blocks.append(("ver", ver, y))
            y += 44
            for b in ver["big"]:
                lines = self.wrap_lines(b["title"], 17, 580, 2)
                hh = 18 + 26 * len(lines)
                blocks.append(("big", (b, lines, hh), y))
                if b["sel"]:
                    sel_y = (y, y + hh)
                y += hh + 6
            for s in ver["small"]:
                blocks.append(("small", s, y))
                y += 24
            y += 14
            if vi < len(v["versions"]) - 1:
                blocks.append(("line", None, y))
                y += 18
        area_top, area_bot = 124, 650
        off = 0
        if sel_y and sel_y[1] > area_bot - area_top:
            off = sel_y[1] - (area_bot - area_top) + 40
        for kind, data, by in blocks:
            yy = area_top + by - off
            if yy < area_top - 4 or yy > area_bot - 20:
                continue
            if kind == "ver":
                self.text(L + 16, yy + 6, data["version"], 22, 700, self.accent if data["new"] else U.TEXT)
                vx = L + 16 + self.width(data["version"], 22, 700) + 14
                self.text(vx, yy + 12, data["date"], 14, 500, U.TEXT3)
                if data["new"]:
                    nx = vx + self.width(data["date"], 14, 500) + 14
                    self.rect(nx, yy + 8, 54, 22, self.accent, r=11)
                    self.text(nx + 27, yy + 19, "NIEUW", 10, 700, U.ON_ACCENT, anchor="mm")
            elif kind == "big":
                b, lines, hh = data
                if b["sel"]:
                    self.rect(L, yy - 6, 680, hh + 4, U.ROW_SEL, r=8)
                    self.rect(L, yy + 4, 3, hh - 16, self.accent, r=1.5)
                self.d.ellipse([self.S(L + 20), self.S(yy + 6), self.S(L + 28), self.S(yy + 14)], fill=self.accent)
                for li, ln in enumerate(lines):
                    self.text(L + 42, yy + li * 26, ln, 17, 500)
                self.text(L + 664, yy, "›", 22, 500, self.accent if b["sel"] else U.TEXT3, anchor="ra")
            elif kind == "small":
                self.text(L + 42, yy, "· " + U.tr(data), 14, 400, U.TEXT2, maxw=620)
            else:
                self.rect(L + 16, yy, 648, 1, hair)
        sd = v["side"]
        if sd:
            x, y, w = 792, 124, 424
            self.rect(x, y, w, 456, U.CELL, r=14)
            yy = self._title_lines(x + 28, y + 26, sd["title"], w - 56)
            for line in self.wrap_lines(sd["text"], 15, w - 56, 8):
                self.text(x + 28, yy, line, 15, 400, U.TEXT2)
                yy += 24
            yy += 14
            self.rect(x + 28, yy, w - 56, 1, hair)
            yy += 18
            self.text(x + 28, yy, "Te vinden in", 14, 500, U.TEXT3)
            self.text(x + w - 28, yy, sd["where"], 14, 600, U.TEXT2, anchor="ra", maxw=260)
            self.rect(x + 28, y + 456 - 78, w - 56, 50, U.TEXT, r=25)
            self.text(x + w / 2, y + 456 - 53, "OK  probeer het", 16, 700, U.BG + (255,), anchor="mm")
        self.rect(L, 664, R - L, 1, hair)
        self.text(L, 684, ("▲ ▼  kiezen   ·   OK  probeer het   ·   " if v["count"] else "") + "Terug  sluiten", 13,
                  500, U.TEXT3)
