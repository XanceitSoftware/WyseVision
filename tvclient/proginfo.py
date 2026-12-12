"""Programma-info: een volledig scherm over één programma (twee keer Info)."""
import io
import os
import time

from PIL import Image

GENRES = {0x1: "Film · drama", 0x2: "Nieuws · actualiteiten", 0x3: "Show · spel", 0x4: "Sport",
          0x5: "Kinderen · jeugd", 0x6: "Muziek", 0x7: "Kunst · cultuur", 0x8: "Maatschappij",
          0x9: "Educatie · wetenschap", 0xA: "Vrije tijd", 0xB: "Bijzonder"}
DAYS = ["ma", "di", "wo", "do", "vr", "za", "zo"]


def when(ts, now):
    lt, ln = time.localtime(ts), time.localtime(now)
    d = (lt.tm_yday - ln.tm_yday) % 366
    day = {0: "Vandaag", 1: "Morgen", 2: "Overmorgen"}.get(d) or f"{DAYS[lt.tm_wday]} {lt.tm_mday}-{lt.tm_mon}"
    return f"{day} {time.strftime('%H:%M', lt)}"


def genres(ev):
    out = []
    for g in ev.genre or []:
        try:
            name = GENRES.get((int(g) >> 4) & 0xF)
        except (TypeError, ValueError):
            continue
        if name and name not in out:
            out.append(name)
    return out[:2]


