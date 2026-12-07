"""Zoeken: OK opent een keuzevenster met kijken, opnemen, serie, herinnering en info."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.tvh import Event  # noqa: E402


def ev(eid, start, stop, ch):
    return Event({"eventId": eid, "title": "Test", "start": start, "stop": stop, "channelUuid": ch})


def run():
    app = demo.fake_app()
    calls = []
    app.record = lambda e: calls.append(("rec", e.id))
    app.record_series = lambda e: calls.append(("series", e.id))
    app.toggle_reminder = lambda e: calls.append(("remind", e.id))
    app.open_search()
    t = time.time()
    ch = app.channels[1].uuid
    later = ev(7, t + 7200, t + 9000, ch)
    app.open_evpop(later, back="search")
    keys = [k for k, *_ in app.evpop_items()]
    assert keys == ["rec", "series", "remind", "info"], keys
    app.on_key("DOWN")
    app.on_key("DOWN")
    app.on_key("OK")                              # herinnering
    assert calls[-1] == ("remind", 7) and app.evpop is None and app.overlay == "search"
    app.open_evpop(later, back="search")
    app.on_key("REC")                             # sneltoets
    assert calls[-1] == ("rec", 7)
    # info en weer terug naar zoeken
    app.open_evpop(later, back="search")
    app.on_key("UP")
    app.on_key("OK")
    assert app.overlay == "pinfo"
    app.on_key("BACK")
    assert app.overlay == "search"
    # nu bezig: kijken staat bovenaan en zapt
    live = ev(8, t - 60, t + 600, ch)
    app.open_evpop(live, back="search")
    assert app.evpop_items()[0][0] == "watch"
    app.on_key("OK")
    assert app.overlay is None and app.current == ch
    # Terug sluit alleen het venster
    app.open_search()
    app.open_evpop(later, back="search")
    app.on_key("BACK")
    assert app.evpop is None and app.overlay == "search"
    # tv-gids: OK opent hetzelfde venster, Terug blijft in de gids
    app.open_guide()
    c, e = app.guide_event()
    if e:
        app.on_key("OK")
        assert app.evpop and app.overlay == "guide"
        vm = app.screen_vm()
        assert "evpop" in vm and "guide" in vm
        app.on_key("BACK")
        assert app.evpop is None and app.overlay == "guide"
        app.on_key("OK")
        app.on_key("INFO")
        assert app.overlay == "pinfo"
        app.on_key("BACK")
        assert app.overlay == "guide"
    print("keuzevenster ok")


if __name__ == "__main__":
    run()
