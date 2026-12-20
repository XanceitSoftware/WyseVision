"""Tips voor vanavond (1.51): een rij op het startscherm Rijen met programma's uit de gids die bij je passen.

Alles gebeurt op de Wyse zelf, zonder internetdienst. Wat telt:
- series die je opneemt (serie-opnames) of waarvan je opnames hebt: het zwaarst;
- programma's die je eerder keek (kijktijd per titel);
- soorten die je vaak kijkt of opneemt (films, sport, …);
- je favoriete zenders en de zenders waar je het meest naar kijkt;
- de uren waarop je meestal kijkt.
Kijktijd wordt per minuut bijgehouden en zakt langzaam weg (elke dag ×0,97), zodat oude gewoontes
vanzelf minder tellen.
"""
import datetime
import time

from .recview import GENRE_KIND

TIPS_MAX = 8
TIPS_MIN_SCORE = 20
CACHE_SECS = 300
DECAY = 0.97                      # per dag
SAMPLE = 60                       # seconden tussen twee metingen van wat je kijkt
TOP_TITLES = 300

REASON_SERIES = "Je neemt deze serie op"
REASON_RECS = "Je hebt hier opnames van"
REASON_WATCHED = "Je keek dit eerder"
REASON_FAV = "Op een van je favoriete zenders"
REASON_CHANNEL = "Een zender waar je vaak naar kijkt"
REASON_KIND = {"Films": "Lijkt op films die je kijkt", "Sport": "Je kijkt vaak sport",
               "Nieuws": "Je kijkt vaak het nieuws", "Kinderen": "Je kijkt vaak kinderprogramma's",
               "Muziek": "Je kijkt vaak muziek"}


def _major(ev_genre):
    for g in ev_genre or []:
        try:
            k = GENRE_KIND.get((int(g) >> 4) & 0xF)
        except (TypeError, ValueError):
            k = None
        if k:
            return k
    return None


def norm(title):
    return " ".join((title or "").casefold().split())


