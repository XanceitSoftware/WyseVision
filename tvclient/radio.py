"""Radio: hoesjes bij het nummer dat speelt, sfeerkleur en eerder gedraaide nummers."""
import colorsys
import hashlib
import io
import os
import queue
import re
import threading
import time

import requests
from PIL import Image

JUNK = re.compile(r"(reclame|commercial|advert|jingle|nieuws|news|^\s*$)", re.I)


def split_song(meta):
    """'Artiest - Titel' → (artiest, titel), of None als het geen nummer lijkt."""
    if not meta:
        return None
    meta = meta.strip().strip("'\"")
    for sep in (" - ", " – ", " — ", " / "):
        if sep in meta:
            artist, title = meta.split(sep, 1)
            artist, title = artist.strip(), title.strip()
            if artist and title and not JUNK.search(meta) and len(meta) < 160:
                return artist, title
    return None


def ambient_color(img):
    """De sprekendste kleur van een plaatje (voor de achtergrond), of None."""
    small = img.convert("RGBA").resize((24, 24), Image.BILINEAR)
    best, score = None, 0.0
    buckets = {}
    for r, g, b, a in small.getdata():
        if a < 128:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.25 or v < 0.2:
            continue
        k = int(h * 12)
        tot = buckets.setdefault(k, [0, 0, 0, 0.0])
        w = s * v
        tot[0] += r * w
        tot[1] += g * w
        tot[2] += b * w
        tot[3] += w
    for tot in buckets.values():
        if tot[3] > score:
            score = tot[3]
            best = tuple(int(c / tot[3]) for c in tot[:3])
    return best if score > 4 else None


class Covers:
    """Hoesjes via de zoekdienst van iTunes (gratis, geen sleutel nodig), bewaard op schijf."""

    def __init__(self, cache_dir, events):
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.events = events
        self.mem, self.fitted, self.busy = {}, {}, set()
        self.todo = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()
        self._prune()

    @staticmethod
    def key(artist, title):
        return hashlib.sha1(f"{artist.lower()}|{title.lower()}".encode()).hexdigest()[:20]

    def _path(self, key, ext=".jpg"):
        return os.path.join(self.dir, key + ext)

    def _worker(self):
        while True:
            key, artist, title = self.todo.get()
            try:
                self._fetch(key, artist, title)
            except Exception:
                pass                       # geen netwerk: later opnieuw proberen
            finally:
                self.busy.discard(key)
                self.events.put(("cover", key))
                time.sleep(0.5)            # de zoekdienst netjes behandelen

    def _fetch(self, key, artist, title):
        clean = re.sub(r"\s*[\(\[].*?[\)\]]", "", title)   # (Radio Edit), [Live] e.d.
        r = requests.get("https://itunes.apple.com/search", timeout=8,
                         params={"term": f"{artist} {clean}", "entity": "song", "limit": 5, "country": "NL"})
        r.raise_for_status()
        results = r.json().get("results") or []
        first = artist.lower().split(" feat")[0].split(" ft.")[0].split(" & ")[0].strip()
        pick = next((x for x in results if first[:12] in (x.get("artistName") or "").lower()), None)
        if not pick or not pick.get("artworkUrl100"):
            open(self._path(key, ".none"), "w").close()
            return
        url = pick["artworkUrl100"].replace("100x100bb", "600x600bb")
        img = requests.get(url, timeout=10)
        img.raise_for_status()
        Image.open(io.BytesIO(img.content)).convert("RGB").save(self._path(key), quality=88)

    def ready(self, artist, title):
        """Sleutel als het hoesje er is; anders None (en het wordt opgezocht)."""
        key = self.key(artist, title)
        if key in self.mem or os.path.exists(self._path(key)):
            return key
        if os.path.exists(self._path(key, ".none")) or key in self.busy:
            return None
        self.busy.add(key)
        self.todo.put((key, artist, title))
        return None

    def image(self, key):
        if key not in self.mem:
            try:
                self.mem[key] = Image.open(self._path(key)).convert("RGBA")
            except OSError:
                return None
            if len(self.mem) > 30:
                self.mem.pop(next(iter(self.mem)))
        return self.mem[key]

    def get(self, key, size):
        k = (key, size)
        if k not in self.fitted:
            img = self.image(key)
            if img is None:
                return None
            if len(self.fitted) > 30:
                self.fitted.pop(next(iter(self.fitted)))
            self.fitted[k] = img.resize((size, size), Image.LANCZOS)
        return self.fitted[k]

    def _prune(self, keep=800):
        try:
            files = sorted((os.path.getmtime(os.path.join(self.dir, f)), f) for f in os.listdir(self.dir))
            for _, f in files[:-keep]:
                os.unlink(os.path.join(self.dir, f))
        except OSError:
            pass
