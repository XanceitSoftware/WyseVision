"""Cd-speler: audio-cd's afspelen met een USB-cd/dvd-speler.

De Wyse leest de inhoudsopgave van de schijf (ioctl's van Linux), rekent daar de disc-ID van MusicBrainz
uit en zoekt album, artiest, nummers en hoes op bij MusicBrainz en de Cover Art Archive. Lukt dat niet, dan
de CD-Text van de schijf zelf (cd-info), en anders "Nummer 1, 2, 3…".

Afspelen gaat met mpv (cdda://): de hele schijf in één keer, dus zonder stilte tussen de nummers.
Welk nummer speelt, volgt uit de afspeelpositie en de inhoudsopgave.
"""
import base64
import fcntl
import glob
import hashlib
import io
import os
import random
import re
import struct
import subprocess
import threading
import time

from .apps import mpv_quote

# ioctl's uit linux/cdrom.h
CDROMREADTOCHDR, CDROMREADTOCENTRY, CDROMEJECT = 0x5305, 0x5306, 0x5309
CDROM_DRIVE_STATUS, CDROM_DISC_STATUS, CDROM_LOCKDOOR = 0x5326, 0x5327, 0x5329
CDS_NO_DISC, CDS_TRAY_OPEN, CDS_DRIVE_NOT_READY, CDS_DISC_OK = 1, 2, 3, 4
CDS_AUDIO, CDS_MIXED = 100, 105
CDROM_LBA, CDROM_LEADOUT, CDROM_DATA_TRACK = 0x01, 0xAA, 0x04
FRAMES = 75                        # sectoren per seconde
MB = "https://musicbrainz.org/ws/2"
CAA = "https://coverartarchive.org/release/{}/front-500"
REPEATS = ("uit", "album", "nummer")


# ---------------------------------------------------------------- de schijf
def drives():
    return sorted(glob.glob("/dev/sr[0-9]*"))


def _open(path):
    return os.open(path, os.O_RDONLY | os.O_NONBLOCK)


def status(path):
    """'none' (geen schijf), 'open' (lade open), 'busy', 'audio' of 'data'."""
    try:
        fd = _open(path)
    except OSError:
        return "none"
    try:
        st = fcntl.ioctl(fd, CDROM_DRIVE_STATUS, 0)
        if st == CDS_TRAY_OPEN:
            return "open"
        if st == CDS_DRIVE_NOT_READY:
            return "busy"
        if st != CDS_DISC_OK:
            return "none"
        disc = fcntl.ioctl(fd, CDROM_DISC_STATUS, 0)
        return "audio" if disc in (CDS_AUDIO, CDS_MIXED) else "data"
    except OSError:
        return "none"
    finally:
        os.close(fd)


def read_toc(path):
    """Inhoudsopgave: {"first", "last", "offsets": [LBA+150 per audionummer], "leadout": LBA+150}."""
    fd = _open(path)
    try:
        hdr = fcntl.ioctl(fd, CDROMREADTOCHDR, b"\0\0")
        first, last = hdr[0], hdr[1]
        entries = {}
        for t in list(range(first, last + 1)) + [CDROM_LEADOUT]:
            buf = struct.pack("BBBxixxxx", t, 0, CDROM_LBA, 0)
            out = fcntl.ioctl(fd, CDROMREADTOCENTRY, buf)
            trk, adr_ctrl, _fmt, lba = struct.unpack("BBBxixxxx", out)[:4]
            entries[t] = (lba, bool((adr_ctrl >> 4) & CDROM_DATA_TRACK))   # cdte_ctrl: bovenste 4 bits
    finally:
        os.close(fd)
    return toc_from_entries(first, last, entries)


def toc_from_entries(first, last, entries):
    """Enhanced cd's hebben een datanummer aan het eind: dat telt niet mee (zoals bij MusicBrainz)."""
    leadout = entries[CDROM_LEADOUT][0]
    while last > first and entries[last][1]:
        leadout = entries[last][0] - 11400          # tweede sessie overslaan
        last -= 1
    return {"first": first, "last": last, "offsets": [entries[t][0] + 150 for t in range(first, last + 1)],
            "leadout": leadout + 150}


def disc_id(toc):
    """Disc-ID van MusicBrainz (zie musicbrainz.org/doc/Disc_ID_Calculation)."""
    s = "%02X%02X%08X" % (toc["first"], toc["last"], toc["leadout"])
    offs = list(toc["offsets"]) + [0] * (99 - len(toc["offsets"]))
    s += "".join("%08X" % o for o in offs[:99])
    b = base64.b64encode(hashlib.sha1(s.encode("ascii")).digest()).decode()
    return b.replace("+", ".").replace("/", "_").replace("=", "-")


