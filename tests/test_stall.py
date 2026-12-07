"""Vastgelopen zender: stoppen + wachten + opnieuw, dan andere bron, dan rustiger doorgaan."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402


def run():
    app = demo.fake_app()
    c = next(c for c in app.channels if not c.radio)
    c.services = ["svcA", "svcB"]
    app.tune(c.uuid)
    t = app.tune_time + 30                       # 30 s later en al 30 s geen voortgang
    log = app.player.log
    log.clear()
    app.watchdog(t)
    assert ("command", ("stop",)) in log and app.reconnect
    assert not [a for n, a in log if n == "play"], "eerst loslaten, nog niet opnieuw spelen"
    app.reconnect_tick(t + 0.5)
    assert not [a for n, a in log if n == "play"]
    app.reconnect_tick(t + 2)
    plays = [a for n, a in log if n == "play"]
    assert plays and "/stream/channel/" in plays[-1][0]
    # tweede keer: andere bron
    t2 = t + 40
    app.watchdog(t2)
    app.reconnect_tick(t2 + 2)
    plays = [a for n, a in log if n == "play"]
    assert "/stream/service/svcB" in plays[-1][0], plays[-1]
    # derde keer: melding en langer wachten
    t3 = t2 + 40
    app.watchdog(t3)
    assert "nog geen beeld" in app.toast["title"]
    assert app.tune_time > t3 + 15
    # zelf zappen breekt een uitgestelde herverbinding af
    app.reconnect = (t3 + 4, c.uuid, "x")
    other = next(x for x in app.channels if not x.radio and x.uuid != c.uuid)
    app.tune(other.uuid)
    assert app.reconnect is None and app.stall is None
    print("vastgelopen zender ok")


if __name__ == "__main__":
    run()