class ProgInfoMixin:
    pi = None

    def open_proginfo(self, event, uuid=None, back=None):
        if not event:
            self.flash("Geen programma-informatie", seconds=2)
            return
        if back:
            self.until.pop("infobar", None)      # terug naar de gids: die blijft zoals hij was
        else:
            self.close_overlay()
        self.mg = None
        self.overlay = "pinfo"
        self.pi = {"ev": event, "uuid": uuid or event.channel, "btn": 0, "img": None, "back": back}
        if event.image:
            url = event.image
            self.pi["img_url"] = url
            cache = self.__dict__.setdefault("_pi_imgs", {})
            if url in cache:
                self.pi["img"] = url
            else:
                def fetch():
                    data = self.tvh.fetch_icon(url)
                    img = Image.open(io.BytesIO(data)).convert("RGBA")
                    img.thumbnail((700, 700))
                    return url, img
                self._bg(fetch, "pinfo-img")
        else:
            self.tmdb_for(event)

    def pi_buttons(self):
        ev = self.pi["ev"]
        t = time.time()
        b = []
        live = ev.start <= t < ev.stop
        if live and self.pi["uuid"] != self.current:
            b.append(("watch", "Kijken"))
        if ev.stop > t:
            b.append(("rec", "Opname gepland" if ev.id in self.planned else "Opnemen"))
            b.append(("series", "Hele serie"))
        if ev.start > t + 60:
            b.append(("remind", "Herinnering uit" if str(ev.id) in self.reminders else "Herinnering"))
        b.append(("close", "Sluiten"))
        return b

    def key_pinfo(self, key):
        pi = self.pi
        btns = self.pi_buttons()
        pi["btn"] = min(pi["btn"], len(btns) - 1)
        if key in ("BACK", "INFO"):
            self.pi_close()
        elif key == "LEFT":
            pi["btn"] = (pi["btn"] - 1) % len(btns)
        elif key == "RIGHT":
            pi["btn"] = (pi["btn"] + 1) % len(btns)
        elif key == "REC":
            self.record(pi["ev"])
        elif key == "OK":
            act = btns[pi["btn"]][0]
            ev = pi["ev"]
            if act == "watch":
                self.close_overlay()
                self.tune(pi["uuid"])
            elif act == "rec":
                self.record(ev)
            elif act == "series":
                self.record_series(ev)
            elif act == "remind":
                self.toggle_reminder(ev)
            else:
                self.pi_close()
        elif key in ("CHUP", "CHDN"):
            self.close_overlay()
            self.zap(1 if key == "CHUP" else -1)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)

    def pi_close(self):
        back = self.pi.get("back") if self.pi else None
        if back:
            self.overlay = back
        else:
            self.close_overlay()
        self.dirty = True

    def handle_pinfo(self, kind, data):
        if kind == "pinfo-img":
            url, img = data
            self.__dict__.setdefault("_pi_imgs", {})[url] = img
            if self.painter is not None:
                self.painter.pi_imgs = self._pi_imgs
            if self.pi and self.pi.get("img_url") == url:
                self.pi["img"] = url
                self.dirty = True
            return True
        if kind == "pinfo-img-error":
            return True
        if kind == "pinfo-tmdb":
            ev, res = data
            if res:
                key = res.get("key") or "tmdb:" + str(res["id"])
                cache = self.__dict__.setdefault("_pi_imgs", {})
                cache[key] = res["image"]
                if self.painter is not None:
                    self.painter.pi_imgs = cache
                if self.pi and self.pi["ev"] is ev:
                    self.pi.update(img=key, img_url=key, tmdb=True, tmdb_text=res["text"],
                                   tmdb_ep=res.get("ep_name", ""))
                    self.dirty = True
            return True
        if kind == "pinfo-tmdb-error":
            return True                     # geen internet of foute sleutel: gewoon zonder plaatje
        if kind == "tmdb-test":
            self.flash("TMDB-sleutel werkt" if data else "TMDB-sleutel werkt niet",
                       "" if data else "Controleer de sleutel (API-sleutel, 32 tekens)", seconds=3)
            return True
        if kind in ("tmdb-clean", "tmdb-clean-error"):
            return True
        return False

    # == TMDB ==================================================================================
    def tmdb_client(self):
        """De TMDB-koppeling, of None als die uit staat of er geen sleutel is."""
        key = self.settings["tmdb_key"]
        if not (self.settings["tmdb"] and key):
            return None
        fmt = self.settings["tmdb_ep_format"]
        cur = getattr(self, "_tmdb", None)
        if cur is None or cur.key != key or cur.ep_format != fmt:
            from .tmdb import Tmdb
            cur = self._tmdb = Tmdb(key, os.path.join(self.state_dir, "tmdb"), ep_format=fmt)
        return cur

    def tmdb_ep_example(self):
        """Een programma uit de gids met seizoen/aflevering in de tekst, en wat de Wyse ervan maakt.
        Het menu vraagt dit elk beeld op: hooguit eens per 5 s echt zoeken."""
        fmt = self.settings["tmdb_ep_format"]
        cached = getattr(self, "_ep_example", None)
        if cached and cached[0] == fmt and time.time() - cached[1] < 5:
            return cached[2]
        val = self._tmdb_ep_example(fmt)
        self._ep_example = (fmt, time.time(), val)
        return val

    def _tmdb_ep_example(self, fmt):
        from .tmdb import episode_numbers
        for evs in list((getattr(self, "epg", None) or {}).values())[:80]:
            for ev in evs[:12]:
                raw = ev.episode or ""
                if not raw and not (ev.season and ev.epnum):
                    continue
                s, e = episode_numbers(ev, fmt)
                shown = raw or f"seizoen {ev.season}, aflevering {ev.epnum}"
                return shown, (f"S{s:02d}E{e:02d}" if s and e else "niet herkend")
        return None

    def tmdb_for(self, ev):
        tm = self.tmdb_client()
        if tm is None:
            return

        def fetch():
            res = tm.lookup(ev)
            if not res:
                return ev, None
            img = Image.open(res["img"]).convert("RGBA")
            img.thumbnail((700, 700))
            return ev, {"id": res["id"], "image": img, "text": res["text"], "ep_name": res.get("ep_name", ""),
                        "key": "tmdb:%s:%s" % (res["id"], os.path.basename(res["img"]))}
        self._bg(fetch, "pinfo-tmdb")

    def set_tmdb(self, on):
        self.change_setting("tmdb", on)
        if on and not self.settings["tmdb_key"]:
            self.flash("Nog een TMDB-sleutel nodig", "Vul hem in bij TMDB-sleutel, hieronder", seconds=3)

    def tmdb_test(self):
        key = self.settings["tmdb_key"]
        if not key:
            self.flash("Nog geen TMDB-sleutel ingevuld", seconds=2)
            return
        from .tmdb import Tmdb
        self._bg(lambda: Tmdb(key, os.path.join(self.state_dir, "tmdb")).check_key(), "tmdb-test")

    def tmdb_usage(self):
        now = time.time()
        cached = getattr(self, "_tmdb_usage", None)
        if cached and now - cached[0] <= 5:                # het menu vraagt dit elk beeld op
            return cached[1]
        folder = os.path.join(self.state_dir, "tmdb")
        if not os.path.isdir(folder):
            val = (0, 0)
        else:
            cur = getattr(self, "_tmdb", None)
            if cur is None:
                from .tmdb import Tmdb
                cur = self._tmdb = Tmdb(self.settings["tmdb_key"], folder)
            val = cur.usage()
        self._tmdb_usage = (now, val)
        return val

    def tmdb_clear(self):
        folder = os.path.join(self.state_dir, "tmdb")
        if os.path.isdir(folder):
            from .tmdb import Tmdb
            Tmdb(self.settings["tmdb_key"], folder).clear()
        self._tmdb = None
        self._tmdb_usage = None
        self.__dict__.setdefault("_pi_imgs", {})
        for k in [k for k in self._pi_imgs if str(k).startswith("tmdb:")]:
            del self._pi_imgs[k]
        self.flash("Opgeslagen plaatjes gewist", seconds=2)

    def tmdb_tick(self, t):
        """Opruimen: kort na het starten en daarna elke 6 uur."""
        due = getattr(self, "_tmdb_clean_at", None)
        if due is None:
            self._tmdb_clean_at = t + 120
            return
        if t < due:
            return
        self._tmdb_clean_at = t + 6 * 3600
        folder = os.path.join(self.state_dir, "tmdb")
        if not os.path.isdir(folder):
            return
        keep = [r.get("title") or "" for r in (self.rec_data.get("done") or [])]
        from .tmdb import Tmdb
        tm = getattr(self, "_tmdb", None) or Tmdb(self.settings["tmdb_key"], folder)
        self._bg(lambda: tm.cleanup(keep), "tmdb-clean")

    def pi_repeats(self, ev, t):
        out = []
        for uuid, evs in self.epg.items():
            for e in evs:
                if e.title == ev.title and e.start > t and e.id != ev.id and \
                        (not ev.subtitle or e.subtitle == ev.subtitle):
                    c = self.chan(uuid)
                    if c:
                        out.append((e.start, f"{when(e.start, t)} · {c.name}"))
        out.sort()
        return [x[1] for x in out[:3]]

    def _vm_pinfo(self, t):
        pi, ev = self.pi, self.pi["ev"]
        c = self.chan(pi["uuid"])
        ep = ev.episode or ""
        if not ep and (ev.season or ev.epnum):
            ep = (f"Seizoen {ev.season} · " if ev.season else "") + (f"aflevering {ev.epnum}" if ev.epnum else "")
        tags = genres(ev)
        if ev.year:
            tags.append(str(ev.year))
        if ev.age:
            tags.append(f"{ev.age}+")
        mins = max(1, (ev.stop - ev.start) // 60)
        live = ev.start <= t < ev.stop
        btns = self.pi_buttons()
        return {"uuid": pi["uuid"], "channel": c.name if c else "", "num": str(c.number or "") if c else "",
                "title": ev.title, "subtitle": ev.subtitle or pi.get("tmdb_ep") or "", "episode": ep, "tags": tags,
                "time": f"{when(ev.start, t)} – {time.strftime('%H:%M', time.localtime(ev.stop))} · {mins} min",
                "live": live, "pct": round((t - ev.start) / max(1, ev.stop - ev.start), 3) if live else None,
                "left": f"nog {max(1, int((ev.stop - t) // 60))} min" if live else "",
                "text": ev.text or ev.summary or pi.get("tmdb_text") or "",
                "tmdb": bool(pi.get("tmdb")), "repeats": self.pi_repeats(ev, t),
                "planned": ev.id in self.planned, "remind": str(ev.id) in self.reminders,
                "img": pi.get("img"), "buttons": [b[1] for b in btns], "btn": min(pi["btn"], len(btns) - 1)}


class EventPopupMixin:
    """Keuzevenster voor een programma (uit zoeken): kijken, opnemen, serie, herinnering, info."""
    evpop = None

    def open_evpop(self, event, back=None):
        if not event:
            return
        self.evpop = {"ev": event, "sel": 0, "back": back or self.overlay}
        self.dirty = True

    def evpop_items(self):
        ev = self.evpop["ev"]
        t = time.time()
        items = []
        if ev.start <= t + 60 and ev.stop > t:
            items.append(("watch", "Nu kijken", "Naar " + self._ev_channel_name(ev)))
        elif self.evpop.get("back") == "guide" and ev.channel != self.current:
            items.append(("watch", "Naar deze zender", "Gids sluiten en " + self._ev_channel_name(ev) + " kijken"))
        if ev.stop > t:
            if ev.id in self.planned:
                items.append(("rec", "Opname gepland", "Staat al klaar in Opnames"))
            else:
                items.append(("rec", "Opnemen", "Alleen deze uitzending"))
            items.append(("series", "Hele serie opnemen", "Alle afleveringen op deze zender"))
        if ev.start > t + 60:
            if str(ev.id) in self.reminders:
                items.append(("remind", "Herinnering weghalen", "Je krijgt nu een melding vooraf"))
            else:
                items.append(("remind", "Herinnering", "Melding voordat het begint"))
        items.append(("info", "Programma-info", "Beschrijving, afleveringen en herhalingen"))
        return items

    def _ev_channel_name(self, ev):
        c = self.chan(ev.channel)
        return c.name if c else ""

    def key_evpop(self, key):
        pop = self.evpop
        items = self.evpop_items()
        pop["sel"] = min(pop["sel"], len(items) - 1)
        ev = pop["ev"]
        shortcut = {"REC": "rec", "REMIND": "remind", "SERIES": "series", "INFO": "info"}.get(key)
        if key == "BACK":
            self.evpop = None
        elif key == "UP":
            pop["sel"] = (pop["sel"] - 1) % len(items)
        elif key == "DOWN":
            pop["sel"] = (pop["sel"] + 1) % len(items)
        elif key == "OK" or shortcut:
            act = shortcut or items[pop["sel"]][0]
            self.evpop = None
            if act == "watch":
                if getattr(self, "rec_play", None):
                    self.stop_recording_playback(reopen=False)
                self.close_overlay()
                self.tune(ev.channel)
            elif act == "rec":
                self.record(ev)
            elif act == "series":
                self.record_series(ev)
            elif act == "remind":
                self.toggle_reminder(ev)
            elif act == "info":
                self.open_proginfo(ev, ev.channel, back=pop["back"])
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        self.dirty = True

    def _vm_evpop(self, t):
        pop = self.evpop
        ev = pop["ev"]
        items = self.evpop_items()
        sel = min(pop["sel"], len(items) - 1)
        when = time.strftime("%H:%M", time.localtime(ev.start)) + " – " + \
            time.strftime("%H:%M", time.localtime(ev.stop))
        from .extras import day_label
        return {"title": ev.title, "sub": f"{day_label(ev.start, t)} {when}  ·  {self._ev_channel_name(ev)}",
                "uuid": ev.channel, "live": ev.start <= t < ev.stop,
                "items": [{"key": k, "label": lb, "desc": d, "sel": i == sel,
                           "on": (k == "rec" and ev.id in self.planned) or
                                 (k == "remind" and str(ev.id) in self.reminders)}
                          for i, (k, lb, d) in enumerate(items)]}
