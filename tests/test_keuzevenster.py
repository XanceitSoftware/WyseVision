"""Instellingen met een lijst namen: OK opent een venstertje; getallen houden ◀ ▶."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.app import is_list_choice  # noqa: E402


def item(app, sec, iid):
    return next(i for i in dict(app.menu())[sec] if i["id"] == iid)


def goto(app, sec, iid):
    app.open_settings_at(sec)
    app.set_item = [i["id"] for i in dict(app.menu())[sec]].index(iid)


def run(shots=None):
    assert is_list_choice("font") and is_list_choice("long-OK") and is_list_choice("weather_area")
    assert not is_list_choice("audio_delay") and not is_list_choice("start_volume")
    app = demo.fake_app()

    # Weerwaarschuwingen: OK opent de lijst bij de huidige keuze, ▲ ▼ en OK kiest
    goto(app, "Weer", "weather_area")
    app.on_key("OK")
    assert app.overlay == "picker"
    v = app.screen_vm()["picker"]
    assert v["title"] == "Weerwaarschuwingen" and v["items"][0][0] == "Uit" and v["sel"] == 0
    assert len(v["items"]) == 15
    app.on_key("DOWN")
    app.on_key("DOWN")
    assert app.settings["weather_area"] == "", "bladeren verandert nog niets"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "keuze-provincie.png", shots)
    app.on_key("OK")
    assert app.overlay == "settings" and app.settings["weather_area"] == "friesland"
    app.on_key("OK")
    assert app.screen_vm()["picker"]["sel"] == 2
    app.on_key("BACK")
    assert app.overlay == "settings" and app.settings["weather_area"] == "friesland", "Terug laat alles staan"

    # Lettertype: elke naam in zijn eigen letter, met de korte uitleg erbij
    goto(app, "Weergave", "font")
    app.on_key("OK")
    v = app.screen_vm()["picker"]
    assert v["fonts"] and v["fonts"][0] == "inter" and v["items"][0][1].startswith("Strak en neutraal")
    app.on_key("DOWN")
    if shots:
        demo.shot(app, app.painter, "keuze-lettertype.png", shots)
    app.on_key("OK")
    assert app.settings["font"] == v["fonts"][1]
    app.change_setting("font", "inter")

    # lang indrukken: 19 functies
    goto(app, "Afstandsbediening", "long-OK")
    before = item(app, "Afstandsbediening", "long-OK")["value"]
    app.on_key("OK")
    v = app.screen_vm()["picker"]
    assert v["title"] == "Lang op OK" and len(v["items"]) > 10 and not v.get("fonts")
    app.on_key("BACK")
    assert item(app, "Afstandsbediening", "long-OK")["value"] == before

    # ◀ ▶ werkt nog gewoon bij een lijst
    goto(app, "Weer", "weather_area")
    app.on_key("RIGHT")
    assert app.settings["weather_area"] != "friesland" and app.overlay == "settings"

    # getallen: OK schuift een stap, geen venster
    goto(app, "Geluid", "audio_delay")
    before = app.settings["audio_delay"]
    app.on_key("OK")
    assert app.overlay == "settings" and app.settings["audio_delay"] != before

    # tekenen in alle talen
    from tvclient import taal
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    goto(app, "Weergave", "font")
    app.on_key("OK")
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        p.render(app.screen_vm())
    taal.set_language("nl")
    print("keuzevenster ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
