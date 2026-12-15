"""Instellingen in tabbladen en Wat is er nieuw.

Belangrijkste eis: er verdwijnt geen enkele instelling. Elke regel uit build_menu moet in een
tabblad of in een eigen scherm (Toetsen aanpassen, Lang op …, Over deze Wyse) te vinden zijn.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import changelog, settingsview as SV  # noqa: E402
from tvclient.settings import VERSION  # noqa: E402


def reachable(app):
    tabs, subs = SV.build_tabs(app.menu(), app.sv_extra_top())
    seen = set()
    for _k, _n, rows in tabs:
        seen |= {(r["sec"], r["it"]["id"]) for r in rows if r["kind"] == "row"}
    for rows in subs.values():
        seen |= {(r["sec"], r["it"]["id"]) for r in rows if r["kind"] == "row"}
    return tabs, subs, seen


def check_complete(app, why):
    _tabs, _subs, seen = reachable(app)
    want = {(sec, it["id"]) for sec, items in app.menu() for it in items}
    missing = want - seen
    assert not missing, (why, sorted(missing))


def vm(app):
    return app.screen_vm()["settings"]


def run(shots=None):
    app = demo.fake_app()
    # 1. niets verdwijnt, ook niet met allerlei standen aan
    check_complete(app, "standaard")
    for k, v in (("signal", False), ("weather_area", "friesland"), ("ss", True), ("ntfy", True),
                 ("long_press", False), ("cec", True)):
        app.settings.set(k, v)
        check_complete(app, k)
    app.settings.set("long_press", True)
    tabs, subs, _seen = reachable(app)
    assert [n for _k, n, _r in tabs] == ["Uiterlijk", "Beeld", "Geluid", "Tv kijken", "Bediening", "Apps",
                                         "Meldingen", "Verbinding", "Systeem"]
    assert len(subs["keys"]) > 30 and len(subs["long"]) >= 7 and len(subs["about"]) == 5
    # een onbekend onderdeel komt onderaan Systeem in plaats van te verdwijnen
    fake = [("Weergave", [{"id": "x", "kind": "info", "label": "X", "desc": "", "value": ""}]),
            ("Iets nieuws", [{"id": "y", "kind": "info", "label": "Y", "desc": "", "value": ""}])]
    t2, _s2 = SV.build_tabs(fake)
    assert t2[-1][1] == "Systeem" and t2[-1][2][-1]["it"]["id"] == "y"

    # 2. bediening: tabbladen, de lijst in, en terug
    app.open_settings()
    v = vm(app)
    assert v["focus"] == "tabs" and v["tab"] == 0 and len(v["tabs"]) == 9 and v["side"]["title"] == "Uiterlijk"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "instellingen-tabbladen.png", shots)
    app.on_key("LEFT")
    assert vm(app)["tab"] == 8, "◀ op het eerste tabblad gaat rond naar Systeem"
    app.on_key("RIGHT")
    for _ in range(3):
        app.on_key("RIGHT")
    assert vm(app)["tabs"][vm(app)["tab"]][1] == "Tv kijken"
    app.on_key("DOWN")
    v = vm(app)
    assert v["focus"] == "items" and v["rows"][0]["kind"] == "head" and v["rows"][1]["sel"]
    assert v["side"]["title"] == "Pijltjestoetsen" and v["side"]["facts"][0][0] == "Nu"
    if shots:
        demo.shot(app, app.painter, "instellingen-kijken.png", shots)
    before = app.settings["arrows"]
    app.on_key("RIGHT")
    assert app.settings["arrows"] != before and vm(app)["tab"] == 3, "◀ ▶ wijzigt een keuze, niet het tabblad"
    app.on_key("LEFT")
    app.on_key("UP")
    assert vm(app)["focus"] == "tabs", "▲ op de eerste regel gaat naar de tabbladen"
    app.on_key("DOWN")
    app.on_key("BACK")
    assert vm(app)["focus"] == "tabs" and app.overlay == "settings"
    app.on_key("BACK")
    assert app.overlay != "settings"

    # schakelaars: alleen echte aan/uit-keuzes
    app.settings_goto("Weergave", "clock_always")
    row = next(r for r in vm(app)["rows"] if r.get("sel"))
    assert row["toggle"] is False
    app.on_key("OK")
    assert app.settings["clock_always"] is True and next(r for r in vm(app)["rows"] if r.get("sel"))["toggle"]
    app.on_key("OK")
    app.settings_goto("Afstandsbediening", "simple_mode")
    assert next(r for r in vm(app)["rows"] if r.get("sel"))["toggle"] is None, "Volledig/Eenvoudig is geen schakelaar"

    # 3. eigen schermen: Toetsen aanpassen
    app.settings_goto("Afstandsbediening", "remotewiz")
    rows = vm(app)["rows"]
    i = next(n for n, r in enumerate(rows) if r["label"] == "Toetsen aanpassen")
    assert rows[i]["kind"] == "open" and rows[i]["value"].endswith("toetsen")
    while not next(r for r in vm(app)["rows"] if r.get("sel"))["label"] == "Toetsen aanpassen":
        app.on_key("DOWN")
    app.on_key("OK")
    v = vm(app)
    assert v["sub"] == "Toetsen aanpassen" and v["rows"][0]["kind"] == "learn" and v["rows"][0]["sel"]
    if shots:
        demo.shot(app, app.painter, "instellingen-toetsen.png", shots)
    app.on_key("UP")
    assert vm(app)["sub"], "▲ bovenaan blijft in het eigen scherm"
    app.on_key("BACK")
    v = vm(app)
    assert not v["sub"] and next(r for r in v["rows"] if r.get("sel"))["label"] == "Toetsen aanpassen"
    # open_settings_at en de oude namen blijven werken, ook naar een regel in een eigen scherm
    app.open_settings_at("Weer")
    assert app.menu()[app.set_sec][0] == "Weer" and vm(app)["tabs"][vm(app)["tab"]][1] == "Apps"
    app.open_settings_at("Afstandsbediening")
    app.set_item = [it["id"] for it in dict(app.menu())["Afstandsbediening"]].index("long-OK")
    assert vm(app)["sub"] == "Lang op …"
    assert app.settings_goto("Systeem", "info-Temperatuur") and vm(app)["sub"] == "Over deze Wyse"
    app.on_key("BACK")
    assert next(r for r in vm(app)["rows"] if r.get("sel"))["label"] == "Over deze Wyse"
    # signaal staat nu bij Tv kijken
    app.settings_goto("Weergave", "signal")
    assert vm(app)["tabs"][vm(app)["tab"]][1] == "Tv kijken"
    # bevestigen blijft werken (twee keer OK)
    app.settings_goto("Zenders & gids", "clear_favs")
    app.on_key("OK")
    assert next(r for r in vm(app)["rows"] if r.get("sel"))["value"] == "Nog een keer OK"
    app.confirm = None

    # 4. Wat is er nieuw: het bestand
    log = changelog.load()
    assert log and log[0]["version"] == VERSION, "wijzigingen.txt hoort de huidige versie bovenaan te hebben"
    assert all(changelog.vkey(a["version"]) > changelog.vkey(b["version"]) for a, b in zip(log, log[1:]))
    for ver in log:
        for b in ver["big"]:
            sec, _, item = b["where"].partition("/")
            assert b["text"] and sec, (ver["version"], b["title"])
            if sec in dict(app.menu()) and item and item != "whatsnew":
                ids = [it["id"] for it in dict(app.menu())[sec]]
                assert item in ids or sec in ("AirPlay",), (b["where"], "bestaat niet")
    sample = changelog.parse("## 1.2 · 2026-01-02\n+ Groot | Weer/weather_area\n  uitleg één\n  twee\n- klein\n"
                             "## 1.10 · 2026-02-01\n- nieuwer\n")
    assert [v["version"] for v in sample] == ["1.10", "1.2"]
    assert sample[1]["big"][0] == {"title": "Groot", "where": "Weer/weather_area", "text": "uitleg één twee"}
    assert changelog.nice_date("2026-12-14") == "14 december"

    # na een update: melding, OK opent het overzicht vanaf de vorige versie
    app.close_overlay()
    app.notices = []
    app.announce_update("1.39")
    assert app.notices[-1]["kind"] == "update" and "versies nieuw" in app.notices[-1]["sub"]
    app.on_key("OK")
    assert app.overlay == "whatsnew"
    w = app.screen_vm()["whatsnew"]
    assert [v["version"] for v in w["versions"]][-1] == "1.40" and w["versions"][0]["new"]
    assert w["side"]["where"] and w["sub"].startswith("Sinds je laatst keek")
    if shots:
        demo.shot(app, app.painter, "wat-is-er-nieuw.png", shots)
    # probeer het: naar Weerwaarschuwingen
    for _ in range(10):
        s = app.screen_vm()["whatsnew"]["side"]
        if s["where"].endswith("› Weer"):
            break
        app.on_key("DOWN")
    app.on_key("OK")
    assert app.overlay == "settings" and app.menu()[app.set_sec][0] == "Weer"
    # geen melding als er niets nieuws is, en na 25 s doet OK weer gewoon OK
    app.close_overlay()
    app.notices = []
    app.announce_update(VERSION)
    assert not app.notices
    app.announce_update("1.42")
    app.wn_offer = time.time() - 60
    app.on_key("OK")
    assert app.overlay != "whatsnew"
    # altijd terug te vinden in Systeem
    app.settings_goto("Systeem", "whatsnew")
    app.on_key("OK")
    assert app.overlay == "whatsnew" and len(app.screen_vm()["whatsnew"]["versions"]) == len(log)
    app.on_key("BACK")
    assert app.overlay == "settings"

    # 5. tekenen: elk tabblad en elk eigen scherm, in alle talen
    from tvclient import taal
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        app.open_settings()
        for t in range(9):
            p.render(app.screen_vm())
            app.on_key("DOWN")
            p.render(app.screen_vm())
            for _ in range(30):
                app.on_key("DOWN")
            p.render(app.screen_vm())
            app.sv.update(focus="tabs", row=0, top=0)
            app.on_key("RIGHT")
        for key in SV.SUBPAGES:
            app.sv.update(sub=key, row=0, top=0, focus="items", back=0)
            p.render(app.screen_vm())
        app.sv["sub"] = None
        app.open_whatsnew()
        p.render(app.screen_vm())
        app.close_overlay()
    taal.set_language("nl")
    print("tabbladen ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
