"""Zenderlogo's: ophalen bij tvheadend, op schijf bewaren, passend maken."""
import hashlib
import io
import os
import queue
import threading

from PIL import Image


class Icons:
    def __init__(self, tvh, cache_dir, events):
        self.tvh = tvh
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.events = events
        self.urls = {}       # uuid -> icon-pad
        self.base = {}       # uuid -> bijgesneden Image (RGBA) of None
        self.fitted = {}     # (uuid, w, h) -> Image
        self.todo = queue.Queue()
        self.busy = set()
        threading.Thread(target=self._worker, daemon=True).start()

    def set_channels(self, channels):
        new = {c.uuid: c.icon for c in channels if c.icon}
        if new != self.urls:
            self.urls = new
            self.base.clear()
            self.fitted.clear()

    def _file(self, uuid):
        h = hashlib.sha1(self.urls.get(uuid, "").encode()).hexdigest()[:10]
        return os.path.join(self.dir, f"{uuid}-{h}.png")

    def _load(self, uuid):
        if uuid in self.base:
            return self.base[uuid]
        if uuid not in self.urls:
            return None
        path = self._file(uuid)
        if os.path.exists(path):
            try:
                img = Image.open(path).convert("RGBA")
                bbox = img.getchannel("A").getbbox()
                self.base[uuid] = img.crop(bbox) if bbox else None
                return self.base[uuid]
            except OSError:
                os.unlink(path)
        if uuid not in self.busy:
            self.busy.add(uuid)
            self.todo.put(uuid)
        return None

    def _worker(self):
        while True:
            uuid = self.todo.get()
            try:
                data = self.tvh.fetch_icon(self.urls[uuid])
                img = Image.open(io.BytesIO(data)).convert("RGBA")
                img.thumbnail((400, 400))
                img.save(self._file(uuid))
                self.events.put(("icon", uuid))
            except Exception:
                self.base[uuid] = None      # geen logo; niet opnieuw proberen
            finally:
                self.busy.discard(uuid)

    def get(self, uuid, w, h):
        """Logo passend in w x h pixels, of None."""
        key = (uuid, w, h)
        if key in self.fitted:
            return self.fitted[key]
        img = self._load(uuid)
        if img is None:
            return None
        k = min(w / img.width, h / img.height)
        out = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
        self.fitted[key] = out
        return out
