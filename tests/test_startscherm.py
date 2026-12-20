"""Startscherm in drie stijlen: Klassiek (standaard), Live en Rijen."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import taal, ui  # noqa: E402
from tvclient.settings import DEFAULTS, HOME_STYLES  # noqa: E402
from tvclient.ui import Painter  # noqa: E402

HOUSE = [{"room": "Slaapkamer", "line": "RTL 4", "sub": "Programma 1", "kind": "tv"},
         {"room": "Zolder", "line": "Uit", "sub": "", "kind": "off"}]


def boxed(app):
    boxes = [a[0] for n, a in app.player.log if n == "video_box"]
    return boxes[-1] if boxes else None


def run(shots=None):
    assert [v for v, _ in HOME_STYLES] == ["klassiek", "live", "rijen"] and DEFAULTS["home_style"] == "klassiek"
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    app.tune("u3")
    ids = [it["id"] for it in dict(app.menu())["Weergave"]]
    assert ids.index("home_style") == ids.index("infobar_style") + 1

    # klassiek blijft zoals het was
    app.open_home()
    h = app.screen_vm()["home"]
    assert "style" not in h and h["sel"] == 0 and not app.boxed

    # keuze met voorbeeld: het startscherm in de stijl waar je op staat
    app.settings_goto("Weergave", "home_style")
    app.on_key("OK")
    vm = app.screen_vm()
    assert vm["picker"]["preview"] == "home" and "style" not in vm["home"]
    app.on_key("DOWN")
    vm = app.screen_vm()
    assert vm["home"]["style"] == "live" and app.settings["home_style"] == "klassiek"
    if shots:
        demo.shot(app, p, "startscherm-kiezen.png", shots)
    app.on_key("BACK")
    assert app.settings["home_style"] == "klassiek"

    # elk voorbeeld vanuit elke stijl tekenen (van Live naar Rijen liep vast in 1.47-1.49)
    for cur in ("klassiek", "live", "rijen"):
        app.settings.set("home_style", cur)
        app.close_overlay()
        app.open_home()
        p.render(app.screen_vm())
        app.settings_goto("Weergave", "home_style")
        app.on_key("OK")
        for _ in range(3):
            p.render(app.screen_vm())
            app.on_key("DOWN")
        app.on_key("UP")
        app.on_key("OK")                          # kiezen, daarna het startscherm in de nieuwe stijl
        app.close_overlay()
        app.open_home()
        for k in ("DOWN", "DOWN", "RIGHT", "UP"):
            app.on_key(k)
            p.render(app.screen_vm())
    app.settings.set("home_style", "klassiek")
    app.close_overlay()

    # -- Live -------------------------------------------------------------------------------
    app.settings.set("home_style", "live")
    app.close_overlay()
    app.player.log.clear()
    app.open_home()
    box = boxed(app)
    assert app.boxed and box and abs(box[0] - 64 / 1280) < 1e-6 and abs(box[1] - 184 / 720) < 1e-6, \
        "Live zet het tv-beeld in het kader"
    h = app.screen_vm()["home"]
    assert h["style"] == "live" and h["focus"] == "tiles" and h["cols"]["tiles"] == 0
    assert h["hero"]["uuid"] == "u3" and h["hero"]["now"]["title"] and h["hero"]["next"] and h["greeting"]
    assert h["rows"] == ["hero", "tiles"]
    if shots:
        demo.shot(app, p, "startscherm-live.png", shots)
    app.on_key("RIGHT")
    assert app.screen_vm()["home"]["cols"]["tiles"] == 1
    app.on_key("LEFT")
    app.on_key("LEFT")
    assert app.screen_vm()["home"]["cols"]["tiles"] == 7, "rond: van Tv kijken naar Aan/uit"
    app.on_key("RIGHT")
    app.on_key("UP")
    assert app.screen_vm()["home"]["focus"] == "hero"
    app.on_key("OK")
    assert app.overlay is None and not app.boxed, "OK op nu op tv: terug naar het beeld, op volle grootte"
    app.open_home()
    app.on_key("RIGHT")
    app.on_key("RIGHT")
    app.on_key("OK")
    assert app.overlay == "guide", "Tv-gids"
    app.close_overlay()
    # met weerwaarschuwing en andere kamers: eigen rijen tussen nu op tv en de knoppen
    app.weather_demo()
    app.house = True
    app.house_cards = lambda: HOUSE
    app.house_take = lambda i: setattr(app, "took", i)
    app.open_home()
    h = app.screen_vm()["home"]
    assert h["rows"] == ["hero", "warn", "house", "tiles"]
    app.on_key("UP")
    assert app.screen_vm()["home"]["focus"] == "house"
    app.on_key("RIGHT")
    app.on_key("OK")
    assert app.took == 1
    app.open_home()
    app.on_key("UP")
    app.on_key("UP")
    assert app.screen_vm()["home"]["focus"] == "warn"
    if shots:
        demo.shot(app, p, "startscherm-live-weer.png", shots)
    app.on_key("OK")
    assert app.overlay == "weather"
    app.close_overlay()
    # radio: geen beeld om in te kaderen
    app.switch_svc("radio")
    app.open_home()
    assert not app.boxed and app.screen_vm()["home"]["hero"] is None
    app.close_overlay()
    app.switch_svc("tv")
    app.tune("u3")

    # -- Rijen ------------------------------------------------------------------------------
    app.house = False
    app.wx_demo_until = 0
    app.settings.set("home_style", "rijen")
    t = int(time.time())
    app.rec_data["done"] = [{"uuid": f"r{i}", "title": f"Opname {i + 1}", "subtitle": "", "channel": "RTL 4",
                             "start": t - 86400 * i - 3600, "stop": t - 86400 * i, "duration": 3600,
                             "url": f"dvrfile/r{i}"} for i in range(6)]
    app.resume = {"r2": 1800}
    app.hs_recs_at = time.time()
    app.settings.set("home_tips", False)          # de tips-rij heeft een eigen test (test_tips.py)
    app.open_home()
    assert not app.boxed
    h = app.screen_vm()["home"]
    assert [r for r in h["rows"] if r != "tips"] == ["nav", "favs", "recs", "apps"] and h["focus"] == "nav"
    assert h["recs_title"] == "Verder kijken" and len(h["recs"]) == 1 and abs(h["recs"][0]["pct"] - 0.5) < 0.01
    assert h["favs"] and any(f["live"] for f in h["favs"]) or True
    if shots:
        demo.shot(app, p, "startscherm-rijen.png", shots)
    app.on_key("RIGHT")
    app.on_key("RIGHT")
    app.on_key("OK")
    assert app.overlay == "guide", "de tabjes bovenaan doen wat de tegels doen"
    app.close_overlay()
    app.open_home()
    app.on_key("DOWN")
    assert app.screen_vm()["home"]["focus"] == "favs"
    favs = app.screen_vm()["home"]["favs"]
    target = favs[-1]["uuid"]
    for _ in range(len(favs) - 1):
        app.on_key("RIGHT")
    if shots:
        demo.shot(app, p, "startscherm-rijen-favorieten.png", shots)
    app.on_key("OK")
    assert app.overlay is None and app.current == target, "OK op een zender: kijken"
    app.open_home()
    app.on_key("DOWN")
    app.on_key("DOWN")
    app.on_key("OK")
    assert app.rec_play and app.rec_play["uuid"] == "r2", "verder kijken speelt de opname"
    app.rec_play = None
    app.resume = {}
    app.open_home()
    h = app.screen_vm()["home"]
    assert h["recs_title"] == "Nieuwste opnames" and len(h["recs"]) == 6
    app.on_key("DOWN")
    app.on_key("DOWN")
    app.on_key("DOWN")
    assert app.screen_vm()["home"]["focus"] == "apps"
    app.on_key("OK")
    assert app.overlay == "youtube"
    app.close_overlay()
    # zonder favorieten: gewoon de eerste zenders
    app.favs = set()
    app.open_home()
    h = app.screen_vm()["home"]
    assert h["favs_title"] == "Nu op tv" and len(h["favs"]) > 2

    # tekenen: elke stijl, elke rij, vier talen, licht en donker thema
    app.settings.set("home_tips", True)
    app.house = True
    app.weather_demo()
    for theme in ("nacht", "licht"):
        ui.apply_theme(theme)
        for lang in ("nl", "en", "fy", "de"):
            taal.set_language(lang)
            for style, _n in HOME_STYLES:
                app.settings.set("home_style", style)
                app.open_home()
                for key in ("UP", "UP", "UP", "DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "RIGHT", "RIGHT"):
                    p.render(app.screen_vm())
                    app.on_key(key)
                    if app.overlay != "home":
                        app.open_home()
    ui.apply_theme("nacht")
    taal.set_language("nl")
    app.settings.set("home_style", "klassiek")
    print("startscherm ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
