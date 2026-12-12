"""Cd-speler: disc-ID, opzoeken, CD-Text, afspelen, volgende/vorige, willekeurig, herhalen, uitwerpen."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw  # noqa: E402

import demo  # noqa: E402
from tvclient import cd  # noqa: E402

SHOTS = os.environ.get("CD_SHOTS", "/tmp")
TOC = {"first": 1, "last": 6, "offsets": [150, 15363, 32314, 46592, 63414, 80489], "leadout": 95462}
DID = "49HHV7Eb8UKF3aQiNmu1GR8vKTY-"
TITLES = ["Zomeravond", "De Brug", "Langs de Dijk", "Noordenwind", "Licht in Huis", "Tot Morgen"]


def mb_answer():
    def rel(rid, country, date, titles):
        return {"id": rid, "title": "Langs de Waterkant", "country": country, "date": date,
                "artist-credit": [{"name": "De Polderband", "joinphrase": ""}],
                "media": [{"position": 1, "discs": [{"id": DID}],
                           "tracks": [{"position": i + 1, "title": t,
                                       "artist-credit": [{"name": "De Polderband", "joinphrase": ""}] if i != 2 else
                                       [{"name": "De Polderband", "joinphrase": " & "}, {"name": "Anna Visser"}]}
                                      for i, t in enumerate(titles)]}]}
    return {"releases": [rel("rel-de", "DE", "2004-05-01", ["x"] * 6), rel("rel-nl", "NL", "2003-10-10", TITLES)]}


def test_disc_id_zoals_musicbrainz():
    assert cd.disc_id(TOC) == DID                       # voorbeeld uit musicbrainz.org/doc/Disc_ID_Calculation
    assert cd.toc_string(TOC) == "1 6 95462 150 15363 32314 46592 63414 80489"
    t = cd.track_times(TOC)
    assert t[0] == (0.0, (15363 - 150) / 75) and abs(sum(x[1] for x in t) - (95462 - 150) / 75) < 1e-6


def test_enhanced_cd_met_datanummer():
    entries = {1: (0, False), 2: (20000, False), 3: (60000, True), 0xAA: (90000, False)}
    toc = cd.toc_from_entries(1, 3, entries)
    assert toc == {"first": 1, "last": 2, "offsets": [150, 20150], "leadout": 60000 - 11400 + 150}


def test_musicbrainz_kiest_de_goede_uitgave():
    calls = []

    def get(url, params):
        calls.append((url, params))
        return 200, mb_answer()
    album = cd.lookup_mb(TOC, get)
    assert calls[0][0].endswith("/discid/" + DID) and calls[0][1]["toc"].startswith("1 6 95462")
    assert album["mbid"] == "rel-nl" and album["year"] == "2003" and album["artist"] == "De Polderband"
    assert [t["title"] for t in album["tracks"]] == TITLES
    assert album["tracks"][2]["artist"] == "De Polderband & Anna Visser" and album["tracks"][0]["artist"] == ""
    assert cd.lookup_mb(TOC, lambda u, p: (404, {"error": "Not Found"})) is None


def test_cd_text():
    out = """CD-TEXT for Disc:
	TITLE: Live in Paradiso
	PERFORMER: Het Orkest
CD-TEXT for Track  1:
	TITLE: Opening
CD-TEXT for Track  2:
	TITLE: Ballade
	PERFORMER: Gastzanger
