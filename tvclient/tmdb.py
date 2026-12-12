"""Plaatjes en beschrijvingen van TMDB voor programma's waarvan de gids geen plaatje heeft.

Alleen bij een zekere match: geen plaatje is beter dan een verkeerd plaatje. Bij nieuws, sport en
talkshows telt alleen een Nederlands of Vlaams programma, omdat die titels vaak algemeen zijn. Alles wordt op de Wyse bewaard en ruimt zichzelf op:

  * een programma dat 14 dagen niet meer is uitgezonden of bekeken gaat eruit,
    behalve als er nog een opname van bestaat;
  * de map wordt nooit groter dan MAX_BYTES: daarboven gaan de langst niet gebruikte eruit.

Dit product gebruikt de TMDB API maar is niet goedgekeurd of gecertificeerd door TMDB.
"""
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/"
KEEP_DAYS = 14
MAX_BYTES = 50 * 1024 * 1024
MISS_DAYS = 7                     # "niets gevonden" ook onthouden, maar korter
TIMEOUT = 8
KEY_RE = re.compile(r"^[0-9a-f]{32}$")

# DVB-genres (hoofdgroep): 1 film/drama, 2 nieuws, 3 show/spel, 4 sport, 5 kinderen, 6 muziek, ...
# Nieuws, sport en talkshows hebben vaak algemene titels ("Journaal", "Sportjournaal") die ook in andere
# landen bestaan: daar alleen een Nederlands of Vlaams programma accepteren.
LOCAL_GENRES = {0x2, 0x4, 0x8}
LOCAL_RE = re.compile(r"\b(journaal|nieuws|weerbericht|het weer|sport|nos|rtl|hart van nederland|talkshow|"
                      r"actualiteiten|live)\b")
LOCAL_COUNTRIES = {"NL", "BE"}
SKIP_RE = re.compile(r"\b(teletekst|programma informatie|tv gids|geen uitzending|einde uitzending)\b")


def norm(s):
    """Titel om te vergelijken: kleine letters, geen accenten, leestekens of lidwoorden vooraan."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " en ")
    s = re.sub(r"\([^)]*\)", " ", s)                        # "(2019)" en dergelijke
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"^(de|het|een|the|a|an)\s+", "", s)
    return s


def clean_title(title):
    """Gidstitels hebben vaak extra's: "Film: Titel", "Titel - Afl. 3", "Titel (herh.)"."""
    t = title or ""
    t = re.sub(r"^(film|movie|speelfilm|serie|docu|documentaire)\s*[:\-–]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[\(\[](herh\.?|herhaling|ondertiteld|ot|hd|nieuw|live)[\)\]]\s*$", "", t, flags=re.I)
    t = re.sub(r"\s+[-–:]\s+(afl\.?|aflevering|deel|ep\.?)\s*\d+.*$", "", t, flags=re.I)
    return t.strip()


GENERIC_EP_RE = re.compile(r"^(aflevering|episode|afl\.?|ep\.?)\s*\d+$", re.I)
EP_PATTERNS = (re.compile(r"\bs(\d{1,2})[\s._-]*e(\d{1,3})\b", re.I),          # S03E07, s03.e07, S3 E7
               re.compile(r"\b(\d{1,2})x(\d{1,3})\b"),
               re.compile(r"seizoen\s*(\d{1,2}).{0,12}?(?:aflevering|afl\.?)\s*(\d{1,3})", re.I),
               re.compile(r"season\s*(\d{1,2}).{0,12}?episode\s*(\d{1,3})", re.I))


def template_regex(template):
    """Eigen notatie, bijvoorbeeld 's{S}.e{E}' of 'Seizoen {S} - Afl. {E}', als zoekpatroon.
    {S} is het seizoen, {E} de aflevering; hoofd- en kleine letters maken niet uit. None als hij niet klopt."""
    t = (template or "").strip()
    if t.count("{S}") != 1 or t.count("{E}") != 1:
        return None
    parts = re.split(r"(\{S\}|\{E\})", t)
    order, rx = [], ""
    for p in parts:
        if p == "{S}":
            rx += r"(\d{1,3})"
            order.append("S")
        elif p == "{E}":
            rx += r"(\d{1,4})"
            order.append("E")
        else:                                       # letterlijke tekst; spaties mogen er ook niet of dubbel zijn
            rx += re.sub(r"(\\s\*)+", r"\\s*", "".join(r"\s*" if ch.isspace() else re.escape(ch) for ch in p))
    try:
        return re.compile(rx, re.I), order
    except re.error:
        return None


