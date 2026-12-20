"""Tips voor vanavond (1.51): alleen in het startscherm Rijen, uit de gids en wat je kijkt en opneemt."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import tips as TP  # noqa: E402
from tvclient.tvh import Event  # noqa: E402
from tvclient.ui import Painter  # noqa: E402


def ev(i, ch, title, start, mins, genre=(), sub=""):
    return Event({"eventId": 9000 + i, "channelUuid": ch, "start": start, "stop": start + mins * 60,
                  "title": title, "subtitle": sub, "genre": list(genre)})


def setup(t):
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    chs = app.svc_channels("tv")
    a, b, c, d = (x.uuid for x in chs[:4])
    app.epg = {
        a: [ev(1, a, "Het Grote Raadsel", t + 1800, 55, [0x30], "Aflevering 7"),
            ev(2, a, "Weerbericht", t + 1800 + 55 * 60, 5)],
        b: [ev(3, b, "Sportavond", t - 1200, 90, [0x40]), ev(4, b, "Golfmagazine", t + 3 * 3600, 30, [0x40])],
        c: [ev(5, c, "De Grote Ontsnapping", t + 2 * 3600, 150, [0x10])],
        d: [ev(6, d, "Op de Boerderij", t + 3600, 45, [0x30], "Aflevering 3"),
            ev(7, d, "Kookcursus", t + 2 * 3600, 30, [0xA0]),
            ev(8, d, "Op de Boerderij", t + 26 * 3600, 45, [0x30], "Aflevering 4")],
    }
    app.rec_data = {"done": [{"uuid": "r1", "title": "De Laatste Trein", "genre": [0x10], "start": t - 86400},
                             {"uuid": "r2", "title": "Een Andere Film", "genre": [0x10], "start": t - 2 * 86400},
                             {"uuid": "r3", "title": "Op de Boerderij", "genre": [0x30], "start": t - 7 * 86400}],
                    "upcoming": [], "series": [{"uuid": "s1", "title": "Het Grote Raadsel"}], "disk": None}
    app.favs = set()
    app.watch["kind"] = {"Sport": 20000, "Films": 4000}
    app.watch["ch"] = {b: 30000}
    return app, p, (a, b, c, d)


def run(shots=None):
    t = time.time()
    app, p, (a, b, c, d) = setup(t)
    tips = app.tips(t, force=True)
    titles = [x["event"].title for x in tips]
    why = {x["event"].title: x["why"] for x in tips}
    assert "Het Grote Raadsel" in titles and why["Het Grote Raadsel"] == TP.REASON_SERIES
    assert why["Op de Boerderij"] == TP.REASON_RECS and titles.count("Op de Boerderij") == 1, "één keer per titel"
    assert why["Sportavond"] in (TP.REASON_KIND["Sport"], TP.REASON_CHANNEL)
    assert why["De Grote Ontsnapping"] == TP.REASON_KIND["Films"]
    assert "Kookcursus" not in titles and "Weerbericht" not in titles, "geen reden of te kort: geen tip"
    assert [x["event"].start for x in tips] == sorted(x["event"].start for x in tips), "op tijd"
    app.favs = {d}
    assert "Kookcursus" in [x["event"].title for x in app.tips(t, force=True)] and \
        {x["event"].title: x["why"] for x in app.tips()}["Kookcursus"] == TP.REASON_FAV
    app.favs = set()
    app.tips(t, force=True)
    t0, t1 = app.tips_window(t)
    assert all(x["event"].start < t1 and x["event"].stop > t0 for x in tips)

    # alleen in Rijen, en uit te zetten
    for style in ("klassiek", "live"):
        app.change_setting("home_style", style)
        app.open_home()
        assert "tips" not in str(app.screen_vm()["home"].get("rows", []))
        app.close_overlay()
    app.change_setting("home_style", "rijen")
    app.open_home()
    h = app.screen_vm()["home"]
    assert "tips" in h["rows"] and h["tips"][0]["when"] == "Nu" and "nog" in h["tips"][0]["sub"]
    app.change_setting("home_tips", False)
    assert "tips" not in app.screen_vm()["home"]["rows"]
    app.change_setting("home_tips", True)
    if shots:
        app.hs = {"row": "tips", "col": {"tips": 1}}
        demo.shot(app, p, "70a-tips.png", shots)

    # OK: al bezig → kijken; nog niet begonnen → herinnering; rood → opnemen
    app.hs = {"row": "tips", "col": {"tips": 0}}
    app.key_home_styled("OK")
    assert app.overlay is None and app.current == b
    app.open_home()
    app.hs = {"row": "tips", "col": {"tips": 1}}
    first_future = app.tips()[1]["event"]
    app.key_home_styled("OK")
    assert str(first_future.id) in app.reminders
    assert app.screen_vm()["home"]["tips"][1]["remind"]
    recorded = []
    app.tvh.record_event = lambda i: recorded.append(i)
    app.hs = {"row": "tips", "col": {"tips": 2}}
    app.key_home_styled("REC")
    demo.drain(app)
    assert recorded == [app.tips()[2]["event"].id] and app.screen_vm()["home"]["tips"][2]["rec"]

    # kijken bijhouden: per minuut, per zender, titel, soort en uur; elke dag iets minder
    app2, _p, (a2, b2, *_r) = setup(t)
    app2.close_overlay()
    app2.watch = {"ch": {}, "title": {}, "kind": {}, "hr": [0] * 24, "day": ""}
    app2.tune(b2)
    app2.tips_tick(t)
    app2.tips_tick(t + 60)
    app2.tips_tick(t + 120)
    w = app2.watch
    assert w["ch"][b2] == 120 and w["title"]["sportavond"] == 120 and w["kind"]["Sport"] == 120
    assert sum(w["hr"]) == 120
    app2.standby = True
    app2.tips_tick(t + 180)
    assert w["ch"][b2] == 120, "in stand-by telt niets"
    app2.standby = False
    w["day"] = "2000-01-01"
    w["ch"][b2] = 10000
    app2.tips_tick(t + 240)
    assert w["ch"][b2] < 10000 + 60, "nieuwe dag: alles iets minder"
    st = app2._tips_state()
    assert set(st["watch"]) == {"ch", "title", "kind", "hr", "day"}

    # geen gids of geen geschiedenis: geen rij (en geen fout)
    app3, _p3, _ = setup(t)
    app3.epg = {}
    app3.change_setting("home_style", "rijen")
    app3.open_home()
    assert "tips" not in app3.screen_vm()["home"]["rows"]

    # tekenen in alle talen en thema's
    from tvclient import taal
    from tvclient.ui import apply_theme
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        for theme in ("donker", "licht"):
            try:
                apply_theme(theme)
            except Exception:
                continue
            app.hs = {"row": "tips", "col": {"tips": 3}}
            p.render(app.screen_vm())
    taal.set_language("nl")
    apply_theme("donker")
    print("tips ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
