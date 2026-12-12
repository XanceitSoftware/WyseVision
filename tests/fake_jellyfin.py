"""Een nagebootste Jellyfin-server (10.11-API) met verzonnen films en series, voor tests en schermafdrukken."""
import io
import json
import urllib.parse

from PIL import Image, ImageDraw, ImageFilter

TOKEN = "tok-123"
USER = "u1"

PALETTE = [(46, 92, 138), (160, 72, 58), (60, 120, 90), (128, 84, 140), (190, 140, 60), (70, 70, 110),
           (40, 110, 120), (150, 60, 90), (90, 120, 50), (110, 80, 60)]


def _poster(seed, w, h, title):
    """Een eenvoudig verzonnen 'filmbeeld': verloop, een zon of maan en heuvels."""
    c1 = PALETTE[seed % len(PALETTE)]
    c2 = PALETTE[(seed * 3 + 1) % len(PALETTE)]
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] * (1 - k) + c2[i] * k) for i in range(3)))
    r = min(w, h) // 5
    cx, cy = int(w * (0.3 + (seed % 5) * 0.1)), int(h * 0.35)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(250, 226, 170))
    for k, col in enumerate(((20, 30, 40), (30, 44, 56))):
        base = int(h * (0.62 + k * 0.12))
        pts = [(0, h)] + [(x, base - int(((x * (seed + 3 + k)) % 97) / 97 * h * 0.12)) for x in range(0, w + 40, 40)] + [(w, h)]
        d.polygon(pts, fill=col)
    img = img.filter(ImageFilter.GaussianBlur(1))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=85)
    return b.getvalue()


def _it(id_, name, typ, **kw):
    d = {"Id": id_, "Name": name, "Type": typ, "ImageTags": {"Primary": "p"}, "BackdropImageTags": ["b"],
         "UserData": {"Played": False, "PlaybackPositionTicks": 0}, "RunTimeTicks": 0}
    d.update(kw)
    return d