def toc_string(toc):
    return " ".join(str(x) for x in [toc["first"], toc["last"], toc["leadout"]] + list(toc["offsets"]))


def track_times(toc):
    """[(begin, lengte)] in seconden, gerekend vanaf het begin van nummer 1 (zo telt mpv ook)."""
    offs = list(toc["offsets"]) + [toc["leadout"]]
    base = offs[0]
    return [((offs[i] - base) / FRAMES, (offs[i + 1] - offs[i]) / FRAMES) for i in range(len(offs) - 1)]


def eject(path):
    fd = _open(path)
    try:
        try:
            fcntl.ioctl(fd, CDROM_LOCKDOOR, 0)
        except OSError:
            pass
        fcntl.ioctl(fd, CDROMEJECT, 0)
    finally:
        os.close(fd)


# ---------------------------------------------------------------- titels opzoeken
def credit(ac):
    return "".join((a.get("name") or "") + (a.get("joinphrase") or "") for a in ac or []).strip()


def parse_mb(data, did, n):
    """Het best passende album uit een antwoord van MusicBrainz, of None."""
    best = None
    for rel in data.get("releases") or []:
        for medium in rel.get("media") or []:
            discs = {d.get("id") for d in medium.get("discs") or []}
            tracks = medium.get("tracks") or []
            if did in discs or len(tracks) == n:
                score = (did in discs, rel.get("country") in ("NL", "BE", "XE", "XW"), bool(rel.get("date")))
                if best is None or score > best[0]:
                    best = (score, rel, medium)
    if not best:
        return None
    _, rel, medium = best
    album_artist = credit(rel.get("artist-credit"))
    tracks = []
    for t in medium.get("tracks") or []:
        artist = credit(t.get("artist-credit")) or album_artist
        tracks.append({"title": t.get("title") or "", "artist": artist if artist != album_artist else ""})
    return {"title": rel.get("title") or "", "artist": album_artist, "year": (rel.get("date") or "")[:4],
            "mbid": rel.get("id"), "tracks": tracks, "source": "MusicBrainz"}


def lookup_mb(toc, get):
    """get(url, params) -> (status, json). Eén vraag: disc-ID, met de inhoudsopgave voor 'ongeveer gelijk'."""
    did = disc_id(toc)
    status_code, data = get(f"{MB}/discid/{did}", {"toc": toc_string(toc), "inc": "recordings+artist-credits",
                                                   "fmt": "json", "cdstubs": "no"})
    if status_code != 200 or not isinstance(data, dict):
        return None
    return parse_mb(data, did, len(toc["offsets"]))


def parse_cdtext(text, n):
    """Uitvoer van cd-info: blokken 'CD-TEXT for Disc:' en 'CD-TEXT for Track  3:' met TITLE en PERFORMER."""
    disc, tracks, cur = {}, {}, None
    for line in text.splitlines():
        m = re.match(r"\s*CD-TEXT for (Disc|Track\s+(\d+)):", line)
        if m:
            cur = disc if m.group(1) == "Disc" else tracks.setdefault(int(m.group(2)), {})
            continue
        m = re.match(r"\s*(TITLE|PERFORMER):\s*(.*?)\s*$", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2)
    if not disc.get("TITLE") and not tracks:
        return None
    artist = disc.get("PERFORMER", "")
    return {"title": disc.get("TITLE", "Audio-cd"), "artist": artist, "year": "", "mbid": None,
            "tracks": [{"title": tracks.get(i, {}).get("TITLE") or f"Nummer {i}",
                        "artist": "" if tracks.get(i, {}).get("PERFORMER", artist) == artist
                        else tracks[i]["PERFORMER"]} for i in range(1, n + 1)],
            "source": "CD-Text"}


