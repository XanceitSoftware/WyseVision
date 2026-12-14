"""Thema kiezen met voorbeeld, en eigen thema's maken, bewaren, bewerken en verwijderen."""
import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import taal, themes as T  # noqa: E402
from tvclient.themepick import EDIT_ROWS, NEW  # noqa: E402


def contrast(a, b):
    la, lb = sorted((T.luminance(a), T.luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def goto(app, name):
    for _ in range(40):
        if app.tp_current() == name:
            return
        app.on_key("DOWN")
    raise AssertionError(name)


def run(shots=None):
    T.set_custom({})
    # elke combinatie blijft leesbaar
    for hue, level, con in itertools.product(T.HUES, T.LEVELS, T.CONTRASTS):
        t = T.derive({"hue": hue[0], "level": level[0], "contrast": con[0], "accent": "#4fd1c5"})
        assert contrast(t["text"], t["bg"]) >= 10, (hue, level)
        assert contrast(t["text2"], t["bg"]) >= 4.5, (hue, level, con, contrast(t["text2"], t["bg"]))
        assert contrast(t["cell_text"], t["cell"]) >= 7, (hue, level)
        for acc in ("#4fd1c5", "#ffe14d", "#e3263b", "#16788a", "#ffffff"):
            t2 = T.derive({"hue": hue[0], "level": level[0], "accent": acc})
            assert contrast(t2["on_accent"], T._rgb(acc)) >= 3, (hue, level, acc)
    assert T.derive({"name": "  " + "x" * 40})["name"] == "x" * 24
    assert T.get("bestaat-niet")["name"] == T.THEMES[T.DEFAULT]["name"]

    app = demo.fake_app()
    weergave = dict(app.menu())["Weergave"]
    row = next(i for i in weergave if i["id"] == "theme")
    assert row["kind"] == "action" and row["value"] == "Nacht"
    assert not any(i["id"] == "accent" for i in weergave)     # accentkleur zit nu in het themascherm
    row["on_ok"]()
    assert app.overlay == "themes" and app.tp_current() == "nacht"

    # rondkijken verandert niets; Terug laat alles zoals het was
    goto(app, "fryslan")
    app.on_key("RIGHT")
    vm = app.screen_vm()["themes"]
    assert vm["pv_name"] == "Fryslân" and vm["accent"] != T.THEMES["fryslan"]["accent"]
    assert app.settings["theme"] == "nacht"
    app.on_key("BACK")
    assert app.overlay == "settings" and app.settings["theme"] == "nacht"

    # kiezen met een andere accentkleur
    app.open_themes()
    goto(app, "oceaan")
    app.on_key("LEFT")
    acc = app.tp["accent"]
    app.on_key("OK")
    assert app.settings["theme"] == "oceaan" and app.settings["accent"] == acc and app.overlay == "settings"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        app.open_themes()
        goto(app, "fryslan")
        demo.shot(app, p, "thema-kiezen.png", shots)

    # eigen thema maken
    app.open_themes()
    goto(app, NEW)
    assert app.screen_vm()["themes"]["new"]
    app.on_key("OK")
    assert app.overlay == "themeedit" and app.te["new"]
    app.on_key("RIGHT")                       # kleur: blauw → nachtblauw
    app.on_key("DOWN")
    app.on_key("RIGHT")                       # helderheid: donker → gedempt
    app.on_key("UP")
    app.on_key("UP")                          # naam
    app.on_key("OK")
    assert app.overlay == "setup" and app.su["text"] == "Mijn thema"
    assert app.field_done("theme_name", "") == "Geef je thema een naam"
    assert app.field_done("theme_name", "  Avond  ") is None
    assert app.overlay == "themeedit" and app.te["spec"]["name"] == "Avond"
    if shots:
        demo.shot(app, app.painter, "thema-eigen.png", shots)
    while app.te["row"] != len(EDIT_ROWS) - 1:
        app.on_key("DOWN")
    app.on_key("OK")
    specs = app.settings["custom_themes"]
    assert list(specs) == ["eigen1"] and specs["eigen1"]["hue"] == "nachtblauw"
    assert specs["eigen1"]["level"] == "gedempt"
    assert app.settings["theme"] == "eigen1" and app.overlay == "themes"
    assert app.screen_vm()["themes"]["msg"]
    from tvclient import ui as U
    assert U.BG == T.CUSTOM["eigen1"]["bg"]                  # meteen in gebruik
    assert dict(app.menu())["Weergave"][1]["value"] == "Avond"

    # na een herstart is het er nog
    app2 = demo.fake_app()
    app2.settings.set("custom_themes", specs)
    T.set_custom({})
    from tvclient.themes import set_custom
    set_custom(app2.settings["custom_themes"])
    assert T.get("eigen1")["name"] == "Avond"

    # bewerken (groen) en annuleren laat het opgeslagen thema staan
    app.open_themes()
    goto(app, "eigen1")
    assert app.screen_vm()["themes"]["custom"]
    app.on_key("TH_EDIT")
    assert app.overlay == "themeedit" and not app.te["new"]
    app.on_key("RIGHT")
    app.on_key("BACK")
    assert app.overlay == "themes" and app.settings["custom_themes"]["eigen1"]["hue"] == "nachtblauw"

    # kopie (geel) en verwijderen (twee keer rood)
    app.on_key("TH_NEW")
    assert app.te["spec"]["name"] == "Avond (2)" and app.te["id"] == "eigen2"
    app.on_key("BACK")
    goto(app, "eigen1")
    app.on_key("DELETE")
    assert "eigen1" in app.settings["custom_themes"] and app.tp["confirm"] == "eigen1"
    app.on_key("DELETE")
    assert "eigen1" not in app.settings["custom_themes"]
    assert app.settings["theme"] == T.DEFAULT                   # was in gebruik: terug naar Nacht
    assert "eigen1" not in T.all_names()

    # vaste thema's kun je niet verwijderen of bewerken
    goto(app, "bos")
    app.on_key("DELETE")
    app.on_key("DELETE")
    app.on_key("TH_EDIT")
    assert "bos" in T.THEMES and app.overlay == "themes"

    # hoogstens MAX_CUSTOM eigen thema's
    specs = {f"eigen{i}": T.new_spec("T%d" % i) for i in range(1, T.MAX_CUSTOM + 1)}
    app.settings.set("custom_themes", specs)
    T.set_custom(specs)
    app.open_themes()
    assert NEW not in app.tp_rows()
    app.on_key("TH_NEW")
    assert app.overlay == "themes" and "verwijder" in app.tp["msg"]

    # kleurtoetsen horen bij dit scherm
    from tvclient.keys import COLOR_CONTEXT
    assert COLOR_CONTEXT["themes"][:3] == ["DELETE", "TH_EDIT", "TH_NEW"]

    # tekenen gaat in alle talen
    from tvclient.ui import Painter
    p = Painter(1280, 720, "#4fd1c5", demo.FakeIcons())
    app.painter = p
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        app.open_themes()
        p.render(app.screen_vm())
        app.theme_edit("eigen1")
        p.render(app.screen_vm())
    taal.set_language("nl")
    T.set_custom({})
    print("thema's ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
