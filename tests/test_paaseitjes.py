"""Paaseitjes: het geheime menu en alles wat erin zit. Allemaal standaard uit."""
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import eggs  # noqa: E402
from tvclient.settings import DEFAULTS  # noqa: E402
from tvclient.ui import Painter  # noqa: E402

KEYS = [k for k, _l, _d in eggs.EGGS]


class FakeReader:
    def names(self):
        return []


def ts(y, mo, d, h=12, mi=0, s=0):
    return datetime(y, mo, d, h, mi, s).timestamp()


def run(shots=None):
    assert KEYS == ["zapruis", "egg_999", "egg_credits", "egg_testcard", "egg_pixel", "egg_seasons"]
    assert all(DEFAULTS[k] is False for k in KEYS), "alles standaard uit"
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    app.tune("u3")

    # uit: niets gebeurt
    for d in "999":
        app.key_digit(d)
    app.commit_digits()
    assert app.overlay is None and "999 bestaat niet" in str(app.toast)
    for k in eggs.KONAMI:
        app.on_key(k)
    assert not app.pixel_on
    app.close_overlay()
    assert eggs.season(ts(2026, 12, 5)) == "sint"
    app.settings.set("egg_seasons", False)
    vm = {}
    app.eggs_vm(vm, ts(2026, 4, 27))
    assert not vm

    # het geheime menu: nergens te zien, alleen via zeven keer OK op Versie
    settings_tabs = app.screen_vm  # noqa: F841
    from tvclient import settingsview as SV
    tabs, subs = SV.build_tabs(app.menu(), app.sv_extra_top())
    sysrows = tabs[-1][2]
    assert tabs[-1][0] == "systeem" and any(r["kind"] == "head" and r["label"] == "Paaseitjes" for r in sysrows)
    assert any(r["kind"] == "row" and r["it"].get("sub") == "secret" for r in sysrows), "gewoon te vinden"
    # via het menu zelf: Systeem → Paaseitjes → OK
    app.settings_goto("Paaseitjes", "zapruis")
    assert app.sv["sub"] == "secret"
    app.on_key("BACK")
    assert app.sv["sub"] is None
    sel = next(r for r in app.screen_vm()["settings"]["rows"] if r.get("sel"))
    assert sel["label"] == "Paaseitjes"
    # Versie in het tabblad Systeem zelf (bij Updates) werkt ook
    app.settings_goto("Updates", "info-Versie")
    assert app.sv["sub"] is None
    for _ in range(7):
        app.on_key("OK")
    assert app.sv["sub"] == "secret"
    app.on_key("BACK")
    assert [r["it"]["id"] for r in subs["secret"]] == KEYS
    app.settings_goto("Systeem", "info-Versie")
    for _ in range(7):
        app.on_key("OK")
    v = app.screen_vm()["settings"]
    assert v["sub"] == "Paaseitjes" and [r["label"] for r in v["rows"]] == [l for _k, l, _d in eggs.EGGS]
    assert all(r["toggle"] is False for r in v["rows"])
    if shots:
        demo.shot(app, p, "geheim-menu.png", shots)
    app.on_key("BACK")
    # ook: OK drie seconden vasthouden op Versie (een afstandsbediening laat snel drukken soms vallen)
    app.keyreader = FakeReader()
    app.settings_goto("Systeem", "info-Versie")
    assert app.hold_start("KEY_ENTER", "OK") and app.hold["egg"] == "secret"
    app.hold_tick(app.hold["t"] + 1)
    assert app.sv["sub"] == "about"
    app.hold_tick(app.hold["t"] + eggs.SECRET_HOLD + 0.1)
    assert app.sv["sub"] == "secret"
    app.hold_release("KEY_ENTER")
    assert app.sv["sub"] == "secret" and not app.settings["zapruis"], "loslaten zet niets aan"
    app.on_key("BACK")
    app.settings_goto("Systeem", "info-Versie")
    app.hold_start("KEY_ENTER", "OK")
    app.hold_release("KEY_ENTER")              # kort: telt gewoon mee voor de zeven keer
    assert app.zr_egg[0] == 1 and app.sv["sub"] == "about"
    app.settings_goto("Systeem", "restart_app")
    assert not app.hold_start("KEY_ENTER", "OK"), "alleen op de regel Versie"
    app.keyreader = None
    app.settings_goto("Systeem", "info-Versie")
    app.on_key("BACK")
    sel = next(r for r in app.screen_vm()["settings"]["rows"] if r.get("sel"))
    assert sel["label"] == "Over deze Wyse", "Terug: naar Systeem, op Over deze Wyse"
    for k in KEYS[1:]:
        app.settings.set(k, True)
    app.close_overlay()

    # kanaal 999
    for d in "999":
        app.key_digit(d)
    app.commit_digits()
    assert app.overlay == "egg999" and ("set", ("mute", True)) in app.player.log
    v = app.screen_vm()["egg999"]
    assert 0 <= v["x"] <= 1280 - eggs.BOUNCE[0] and 0 <= v["y"] <= 720 - eggs.BOUNCE[1]
    x, y, n, corner = eggs.bounce_state(0)
    assert (x, y, n) == (0, 0, 0) and corner, "begint in een hoek"
    _x, _y, n2, _c = eggs.bounce_state(20)
    assert n2 > 3, "botst en wisselt van kleur"
    app.egg_corner_at = time.time()
    assert app.screen_vm()["egg999"]["party"]
    if shots:
        demo.shot(app, p, "kanaal-999.png", shots)
    app.player.log.clear()
    app.on_key("OK")
    assert app.overlay is None and ("set", ("mute", False)) in app.player.log
    # testbeeld
    for d in "0000":
        app.key_digit(d)
    app.commit_digits()
    assert app.overlay == "testcard" and app.screen_vm()["testcard"]["clock"]
    if shots:
        demo.shot(app, p, "testbeeld.png", shots)
    app.on_key("VOLUP")
    assert app.overlay == "testcard", "volume mag, de rest sluit"
    app.on_key("BACK")
    assert app.overlay is None
    # gewone zendernummers werken gewoon
    app.key_digit("5")
    app.commit_digits()
    assert app.overlay is None and app.chan(app.current).number == 5

    # aftiteling: 0 vijf seconden vasthouden
    app.keyreader = FakeReader()
    app.settings.set("long_press", True)
    assert app.hold_start("KEY_0", "0") and app.hold["egg"]
    app.hold_tick(app.hold["t"] + 2)
    assert app.overlay is None and not app.hold["fired"], "na 2 s nog niets"
    app.hold_tick(app.hold["t"] + eggs.CREDITS_HOLD + 0.1)
    assert app.overlay == "credits"
    c = app.screen_vm()["credits"]
    assert c["lines"][0] == ("titel", "Wysevision") and any(t == "kop" for t, _ in c["lines"])
    app.egg_overlay_t = time.time() - 6
    if shots:
        demo.shot(app, p, "aftiteling.png", shots)
    app.hold_release("KEY_0")
    assert app.overlay == "credits", "loslaten na de aftiteling sluit hem niet"
    app.on_key("BACK")
    # kort 0: gewoon het cijfer; lang (maar geen 5 s): de gewone lange functie (vorige zender)
    app.prev = "u5"
    app.hold_start("KEY_0", "0")
    app.hold["t"] = time.time() - 2
    app.hold_release("KEY_0")
    assert app.current == "u5", "lang 0 blijft vorige zender"
    app.hold_start("KEY_0", "0")
    app.hold_release("KEY_0")
    assert app.digits == "0"
    app.digits = ""
    # de aftiteling sluit vanzelf aan het eind
    app.open_egg("credits")
    app.egg_overlay_t = time.time() - 10000
    app.eggs_tick(time.time())
    assert app.overlay is None

    # pixelmodus
    for k in eggs.KONAMI:
        app.on_key(k)
    assert app.pixel_on and app.screen_vm().get("pixel") and app.overlay is None, "OK aan het eind doet verder niets"
    app.tune("u3")
    app.show("infobar", 8)
    img = p.render(app.screen_vm())
    assert img is not None
    if shots:
        demo.shot(app, p, "pixelmodus.png", shots)
    for k in eggs.KONAMI:
        app.on_key(k)
    assert not app.pixel_on
    app.close_overlay()

    # seizoensgrapjes
    assert eggs.season(ts(2026, 12, 5)) == "sint" and eggs.season(ts(2027, 4, 27)) == "koning"
    assert eggs.season(ts(2026, 12, 31, 23, 59, 30)) == "aftellen"
    assert eggs.season(ts(2027, 1, 1, 0, 1)) == "vuurwerk" and eggs.season(ts(2027, 1, 1, 0, 3)) is None
    assert eggs.season(ts(2026, 12, 20)) is None
    vm = {}
    app.eggs_vm(vm, ts(2027, 4, 27))
    assert vm["accent_today"] == eggs.ORANGE
    vm = {}
    app.eggs_vm(vm, ts(2026, 12, 31, 23, 59, 45))
    assert vm["newyear"]["kind"] == "aftellen" and vm["newyear"]["left"] == 15
    real = eggs.season
    for when, name in ((ts(2026, 12, 5), "sint"), (ts(2026, 12, 31, 23, 59, 50), "aftellen"),
                       (ts(2027, 1, 1, 0, 0, 20), "vuurwerk"), (ts(2027, 4, 27), "koning")):
        eggs.season = lambda now=None, w=when: real(w)
        if name == "sint":
            app.open_home()
        else:
            app.close_overlay()
            app.show("infobar", 8)
        vm = app.screen_vm()
        assert ("sint" in vm) if name == "sint" else True
        assert ("newyear" in vm) if name in ("aftellen", "vuurwerk") else True
        p.render(vm)
        if shots:
            demo.shot(app, p, f"seizoen-{name}.png", shots)
    eggs.season = real
    app.close_overlay()
    print("paaseitjes ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
