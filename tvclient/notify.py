"""Meldingen van tvheadend: opname gestart, klaar, mislukt, nieuwe aflevering, schijf vol, server weg.

Elke 30 seconden een momentopname van de opnames op de achtergrond; de vergelijking met de vorige
momentopname gebeurt in de interface-thread. Bij de allereerste momentopname komt er niets in beeld
(anders krijg je bij het opstarten alles van vandaag nog een keer).
"""
import time
import urllib.parse

NOTICE_SECONDS = 7
MAX_NOTICES = 3
DISK_WARN_GB = 20
DISK_WARN_FRACTION = 0.05


def dvr_snapshot(tvh):
    snap = {"recording": {}, "finished": {}, "failed": {}, "disk": None, "t": time.time()}
    for e in tvh._get("/api/dvr/entry/grid_upcoming", limit=500).get("entries", []):
        if (e.get("sched_status") or "").startswith("recording"):
            snap["recording"][e.get("uuid")] = {"title": e.get("disp_title") or "Opname",
                                               "channel": e.get("channelname") or ""}
    for kind, path in (("finished", "/api/dvr/entry/grid_finished"), ("failed", "/api/dvr/entry/grid_failed")):
        try:
            data = tvh._get(path, limit=40, sort="stop_real", dir="DESC")
        except Exception:
            if kind == "failed":
                continue
            raise
        for e in data.get("entries", []):
            snap[kind][e.get("uuid")] = {
                "title": e.get("disp_title") or "Opname", "channel": e.get("channelname") or "",
                "subtitle": e.get("disp_subtitle") or "", "series": bool(e.get("autorec")),
                "status": e.get("status") or "", "errors": int(e.get("errors") or 0) + int(e.get("data_errors") or 0),
                "stop": int(e.get("stop_real") or e.get("stop") or 0)}
    snap["disk"] = disk_space(tvh)
    return snap


def disk_space(tvh):
    """(vrij, totaal) in bytes van de opnameschijf van de server, via HTSP; None als dat niet lukt."""
    try:
        from .htsp import HTSPClient
        host = urllib.parse.urlsplit(tvh.base).hostname or "localhost"
        c = HTSPClient(host, tvh.htsp_port, timeout=5)
        try:
            c.login(tvh.user, tvh.password)
            r = c.call({"method": "getDiskSpace"})
            return int(r.get("freediskspace", 0)), int(r.get("totaldiskspace", 0))
        finally:
            c.close()
    except Exception:
        return None


def gb(n):
    return f"{n / 1e9:.0f} GB" if n >= 10e9 else f"{n / 1e9:.1f} GB"


def reason_nl(status):
    s = (status or "").lower()
    for k, v in (("no input", "geen signaal"), ("no space", "schijf vol"), ("disk", "schijfprobleem"),
                 ("file missing", "bestand ontbreekt"), ("aborted", "afgebroken"), ("time missed", "tijd gemist"),
                 ("tuner", "geen tuner vrij"), ("subscription", "geen tuner vrij"), ("scrambl", "versleuteld"),
                 ("encrypt", "versleuteld"), ("not enough", "geen tuner vrij")):
        if k in s:
            return v
    return status or "onbekende reden"


class NotifyMixin:
    def _init_notify(self):
        self.notices = []
        self._nsnap = None
        self._nfail = 0
        self._server_down = False
        self._disk_warned = 0

    def refresh_notify(self):
        if getattr(self, "tvh", None) and self.tvh_config().get("url"):
            self._bg(lambda: dvr_snapshot(self.tvh), "notify-snap")

    def notice(self, kind, title, sub="", setting=None, channel="", extra=None, seconds=NOTICE_SECONDS):
        if setting and not self.settings[setting]:
            return
        t = time.time()
        self.notices = [n for n in self.notices if n["until"] > t][-(MAX_NOTICES - 1):]
        self.notices.append({"kind": kind, "title": title, "sub": sub, "until": t + seconds,
                             "at": time.strftime("%H:%M", time.localtime(t)), "channel": channel,
                             "extra": tuple(sorted((extra or {}).items()))})
        self.dirty = True

    def handle_notify(self, kind, data):
        if kind == "notify-snap":
            if self._server_down:
                self._server_down = False
                self.notice("server-ok", "Weer verbonden", "tvheadend is weer bereikbaar", "notify_server")
            self._nfail = 0
            self.compare_snapshot(data)
        elif kind == "notify-snap-error":
            self._nfail += 1
            if self._nfail == 2 and not self._server_down:
                self._server_down = True
                self.notice("server", "Geen verbinding", "tvheadend reageert niet", "notify_server")
        else:
            return False
        return True

    def compare_snapshot(self, snap):
        old, self._nsnap = self._nsnap, snap
        if old is None:
            return
        for uuid, r in snap["recording"].items():
            if uuid not in old["recording"]:
                self.notice("rec", r["title"], r["channel"], "notify_rec", r["channel"])
        for uuid, r in snap["finished"].items():
            if uuid in old["finished"] or r["stop"] < old["t"] - 3600:
                continue
            sub = r["channel"] + (" · " + r["subtitle"] if r["subtitle"] else "")
            if r["errors"] > 50:
                self.notice("warn", r["title"], f"{r['channel']} · {r['errors']} haperingen in het signaal",
                            "notify_rec", r["channel"])
            elif r["series"]:
                self.notice("series", r["title"], sub, "notify_rec", r["channel"])
            else:
                self.notice("done", r["title"], sub, "notify_rec", r["channel"])
        for uuid, r in snap["failed"].items():
            if uuid in old["failed"] or r["stop"] < old["t"] - 3600:
                continue
            self.notice("fail", r["title"], f"{r['channel']} · {reason_nl(r['status'])}", "notify_rec",
                        r["channel"])
        disk = snap.get("disk")
        if disk and disk[1]:
            free, total = disk
            low = free < DISK_WARN_GB * 1e9 or free < total * DISK_WARN_FRACTION
            if low and time.time() - self._disk_warned > 6 * 3600:
                self._disk_warned = time.time()
                self.notice("disk", "Schijf bijna vol", f"nog {gb(free)} vrij van {gb(total)}", "notify_disk")
            elif not low:
                self._disk_warned = 0

    def _vm_notices(self, t):
        live = [n for n in self.notices if n["until"] > t]
        if len(live) != len(self.notices):
            self.notices = live
        uuids = {c.name: c.uuid for c in getattr(self, "channels", [])}
        return [(n["kind"], n["title"], n["sub"], n["at"], uuids.get(n.get("channel"), ""), n.get("extra", ()))
                for n in live]
