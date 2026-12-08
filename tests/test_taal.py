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
        rows = dict(line.split(": ", 1) for line in b.splitlines() if line[:3] in ("nl:", "en:", "fy:"))
        if "nl" in rows:
            want = sorted(re.findall(r"\{[a-j]\}", rows["nl"]))
            for lang in ("en", "fy"):
                assert lang in rows, ("vertaling ontbreekt", rows["nl"], lang)
                assert sorted(re.findall(r"\{[a-j]\}", rows[lang])) == want, (rows["nl"], lang)

    # in de app: taal kiezen in Instellingen, en als eerste stap van het welkomstscherm
    app = demo.fake_app()
    weergave = dict(app.menu())["Weergave"]
    assert weergave[0]["id"] == "language"
    app.open_setup(first=True)
    assert app.su["step"] == "lang"
    app.key_setup("DOWN")                       # English: meteen zichtbaar
    assert app.settings["language"] == "en" and taal.language() == "en"
    assert taal.tr("Welkom") == "Welcome"
    app.key_setup("DOWN")
    assert taal.language() == "fy" and taal.tr("Welkom") == "Wolkom"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        demo.shot(app, p, "taal-welkom.png", shots)
    app.key_setup("OK")                          # door naar server zoeken
    assert app.su["step"] == "scan"
    app.on_setting("language", "nl") if hasattr(app, "on_setting") else taal.set_language("nl")
    taal.set_language("nl")
    print("talen ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
