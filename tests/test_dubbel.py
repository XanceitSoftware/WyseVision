"""Dubbele toetsen: stuiteren, twee ingangen, te vroege herhaling en twee bronnen (CEC + IR)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.keys import KeyFilter  # noqa: E402


def run(f, seq):
    """seq: (tijd, apparaat, toets, waarde) -> lijst van wat er doorkomt."""
    out = []
    for t, dev, name, val in seq:
        ok, why, ms = f.check(dev, name, val, t)
        out.append((name, val, ok, why))
    return out


def test_stuiteren():
    f = KeyFilter("normaal")
    r = run(f, [(0.000, "a", "KEY_DOWN", 1), (0.030, "a", "KEY_DOWN", 0),
                (0.042, "a", "KEY_DOWN", 1), (0.090, "a", "KEY_DOWN", 0)])
    assert [x[2] for x in r] == [True, True, False, False]       # tweede druk én zijn loslaten weg
    assert r[2][3] == "stuiteren"
    # snel bladeren: 8 tikken per seconde, 40 ms tussen loslaten en indrukken: alles telt
    seq, t0 = [], 1.0
    for i in range(8):
        seq += [(t0, "a", "KEY_DOWN", 1), (t0 + 0.085, "a", "KEY_DOWN", 0)]
        t0 += 0.125
    assert all(x[2] for x in run(f, seq))


def test_twee_ingangen():
    f = KeyFilter("normaal")
    r = run(f, [(0.000, "event3", "KEY_ENTER", 1), (0.004, "event4", "KEY_ENTER", 1),
                (0.090, "event3", "KEY_ENTER", 0), (0.092, "event4", "KEY_ENTER", 0)])
    assert [x[2] for x in r] == [True, False, True, False] and r[1][3] == "tweede ingang"
    # twee verschillende afstandsbedieningen, rustig na elkaar: allebei door
    r = run(f, [(1.0, "event3", "KEY_ENTER", 1), (1.1, "event3", "KEY_ENTER", 0),
                (1.4, "event4", "KEY_ENTER", 1), (1.5, "event4", "KEY_ENTER", 0)])
    assert all(x[2] for x in r)


def test_vasthouden_om_te_bladeren():
    f = KeyFilter("normaal")                                         # zoals altijd: herhalingen meteen
    r = run(f, [(0.00, "a", "KEY_UP", 1), (0.25, "a", "KEY_UP", 2), (0.28, "a", "KEY_UP", 2),
                (0.31, "a", "KEY_UP", 2), (0.40, "a", "KEY_UP", 0)])
    assert all(x[2] for x in r)
    f = KeyFilter("sterk")                                           # sterk: iets te lang = één stap
    r = run(f, [(1.00, "a", "KEY_UP", 1), (1.25, "a", "KEY_UP", 2), (1.36, "a", "KEY_UP", 2),
                (1.40, "a", "KEY_UP", 0)])
    assert [x[2] for x in r] == [True, False, True, True]


def test_verloren_loslaten_blokkeert_niets():
    f = KeyFilter("normaal")
    run(f, [(0.0, "a", "KEY_OK", 1), (0.01, "a", "KEY_OK", 0), (0.015, "a", "KEY_OK", 1)])   # tegengehouden
    # het loslaten van die druk komt nooit (apparaat even weg): de volgende druk werkt gewoon
    assert f.check("a", "KEY_OK", 1, 2.0)[0] is True
    assert f.check("a", "KEY_OK", 2, 2.3)[0] is True


def test_uit_en_sterk():
    f = KeyFilter("uit")
    r = run(f, [(0.0, "a", "KEY_UP", 1), (0.01, "a", "KEY_UP", 0), (0.02, "a", "KEY_UP", 1),
                (0.03, "b", "KEY_UP", 1), (0.1, "a", "KEY_UP", 2)])
    assert all(x[2] for x in r)
    f = KeyFilter("sterk")
    r = run(f, [(0.0, "a", "KEY_UP", 1), (0.05, "a", "KEY_UP", 0), (0.08, "a", "KEY_UP", 1)])
    assert [x[2] for x in r] == [True, True, False]                 # 30 ms: sterk houdt tegen
    f.set_mode("normaal")
    assert f.check("a", "KEY_UP", 0, 0.2)[0] is False               # loslaten van de tegengehouden druk
    assert f.check("a", "KEY_UP", 1, 0.5)[0] is True


class FakeReader:
    def __init__(self):
        self.filter = KeyFilter()

    def names(self):
        return ["2.4G Wireless Receiver"]


def test_cec_en_ir_samen():
    app = demo.fake_app()
    app.keyreader = FakeReader()
    done = []
    real = app.on_key
    app.on_key = lambda k: (done.append(k), real(k))
    app.on_raw_key("CEC_OK", False, "HDMI-CEC")
    app.handle("rawkey", ("KEY_ENTER", "flirc.tv flirc Keyboard", False))   # zelfde druk via IR
    app.handle("rawkey-up", "KEY_ENTER")
    app.handle("rawkey-up", "CEC_OK")
    assert done.count("OK") == 1
    assert app.key_drops[0]["why"] == "tweede bron" and app.key_drops[0]["name"] == "KEY_ENTER"
    # even later gewoon weer drukken: telt
    time.sleep(0.3)
    n = len(done)
    app.handle("rawkey", ("KEY_DOWN", "flirc.tv flirc Keyboard", False))
    app.handle("rawkey-up", "KEY_DOWN")
    time.sleep(0.3)
    app.handle("rawkey", ("CEC_DOWN", "HDMI-CEC", False))
    app.handle("rawkey-up", "CEC_DOWN")
    assert done[n:] == ["DOWN", "DOWN"]


def test_snel_bladeren_in_een_menu():
    app = demo.fake_app()
    app.keyreader = FakeReader()
    app.open_guide()
    app.close_overlay()
    app.open_settings()
    app.set_focus = "items"
    start = app.set_item if hasattr(app, "set_item") else None
    seen = []
    real = app.on_key
    app.on_key = lambda k: (seen.append(k), real(k))
    f = app.keyreader.filter
    t0 = time.monotonic()
    for i in range(8):                                    # 8 tikken in een seconde, via het filter
        tt = t0 + i * 0.125
        for val, dt in ((1, 0.0), (0, 0.085)):
            ok, why, ms = f.check("/dev/input/event3", "KEY_DOWN", val, tt + dt)
            if ok:
                app.handle("rawkey" if val else "rawkey-up",
                           ("KEY_DOWN", "2.4G Wireless Receiver", False) if val else "KEY_DOWN")
    assert seen.count("DOWN") == 8
    assert not getattr(app, "key_drops", None)


def test_zichtbaar_in_test_en_instellingen():
    app = demo.fake_app()
    app.keyreader = FakeReader()
    app.open_keytest()
    app.handle("rawkey-dropped", ("KEY_ENTER", "2.4G Wireless Receiver", "stuiteren", 23))
    vm = app._vm_keytest()
    assert "stuiteren (23 ms)" in vm["dropped"]
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    p.render(app.build_vm())
    app.close_overlay()
    items = dict(app.menu())["Afstandsbediening"]
    row = next(i for i in items if i["label"] == "Laatst tegengehouden")
    assert "stuiteren" in row["value"] and "2.4G" in row["desc"]
    app.set_key_dedupe("sterk")
    assert app.keyreader.filter.cfg == KeyFilter.MODES["sterk"] and app.settings["key_dedupe"] == "sterk"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