def episode_numbers(ev, template=""):
    """(seizoen, aflevering) uit de gids, of (0, 0). Eerst de losse velden, dan een eigen notatie als die is
    ingesteld, dan de bekende vormen zoals 'S03E07', 's03.e07', '3x07' en 'seizoen 3, aflevering 7'."""
    if ev.season and ev.epnum:
        return ev.season, ev.epnum
    texts = (ev.episode, ev.subtitle, ev.title, getattr(ev, "summary", ""))
    own = template_regex(template) if template else None
    if own:
        rx, order = own
        for text in texts:
            m = rx.search(text or "")
            if m:
                vals = dict(zip(order, (int(g) for g in m.groups())))
                return vals["S"], vals["E"]
    for text in texts:
        for rx in EP_PATTERNS:
            m = rx.search(text or "")
            if m:
                return int(m.group(1)), int(m.group(2))
    return 0, 0


def shrink(data, width=780):
    """Beelden van een aflevering zijn soms groot: verkleinen tot wat het scherm nodig heeft."""
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width <= width:
            return data
        im.thumbnail((width, width * 2))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return out.getvalue()
    except Exception:
        return data


def majors(ev):
    out = set()
    for g in ev.genre or []:
        try:
            out.add((int(g) >> 4) & 0xF)
        except (TypeError, ValueError):
            pass
    return out


def local_only(ev):
    """Nieuws, sport en talkshows: alleen een Nederlands of Vlaams programma telt als match."""
    if 0x1 in majors(ev):
        return False
    return bool(majors(ev) & LOCAL_GENRES) or bool(LOCAL_RE.search(norm(clean_title(ev.title))))


def kind_for(ev):
    """'movie', 'tv' of None (niet opzoeken)."""
    title = norm(clean_title(ev.title))
    if not title or title == "geen informatie" or SKIP_RE.search(title):
        return None
    major = majors(ev)
    if ev.season or ev.epnum or ev.episode:
        return "tv"
    if 0x1 in major and (ev.stop - ev.start) >= 70 * 60:
        return "movie"                                       # lange film/drama zonder afleveringen
    return "tv"


def pick(results, title, year, kind, local=False):
    """Het ene zekere resultaat, of None. Titel moet (genormaliseerd) gelijk zijn; bij meerdere
    kandidaten moet het jaartal de doorslag geven. local: alleen Nederlandse of Vlaamse programma's."""
    want = norm(title)
    if not want:
        return None
    if local:
        results = [r for r in results if set(r.get("origin_country") or []) & LOCAL_COUNTRIES
                   or r.get("original_language") == "nl"]
    date_key = "release_date" if kind == "movie" else "first_air_date"
    name_keys = ("title", "original_title") if kind == "movie" else ("name", "original_name")
    same = [r for r in results if any(norm(r.get(k)) == want for k in name_keys)]
    if not same:
        return None

    def ry(r):
        try:
            return int((r.get(date_key) or "0")[:4])
        except ValueError:
            return 0
    if year:
        close = [r for r in same if ry(r) and abs(ry(r) - year) <= 1]
        if kind == "movie":
            same = close                                     # films: jaartal moet kloppen als we het weten
        elif close:
            same = close                                     # series: jaar van de aflevering ≠ start serie
    if len(same) != 1:
        return None
    r = same[0]
    if not (r.get("backdrop_path") or r.get("poster_path")):
        return None
    return r


