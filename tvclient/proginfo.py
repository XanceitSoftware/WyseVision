"""Programma-info: een volledig scherm over één programma (twee keer Info)."""
import io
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
        return False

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
                "title": ev.title, "subtitle": ev.subtitle, "episode": ep, "tags": tags,
                "time": f"{when(ev.start, t)} – {time.strftime('%H:%M', time.localtime(ev.stop))} · {mins} min",
                "live": live, "pct": round((t - ev.start) / max(1, ev.stop - ev.start), 3) if live else None,
                "left": f"nog {max(1, int((ev.stop - t) // 60))} min" if live else "",
                "text": ev.text or ev.summary or "", "repeats": self.pi_repeats(ev, t),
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
