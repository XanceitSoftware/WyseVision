"""Stijlen van de infobalk: Klassiek (standaard) en acht andere.

Elke stijl moet alle situaties van de infobalk kunnen tekenen, in elk thema en elke taal.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import taal, ui  # noqa: E402
from tvclient.settings import INFOBAR_STYLES, DEFAULTS  # noqa: E402
from tvclient.ui import Painter  # noqa: E402

STYLES = [v for v, _ in INFOBAR_STYLES]


def run(shots=None):
    assert STYLES == ["klassiek", "beeld", "lagen", "tijdlijn", "compact", "zijbalk", "rand", "kaarten",
                      "teletekst", "rond", "gidsstrook"] and DEFAULTS["infobar_style"] == "klassiek"
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    for s in STYLES[1:]:
        assert hasattr(p, "draw_infobar_" + s), s

    # standaard: klassiek, en de stijl gaat mee in het beeldmodel
    app.tune("u3")
    app.show("infobar", 8)
    ib = app.screen_vm()["infobar"]
    assert ib["style"] == "klassiek"
    assert ib["now"]["start"] and ib["now"]["end"] and isinstance(ib["now"]["left"], int)
    assert ib["next"]["end"] and ib["after"]["title"] and ib["after"]["time"] >= ib["next"]["time"]

    # de instelling staat in Uiterlijk, vlak onder Infobalk tonen
    ids = [it["id"] for it in dict(app.menu())["Weergave"]]
    assert ids.index("infobar_style") == ids.index("infobar_seconds") + 1
    # OK opent een venster met voorbeeld: de infobalk in de stijl waar je op staat
    app.settings_goto("Weergave", "infobar_style")
    app.on_key("OK")
    assert app.overlay == "picker"
    vm = app.screen_vm()
    assert vm["picker"]["preview"] and vm["infobar"]["style"] == "klassiek"
    assert [lbl for lbl, _d in vm["picker"]["items"]][:4] == ["Klassiek", "Op het beeld", "Twee lagen", "Tijdlijn"]
    assert len(vm["picker"]["items"]) == 11
    app.on_key("DOWN")
    assert app.screen_vm()["infobar"]["style"] == "beeld"
    assert app.settings["infobar_style"] == "klassiek", "bladeren verandert nog niets"
    if shots:
        demo.shot(app, p, "infobalk-kiezen.png", shots)
    app.on_key("BACK")
    assert app.overlay == "settings" and app.settings["infobar_style"] == "klassiek"
    app.on_key("OK")
    for _ in range(3):
        app.on_key("DOWN")
    app.on_key("OK")
    assert app.settings["infobar_style"] == "tijdlijn" and app.overlay == "settings"
    app.close_overlay()
    app.show("infobar", 8)
    assert app.screen_vm()["infobar"]["style"] == "tijdlijn"
    # gidsstrook: de zender in het midden, met die ervoor en erna, en de lijn op nu
    app.settings.set("infobar_style", "gidsstrook")
    ib = app.screen_vm()["infobar"]
    st = ib["strip"]
    assert len(st["rows"]) == 3 and [r["cur"] for r in st["rows"]] == [False, True, False]
    assert st["rows"][1]["uuid"] == "u3" and st["t0"] <= st["now"] < st["t1"] and st["sel"] is None
    assert all(e["stop"] > st["t0"] and e["start"] < st["t1"] for r in st["rows"] for e in r["events"])
    app.settings.set("arrows", "minigids")
    app.on_key("DOWN")
    app.on_key("RIGHT")
    st = app.screen_vm()["infobar"]["strip"]
    assert st["sel"] and st["sel"] > st["now"], "in de mini-gids is het gekozen programma uitgelicht"
    app.mg = None
    app.settings.set("arrows", DEFAULTS["arrows"])
    app.tune("u3")
    for other in ("klassiek", "rond"):
        app.settings.set("infobar_style", other)
        assert "strip" not in app.screen_vm()["infobar"], "alleen de gidsstrook rekent de strook uit"
    # bij radio geen voorbeeld (geen infobalk), wel gewoon kiezen
    app.settings.set("infobar_style", "klassiek")

    # elke stijl in elke situatie, in alle talen en een licht en donker thema
    real_now_next = app.now_next
    situations = []

    def normal():
        app.now_next = real_now_next
        app.mg = None
        app.tune("u3")
        app.show("infobar", 8)

    def no_logo():
        normal()
        app.tune("u5")                     # FakeIcons: deze zender heeft geen logo
        app.show("infobar", 8)

    def no_epg():
        normal()
        app.now_next = lambda uuid, t=None: (None, None)

    def minigids_later():
        normal()
        app.settings.set("arrows", "minigids")
        app.on_key("DOWN")
        app.on_key("RIGHT")
        app.on_key("RIGHT")

    def flags():
        normal()
        app.settings.set("arrows", "minigids")
        app.on_key("DOWN")
        app.on_key("RIGHT")
        mg = app._vm_minigids
        app._vm_minigids = lambda t: dict(mg(t), rec=True, remind=True)

    def long_names():
        normal()
        nn = real_now_next

        def longer(uuid, t=None):
            now, nxt = nn(uuid, t)
            if now:
                now = now._replace(title="Een heel erg lange titel van een programma dat maar niet ophoudt " * 2) \
                    if hasattr(now, "_replace") else now
            return now, nxt
        app.now_next = longer

    def numbers_off():
        normal()
        app.settings.set("numbers", False)
        app.settings.set("logos", False)

    situations = [normal, no_logo, no_epg, minigids_later, flags, long_names, numbers_off]
    for theme in ("nacht", "licht"):
        ui.apply_theme(theme)
        for lang in ("nl", "en", "fy", "de"):
            taal.set_language(lang)
            for style in STYLES:
                app.settings.set("infobar_style", style)
                for sit in situations:
                    sit()
                    vm = app.screen_vm()
                    assert vm.get("infobar") and vm["infobar"]["style"] == style, (style, sit.__name__)
                    p.render(vm)
                    if "_vm_minigids" in app.__dict__:
                        del app._vm_minigids
                    app.settings.set("numbers", True)
                    app.settings.set("logos", True)
    ui.apply_theme("nacht")
    taal.set_language("nl")
    app.now_next = real_now_next
    app.mg = None

    # de schermafbeeldingen voor het boek
    if shots:
        app.tune("u3")
        for style in STYLES:
            app.settings.set("infobar_style", style)
            app.show("infobar", 8)
            demo.shot(app, p, f"infobalk-{style}.png", shots)
        app.settings.set("infobar_style", "klassiek")
    print("infobalk ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