"""
    a = cd.parse_cdtext(out, 3)
    assert a["title"] == "Live in Paradiso" and a["artist"] == "Het Orkest" and a["source"] == "CD-Text"
    assert [t["title"] for t in a["tracks"]] == ["Opening", "Ballade", "Nummer 3"]
    assert a["tracks"][1]["artist"] == "Gastzanger" and a["tracks"][0]["artist"] == ""
    assert cd.parse_cdtext("geen cd-text hier", 3) is None


def cover():
    img = Image.new("RGB", (500, 500), (30, 90, 120))
    d = ImageDraw.Draw(img)
    d.ellipse([150, 110, 350, 310], fill=(245, 210, 120))
    d.rectangle([0, 330, 500, 500], fill=(20, 50, 70))
    return img


def make_app():
    app = demo.fake_app()
    calls = {"play": [], "seek": [], "set": [], "cmd": []}
    app.player.play = lambda url, opts=None, scale=True: calls["play"].append((url, opts))
    app.player.seek = lambda s, mode="relative": calls["seek"].append((s, mode))
    app.player.set = lambda k, v: calls["set"].append((k, v))
    app.player.command = lambda *a: calls["cmd"].append(a)
    app.cd_get = lambda url, params: (200, mb_answer())
    app.cd_cover_fetch = lambda mbid: (mbid, cover())
    app.calls = calls
    return app


def drain(app, wait=0.3):
    time.sleep(wait)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def insert(app):
    app.handle("cd-state", {"drive": "/dev/sr0", "status": "audio", "toc": TOC})
    drain(app)                                                # titels
    drain(app)                                                # daarna de hoes


def render(app, name):
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    p.cd_cover = app.cd["cover"]
    img = p.render(app.build_vm())
    assert img is not None
    img.save(os.path.join(SHOTS, name))


def test_plaatsen_en_meteen_afspelen():
    app = make_app()
    app.handle("cd-state", {"drive": "/dev/sr0", "status": "none", "toc": None})
    app.open_cd()
    render(app, "cd-leeg.png")
    app.close_overlay()
    insert(app)
    assert app.cd["album"]["title"] == "Langs de Waterkant" and app.cd["cover"] is not None
    note = next(n for n in app.notices if n["kind"] == "cd")
    assert "Langs de Waterkant" in note["title"] and "OK om af te spelen" in note["sub"]
    app.on_key("OK")                                         # aanbod aannemen
    assert app.overlay == "cd" and app.cd_on
    url, opts = app.calls["play"][-1]
    assert url == "cdda://" and "cdrom-device=" in opts and "/dev/sr0" in opts and "start=" not in opts


def test_nummers_volgen_de_positie():
    app = make_app()
    insert(app)
    app.open_cd()
    app.on_key("3")                                          # nummer 3 met het cijfer
    times = cd.track_times(TOC)
    assert app.cd_track == 2 and "start=" + str(round(times[2][0], 2)) in app.calls["play"][-1][1]
    app.pos = times[2][0] + 1
    app.cd_tick(time.time())
    assert app.cd_expect is None
    app.pos = times[3][0] + 0.5                               # vanzelf door naar nummer 4
    app.cd_tick(time.time())
    assert app.cd_track == 3
    vm = app._vm_cd()
    assert vm["now"] == "Noordenwind" and [t["playing"] for t in vm["tracks"]].index(True) == 3
    app.on_key("RIGHT")
    assert app.calls["seek"][-1] == (times[4][0], "absolute") and app.cd_track == 4
    app.pos = times[4][0] + 10                                # 10 s in het nummer: vorige = opnieuw
    app.cd_expect = None
    app.on_key("LEFT")
    assert app.calls["seek"][-1] == (times[4][0], "absolute") and app.cd_track == 4
    app.pos = times[4][0] + 1                                 # net begonnen: echt naar het vorige
    app.cd_expect = None
    app.on_key("LEFT")
    assert app.cd_track == 3
    app.on_key("OK")                                          # OK op het spelende nummer: pauze
    assert app.cd_paused and ("pause", True) in app.calls["set"]
    render(app, "cd-speelt.png")


def test_willekeurig_en_herhalen():
    app = make_app()
    insert(app)
    app.open_cd()
    times = cd.track_times(TOC)
    app.on_key("OK")                                          # nummer 1
    app.on_key("CD_SHUFFLE")
    assert app.cd_shuffle and app.cd_order[0] == 0 and sorted(app.cd_order) == list(range(6))
    app.cd_order = [0, 4, 2, 5, 1, 3]
    app.pos = times[0][0] + 5
    app.cd_tick(time.time())
    app.pos = times[1][0] + 0.3                               # cd loopt vanzelf door naar 2 ...
    app.cd_tick(time.time())
    assert app.cd_track == 4 and app.calls["seek"][-1] == (times[4][0], "absolute")   # ... maar 5 is aan de beurt
    app.on_key("CD_SHUFFLE")
    app.on_key("CD_REPEAT")
    app.on_key("CD_REPEAT")
    assert app.cd_repeat == "nummer"
    app.pos = times[4][0] + 2
    app.cd_tick(time.time())
    app.pos = times[5][0] + 0.3
    app.cd_tick(time.time())
    assert app.cd_track == 4 and app.calls["seek"][-1] == (times[4][0], "absolute")   # zelfde nummer opnieuw
    # einde van de schijf met hele cd herhalen: weer van voren
    app.on_key("CD_REPEAT")                                   # nummer -> uit
    app.on_key("CD_REPEAT")                                   # uit -> hele cd
    assert app.cd_repeat == "album"
    app.cd_track = 5
    n = len(app.calls["play"])
    app.on_mpv({"event": "end-file", "reason": "eof"})
    assert app.cd_on and app.cd_track == 0 and len(app.calls["play"]) == n + 1
    # zonder herhalen: stoppen
    app.cd_repeat = "uit"
    app.cd_track = 5
    app.on_mpv({"event": "end-file", "reason": "eof"})
    assert not app.cd_on and "afgelopen" in app.toast["title"]


def test_uitwerpen_weghalen_en_stoppen():
    app = make_app()
    ejected = []
    cd.eject = lambda path: ejected.append(path)
    insert(app)
    app.open_cd()
    app.on_key("OK")
    app.on_key("CD_EJECT")
    drain(app)
    assert ejected == ["/dev/sr0"] and not app.cd_on
    # schijf weg terwijl hij speelt
    app.on_key("OK")
    app.handle("cd-state", {"drive": "/dev/sr0", "status": "open", "toc": None})
    assert not app.cd_on and app.cd["album"] is None
    insert(app)
    app.on_key("OK")
    assert app.cd_on
    app.enter_standby()                                       # stand-by: stil
    assert not app.cd_on
    app.leave_standby()
    app.open_cd()
    app.on_key("OK")
    app.on_key("BACK")                                        # terug: cd stopt, tv verder
    assert not app.cd_on and app.overlay == "apps"
    app.handle("cd-state", {"drive": "/dev/sr0", "status": "data", "toc": None})
    app.open_cd()
    assert app._vm_cd()["status"] == "data"


def test_zonder_internet_en_instellingen():
    app = make_app()
    app.settings.data["cd_lookup"] = False
    cd.lookup_cdtext = lambda path, n: None
    insert(app)
    a = app.cd["album"]
    assert a["title"] == "Audio-cd" and [t["title"] for t in a["tracks"]][:2] == ["Nummer 1", "Nummer 2"]
    items = dict(app.menu())["Cd-speler"]
    assert items[0]["value"] == "audio-cd" and items[1]["label"] == "Titels opzoeken"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
