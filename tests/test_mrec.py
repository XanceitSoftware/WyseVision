"""Handmatig opnemen: formulier, tijden intypen, en de juiste tvheadend-aanroep."""
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402


class FakeTvh:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a)) or {}


def run():
    app = demo.fake_app()
    app.tvh = FakeTvh()
    app._bg = lambda fn, kind: app.events.put((kind, fn()))
    # REC zonder gids opent het formulier
    app.epg = {}
    app.on_key("REC")
    assert app.overlay == "mrec"
    cur = app.current
    # morgen 20:30 – 21:45
    for k in ["DOWN", "RIGHT", "DOWN", "2", "0", "3", "0"]:
        app.on_key(k)
    assert app.mrec["start"] == 20 * 60 + 30 and app.mrec["row"] == 3
    for k in ["2", "1", "4", "5"]:
        app.on_key(k)
    assert app.mrec["stop"] == 21 * 60 + 45
    vm = app._vm_mrec(time.time())
    assert "1 u 15 min" in vm["summary"], vm["summary"]
    app.on_key("REC")
    name, args = app.tvh.calls[-1]
    assert name == "record_manual", app.tvh.calls
    uuid, title, start, stop = args
    assert uuid == cur and stop - start == 75 * 60
    d = datetime.fromtimestamp(start)
    assert (d.hour, d.minute) == (20, 30)
    assert (datetime.fromtimestamp(start).date() - datetime.now().date()).days == 1
    assert app.overlay is None
    # herhalend, over middernacht: werkdagen 23:30 – 00:30
    app.open_mrec(cur)
    m = app.mrec
    m["start"], m["stop"], m["rep"] = 23 * 60 + 30, 30, 2
    m["row"] = 5
    app.on_key("OK")
    name, args = app.tvh.calls[-1]
    assert name == "record_timer" and args[2:] == ("23:30", "00:30", [1, 2, 3, 4, 5]), args
    # nu beginnen: begin ligt in het verleden van vandaag -> start = nu
    app.open_mrec(cur)
    s, e = app.mrec_times()
    assert abs(s - time.time()) < 330 and e > s
    # vanuit Opnames > Gepland: eerste regel is handmatig
    app.rec_data = {"done": [], "upcoming": [], "series": []}
    app.open_recordings()
    app.rec_data = {"done": [], "upcoming": [], "series": []}
    app.rec_tab = 1
    app.rec_sel = 0
    app.key_recordings("OK")
    assert app.overlay == "mrec"
    app.on_key("BACK")
    assert app.overlay == "recordings" and app.rec_tab == 1
    # losse knop: opname stoppen (twee keer drukken)
    app.close_overlay()
    c = app.chan(cur)
    running = [{"uuid": "d1", "title": "Journaal", "channel": c.name, "recording": True},
               {"uuid": "d2", "title": "Film", "channel": "Andere", "recording": True}]
    app.tvh.upcoming = lambda: running
    app.tvh.recordings_active = lambda: (set(), set())
    app.on_key("RECSTOP")
    while not app.events.empty():
        app.handle(*app.events.get_nowait())
    assert app.recstop_confirm and app.recstop_confirm[0] == "d1", app.recstop_confirm
    app.on_key("RECSTOP")
    assert app.tvh.calls[-1] == ("stop_recording", ("d1",)), app.tvh.calls[-1]
    # elders meerdere opnames: lijst openen
    app.tvh.upcoming = lambda: running[1:] + [dict(running[1], uuid="d3")]
    app.on_key("RECSTOP")
    while not app.events.empty():
        app.handle(*app.events.get_nowait())
    assert app.overlay == "recordings" and app.rec_tab == 1
    # niets loopt
    app.close_overlay()
    app.tvh.upcoming = lambda: []
    app.on_key("RECSTOP")
    while not app.events.empty():
        app.handle(*app.events.get_nowait())
    assert "geen opname" in app.toast["title"]
    print("handmatig opnemen ok")


if __name__ == "__main__":
    run()
