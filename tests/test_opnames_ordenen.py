"""Opnames ordenen (1.50): mappen, Verder kijken, nieuw/half/gezien, sorteren, soorten, ruimte en zoeken."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import recview  # noqa: E402
from tvclient.keys import COLOR_CONTEXT  # noqa: E402
from tvclient.ui import Painter  # noqa: E402

T = int(time.time())


def rec(i, title, sub, ch, days, dur, genre=(), seen=False):
    return {"uuid": f"r{i}", "title": title, "subtitle": sub, "text": "Uit de gids.", "channel": ch,
            "start": T - 86400 * days - 3600 - i, "stop": T - 86400 * days, "duration": dur,
            "size": int(2.5e9 * dur / 3600), "url": f"dvrfile/r{i}", "status": "Completed OK",
            "genre": list(genre), "seen": seen}


def data():
    return [rec(0, "Boer zoekt vrouw", "Aflevering 6", "NPO 1", 0, 3000, [0x30]),
            rec(1, "Boer zoekt vrouw", "Aflevering 5", "NPO 1", 7, 3000, [0x30]),
            rec(2, "Boer zoekt vrouw", "Aflevering 4", "NPO 1", 14, 3000, [0x30]),
            rec(3, "The Matrix", "", "Veronica", 2, 8100, [0x10]),
            rec(4, "Studio Sport", "", "NPO 1", 1, 4800, [0x40]),
            rec(5, "Journaal", "", "NPO 1", 0, 1500, [0x20]),
            rec(6, "Het Klokhuis", "", "NPO 3", 3, 1200, [0x50]),
            rec(7, "Wie is de Mol?", "Aflevering 2", "NPO 3", 5, 3300),
            rec(8, "Wie is de Mol?", "Aflevering 1", "NPO 3", 12, 3300, seen=True)]


def titles(app):
    return [(it.get("kind") or "rec", it["title"]) for it in app.rec_items()]


def sel(app):
    return app.rec_items()[app.rec_sel]


def run(shots=None):
    assert COLOR_CONTEXT["recordings"] == ["DELETE", "REC_SORT", "REC_UNSEEN", "REC_KIND"]
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    app.tvh.recordings = data
    app.tvh.upcoming = lambda: []
    app.tvh.autorecs = lambda: []
    app.tvh.timerecs = lambda: []
    app.resume = {"r3": 3000, "r7": 1500}
    app.rec_seen = {"r2": 1}
    app.open_recordings()
    demo.drain(app)
    app.rec_data["disk"] = (412e9, 2000e9)
    vm = app.screen_vm()["recordings"]
    assert vm["opnames"] and app.rec_items()[0] == {"kind": "head", "title": "Verder kijken"}

    # Verder kijken bovenaan, half gezien; daarna alles, series als map
    t = titles(app)
    assert t[:4] == [("head", "Verder kijken"), ("rec", "The Matrix"), ("rec", "Wie is de Mol?"),
                     ("head", "Alle opnames")]
    folders = [x for k, x in t if k == "folder"]
    assert folders == ["Boer zoekt vrouw", "Wie is de Mol?"]
    assert ("rec", "Boer zoekt vrouw") not in t[4:], "afleveringen zitten in de map"
    assert sel(app)["title"] == "The Matrix", "de kopjes worden overgeslagen"

    # nieuw, half en gezien
    st = {r["uuid"]: app.rec_status(r) for r in app.rec_data["done"]}
    assert st["r0"] == "nieuw" and st["r3"] == "half" and st["r2"] == "gezien" and st["r8"] == "gezien", \
        "gezien op deze Wyse of volgens de server (playcount)"
    rows = app.screen_vm()["recordings"]["rows"]
    boer = next(r for r in rows if r["title"] == "Boer zoekt vrouw")
    assert boer["kind"] == "folder" and boer["count"] == 3 and "2 nieuw" in boer["sub"] and boer["status"] == "nieuw"
    if shots:
        demo.shot(app, p, "opnames-ordenen.png", shots)

    # map openen en terug
    for _ in range(2):
        app.key_recordings("DOWN")
    assert sel(app)["title"] == "Boer zoekt vrouw" and sel(app)["kind"] == "folder"
    app.key_recordings("OK")
    assert app.rv["folder"] == "Boer zoekt vrouw" and [r["subtitle"] for r in app.rec_items()] == \
        ["Aflevering 6", "Aflevering 5", "Aflevering 4"]
    rows = app.screen_vm()["recordings"]["rows"]
    assert rows[0]["title"] == "Aflevering 6" and rows[2]["sub"].startswith("✓ gezien")
    if shots:
        demo.shot(app, p, "opnames-map.png", shots)
    app.key_recordings("OK")
    assert app.rec_play and app.rec_play["uuid"] == "r0"
    app.on_prop("time-pos", 2900.0)
    app.on_prop("duration", 3000.0)
    app.stop_recording_playback(reopen=True)
    assert "r0" in app.rec_seen, "tot (bijna) het eind gekeken: gezien"
    app.open_recordings()
    demo.drain(app)
    for _ in range(2):
        app.key_recordings("DOWN")
    app.key_recordings("OK")
    app.key_recordings("BACK")
    assert app.rv["folder"] is None and sel(app)["title"] == "Boer zoekt vrouw" and app.overlay == "recordings"
    app.key_recordings("OK")
    app.key_recordings("LEFT")
    assert app.rv["folder"] is None and app.rec_tab == 0, "◀ in een map: terug, niet naar een ander tabblad"

    # sorteren
    app.on_key("REC_SORT")
    assert recview.SORTS[app.rv["sort"]] == "A–Z"
    main = [x for k, x in titles(app)[4:]]
    assert main == sorted(main, key=str.casefold)
    app.on_key("REC_SORT")
    app.on_key("REC_SORT")
    assert recview.SORTS[app.rv["sort"]] == "Langste"
    assert titles(app)[4][1] == "Boer zoekt vrouw", "map: alle afleveringen samen het langst"
    app.on_key("REC_SORT")
    assert app.rv["sort"] == 0
    # alleen nog niet gezien
    app.on_key("REC_UNSEEN")
    uu = [it["uuid"] for it in app.rec_items() if it.get("kind") not in ("head", "folder")]
    assert "r2" not in uu and all(app.rec_status(r) != "gezien"
                                  for r in app.rec_data["done"] if r["uuid"] in uu)
    assert app.screen_vm()["recordings"]["colors"][2] == ("geel", "alleen nieuw", True)
    app.on_key("REC_UNSEEN")
    # soorten uit het genre
    assert app.rv_kinds() == ["Alles", "Series", "Films", "Sport", "Nieuws", "Kinderen"]
    app.on_key("REC_KIND")
    assert app.rv["kind"] == "Series" and [k for k, _ in titles(app)] == ["folder", "folder"]
    app.on_key("REC_KIND")
    assert app.rv["kind"] == "Films" and titles(app) == [("rec", "The Matrix")]
    if shots:
        demo.shot(app, p, "opnames-soort.png", shots)
    for _ in range(4):
        app.on_key("REC_KIND")
    assert app.rv["kind"] == "Alles"

    # vrije ruimte
    app.rec_data["disk"] = (412e9, 2000e9)
    d = app.rv_disk()
    assert d["free"] == "412 GB" and d["hours"] and 140 < d["hours"] < 190 and not d["low"]
    app.rec_data["disk"] = (15e9, 2000e9)
    assert app.rv_disk()["low"]
    app.rec_data["disk"] = None
    assert app.rv_disk() is None or app.rv_disk().get("free")
    app.rec_data["disk"] = (412e9, 2000e9)

    # zoeken: toetsenbord, meteen filteren, echt toetsenbord en telefoon
    app.key_recordings("SEARCH")
    assert app.rv["kbd"] and app.overlay == "recordings", "zoeken blijft in het opnamescherm"
    for ch in "MOL":
        app.rv_type(ch)
    assert titles(app) == [("folder", "Wie is de Mol?")]
    if shots:
        demo.shot(app, p, "opnames-zoeken.png", shots)
    assert app.rv_raw("KEY_BACKSPACE") and app.rv["query"] == "mo"
    app.key_recordings("BACK")
    assert not app.rv["kbd"] and app.rv["query"] == "mo"
    app.key_recordings("BACK")
    assert app.rv["query"] == "" and app.overlay == "recordings", "Terug wist eerst de zoekopdracht"
    app.phone_text("matrix", True)
    assert [x for k, x in titles(app) if k != "head"] == ["The Matrix"]
    app.rv["query"] = ""
    for ch in "zzzz":
        app.rv_type(ch)
    assert app.rec_items() == [] and app.screen_vm()["recordings"]["empty"] == "Niets gevonden"
    app.rv.update(query="", kbd=False)

    # wissen: één opname, ook vanuit Verder kijken; een hele map met dubbele bevestiging
    app.rv_reset()
    assert sel(app)["uuid"] == "r3"
    app.key_recordings("DELETE")
    app.key_recordings("DELETE")
    assert all(r["uuid"] != "r3" for r in app.rec_data["done"])
    deleted = []
    app.tvh.delete_node = lambda u: deleted.append(u)
    while sel(app).get("kind") != "folder" or sel(app)["title"] != "Boer zoekt vrouw":
        app.key_recordings("DOWN")
    app.key_recordings("DELETE")
    row = next(r for r in app.screen_vm()["recordings"]["rows"] if r.get("sel"))
    assert row["confirm"]
    app.key_recordings("DELETE")
    demo.drain(app)
    assert sorted(deleted) == ["r0", "r1", "r2"] and all(r["title"] != "Boer zoekt vrouw"
                                                        for r in app.rec_data["done"])

    # andere tabbladen blijven zoals ze waren; kleurtoetsen doen daar niets nieuws
    app.key_recordings("RIGHT")
    assert app.rec_tab == 1 and "opnames" not in app.screen_vm()["recordings"]
    before = dict(app.rv)
    app.on_key("REC_SORT")
    assert app.rv == before
    app.key_recordings("SEARCH")
    assert app.overlay == "search", "in andere tabbladen: het gewone zoeken"

    # onthouden: sorteren en filter
    app.rv["sort"], app.rv["unseen"] = 2, True
    st = app._recview_state()
    assert st["rec_sort"] == 2 and st["rec_unseen"] and "r0" in st["rec_seen"]

    # "probeer het" in Wat is er nieuw opent het opnamescherm
    app.close_overlay()
    app.open_whatsnew("1.49.2")
    line = next((n for n, (vi, bi) in enumerate(app.wn["lines"])
                 if app.wn["versions"][vi]["big"][bi]["where"] == "@opnames"), None)
    assert line is not None
    app.wn["sel"] = line
    app.key_whatsnew("OK")
    assert app.overlay == "recordings" and app.wn is None

    # tekenen in alle talen en thema's
    from tvclient import taal
    from tvclient.ui import apply_theme
    app.close_overlay()
    app.tvh.recordings = data
    app.rv.update(sort=0, unseen=False)
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        for theme in ("donker", "licht"):
            try:
                apply_theme(theme)
            except Exception:
                continue
            app.open_recordings()
            demo.drain(app)
            app.rec_data["disk"] = (412e9, 2000e9)
            p.render(app.screen_vm())
            app.key_recordings("SEARCH")
            p.render(app.screen_vm())
            app.close_overlay()
    taal.set_language("nl")
    apply_theme("donker")
    print("opnames ordenen ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
