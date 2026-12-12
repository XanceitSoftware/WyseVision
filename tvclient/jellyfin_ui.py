"""Schermen van de Jellyfin-app. Wordt aan Painter toegevoegd (zie onderaan ui.py).

Kleuren komen steeds vers uit ui (U.BGA enzovoort), omdat een ander thema die tijdens het draaien verandert.
"""
from PIL import Image, ImageDraw

from . import ui as U

WIDE_W, WIDE_H = 208, 117
POST_W, POST_H = 140, 210


class JfScreens:
    # -- hulpjes ---------------------------------------------------------------------------------
    def _jf_img(self, ref, x, y, w, h, r=10, width=400, placeholder="PLAY"):
        imgs = getattr(self, "jf_images", None)
        img = imgs.get(ref, width, self.S(w), self.S(h)) if (imgs and ref) else None
        if img is None:
            self.rect(x, y, w, h, U.CELL, r=r)
            if placeholder:
                self._icon(placeholder, x + w / 2, y + h / 2, U.TEXT3)
            return False
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=self.S(r), fill=255)
        self.img.paste(img, (self.S(x), self.S(y)), mask)
        return True

    def _jf_fade(self, w, h, side):
        """Masker dat naar links en naar onder wegloopt; één keer gemaakt per maat (in C, via Pillow)."""
        cache = self.__dict__.setdefault("_jf_fades", {})
        key = (w, h, side)
        if key not in cache:
            from PIL import ImageChops
            W, H = self.S(w), self.S(h)
            ramp = Image.linear_gradient("L")                   # 256x256, boven 0 -> onder 255
            hx = ramp.rotate(90, expand=True)                   # links 0 -> rechts 255
            fx = Image.new("L", (W, H), 255)
            fx.paste(hx.resize((max(1, int(W * 0.55)), H)), (0, 0))
            fy = Image.new("L", (W, H), 255)
            vy = ramp.transpose(Image.FLIP_TOP_BOTTOM).resize((W, max(1, int(H * 0.45))))  # boven 255 -> onder 0
            fy.paste(vy, (0, H - vy.height))
            m = ImageChops.multiply(fx, fy).point(lambda v: int(v * 0.55))
            cache[key] = m
        return cache[key]

    def _jf_backdrop(self, ref, x, y, w, h):
        imgs = getattr(self, "jf_images", None)
        img = imgs.get(ref, 1280, self.S(w), self.S(h)) if (imgs and ref) else None
        if img is not None:
            self.img.paste(img, (self.S(x), self.S(y)), self._jf_fade(w, h, "both"))

    def _jf_header(self, v, clock, title="Jellyfin"):
        self._icon("PLAY", 98, 58, self.accent)
        self.text(144, 58, title, 28, 700, anchor="lm", maxw=620)
        who = " · ".join(p for p in (v.get("server"), v.get("user")) if p)
        if who:
            self.text(1210 - (self.width(clock, 22, 600) + 24 if clock else 0), 58, who, 14, 500, U.TEXT3,
                      anchor="rm", maxw=380)
        if clock:
            self.text(1210, 58, clock, 22, 600, U.TEXT2, anchor="rm")

    def _jf_card(self, c, x, y, w, h):
        if c["sel"]:
            self.rect(x - 7, y - 7, w + 14, h + 62, U.ROW_SEL, r=14)
            self.outline(x - 7, y - 7, w + 14, h + 62, r=14, color=self.accent, width=3)
        self._jf_img(c["img"], x, y, w, h, placeholder="LIST" if c.get("lib") else "PLAY")
        if c.get("played"):
            cx, cy = x + w - 18, y + 18
            self.d.ellipse([self.S(cx - 12), self.S(cy - 12), self.S(cx + 12), self.S(cy + 12)], fill=self.accent)
            self.text(cx, cy + 1, "✓", 15, 700, U.ON_ACCENT, anchor="mm")
        if c.get("pct"):
            self.rect(x, y + h - 6, w, 6, (0, 0, 0, 160), r=3)
            self.rect(x, y + h - 6, max(6, w * min(1, c["pct"])), 6, self.accent, r=3)
        self.text(x, y + h + 18, c["title"], 15, 600, U.TEXT if c["sel"] else U.TEXT2, maxw=w)
        if c.get("sub"):
            self.text(x, y + h + 38, c["sub"], 13, 400, U.TEXT3, maxw=w)

    def _jf_focus(self, f, y=100, maxw=640):
        """Titel, gegevens en een paar regels tekst van wat er geselecteerd is."""
        if not f:
            return
        self.text(80, y + 10, f["title"], 30, 700, maxw=maxw)
        line = " · ".join(p for p in (f.get("sub"), f.get("meta")) if p)
        if line:
            self.text(80, y + 48, line, 15, 600, U.TEXT2, maxw=maxw)
        if f.get("overview"):
            self.wrap(80, y + 74, f["overview"], 15, maxw, 3, fill=U.TEXT2, lh=1.45)

    # -- het scherm --------------------------------------------------------------------------------
    def draw_jellyfin(self, v, clock):
        self.rect(0, 0, 1280, 720, U.BGA)
        view = v["view"]
        if view == "home" and v.get("focus"):
            self._jf_backdrop(v["focus"].get("img"), 560, 0, 720, 300)
        elif view == "detail":
            self._jf_backdrop(v["detail"].get("img"), 400, 0, 880, 460)
        elif view == "series":
            self._jf_backdrop(v["series"].get("backdrop"), 400, 0, 880, 360)
        title = {"grid": (v.get("grid") or {}).get("title", ""), "search": (v.get("grid") or {}).get("title", ""),
                 "series": (v.get("series") or {}).get("title", "")}
        self._jf_header(v, clock, title.get(view) or "Jellyfin")
        getattr(self, "_jf_draw_" + view)(v)
        if v.get("busy"):
            self.text(640, 400, v["busy"], 18, 500, U.TEXT2, anchor="mm")
        elif v.get("error") and view != "login":
            self.text(640, 400, v["error"], 17, 500, (255, 122, 144, 255), anchor="mm", maxw=1100)
            self.text(640, 432, "OK  opnieuw proberen   ·   Terug  sluiten", 14, 400, U.TEXT3, anchor="mm")
        if v.get("kbd"):
            self._yt_keyboard({"query": v["query"], "keyboard": v["keyboard"], "kx": v["kx"], "ky": v["ky"],
                               "placeholder": "Zoek in Jellyfin"})

    def _jf_hint(self, text):
        self.text(80, 684, text, 13, 400, U.TEXT3, maxw=1120)

    def _jf_draw_login(self, v):
        lg = v["login"]
        st = lg.get("step")
        x, w = 240, 800
        self.rect(x, 130, w, 470, U.CHIP, r=22)
        cx = x + w / 2
        if st == "server":
            self.text(cx, 180, "Kies je Jellyfin-server", 26, 700, anchor="mm")
            found = lg.get("found")
            if found is None:
                self.text(cx, 222, "Zoeken naar servers op je netwerk…", 15, 400, U.TEXT2, anchor="mm")
                found = []
            else:
                self.text(cx, 222, f"{len(found)} gevonden op je netwerk" if found
                          else "Geen server gevonden op je netwerk", 15, 400, U.TEXT2, anchor="mm")
            opts = [(n, a) for n, a in found] + [("Ander adres invullen…", "Bijvoorbeeld 192.168.1.10")]
            for i, (name, addr) in enumerate(opts[:5]):
                yy = 262 + i * 64
                sel = i == lg.get("sel", 0)
                self.rect(x + 40, yy, w - 80, 54, U.ROW_SEL if sel else U.CELL, r=12)
                if sel:
                    self.outline(x + 40, yy, w - 80, 54, r=12, color=self.accent, width=2)
                self.text(x + 64, yy + 19, name, 17, 600, maxw=w - 140)
                self.text(x + 64, yy + 40, addr, 13, 400, U.TEXT3, maxw=w - 140)
            self._jf_hint("▲ ▼  kiezen   ·   OK  verbinden   ·   Terug  sluiten")
        elif st == "qc":
            self.text(cx, 180, "Inloggen met Quick Connect", 26, 700, anchor="mm")
            code = lg.get("code", "")
            spaced = "  ".join(code)
            self.rect(cx - 230, 230, 460, 110, U.CELL, r=18)
            self.text(cx, 286, spaced, 54, 700, self.accent, anchor="mm")
            steps = ["Open Jellyfin op je telefoon of computer.",
                     "Ga naar je profiel  →  Quick Connect.",
                     "Vul deze code in. De Wyse logt dan vanzelf in."]
            for i, s in enumerate(steps):
                self.text(cx, 382 + i * 30, f"{i + 1}.  {s}", 16, 500, U.TEXT2, anchor="mm")
            b = lg.get("btn", 0)
            for i, lbl in enumerate(("Wachten…", "Nieuwe code")):
                bw = 200
                bx = cx - bw - 10 + i * (bw + 20)
                sel = i == b
                self.rect(bx, 498, bw, 46, self.accent if sel and i == 1 else (U.ROW_SEL if sel else U.CELL), r=12)
                self.text(bx + bw / 2, 521, lbl, 15, 600, U.ON_ACCENT if sel and i == 1 else U.TEXT2, anchor="mm")
            self._jf_hint("▼  inloggen met naam en wachtwoord   ·   ◀ ▶  kiezen   ·   Terug  sluiten")
        elif st == "name":
            self.text(cx, 200, "Inloggen bij Jellyfin", 26, 700, anchor="mm")
            if lg.get("msg"):
                self.wrap(x + 60, 250, lg["msg"], 16, w - 120, 3, fill=U.TEXT2)
            self.text(cx, 360, v.get("address", "").replace("http://", ""), 15, 500, U.TEXT3, anchor="mm")
            self.rect(cx - 160, 420, 320, 52, self.accent, r=12)
            self.text(cx, 446, "Naam en wachtwoord invullen", 16, 700, U.ON_ACCENT, anchor="mm")
            self._jf_hint("OK  invullen (kan ook met je telefoon)   ·   Terug  sluiten")
        elif st == "error":
            self.text(cx, 220, "Verbinden lukt niet", 26, 700, anchor="mm")
            self.wrap(x + 60, 270, lg.get("msg", ""), 17, w - 120, 3, fill=(255, 122, 144, 255))
            self.text(cx, 380, v.get("address", "").replace("http://", ""), 15, 500, U.TEXT3, anchor="mm")
            self._jf_hint("OK  opnieuw proberen   ·   ▲  andere server kiezen   ·   Terug  sluiten")
        else:
            self.text(cx, 360, lg.get("msg") or "Even geduld…", 18, 500, U.TEXT2, anchor="mm")

    def _jf_draw_home(self, v):
        self._jf_focus(v.get("focus"), 92, 600)
        rows = v.get("rows") or []
        y0 = 254
        for i, row in enumerate(rows):
            y = y0 + i * 210
            self.text(80, y, row["title"], 17, 700, U.TEXT if row["sel"] else U.TEXT2)
            if row["pos"]:
                self.text(1200, y, row["pos"], 13, 500, U.TEXT3, anchor="ra")
            for j, c in enumerate(row["cards"]):
                self._jf_card(c, 80 + j * (WIDE_W + 20), y + 30, WIDE_W, WIDE_H)
            if row["more_r"]:
                self.text(1232, y + 30 + WIDE_H / 2, "›", 34, 700, U.TEXT3, anchor="mm")
            if row["more_l"]:
                self.text(56, y + 30 + WIDE_H / 2, "‹", 34, 700, U.TEXT3, anchor="mm")
        if rows:
            self._jf_hint("OK  openen of afspelen   ·   Info  meer over   ·   Blauw  zoeken   ·   "
                          "Rood  vernieuwen   ·   Terug  apps")

    def _jf_draw_grid(self, v):
        g = v["grid"]
        if g.get("count"):
            sort = f"   ·   {g['sort']}" if g.get("sort") and not g.get("box") else ""
            self.text(1210, 104, g["count"] + sort, 14, 500, U.TEXT3, anchor="rm")
        cols = 7
        for i, c in enumerate(g["cards"]):
            x = 78 + (i % cols) * (POST_W + 24)
            y = 140 + (i // cols) * (POST_H + 60)
            self._jf_card(c, x, y, POST_W, POST_H)
        if not g["cards"] and g.get("empty"):
            self.text(640, 400, g["empty"], 17, 400, U.TEXT2, anchor="mm")
        elif g.get("loading") and not g["cards"]:
            self.text(640, 400, "Laden…", 18, 500, U.TEXT2, anchor="mm")
        hint = "OK  openen   ·   Afspeelknop  meteen spelen   ·   Info  meer over"
        if v["view"] == "grid" and not g.get("box"):
            hint += "   ·   Groen  sorteren"
        self._jf_hint(hint + "   ·   Terug")

    _jf_draw_search = _jf_draw_grid

    def _jf_draw_series(self, v):
        s = v["series"]
        self._jf_img(s.get("poster"), 80, 110, 200, 300, r=14, placeholder="LIST")
        tx = 316
        x = tx
        for i, name in enumerate(s["seasons"]):
            act = i == s["season"]
            tw = self.width(name, 15, 600) + 26
            if x + tw > 1210:
                break
            if act:
                self.rect(x - 4, 96, tw, 34, U.ROW_SEL, r=10)
            self.text(x + 9, 113, name, 15, 600 if act else 400, self.accent if act else U.TEXT3, anchor="lm")
            x += tw + 6
        if s.get("count"):
            self.text(1210, 150, s["count"], 13, 500, U.TEXT3, anchor="ra")
        if s.get("loading"):
            self.text(760, 360, "Laden…", 18, 500, U.TEXT2, anchor="mm")
        for i, e in enumerate(s["eps"]):
            y = 168 + i * 124
            w = 1210 - tx
            if e["sel"]:
                self.rect(tx - 10, y - 8, w + 20, 116, U.ROW_SEL, r=14)
                self.outline(tx - 10, y - 8, w + 20, 116, r=14, color=self.accent, width=2)
            self._jf_img(e.get("img"), tx, y, 178, 100, r=10)
            if e.get("pct") and not e["played"]:
                self.rect(tx, y + 94, 178 * min(1, e["pct"]), 6, self.accent, r=3)
            mx = tx + 196
            title = ("✓  " if e["played"] else "") + e["title"]
            self.text(mx, y + 14, title, 17, 700, U.TEXT if e["sel"] else U.TEXT2, maxw=w - 300)
            if e.get("runtime"):
                self.text(tx + w - 8, y + 14, e["runtime"], 13, 500, U.TEXT3, anchor="rm")
            if e.get("overview"):
                self.wrap(mx, y + 34, e["overview"], 14, w - 214, 3, fill=U.TEXT3, lh=1.4)
        self._jf_hint("▲ ▼  aflevering   ·   ◀ ▶  seizoen   ·   OK  afspelen   ·   Info  meer over   ·   "
                      "Geel  gezien   ·   Terug")

    def _jf_draw_detail(self, v):
        d = v["detail"]
        wide = d["type"] == "Episode"
        if wide:
            self._jf_img(d.get("img"), 80, 120, 400, 225, r=14)
            tx = 512
        else:
            self._jf_img(d.get("poster"), 80, 110, 240, 360, r=14, placeholder="PLAY")
            tx = 356
        w = 1200 - tx
        self.text(tx, 132, d["title"], 32, 700, maxw=w)
        y = 168
        if d.get("sub"):
            self.text(tx, y, d["sub"], 19, 600, U.TEXT2, maxw=w)
            y += 30
        if d.get("meta"):
            self.text(tx, y, d["meta"], 15, 500, U.TEXT3, maxw=w)
            y += 28
        if d.get("pct"):
            self.bar(tx, y + 2, 260, 5, d["pct"])
            y += 18
        if d.get("overview"):
            n = self.wrap(tx, y + 8, d["overview"], 16, w, 8, fill=U.TEXT2, lh=1.5)
            y += 8 + n * 24
        by = max(y + 24, 500)
        bx = tx
        for i, lbl in enumerate(d["buttons"]):
            bw = self.width(lbl, 16, 700) + 44
            sel = i == d["btn"]
            self.rect(bx, by, bw, 50, self.accent if sel else U.CELL, r=12)
            self.text(bx + bw / 2, by + 25, lbl, 16, 700, U.ON_ACCENT if sel else U.TEXT2, anchor="mm")
            bx += bw + 14
        self._jf_hint("◀ ▶  kiezen   ·   OK  doen   ·   Geel  gezien   ·   Terug")
