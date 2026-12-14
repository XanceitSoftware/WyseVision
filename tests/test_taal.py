"""Talen: vertalen bij het tekenen, sjablonen, datums, de taalkeuze en het welkomstscherm."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import taal  # noqa: E402


def run(shots=None):
    taal.load()
    taal.set_language("nl")
    assert taal.tr("Opnames") == "Opnames"                     # Nederlands blijft zoals het is
    cases = {
        "en": {"Opnames": "Recordings", "Zender 12 bestaat niet": "Channel 12 doesn't exist",
               "Gisteren 13:39 · Nederland Twee · 55 min": "Yesterday 13:39 · Nederland Twee · 55 min",
               "3 dagen geleden": "3 days ago", "Do 3 dec 13:30": "Thu 3 Dec 13:30",
               "▲ ▼  kiezen   ·   OK  uitvoeren   ·   Terug  sluiten": "▲ ▼  select   ·   OK  run   ·   Back  close",
               "INGEPLAND": "SCHEDULED", "Een programma dat niemand kent": "Een programma dat niemand kent",
               "Nederlands": "Dutch", "Nederlands ": "Nederlands "},
        "de": {"Instellingen": "Einstellungen", "Woensdag 9 december": "Mittwoch 9 Dezember",
               "Do 3 dec 13:30": "Do 3 Dez 13:30", "Zender 12 bestaat niet": "Sender 12 gibt es nicht",
               "INGEPLAND": "GEPLANT", "3 zenders": "3 Sender", "2 dagen geleden": "vor 2 Tagen",
               "Gisteren 13:39 · Nederland Twee · 55 min": "Gestern 13:39 · Nederland Twee · 55 Min"},
        "fy": {"Instellingen": "Ynstellingen", "Woensdag 9 december": "Woansdei 9 desimber",
               "Opname mislukt": "Opname mislearre", "Lang op Info": "Lang op Ynfo",
               "Zoeken naar ‘jazz’…": "Sykje nei ‘jazz’…"},
    }
    for lang, pairs in cases.items():
        taal.set_language(lang)
        for nl, want in pairs.items():
            got = taal.tr(nl)
            assert got == want, (lang, nl, got)
    taal.set_language("nl")

    # elke sjabloon heeft in alle talen dezelfde plaatshouders
    import re
    blocks = open(taal.FILE, encoding="utf-8").read().split("\n\n")
    for b in blocks:
        rows = dict(line.split(": ", 1) for line in b.splitlines() if line[:3] in ("nl:", "en:", "fy:", "de:"))
        if "nl" in rows:
            want = sorted(re.findall(r"\{[a-j]\}", rows["nl"]))
            for lang in ("en", "fy", "de"):
                assert lang in rows, ("vertaling ontbreekt", rows["nl"], lang)
                got = sorted(re.findall(r"\{[a-j]\}", rows[lang]))
                if lang == "de":        # "{a} Sender{b}": het Duits heeft geen meervouds-s nodig
                    assert set(got) <= set(want) and "{a}" in got + ["{a}"], (rows["nl"], lang)
                else:
                    assert got == want, (rows["nl"], lang)

    # in de app: taal kiezen in Instellingen, en als eerste stap van het welkomstscherm
    app = demo.fake_app()
    weergave = dict(app.menu())["Weergave"]
    assert weergave[0]["id"] == "language"
    # OK op Taal opent een venstertje met alle talen, elk met een groet in die taal
    app.open_settings_at("Weergave")
    app.set_item = 0
    app.on_key("OK")
    assert app.overlay == "picker"
    v = app.screen_vm()["picker"]
    assert [l for l, _d in v["items"]] == [n for _c, n in taal.LANGS] and v["sel"] == 0
    assert v["items"][3][1] == "Willkommen bei Wysevision"
    for _ in range(3):
        app.on_key("DOWN")
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "taal-kiezen.png", shots)
    app.on_key("OK")
    assert app.overlay == "settings" and app.settings["language"] == "de" and taal.language() == "de"
    assert app.settings["keyboard"] == "qwertz"
    app.on_key("OK")
    assert app.screen_vm()["picker"]["sel"] == 3, "het venstertje begint bij de huidige taal"
    app.on_key("BACK")
    assert app.overlay == "settings" and app.settings["language"] == "de", "Terug verandert niets"
    app.on_key("OK")
    for _ in range(3):
        app.on_key("UP")
    app.on_key("OK")
    assert app.settings["language"] == "nl" and app.settings["keyboard"] == "qwerty"
    app.settings.set("keyboard", "abc")
    app.change_setting("language", "de")
    assert app.settings["keyboard"] == "abc", "een eigen keuze (ABC) blijft staan"
    app.change_setting("language", "nl")
    app.settings.set("keyboard", "qwerty")
    app.close_overlay()
    app.open_setup(first=True)
    assert app.su["step"] == "lang"
    app.key_setup("DOWN")                       # English: meteen zichtbaar
    assert app.settings["language"] == "en" and taal.language() == "en"
    assert taal.tr("Welkom") == "Welcome"
    app.key_setup("DOWN")
    assert taal.language() == "fy" and taal.tr("Welkom") == "Wolkom"
    app.key_setup("DOWN")
    assert taal.language() == "de" and taal.tr("Welkom") == "Willkommen"
    assert app.settings["keyboard"] == "qwertz", "Duits: meteen het Duitse toetsenbord"
    app.key_setup("UP")
    assert app.settings["keyboard"] == "qwerty"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        demo.shot(app, p, "taal-welkom.png", shots)
    app.key_setup("OK")                          # door naar server zoeken
    assert app.su["step"] == "scan"
    app.on_setting("language", "nl") if hasattr(app, "on_setting") else taal.set_language("nl")
    # QWERTZ: Ö Ä Ü ß op de lettertoetsen, rijen niet breder dan het raster
    from tvclient import keyboards
    for scr in keyboards.SCREENS:
        rows = keyboards.layout(scr, "qwertz")
        assert all(len(r) <= keyboards.COLS for r in rows[:-1]), scr
        flat = "".join("".join(r) for r in rows[:-1]).upper()
        assert "QWERTZ" in flat and all(c in flat for c in "ÄÖÜ"), scr
    assert "ß" in "".join(keyboards.SYMBOLS)
    taal.set_language("nl")
    print("talen ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
