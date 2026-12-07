"""Handmatig opnemen: zelf zender, dag, begin- en eindtijd kiezen (eenmalig of herhalend).

Eenmalig wordt een gewone tvheadend-opname (dvr/entry/create), herhalen een
tijdopname (dvr/timerec/create). Werkt dus ook voor zenders zonder gids.
"""
import time
from datetime import datetime, timedelta

MREC_ROWS = ["chan", "day", "start", "stop", "repeat", "go"]
REPEATS = [("once", "Eenmalig", None), ("daily", "Elke dag", [1, 2, 3, 4, 5, 6, 7]),
           ("workdays", "Werkdagen", [1, 2, 3, 4, 5]), ("weekend", "Weekend", [6, 7]),
           ("weekly", "Elke week", None)]
DAYS_AHEAD = 14
STEP = 5 * 60
WEEKDAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
NEW_ITEM_UUID = "__mrec__"


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def day_name(day0, i):
    if i == 0:
        return "Vandaag"
    if i == 1:
        return "Morgen"
    d = datetime.fromtimestamp(day0) + timedelta(days=i)
    return f"{WEEKDAYS[d.weekday()].capitalize()} {d.day} {d.strftime('%b').lower().rstrip('.')}"


def midnight(ts):
    d = datetime.fromtimestamp(ts)
    return datetime(d.year, d.month, d.day).timestamp()


