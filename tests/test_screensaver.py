"""Schermbeveiliging bij alleen geluid: wanneer hij komt, wat hij laat zien, en wakker worden."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import screensaver as ss  # noqa: E402


def run(shots=None):
    # avondstijl: van het gekozen uur tot 7:00
    assert ss.is_night(23, 23) and ss.is_night(3, 23) and not ss.is_night(7, 23) and not ss.is_night(22, 23)
    assert ss.is_night(0, 0) and ss.is_night(6, 0) and not ss.is_night(23, 0)
    assert ss.is_night(22, 22) and not ss.is_night(12, None)
    # alles blijft in beeld, en beweegt echt
    for style, (x0, x1, y0, y1) in {"hoes": (110, 530, 50, 290), "klok": (-30, 30, -20, 20),
                                    "zwart": (80, 960, 80, 600)}.items():
        seen = set()
        for t in range(0, 100000, 37):
            x, y = ss.drift(t, style)
            assert x0 <= x <= x1 and y0 <= y <= y1, (style, x, y)
            seen.add((x, y))
        assert len(seen) > 20, style
    # hoes: kleine stapjes
    a, b = ss.drift(3000, "hoes"), ss.drift(3003, "hoes")
    assert abs(a[0] - b[0]) <= 6 and abs(a[1] - b[1]) <= 6

    app = demo.fake_app()
    assert app.settings["ss"] is False                     # standaard uit
    app.last_input = time.time() - 3600
    app.tune("u15")
    app.ss_tick(time.time())
    assert not app.ss_on
    app.settings.set("ss", True)
    app.settings.set("ss_night", None)
    # tv: geen schermbeveiliging
    app.tune("u1")
    app.last_input = time.time() - 3600
    app.ss_tick(time.time())
    assert not app.ss_on

    # radio, 5 minuten niets gedaan
    app.tune("u15")
    app.playing_meta = "Golden Earring - Radar Love"
    app.close_overlay()
    app.last_input = time.time() - 4 * 60
    app.ss_tick(time.time())
    assert not app.ss_on, "nog geen 5 minuten"
    app.last_input = time.time() - 5 * 60 - 1
    app.ss_tick(time.time())
    assert app.ss_on
    vm = app.screen_vm()
    v = vm["screensaver"]
    assert v["style"] == "hoes" and v["title"] == "Radar Love" and v["artist"] == "Golden Earring"
    assert v["label"] == "NPO Radio 2" and "song" not in v
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "ss-hoes.png", shots)

    # nieuw nummer: kaartje een paar seconden
    app.playing_meta = "Eagles - Hotel California"
    t = time.time()
    app.ss_tick(t)
    assert app.screen_vm()["screensaver"]["song"]["title"] == "Hotel California"
    app.ss_until = 0
    app.ss_song_until = t - 1
    assert "song" not in app.screen_vm()["screensaver"]
    # uit te zetten
    app.settings.set("ss_song", False)
    app.playing_meta = "Queen - Bohemian Rhapsody"
    app.ss_tick(time.time())
    assert "song" not in app.screen_vm()["screensaver"]
    app.settings.set("ss_song", True)

    # volume werkt gewoon, de schermbeveiliging blijft
    vol = app.volume
    app.on_key("VOLUP")
    assert app.ss_on and app.volume != vol
    # eerste andere toets maakt alleen wakker
    cur = app.current
    app.on_key("CHUP")
    assert not app.ss_on and app.current == cur
    app.on_key("CHUP")
    assert app.current != cur                              # de tweede toets werkt weer

    # menu open: niet
    app.tune("u15")
    app.open_guide() if hasattr(app, "open_guide") else app.on_key("GUIDE")
    app.last_input = time.time() - 3600
    app.ss_tick(time.time())
    assert not app.ss_on
    app.close_overlay()

    # stijlen: overdag en 's avonds
    app.settings.set("ss_style", "klok")
    app.settings.set("ss_night", 0)
    app.settings.set("ss_night_style", "zwart")
    noon = time.mktime((2026, 12, 13, 12, 0, 0, 0, 0, -1))
    night = time.mktime((2026, 12, 13, 2, 0, 0, 0, 0, -1))
    assert app.ss_style(noon) == "klok" and app.ss_style(night) == "zwart"
    app.ss_tick(time.time())
    assert app.ss_on
    if shots:
        app.settings.set("ss_night", None)
        demo.shot(app, app.painter, "ss-klok.png", shots)
        app.settings.set("ss_style", "zwart")
        demo.shot(app, app.painter, "ss-zwart.png", shots)
        app.playing_meta = "Fleetwood Mac - Dreams"
        app.ss_tick(time.time())
        demo.shot(app, app.painter, "ss-nieuw-nummer.png", shots)

    # uitgezet in Instellingen
    app.on_key("OK")
    app.settings.set("ss", False)
    app.last_input = time.time() - 3600
    app.ss_tick(time.time())
    assert not app.ss_on
    app.settings.set("ss", True)

    # AirPlay en Spotify tellen ook
    import tvclient.airplay as ap
    ap.remote_async = lambda *a, **k: None
    app.ap.title, app.ap.artist, app.ap.sender, app.ap.active = "Noorderlicht", "Sanne de Vries", "iPhone", True
    app.airplay_take_over()
    assert app.ss_source() == "airplay"
    app.last_input = time.time() - 3600
    app.ss_tick(time.time())
    info = app.ss_info()
    assert app.ss_on and info["title"] == "Noorderlicht" and info["label"] == "AirPlay · iPhone"
    app.on_key("OK")                                       # wakker, geen pauze naar de iPhone
    assert not app.ss_on and app.ap_on
    app.airplay_leave(resume_tv=True, pause=False)

    # Nu bekijken: meteen, ook zonder muziek; een toets brengt je terug in Instellingen
    app.tune("u1")
    app.open_settings_at("Schermbeveiliging")
    item = next(i for i in dict(app.menu())["Schermbeveiliging"] if i["id"] == "ss_try")
    item["on_ok"]()
    assert app.ss_on and app.ss_preview and app.screen_vm()["screensaver"]["label"] == "Voorbeeld"
    app.ss_tick(time.time())
    assert app.ss_on, "voorbeeld blijft staan, ook bij tv"
    app.on_key("DOWN")
    assert not app.ss_on and app.overlay == "settings"
    assert [m[0] for m in app.menu()][app.set_sec] == "Schermbeveiliging"

    # stand-by maakt er een eind aan
    app.close_overlay()
    app.tune("u15")
    app.ss_start()
    app.on_key("STANDBY")
    app.ss_tick(time.time())
    assert not app.ss_on

    # tekenen in alle stijlen en talen gaat goed
    from tvclient import taal
    from tvclient.ui import Painter
    p = Painter(1280, 720, "#4fd1c5", demo.FakeIcons())
    app.painter = p
    app.leave_standby() if app.standby else None
    app.tune("u15")
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        for st in ("hoes", "klok", "zwart"):
            app.settings.set("ss_style", st)
            app.ss_start()
            app.ss_song_until = time.time() + 5
            assert p.render(app.screen_vm()) is not None
    taal.set_language("nl")
    print("schermbeveiliging ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