def lookup_cdtext(path, n):
    try:
        out = subprocess.run(["cd-info", "--no-header", "--no-device-info", "--no-cddb", "--no-vcd", "-C", path],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_cdtext(out, n)


def plain_album(n):
    return {"title": "Audio-cd", "artist": "", "year": "", "mbid": None,
            "tracks": [{"title": f"Nummer {i}", "artist": ""} for i in range(1, n + 1)], "source": ""}


def mmss(sec):
    sec = max(0, int(sec))
    return f"{sec // 60}:{sec % 60:02d}"


# ---------------------------------------------------------------- de lade in de gaten houden
class Watcher(threading.Thread):
    """Kijkt elke 2 s of er een schijf in een cd-speler zit; stuurt ("cd-state", {...}) bij een verandering."""

    def __init__(self, events, interval=2.0):
        super().__init__(daemon=True)
        self.events, self.interval = events, interval
        self.last = None

    def snapshot(self):
        for path in drives():
            st = status(path)
            if st == "audio":
                try:
                    return {"drive": path, "status": "audio", "toc": read_toc(path)}
                except OSError:
                    return {"drive": path, "status": "busy", "toc": None}
            if st in ("data", "busy", "open"):
                return {"drive": path, "status": st, "toc": None}
        return {"drive": (drives() or [None])[0], "status": "none" if drives() else "nodrive", "toc": None}

    def run(self):
        while True:
            snap = self.snapshot()
            key = (snap["drive"], snap["status"], snap["toc"] and disc_id(snap["toc"]))
            if key != self.last:
                self.last = key
                self.events.put(("cd-state", snap))
            time.sleep(self.interval)


# ---------------------------------------------------------------- de app
class CdMixin:
    def _init_cd(self):
        self.cd = {"drive": None, "status": "nodrive", "toc": None, "id": None, "album": None, "lookup": "",
                   "sel": 0, "cover": None}
        self.cd_on = False
        self.cd_track = 0
        self.cd_expect = None          # nummer waar we zelf naartoe sprongen
        self.cd_shuffle = False
        self.cd_order = []
        self.cd_repeat = "uit"
        self.cd_offer = 0
        self.cd_watcher = None
        self.cd_paused = False

    def cd_start_watcher(self):
        if self.cd_watcher is None:
            self.cd_watcher = Watcher(self.events)
            self.cd_watcher.start()

    def cd_get(self, url, params):
        import requests
        from .settings import _read_version
        r = requests.get(url, params=params, timeout=10, headers={
            "User-Agent": f"Wysevision/{_read_version()} ( https://github.com/XanceitSoftware/WyseVision )",
            "Accept": "application/json"})
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else None)

    def cd_cover_fetch(self, mbid):
        import requests
        from PIL import Image
        r = requests.get(CAA.format(mbid), timeout=15)
        r.raise_for_status()
        return mbid, Image.open(io.BytesIO(r.content)).convert("RGB")

    # -- gebeurtenissen ------------------------------------------------------------------------
    def handle_cd(self, kind, data):
        if not kind.startswith("cd-"):
            return False
        c = self.cd
        if kind == "cd-state":
            new_id = disc_id(data["toc"]) if data.get("toc") else None
            had = c["id"]
            c.update(drive=data["drive"], status=data["status"], toc=data["toc"])
            if new_id != had:
                c.update(id=new_id, album=None, cover=None, sel=0, lookup="")
                if self.cd_on:
                    self.cd_stop(resume_tv=True)
                    self.flash("Cd verwijderd", seconds=2)
                if new_id:
                    self.cd_lookup()
                    if self.overlay != "cd" and not self.standby:
                        self.cd_offer = time.time()
                        n = len(data["toc"]["offsets"])
                        self.notice("cd", "Cd geplaatst", f"{n} nummers · OK om af te spelen", seconds=12)
        elif kind == "cd-album":
            did, album = data
            if did == c["id"]:
                c["album"], c["lookup"] = album, "klaar"
                if album.get("mbid"):
                    mbid = album["mbid"]
                    self._bg(lambda: self.cd_cover_fetch(mbid), "cd-cover")
                if self.cd_offer and self.notices:
                    for n in self.notices:
                        if n["kind"] == "cd":
                            n["title"] = album["title"] + (" · " + album["artist"] if album["artist"] else "")
        elif kind == "cd-cover":
            mbid, img = data
            if c["album"] and c["album"].get("mbid") == mbid:
                c["cover"] = img
                if self.painter is not None:
                    self.painter.cd_cover = img
        elif kind == "cd-ejected-error":
            self.flash("Uitwerpen lukt niet", "Druk op de knop van de cd-speler zelf", seconds=3)
        self.dirty = True
        return True

    def cd_lookup(self):
        c = self.cd
        toc, path, did = c["toc"], c["drive"], c["id"]
        n = len(toc["offsets"])
        c["lookup"] = "zoeken"
        online = self.settings["cd_lookup"]

        def run():
            album = None
            if online:
                try:
                    album = lookup_mb(toc, self.cd_get)
                except Exception:
                    album = None
            album = album or lookup_cdtext(path, n) or plain_album(n)
            if len(album["tracks"]) < n:                       # nooit minder titels dan nummers
                album["tracks"] += plain_album(n)["tracks"][len(album["tracks"]):]
            return did, album
        self._bg(run, "cd-album")

    # -- openen en afspelen -------------------------------------------------------------------
    def open_cd(self):
        self.close_overlay()
        self.overlay = "cd"
        self.cd_offer = 0
        if self.painter is not None:
            self.painter.cd_cover = self.cd["cover"]
        self.dirty = True

    def cd_times(self):
        return track_times(self.cd["toc"]) if self.cd["toc"] else []

    def cd_play(self, idx=0):
        c = self.cd
        if not c["toc"] or c["status"] != "audio":
            return
        times = self.cd_times()
        idx = max(0, min(len(times) - 1, idx))
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        if self.sp_on:
            self.spotify_leave(resume_tv=False)
        if self.ap_on:
            self.airplay_leave(resume_tv=False)
        self.ir_on = False
        if self.cd_shuffle and (not self.cd_order or idx not in self.cd_order):
            self.cd_new_order(idx)
        self.cd_track = idx
        self.cd_expect = idx
        start = times[idx][0]
        if self.cd_on:
            self.player.set("pause", False)
            self.player.seek(start, "absolute")
        else:
            self.cd_on = True
            self.reset_playback()
            opts = ["cdrom-device=" + mpv_quote(c["drive"]), "cache=no"]
            if start:
                opts.append("start=" + str(round(start, 2)))
            self.player.set("pause", False)
            self.player.play("cdda://", ",".join(opts), getattr(self, "mpv_scale", True))
        self.cd_paused = False
        self.paused = False
        self.pos = start
        self.dirty = True

    def cd_new_order(self, first):
        n = len(self.cd_times())
        rest = [i for i in range(n) if i != first]
        random.shuffle(rest)
        self.cd_order = [first] + rest

    def cd_next_index(self, cur, natural=False):
        n = len(self.cd_times())
        if natural and self.cd_repeat == "nummer":
            return cur
        if self.cd_shuffle and self.cd_order:
            i = self.cd_order.index(cur) if cur in self.cd_order else -1
            if i + 1 < len(self.cd_order):
                return self.cd_order[i + 1]
            return self.cd_order[0] if self.cd_repeat == "album" else None
        if cur + 1 < n:
            return cur + 1
        return 0 if self.cd_repeat == "album" else None

    def cd_stop(self, resume_tv=True):
        if not self.cd_on:
            return
        self.cd_on = False
        self.cd_paused = False
        self.paused = False
        if resume_tv:
            target = self.last.get(self.svc) or self.current
            self.current = None
            if target and self.chan(target):
                self.tune(target, show_info=False)
            elif self.player:
                self.player.command("stop")
        elif self.player:
            self.player.command("stop")
        self.dirty = True

    def cd_eject(self):
        c = self.cd
        if not c["drive"]:
            return
        self.cd_stop(resume_tv=False)
        path = c["drive"]
        self._bg(lambda: eject(path), "cd-ejected")
        self.flash("Cd wordt uitgeworpen", seconds=2)

    def cd_toggle_pause(self):
        if not self.cd_on:
            return self.cd_play(self.cd["sel"])
        self.cd_paused = not self.cd_paused
        self.paused = self.cd_paused
        self.player.set("pause", self.cd_paused)

    def cd_current(self):
        """Welk nummer speelt er volgens de afspeelpositie?"""
        times = self.cd_times()
        pos = self.pos or 0
        idx = 0
        for i, (start, _) in enumerate(times):
            if pos + 0.25 >= start:
                idx = i
        return idx

    def cd_tick(self, t):
        if not self.cd_on:
            return
        self.poll_position()
        now = self.cd_current()
        if self.cd_expect is not None:
            if now == self.cd_expect:
                self.cd_expect = None
            return
        if now != self.cd_track:
            natural = now == self.cd_track + 1
            if natural and (self.cd_shuffle or self.cd_repeat == "nummer"):
                nxt = self.cd_next_index(self.cd_track, natural=True)
                if nxt is None:
                    self.cd_stop(resume_tv=False)
                    self.flash("Cd afgelopen", seconds=3)
                    return
                if nxt != now:
                    return self.cd_play(nxt)
            self.cd_track = now
            self.dirty = True

    def cd_end_file(self, reason):
        """mpv is aan het eind van de schijf (of kon hem niet lezen)."""
        if reason == "error":
            self.cd_on = False
            self.flash("Cd kan niet worden gelezen", "Is de schijf schoon en zit hij goed?", seconds=4)
            return
        nxt = self.cd_next_index(self.cd_track, natural=True)
        self.cd_on = False
        if nxt is not None and self.cd["status"] == "audio":
            self.cd_play(nxt)
        else:
            self.flash("Cd afgelopen", seconds=3)
        self.dirty = True

    # -- toetsen -------------------------------------------------------------------------------
    def key_cd(self, key):
        c = self.cd
        n = len(self.cd_times())
        self.dirty = True
        if key in ("BACK", "HOME"):
            self.cd_stop(resume_tv=True)
            self.close_overlay()
            return self.open_home() if key == "HOME" else self.open_apps()
        if key == "CD_EJECT":
            return self.cd_eject()
        if not n:
            return
        if key in ("UP", "DOWN"):
            c["sel"] = (c["sel"] + (1 if key == "DOWN" else -1)) % n
        elif key in ("CHUP", "CHDN"):
            c["sel"] = max(0, min(n - 1, c["sel"] + (8 if key == "CHDN" else -8)))
        elif key == "OK":
            if self.cd_on and c["sel"] == self.cd_track:
                self.cd_toggle_pause()
            else:
                self.cd_play(c["sel"])
        elif key in ("PLAYPAUSE", "PLAY", "PAUSE"):
            self.cd_toggle_pause()
        elif key in ("RIGHT", "NEXT"):
            if self.cd_on:
                nxt = self.cd_next_index(self.cd_track)
                if nxt is not None:
                    self.cd_play(nxt)
                    c["sel"] = nxt
        elif key in ("LEFT", "PREV"):
            if self.cd_on:
                start = self.cd_times()[self.cd_track][0]
                if (self.pos or 0) - start > 3 or self.cd_track == 0:
                    self.cd_play(self.cd_track)
                else:
                    self.cd_play(self.cd_track - 1)
                    c["sel"] = self.cd_track
        elif key in ("FF", "REW") and self.cd_on:
            self.player.seek(10 if key == "FF" else -10, "relative")
        elif key == "CD_SHUFFLE":
            self.cd_shuffle = not self.cd_shuffle
            if self.cd_shuffle:
                self.cd_new_order(self.cd_track if self.cd_on else c["sel"])
            self.flash("Willekeurig aan" if self.cd_shuffle else "Willekeurig uit", seconds=1.5)
        elif key == "CD_REPEAT":
            self.cd_repeat = REPEATS[(REPEATS.index(self.cd_repeat) + 1) % len(REPEATS)]
            self.flash({"uit": "Herhalen uit", "album": "Hele cd herhalen", "nummer": "Dit nummer herhalen"}
                       [self.cd_repeat], seconds=1.5)
        elif key.isdigit():
            i = int(key) - 1 if key != "0" else 9
            if 0 <= i < n:
                c["sel"] = i
                self.cd_play(i)

    # -- beeldmodel ----------------------------------------------------------------------------
    def _vm_cd(self):
        c = self.cd
        base = {"status": c["status"], "lookup": c["lookup"], "shuffle": self.cd_shuffle, "repeat": self.cd_repeat,
                "has_cover": c["cover"] is not None, "cover_id": c["id"] or ""}
        if c["status"] != "audio" or not c["toc"]:
            return base
        times = self.cd_times()
        album = c["album"] or plain_album(len(times))
        rows = 8
        top = max(0, min(c["sel"] - rows // 2, len(times) - rows))
        playing = self.cd_track if self.cd_on else None
        pos = (self.pos or 0) - times[self.cd_track][0] if self.cd_on else 0
        tl = times[self.cd_track][1] if times else 0
        base.update(
            title=album["title"], artist=album["artist"], year=album["year"], source=album["source"],
            total=mmss(sum(x[1] for x in times)), count=len(times),
            tracks=[{"n": i + 1, "title": album["tracks"][i]["title"], "artist": album["tracks"][i]["artist"],
                     "len": mmss(times[i][1]), "sel": i == c["sel"], "playing": i == playing}
                    for i in range(top, min(len(times), top + rows))],
            on=self.cd_on, paused=self.cd_paused,
            now=album["tracks"][self.cd_track]["title"] if self.cd_on else "",
            pos=mmss(pos), len=mmss(tl), pct=round(max(0, min(1, pos / tl)), 3) if tl and self.cd_on else 0)
        return base