def at(day_ts, minutes):
    """Tijdstip op een dag, op de klok (goed rond zomer/wintertijd)."""
    d = datetime.fromtimestamp(day_ts)
    return datetime(d.year, d.month, d.day, minutes // 60, minutes % 60).timestamp()


class ManualRecMixin:
    mrec = None

    def open_mrec(self, channel=None, back=None, event=None):
        """Formulier openen; standaard: deze zender, vanaf nu, één uur."""
        now = time.time()
        chans = [c for c in self.channels if not c.radio] + [c for c in self.channels if c.radio]
        uuid = channel or self.current or (chans[0].uuid if chans else None)
        start_min = int((now - midnight(now)) // STEP * STEP // 60)
        stop_min = start_min + 60
        if event:                                  # vanuit een programma zonder gids-koppeling
            start_min = int((event.start - midnight(event.start)) // 60)
            stop_min = start_min + max(5, int((event.stop - event.start) // 60))
        self.mrec = {"row": 0, "chans": [c.uuid for c in chans],
                     "ci": max(0, next((i for i, c in enumerate(chans) if c.uuid == uuid), 0)),
                     "day": 0, "start": start_min, "stop": stop_min, "rep": 0, "digits": "",
                     "back": back, "day0": midnight(now)}
        self.close_overlay()
        self.overlay = "mrec"
        self.dirty = True

    # -- berekenen --
    def mrec_times(self):
        m = self.mrec
        day = m["day0"] + m["day"] * 86400 + 3 * 3600          # 03:00 op die dag: veilig rond de klokwissel
        start = at(day, m["start"] % 1440)
        stop_min = m["stop"] if m["stop"] > m["start"] else m["stop"] + 1440
        stop = at(day + (stop_min // 1440) * 86400, stop_min % 1440)
        if m["day"] == 0 and m["start"] < (time.time() - m["day0"]) // 60 - 1 and m["rep"] == 0:
            start = max(start, time.time())                      # al begonnen: begint meteen
        return start, stop

    def mrec_channel(self):
        m = self.mrec
        return self.chan(m["chans"][m["ci"]]) if m["chans"] else None

    # -- toetsen --
    def key_mrec(self, key):
        m = self.mrec
        row = MREC_ROWS[m["row"]]
        if key != "OK" and not key.isdigit():
            m["digits"] = ""
        if key == "BACK":
            back = m.get("back")
            self.mrec = None
            self.close_overlay()
            if back == "recordings":
                self.open_recordings()
                self.rec_tab = 1
            return
        if key == "UP":
            m["row"] = (m["row"] - 1) % len(MREC_ROWS)
        elif key == "DOWN":
            m["row"] = (m["row"] + 1) % len(MREC_ROWS)
        elif key in ("LEFT", "RIGHT", "CHUP", "CHDN"):
            step = 1 if key in ("RIGHT", "CHUP") else -1
            big = key in ("CHUP", "CHDN")
            if row == "chan" and m["chans"]:
                m["ci"] = (m["ci"] + step * (10 if big else 1)) % len(m["chans"])
            elif row == "day":
                m["day"] = max(0, min(DAYS_AHEAD - 1, m["day"] + step))
            elif row in ("start", "stop"):
                delta = (60 if big else 5) * step
                if row == "start":
                    length = (m["stop"] - m["start"]) % 1440 or 60
                    m["start"] = (m["start"] + delta) % 1440
                    m["stop"] = (m["start"] + length) % 1440      # duur blijft gelijk
                else:
                    m["stop"] = (m["stop"] + delta) % 1440
                    if m["stop"] == m["start"]:
                        m["stop"] = (m["stop"] + delta) % 1440
            elif row == "repeat":
                m["rep"] = (m["rep"] + step) % len(REPEATS)
            elif row == "go":
                pass
        elif key.isdigit() and row in ("start", "stop"):
            m["digits"] += key                     # tijd intypen: 2 0 3 0 = 20:30
            if len(m["digits"]) == 4:
                hh, mm = int(m["digits"][:2]), int(m["digits"][2:])
                m["digits"] = ""
                if hh < 24 and mm < 60:
                    v = hh * 60 + mm
                    if row == "start":
                        length = (m["stop"] - m["start"]) % 1440 or 60
                        m["start"], m["stop"] = v, (v + length) % 1440
                    else:
                        m["stop"] = v
                    m["row"] += 1
        elif key in ("OK", "REC"):
            if row == "go" or key == "REC":
                self.mrec_submit()
                return
            m["row"] = min(len(MREC_ROWS) - 1, m["row"] + 1)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        self.dirty = True

    def mrec_submit(self):
        m = self.mrec
        c = self.mrec_channel()
        if not c:
            self.flash("Geen zender gekozen", seconds=2.5)
            return
        start, stop = self.mrec_times()
        if stop <= time.time():
            self.flash("Die tijd is al voorbij", "Kies een latere eindtijd of een andere dag", seconds=3)
            return
        key, label, days = REPEATS[m["rep"]]
        if key == "weekly":
            days = [datetime.fromtimestamp(start).isoweekday()]
        if days:
            title = f"{c.name} {hm(start)}"
            fn = lambda: self.tvh.record_timer(c.uuid, title, hm(start), hm(stop), days)  # noqa: E731
            sub = f"{c.name} · {label.lower() if key != 'weekly' else 'elke ' + WEEKDAYS[days[0] - 1]} " \
                  f"{hm(start)} – {hm(stop)}"
            self.flash("Herhalende opname ingesteld", sub, color=self.rec_color(), seconds=3.5)
        else:
            title = f"{c.name} · {time.strftime('%d-%m %H:%M', time.localtime(start))}"
            fn = lambda: self.tvh.record_manual(c.uuid, title, start, stop)  # noqa: E731
            now = start <= time.time() + 30
            head = "Opname gestart" if now else "Opname ingepland"
            when = "nu" if now else f"{day_name(m['day0'], m['day']).lower()} {hm(start)}"
            self.flash(head + f": {c.name}", f"{when} – {hm(stop)}", color=self.rec_color(), seconds=3.5)
        self._bg(fn, "recorded")
        back = m.get("back")
        self.mrec = None
        self.close_overlay()
        if back == "recordings":
            self.open_recordings()
            self.rec_tab = 1

    def current_recording(self):
        """Wordt de zender waar je naar kijkt nu opgenomen? (rec_channels: uuid's uit tvheadend)"""
        return bool(self.current and self.current in getattr(self, "rec_channels", set()))

    # -- opname stoppen (losse knop) --
    def rec_stop_key(self):
        """Eerste druk: zoeken wat er loopt en vragen; tweede druk binnen 4 s: stoppen."""
        cf = getattr(self, "recstop_confirm", None)
        if cf and time.time() - cf[2] < 4:
            self.recstop_confirm = None
            uuid, title = cf[0], cf[1]
            self.flash("Opname gestopt", title, color=self.rec_color(), seconds=3)
            self._bg(lambda: self.tvh.stop_recording(uuid), "recstopped")
            return
        self._bg(self.tvh.upcoming, "recstop-list")

    def handle_recstop(self, kind, data):
        if kind == "recstopped":
            self.refresh_recordings()
            return True
        if kind == "recstop-list-error":
            self.flash("Geen verbinding met tvheadend", seconds=2.5)
            return True
        if kind != "recstop-list":
            return False
        running = [r for r in (data or []) if r.get("recording")]
        if not running:
            self.flash("Er loopt nu geen opname", seconds=2.5)
            return True
        c = self.chan(self.current)
        mine = [r for r in running if c and r.get("channel") == c.name]
        pick = mine[0] if mine else (running[0] if len(running) == 1 else None)
        if pick is None:                         # meerdere opnames elders: laat de lijst zien
            self.open_recordings()
            self.rec_tab = 1
            self.flash("Er lopen meerdere opnames", "Kies er een en druk op Rood / Delete", seconds=3.5)
            return True
        self.recstop_confirm = (pick["uuid"], pick["title"], time.time())
        self.flash("Opname stoppen? Druk nogmaals", f"{pick['title']} · {pick.get('channel', '')}",
                   color=self.rec_color(), seconds=4)
        return True

    def rec_color(self):
        from .ui import REC
        return REC

    # -- beeld --
    def _vm_mrec(self, t):
        m = self.mrec
        c = self.mrec_channel()
        start, stop = self.mrec_times()
        key, label, days = REPEATS[m["rep"]]
        if key == "weekly":
            label = "Elke " + WEEKDAYS[datetime.fromtimestamp(start).weekday()]
        dur = int(round((stop - start) / 60))
        typing = m["digits"]

        def tval(row, v):
            if typing and MREC_ROWS[m["row"]] == row:
                d = (typing + "----")[:4]
                return f"{d[:2]}:{d[2:]}".replace("-", "_")
            return f"{v // 60:02d}:{v % 60:02d}"
        rows = [
            {"key": "chan", "label": "Zender", "value": c.name if c else "–", "uuid": c.uuid if c else None,
             "hint": (str(c.number) if c and c.number else "")},
            {"key": "day", "label": "Dag", "value": day_name(m["day0"], m["day"]) if key == "once" else "vanaf "
             + day_name(m["day0"], m["day"]).lower(), "hint": ""},
            {"key": "start", "label": "Begin", "value": tval("start", m["start"]),
             "hint": "nu" if m["day"] == 0 and key == "once" and start <= t + 30 else ""},
            {"key": "stop", "label": "Einde", "value": tval("stop", m["stop"]),
             "hint": ("volgende dag" if m["stop"] <= m["start"] else "")},
            {"key": "repeat", "label": "Herhalen", "value": label, "hint": ""},
            {"key": "go", "label": "", "value": "Opname inplannen", "hint": ""},
        ]
        for i, r in enumerate(rows):
            r["sel"] = i == m["row"]
        h, mi = divmod(dur, 60)
        length = (f"{h} u " if h else "") + (f"{mi} min" if mi else "")
        span = f"{hm(start)} – {hm(stop)}"
        if key == "once":
            summary = f"{day_name(m['day0'], m['day'])} {span}  ·  {length.strip()}"
        else:
            summary = f"{label} {span}  ·  {length.strip()}"
        prog = None
        if c:
            for e in self.epg.get(c.uuid, []):
                if e.start < stop and e.stop > start:
                    prog = e.title
                    break
        row = MREC_ROWS[m["row"]]
        hint = {"start": "Cijfers: tijd intypen (2030 = 20:30)  ·  CH+/−  per uur",
                "stop": "Cijfers: tijd intypen (2030 = 20:30)  ·  CH+/−  per uur",
                "chan": "CH+/−  tien zenders verder",
                "go": "OK of Opnemen  inplannen"}.get(row, "")
        return {"rows": rows, "summary": summary, "prog": prog, "past": stop <= t, "hint": hint}