class Tmdb:
    def __init__(self, key, folder, opener=None, ep_format=""):
        self.ep_format = ep_format
        self.key = (key or "").strip()
        self.folder = folder
        self.opener = opener or self._http
        self.lock = threading.Lock()
        os.makedirs(os.path.join(folder, "img"), exist_ok=True)
        self.index_path = os.path.join(folder, "index.json")
        try:
            with open(self.index_path) as f:
                self.index = json.load(f)
        except (OSError, ValueError):
            self.index = {}

    # -- netwerk --------------------------------------------------------------------------------
    def _http(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": "Wysevision", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()

    def _api(self, path, **params):
        params.update(api_key=self.key, language="nl-NL")
        return json.loads(self.opener(f"{API}{path}?{urllib.parse.urlencode(params)}"))

    def check_key(self):
        """True als de sleutel werkt (instellingen: 'Sleutel testen')."""
        try:
            self._api("/configuration")
            return True
        except Exception:
            return False

    # -- opzoeken -------------------------------------------------------------------------------
    @staticmethod
    def cache_key(ev):
        return norm(clean_title(ev.title)) + "|" + (str(ev.year) if ev.year else "")

    def lookup(self, ev, now=None):
        """{"img": pad-naar-jpg, "text": beschrijving, "title": ..., "ep_name": ...} of None.
        Blokkeert: altijd via _bg. Bij een serie met seizoen en aflevering in de gids komt het beeld en de
        tekst van die aflevering; lukt dat niet, dan die van de serie."""
        now = now or time.time()
        show = self._show(ev, now)
        if show is None:
            return None
        out = self._out(show)
        s, e = episode_numbers(ev, self.ep_format)
        if show.get("kind") == "tv" and s and e:
            ep = self._episode(show, s, e, ev, now)
            if ep:
                if ep.get("file") and os.path.exists(self._img(ep)):
                    out["img"] = self._img(ep)
                out["text"] = ep.get("text") or out["text"]
                out["ep_name"] = ep.get("name", "")
                out["episode"] = (s, e)
        return out

    def _show(self, ev, now):
        kind = kind_for(ev)
        if not kind or not self.key:
            return None
        ck = self.cache_key(ev)
        with self.lock:
            hit = self.index.get(ck)
            if hit:
                hit["used"] = now
                hit["aired"] = max(hit.get("aired", 0), ev.start)
                if hit.get("miss"):
                    if now - hit.get("at", 0) < MISS_DAYS * 86400:
                        return None
                elif os.path.exists(self._img(hit)):
                    return hit
        title = clean_title(ev.title)
        local = local_only(ev)
        res = self._search(kind, title, ev.year, local)
        if res is None and kind == "movie":                 # film die eigenlijk een serie-uitzending is
            kind = "tv"
            res = self._search(kind, title, ev.year, local)
        if res is None:
            self._store(ck, {"miss": True, "at": now, "used": now, "aired": ev.start})
            return None
        path = res.get("backdrop_path") or res.get("poster_path")
        size = "w780" if res.get("backdrop_path") else "w342"
        data = self.opener(IMG + size + path)
        entry = {"id": res["id"], "kind": kind, "title": res.get("title") or res.get("name") or title,
                 "text": (res.get("overview") or "").strip(), "file": f"{kind}-{res['id']}.jpg",
                 "at": now, "used": now, "aired": ev.start}
        with open(self._img(entry), "wb") as f:
            f.write(data)
        entry["bytes"] = len(data)                            # onthouden: het menu hoeft niets na te meten
        self._store(ck, entry)
        return entry

    def _episode(self, show, s, e, ev, now):
        """Een aflevering: eigen beeld (still), naam en beschrijving. None als TMDB hem niet kent."""
        ck = self.cache_key(ev) + f"#s{s}e{e}"
        with self.lock:
            hit = self.index.get(ck)
            if hit:
                hit["used"] = now
                hit["aired"] = max(hit.get("aired", 0), ev.start)
                if hit.get("miss"):
                    if now - hit.get("at", 0) < MISS_DAYS * 86400:
                        return None
                elif not hit.get("file") or os.path.exists(self._img(hit)):
                    return hit
        try:
            ep = self._api(f"/tv/{show['id']}/season/{s}/episode/{e}")
        except Exception as err:
            if getattr(err, "code", None) == 404:            # seizoen of aflevering bestaat niet bij TMDB
                self._store(ck, {"miss": True, "at": now, "used": now, "aired": ev.start})
                return None
            raise
        name = (ep.get("name") or "").strip()
        if GENERIC_EP_RE.match(name):                        # "Aflevering 7" zegt niets
            name = ""
        entry = {"id": show["id"], "kind": "ep", "name": name, "text": (ep.get("overview") or "").strip(),
                 "at": now, "used": now, "aired": ev.start}
        if ep.get("still_path"):
            data = self.opener(IMG + "w780" + ep["still_path"])
            data = shrink(data)
            entry["file"] = f"ep-{show['id']}-s{s}e{e}.jpg"
            with open(self._img(entry), "wb") as f:
                f.write(data)
            entry["bytes"] = len(data)
        self._store(ck, entry)
        return entry

    def _search(self, kind, title, year, local=False):
        params = {"query": title, "include_adult": "false"}
        if kind == "movie" and year:
            params["year"] = year
        res = self._api(f"/search/{kind}", **params).get("results") or []
        r = pick(res, title, year, kind, local)
        if r is None and kind == "movie" and year:          # jaartal in de gids kan net naast zitten
            res = self._api(f"/search/{kind}", query=title, include_adult="false").get("results") or []
            r = pick(res, title, year, kind, local)
        return r

    def _img(self, entry):
        return os.path.join(self.folder, "img", entry.get("file") or "-")

    def _out(self, e):
        return {"img": self._img(e), "text": e.get("text", ""), "title": e.get("title", ""), "id": e.get("id"),
                "ep_name": "", "episode": None}

    def _store(self, ck, entry):
        with self.lock:
            self.index[ck] = entry
            self._save()

    def _save(self):
        tmp = self.index_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.index, f)
        os.replace(tmp, self.index_path)

    # -- opruimen -------------------------------------------------------------------------------
    def cleanup(self, keep_titles=(), now=None, max_bytes=MAX_BYTES):
        """Oud spul weg. keep_titles: titels van bestaande opnames, die blijven altijd."""
        now = now or time.time()
        keep = {norm(clean_title(t)) for t in keep_titles}
        removed = 0
        with self.lock:
            for ck, e in list(self.index.items()):
                title = ck.split("|", 1)[0]
                last = max(e.get("aired", 0), e.get("used", 0))
                if title in keep and not e.get("miss"):
                    continue
                limit = MISS_DAYS if e.get("miss") else KEEP_DAYS
                if now - last > limit * 86400:
                    del self.index[ck]
                    removed += 1
            # te groot: langst niet gebruikt eerst (opnames het laatst)
            live = [(ck, e) for ck, e in self.index.items() if not e.get("miss") and e.get("file")]
            sizes = {ck: self._size(e) for ck, e in live}
            total = sum(sizes.values())
            if total > max_bytes:
                order = sorted(live, key=lambda x: (x[0].split("|", 1)[0] in keep, x[1].get("used", 0)))
                for ck, e in order:
                    if total <= max_bytes * 0.8:             # een beetje lucht, niet elke keer opnieuw
                        break
                    total -= sizes[ck]
                    del self.index[ck]
                    removed += 1
            # afleveringen hangen aan hun serie: zonder serie geen aflevering
            shows = {ck.split("#", 1)[0] for ck in self.index if "#" not in ck}
            for ck in [ck for ck in self.index if "#" in ck and ck.split("#", 1)[0] not in shows]:
                del self.index[ck]
                removed += 1
            used_files = {e.get("file") for e in self.index.values() if not e.get("miss")}
            img_dir = os.path.join(self.folder, "img")
            for name in os.listdir(img_dir):
                if name not in used_files:
                    try:
                        os.remove(os.path.join(img_dir, name))
                    except OSError:
                        pass
            self._save()
        return removed

    def _size(self, e):
        if "bytes" in e:
            return e["bytes"]
        try:
            return os.path.getsize(self._img(e))
        except OSError:
            return 0

    def usage(self):
        with self.lock:
            items = [e for e in self.index.values() if not e.get("miss") and e.get("kind") != "ep"]
            files = [e for e in self.index.values() if not e.get("miss") and e.get("file")]
            return len(items), sum(self._size(e) for e in files)

    def clear(self):
        with self.lock:
            self.index = {}
            img_dir = os.path.join(self.folder, "img")
            for name in os.listdir(img_dir):
                try:
                    os.remove(os.path.join(img_dir, name))
                except OSError:
                    pass
            self._save()