class FakeJellyfin:
    def __init__(self, quick_connect=True):
        self.calls = []
        self.qc = quick_connect
        self.qc_polls = 0
        self.played = {}
        self.reports = []
        self.deleted = []
        self.reject = False                     # True: elke vraag met token geeft 401
        T = 10_000_000
        self.libs = [_it("lib-films", "Films", "CollectionFolder", CollectionType="movies"),
                     _it("lib-series", "Series", "CollectionFolder", CollectionType="tvshows"),
                     _it("lib-muziek", "Muziek", "CollectionFolder", CollectionType="music")]
        names = ["De Vuurtoren", "Zomer aan Zee", "Het Laatste Station", "Noorderlicht", "De Stille Rivier",
                 "Avond in Amsterdam", "Wolkenkrabber", "De Molenaar", "Polderland", "Storm op het Wad",
                 "Eiland van Glas", "Het Verloren Dorp", "Middernachtsbus", "De Koude Kust", "Lichtjaren",
                 "Het Grote Meer", "Rode Lantaarn"]
        self.movies = [_it(f"m{i}", n, "Movie", ProductionYear=2001 + (i * 7) % 24, RunTimeTicks=(88 + i * 3) * 60 * T,
                           OfficialRating=["AL", "6", "12", "16"][i % 4], CommunityRating=6.1 + (i % 7) * 0.4,
                           Overview=f"{n} is een verzonnen film voor de handleiding van Wysevision.",
                           Genres=["Drama", "Avontuur"])
                       for i, n in enumerate(names)]
        self.movies[0]["UserData"] = {"Played": False, "PlaybackPositionTicks": 41 * 60 * T}
        self.movies[1]["UserData"] = {"Played": True, "PlaybackPositionTicks": 0}
        self.movies[2]["MediaSourcesTranscode"] = True             # deze moet de server omzetten
        self.series = [_it("s1", "Het Kanaal", "Series", ProductionYear=2019, ChildCount=2,
                           Overview="Een verzonnen dramaserie over een schippersfamilie langs het kanaal.",
                           UserData={"Played": False, "UnplayedItemCount": 9}),
                       _it("s2", "Grensgebied", "Series", ProductionYear=2022, ChildCount=1,
                           Overview="Een verzonnen misdaadserie in Zuid-Limburg.", UserData={"UnplayedItemCount": 6})]
        self.seasons = {"s1": [_it("s1-1", "Seizoen 1", "Season", IndexNumber=1, SeriesId="s1"),
                               _it("s1-2", "Seizoen 2", "Season", IndexNumber=2, SeriesId="s1")],
                        "s2": [_it("s2-1", "Seizoen 1", "Season", IndexNumber=1, SeriesId="s2")]}
        titles = ["De sluis", "Laag water", "Nachtvaart", "Het pakhuis", "Mist", "Terug naar de werf"]
        self.episodes = {}
        for sid, seasons in self.seasons.items():
            sname = next(s["Name"] for s in self.series if s["Id"] == sid)
            for se in seasons:
                n = 6 if se["IndexNumber"] == 1 else 4
                self.episodes[se["Id"]] = [
                    _it(f"{se['Id']}-e{e}", titles[(e - 1) % len(titles)], "Episode", SeriesId=sid, SeriesName=sname,
                        SeasonId=se["Id"], ParentIndexNumber=se["IndexNumber"], IndexNumber=e,
                        RunTimeTicks=46 * 60 * T, BackdropImageTags=[],
                        Overview=f"Aflevering {e} van {sname}: een verzonnen verhaal over het leven aan het water.",
                        UserData={"Played": sid == "s1" and se["IndexNumber"] == 1 and e <= 2,
                                  "PlaybackPositionTicks": 12 * 60 * T if (se["IndexNumber"], e) == (1, 3) else 0})
                    for e in range(1, n + 1)]

    def all_items(self):
        out = self.libs + self.movies + self.series
        for s in self.seasons.values():
            out += s
        for e in self.episodes.values():
            out += e
        return out

    def find(self, id_):
        return next(i for i in self.all_items() if i["Id"] == id_)

    def __call__(self, method, url, body, headers):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        p = u.path
        self.calls.append((method, p, q, json.loads(body) if body else None, headers.get("Authorization", "")))
        auth = headers.get("Authorization", "")
        if "/Images/" in p:
            id_ = p.split("/")[2]
            seed = sum(map(ord, id_))
            wide = "Backdrop" in p or "Thumb" in p or id_.count("-e") or id_.startswith("lib")
            w = int(q.get("maxWidth", 400))
            return 200, _poster(seed, w, int(w * (9 / 16 if wide else 1.5)), id_)
        if p == "/System/Info/Public":
            return self.ok({"ServerName": "Thuisserver", "Version": "10.11.4", "Id": "srv1"})
        if p == "/QuickConnect/Enabled":
            return self.ok(self.qc)
        if p == "/QuickConnect/Initiate":
            return self.ok({"Secret": "geheim", "Code": "482913"})
        if p == "/QuickConnect/Connect":
            self.qc_polls += 1
            return self.ok({"Authenticated": self.qc_polls >= 2})
        if p == "/Users/AuthenticateWithQuickConnect":
            return self.ok({"AccessToken": TOKEN, "User": {"Id": USER, "Name": "Gezin"}})
        if p == "/Users/AuthenticateByName":
            b = json.loads(body)
            if b.get("Pw") != "goed":
                return 401, b""
            return self.ok({"AccessToken": TOKEN, "User": {"Id": USER, "Name": b["Username"]}})
        if f'Token="{TOKEN}"' not in auth or self.reject:
            return 401, b""
        if p == "/UserViews":
            return self.ok({"Items": self.libs})
        if p == "/UserItems/Resume":
            items = [self.movies[0], self.episodes["s1-1"][2]]
            return self.ok({"Items": [self.apply(i) for i in items]})
        if p == "/Shows/NextUp":
            return self.ok({"Items": [self.apply(self.episodes["s2-1"][0])]})
        if p == "/Items/Latest":
            lib = q["parentId"]
            items = self.movies[-6:][::-1] if lib == "lib-films" else self.series if lib == "lib-series" else []
            return self.ok([self.apply(i) for i in items])
        if p == "/Items" and q.get("searchTerm"):
            t = q["searchTerm"].lower()
            hits = [i for i in self.movies + self.series if t in i["Name"].lower()]
            return self.ok({"Items": [self.apply(i) for i in hits], "TotalRecordCount": len(hits)})
        if p == "/Items":
            lib = q["parentId"]
            items = self.movies if lib == "lib-films" else self.series
            if q.get("sortBy", "").startswith("DateCreated"):
                items = items[::-1]
            else:
                items = sorted(items, key=lambda i: i["Name"])
            s, n = int(q.get("startIndex", 0)), int(q.get("limit", 100))
            return self.ok({"Items": [self.apply(i) for i in items[s:s + n]], "TotalRecordCount": len(items)})
        if p.startswith("/Shows/") and p.endswith("/Seasons"):
            return self.ok({"Items": self.seasons[p.split("/")[2]]})
        if p.startswith("/Shows/") and p.endswith("/Episodes"):
            return self.ok({"Items": [self.apply(e) for e in self.episodes[q["seasonId"]]]})
        if p.startswith("/UserPlayedItems/"):
            self.played[p.split("/")[2]] = method == "POST"
            return 200, b"{}"
        if p.endswith("/PlaybackInfo"):
            id_ = p.split("/")[2]
            it = self.find(id_)
            if it.get("MediaSourcesTranscode"):
                src = {"Id": "ms-" + id_, "SupportsDirectPlay": False, "SupportsDirectStream": False,
                       "TranscodingUrl": f"/videos/{id_}/master.m3u8?MediaSourceId=ms-{id_}&ApiKey={TOKEN}",
                       "RunTimeTicks": it["RunTimeTicks"], "MediaStreams": []}
            else:
                src = {"Id": "ms-" + id_, "SupportsDirectPlay": True, "RunTimeTicks": it["RunTimeTicks"],
                       "MediaStreams": [{"Type": "Subtitle", "DeliveryMethod": "External",
                                         "DeliveryUrl": f"/Videos/{id_}/ms-{id_}/Subtitles/2/0/Stream.srt"}]}
            return self.ok({"MediaSources": [src], "PlaySessionId": "ps-" + id_})
        if p.startswith("/Sessions/Playing"):
            self.reports.append((p, json.loads(body)))
            return 204, b""
        if p == "/Videos/ActiveEncodings":
            self.deleted.append(q)
            return 204, b""
        if p == "/Sessions/Logout":
            return 204, b""
        return 404, b""

    def apply(self, it):
        it = dict(it)
        if it["Id"] in self.played:
            it["UserData"] = dict(it.get("UserData") or {}, Played=self.played[it["Id"]], PlaybackPositionTicks=0)
        return it

    @staticmethod
    def ok(d):
        return 200, json.dumps(d).encode()
