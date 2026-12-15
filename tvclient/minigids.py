"""Minigids in de infobalk: ▲ ▼ bladert door zenders, ◀ ▶ door hun programma's (zoals de Ziggo Next)."""
import time

MG_SECONDS = 10


def day_word(ts, now):
    d = (time.localtime(ts).tm_yday - time.localtime(now).tm_yday) % 366
    return {0: "", 1: "morgen ", 2: "overmorgen "}.get(d, time.strftime("%a ", time.localtime(ts)))


class MinigidsMixin:
    mg = None

    def mg_events(self, uuid, t):
        """Programma's vanaf wat nu loopt."""
        return [e for e in self.epg.get(uuid, []) if e.stop > t]

    def mg_start(self, uuid, idx=0):
        self.mg = {"uuid": uuid, "idx": idx}
        self.mg_clamp()
        self.show("infobar", MG_SECONDS)

    def mg_clamp(self):
        evs = self.mg_events(self.mg["uuid"], time.time())
        self.mg["idx"] = max(0, min(self.mg["idx"], max(0, len(evs) - 1)))

    def mg_event(self):
        if not self.mg:
            return None
        evs = self.mg_events(self.mg["uuid"], time.time())
        return evs[self.mg["idx"]] if evs and self.mg["idx"] < len(evs) else None

    def mg_step_channel(self, step):
        chans = self.zap_list()
        if not chans:
            return
        idx = next((i for i, c in enumerate(chans) if c.uuid == self.mg["uuid"]), 0)
        when = self.mg_event()
        t = time.time()
        target = max(t, when.start) if when else t
        self.mg["uuid"] = chans[(idx + step) % len(chans)].uuid
        # zelfde tijdstip houden op de nieuwe zender
        evs = self.mg_events(self.mg["uuid"], t)
        self.mg["idx"] = next((i for i, e in enumerate(evs) if e.start <= target < e.stop), 0)
        self.mg_clamp()

    def mg_close(self):
        self.mg = None
        self.until.pop("infobar", None)
        self.dirty = True

    def minigids_key(self, key):
        """Geeft True als de minigids de toets heeft afgehandeld."""
        if self.svc != "tv" or self.arrow_mode() != "minigids":
            return False
        browsing = self.mg is not None and self.visible("infobar")
        if not browsing:
            self.mg = None
            if key in ("UP", "DOWN") and self.current:
                self.mg_start(self.current)
                self.mg_step_channel(1 if key == "UP" else -1)
                return True
            if key in ("LEFT", "RIGHT") and self.visible("infobar") and self.current \
                    and not self.paused and self.behind() < 5:
                self.mg_start(self.current, 1 if key == "RIGHT" else 0)
                return True
            return False
        if key in ("UP", "DOWN"):
            self.mg_step_channel(1 if key == "UP" else -1)
        elif key in ("LEFT", "RIGHT"):
            self.mg["idx"] += 1 if key == "RIGHT" else -1
            self.mg_clamp()
        elif key == "OK":
            e = self.mg_event()
            uuid = self.mg["uuid"]
            if e and e.start > time.time() + 60:
                self.toggle_reminder(e)
            else:
                self.mg = None
                if uuid != self.current:
                    self.tune(uuid)
                else:
                    self.show("infobar", 4)
                return True
        elif key == "REC":
            self.record(self.mg_event())
        elif key == "INFO":
            self.open_proginfo(self.mg_event(), self.mg["uuid"])
            return True
        elif key == "BACK":
            self.mg_close()
            return True
        elif key in ("CHUP", "CHDN", "GUIDE", "LIST"):
            self.mg = None
            return False
        else:
            return False
        self.show("infobar", MG_SECONDS)
        return True

    def _vm_minigids(self, t):
        c = self.chan(self.mg["uuid"])
        if not c:
            self.mg = None
            return None
        evs = self.mg_events(c.uuid, t)
        e = evs[self.mg["idx"]] if evs and self.mg["idx"] < len(evs) else None
        nxt = evs[self.mg["idx"] + 1] if e and self.mg["idx"] + 1 < len(evs) else None
        vm = {"uuid": c.uuid, "num": str(c.number or ""), "name": c.name, "badges": [], "browse": True,
              "watching": c.uuid == self.current,
              "watching_name": (self.chan(self.current).name if self.chan(self.current) else ""),
              "next": self._ev_dict(nxt),
              "after": self._ev_dict(evs[self.mg["idx"] + 2] if e and self.mg["idx"] + 2 < len(evs) else None)}
        if e and e.start <= t:
            vm["now"] = self._now_dict(e, t)
            vm["label"] = "NU"
            vm["ok"] = "OK  kijken" if c.uuid != self.current else "OK  sluiten"
        elif e:
            vm["now"] = {"title": e.title, "time": f"{day_word(e.start, t)}{hm(e.start)} – {hm(e.stop)}",
                         "pct": None}
            vm["label"] = "STRAKS" if self.mg["idx"] <= 1 else "LATER"
            reminded = str(e.id) in self.reminders
            vm["ok"] = "OK  herinnering uit" if reminded else "OK  herinnering"
            vm["remind"] = reminded
        else:
            vm["label"] = ""
            vm["ok"] = "OK  kijken"
        vm["rec"] = bool(e and e.id in getattr(self, "planned", {}))
        vm["can_left"] = self.mg["idx"] > 0
        vm["can_right"] = bool(e and self.mg["idx"] + 1 < len(evs))
        return vm


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))