class TipsMixin:
    def _init_tips(self, saved):
        w = saved.get("watch") or {}
        self.watch = {"ch": dict(w.get("ch", {})), "title": dict(w.get("title", {})),
                      "kind": dict(w.get("kind", {})), "hr": (list(w.get("hr") or []) + [0] * 24)[:24],
                      "day": w.get("day", "")}
        self._watch_t = 0
        self._tips = (0, [])

    def _tips_state(self):
        w = self.watch
        titles = dict(sorted(w["title"].items(), key=lambda kv: -kv[1])[:TOP_TITLES])
        return {"watch": {"ch": w["ch"], "title": titles, "kind": w["kind"], "hr": w["hr"], "day": w["day"]}}

    # -- kijken bijhouden --------------------------------------------------------------------
    def tips_tick(self, t):
        if t - self._watch_t < SAMPLE:
            return
        step = SAMPLE if self._watch_t and t - self._watch_t < SAMPLE * 3 else 0
        self._watch_t = t
        w = self.watch
        today = time.strftime("%Y-%m-%d", time.localtime(t))
        if w["day"] != today:
            if w["day"]:
                for part in ("ch", "title", "kind"):
                    w[part] = {k: round(v * DECAY) for k, v in w[part].items() if v * DECAY >= 30}
                w["hr"] = [round(v * DECAY) for v in w["hr"]]
            w["day"] = today
        if not step or self.standby or self.svc != "tv" or not self.current or getattr(self, "rec_play", None):
            return
        if getattr(self, "paused", False):
            return
        now = self.now_next(self.current, t)[0]
        w["ch"][self.current] = w["ch"].get(self.current, 0) + step
        w["hr"][time.localtime(t).tm_hour] += step
        if now:
            k = norm(now.title)
            w["title"][k] = w["title"].get(k, 0) + step
            kind = _major(now.genre)
            if kind:
                w["kind"][kind] = w["kind"].get(kind, 0) + step

    # -- tips kiezen -------------------------------------------------------------------------
    def tips_window(self, t):
        """Van nu tot middernacht; na tienen tot drie uur verder."""
        lt = datetime.datetime.fromtimestamp(t)
        midnight = datetime.datetime(lt.year, lt.month, lt.day) + datetime.timedelta(days=1)
        return t, max(midnight.timestamp(), t + 3 * 3600)

    def tips(self, t=None, force=False):
        t = t or time.time()
        if not force and t - self._tips[0] < CACHE_SECS and self._tips[0]:
            return self._tips[1]
        out = self._tips_compute(t)
        self._tips = (t, out)
        return out

    def _tips_compute(self, t):
        t0, t1 = self.tips_window(t)
        w = self.watch
        series = {norm(s.get("title")) for s in (self.rec_data.get("series") or [])}
        rec_titles = {norm(r["title"]) for r in (self.rec_data.get("done") or [])}
        rec_kinds = {}
        for r in self.rec_data.get("done") or []:
            k = _major(r.get("genre"))
            if k:
                rec_kinds[k] = rec_kinds.get(k, 0) + 1
        kind_total = sum(w["kind"].values()) or 1
        rec_total = sum(rec_kinds.values()) or 1
        ch_total = sum(w["ch"].values()) or 1
        hr_total = sum(w["hr"]) or 1
        upcoming = {(norm(u.get("title")), int(u.get("start") or 0)) for u in (self.rec_data.get("upcoming") or [])}
        cands = []
        for c in self.svc_channels("tv"):
            for e in self.epg.get(c.uuid, []):
                if e.stop <= t0 or e.start >= t1 or e.stop - e.start < 600:
                    continue
                if e.start < t0 and e.stop - t0 < 15 * 60:
                    continue                                  # bijna afgelopen
                title = norm(e.title)
                if not title or e.title == "Geen informatie":
                    continue
                score, why = 0, None
                if title in series:
                    score, why = 100, REASON_SERIES
                elif title in rec_titles:
                    score, why = 70, REASON_RECS
                elif w["title"].get(title, 0) >= 600:
                    score, why = 50 + min(30, w["title"][title] / 600), REASON_WATCHED
                kind = _major(e.genre)
                if kind:
                    share = w["kind"].get(kind, 0) / kind_total * 0.6 + rec_kinds.get(kind, 0) / rec_total * 0.4
                    ks = 45 * share
                    if ks > 10 and (why is None or ks > score):
                        why = why or REASON_KIND.get(kind)
                    score += ks
                if c.uuid in self.favs:
                    score += 20
                    why = why or REASON_FAV
                cs = 20 * w["ch"].get(c.uuid, 0) / ch_total
                score += cs
                if cs > 6:
                    why = why or REASON_CHANNEL
                score += 10 * w["hr"][time.localtime(max(e.start, t0)).tm_hour] / hr_total * 24 / 4
                if e.start < t0:
                    score -= 10                                 # al bezig: iets minder
                if score < TIPS_MIN_SCORE or not why:
                    continue
                rec = e.id in self.planned or (title, e.start) in upcoming or e.channel in self.rec_channels \
                    and e.start <= t <= e.stop
                cands.append((score, e, c, why, rec))
        cands.sort(key=lambda x: (-x[0], x[1].start))
        out, seen = [], set()
        for score, e, c, why, rec in cands:
            if norm(e.title) in seen:
                continue
            seen.add(norm(e.title))
            out.append({"event": e, "channel": c, "why": why, "rec": rec, "score": round(score, 1)})
            if len(out) == TIPS_MAX:
                break
        out.sort(key=lambda x: x["event"].start)
        return out

    # -- doen --------------------------------------------------------------------------------
    def tip_ok(self, i):
        tips = self.tips()
        if i >= len(tips):
            return
        e, c = tips[i]["event"], tips[i]["channel"]
        if e.start <= time.time():
            self.close_overlay()
            if self.svc != "tv":
                self.switch_svc("tv")
            self.tune(c.uuid)
        else:
            self.toggle_reminder(e)

    def tip_rec(self, i):
        tips = self.tips()
        if i < len(tips):
            self.record(tips[i]["event"])
            tips[i]["rec"] = True

    def tips_vm(self, t):
        def hm(ts):
            return time.strftime("%H:%M", time.localtime(ts))
        out = []
        for tip in self.tips(t):
            e, c = tip["event"], tip["channel"]
            when = "Nu" if e.start <= t else hm(e.start)
            sub = e.subtitle or e.episode or ""
            if e.start <= t:
                left = round((e.stop - t) / 60)
                sub = (sub + " · " if sub else "") + f"nog {left} min"
            elif not sub:
                sub = f"{round((e.stop - e.start) / 60)} min"
            out.append({"when": when, "chan": c.name, "title": e.title, "sub": sub, "why": tip["why"],
                        "rec": tip["rec"], "remind": str(e.id) in self.reminders})
        return out
