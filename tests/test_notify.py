"""Meldingen: vergelijking van momentopnames (zonder echte tvheadend)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tvclient.notify import NotifyMixin, reason_nl  # noqa: E402


class Fake(NotifyMixin):
    def __init__(self):
        self.settings = {"notify_rec": True, "notify_disk": True, "notify_server": True}
        self.dirty = False
        self._init_notify()


def snap(rec=(), fin=(), fail=(), disk=(500e9, 2000e9)):
    t = time.time()
    return {"t": t, "disk": disk,
            "recording": {u: {"title": ti, "channel": "NPO 1"} for u, ti in rec},
            "finished": {u: {"title": ti, "channel": "NPO 1", "subtitle": "", "series": s, "status": "Completed OK",
                             "errors": e, "stop": t} for u, ti, s, e in fin},
            "failed": {u: {"title": ti, "channel": "RTL 4", "subtitle": "", "series": False, "status": st,
                           "errors": 0, "stop": t} for u, ti, st in fail}}


def main():
    a = Fake()
    a.handle_notify("notify-snap", snap(rec=[("r1", "Journaal")], fin=[("f0", "Oud", False, 0)]))
    assert a.notices == [], "eerste momentopname geeft geen meldingen"
    a.handle_notify("notify-snap", snap(rec=[("r1", "Journaal"), ("r2", "Boer zoekt vrouw")],
                                        fin=[("f0", "Oud", False, 0), ("f1", "Wie is de Mol?", True, 0),
                                             ("f2", "Film", False, 400)],
                                        fail=[("x1", "Voetbal", "No input detected")], disk=(8e9, 2000e9)))
    titles = [n["title"] for n in a.notices]
    assert len(titles) == 3, titles                          # maximaal 3 tegelijk
    a.notices = []
    a.handle_notify("notify-snap", snap(rec=[("r2", "Boer zoekt vrouw")], disk=(8e9, 2000e9)))
    assert a.notices == [], "schijfmelding niet elke 30 s herhalen"
    a.handle_notify("notify-snap-error", OSError("timeout"))
    assert not a.notices
    a.handle_notify("notify-snap-error", OSError("timeout"))
    assert a.notices[-1]["kind"] == "server", a.notices
    a.handle_notify("notify-snap", snap())
    assert a.notices[-1]["kind"] == "server-ok"
    a.settings["notify_rec"] = False
    a.notices = []
    a.handle_notify("notify-snap", snap(rec=[("r9", "Nieuws")]))
    assert a.notices == []
    assert reason_nl("No input detected") == "geen signaal"
    assert reason_nl("Not enough free tuners") == "geen tuner vrij"
    print("meldingen ok")


if __name__ == "__main__":
    main()
