"""Plaatjes van TMDB: alleen bij een zekere match, op de Wyse bewaard, en vanzelf opgeruimd."""
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image  # noqa: E402

import demo  # noqa: E402
from tvclient import tmdb  # noqa: E402
from tvclient.tvh import Event  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
DAY = 86400


def jpg(size=(780, 439), color=(40, 120, 200)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return b.getvalue()


class FakeTmdb:
    """Doet alsof het TMDB is. Houdt bij wat er gevraagd wordt."""
    def __init__(self):
        self.calls = []
        self.tv = {"Flikken Maastricht": [{"id": 11, "name": "Flikken Maastricht", "original_name": "Flikken Maastricht",
                                            "first_air_date": "2007-01-05", "backdrop_path": "/fm.jpg",
                                            "overview": "Politieserie in Maastricht."}],
                   "Wie is de Mol?": [{"id": 12, "name": "Wie is de Mol?", "first_air_date": "1999-11-27",
                                       "poster_path": "/mol.jpg", "overview": "Spelprogramma."}],
                   "NOS Journaal": [{"id": 40, "name": "NOS Journaal", "origin_country": ["NL"],
                                     "original_language": "nl", "first_air_date": "1956-01-05",
                                     "backdrop_path": "/nos.jpg", "overview": "Het nieuws van de NOS."}],
                   "Sportjournaal": [{"id": 41, "name": "Sportjournaal", "origin_country": ["DE"],
                                      "original_language": "de", "first_air_date": "1990-01-01",
                                      "backdrop_path": "/de.jpg"},
                                     {"id": 42, "name": "Sportjournaal", "origin_country": ["NL"],
                                      "original_language": "nl", "first_air_date": "2001-01-01",
                                      "backdrop_path": "/nl.jpg"}],
                   "Op1": [{"id": 43, "name": "Op1", "origin_country": ["US"], "original_language": "en",
                            "first_air_date": "2015-01-01", "backdrop_path": "/us.jpg"}],
                   "Dubbel": [{"id": 20, "name": "Dubbel", "first_air_date": "2010-01-01", "backdrop_path": "/a.jpg"},
                              {"id": 21, "name": "Dubbel", "first_air_date": "2019-01-01", "backdrop_path": "/b.jpg"}]}
        self.movie = {"Alles is liefde": [{"id": 30, "title": "Alles is liefde", "release_date": "2007-10-11",
                                           "backdrop_path": "/ail.jpg", "overview": "Romantische komedie."},
                                          {"id": 31, "title": "Alles is liefde", "release_date": "1984-01-01",
                                           "backdrop_path": "/oud.jpg"}]}

    EPISODES = {(11, 17, 4): {"name": "De val", "overview": "Floor en Ralph zoeken een verdwenen getuige.",
                              "still_path": "/s17e4.jpg"},
                (11, 17, 5): {"name": "Aflevering 5", "overview": "Een inbraak bij de burgemeester.",
                              "still_path": "/s17e5.jpg"},
                (11, 17, 6): {"name": "Schaduw", "overview": "Zonder beeld bij TMDB.", "still_path": None}}

    def __call__(self, url):
        self.calls.append(url)
        if url.startswith(tmdb.IMG):
            return jpg((1920, 1080) if "/s17" in url else (780, 439))
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        assert q["api_key"] == KEY and q["language"] == "nl-NL"
        if u.path.endswith("/configuration"):
            return b"{}"
        m = re.search(r"/tv/(\d+)/season/(\d+)/episode/(\d+)$", u.path)
        if m:
            ep = self.EPISODES.get(tuple(int(x) for x in m.groups()))
            if ep is None:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return json.dumps(ep).encode()
        kind = u.path.rsplit("/", 1)[1]
        res = (self.tv if kind == "tv" else self.movie).get(q["query"], [])
        if kind == "movie" and q.get("year"):
            res = [r for r in res if r["release_date"].startswith(q["year"])]
        return json.dumps({"results": res}).encode()

    def searches(self):
        return [c for c in self.calls if "/search/" in c]


def ev(title, start=None, mins=50, genre=(), season=0, year=0, image="", epnum=0, onscreen="", subtitle=""):
    start = start or int(time.time())
    return Event({"eventId": abs(hash(title)) % 99999, "channelUuid": "u1", "start": start, "stop": start + mins * 60,
                  "title": title, "genre": list(genre), "seasonNumber": season, "copyright_year": year,
                  "image": image, "episodeNumber": epnum, "episodeOnscreen": onscreen, "subtitle": subtitle})


def client():
    fake = FakeTmdb()
    return tmdb.Tmdb(KEY, tempfile.mkdtemp(), opener=fake), fake


def test_titels_opschonen_en_vergelijken():
    assert tmdb.clean_title("Film: Alles is liefde (herh.)") == "Alles is liefde"
    assert tmdb.clean_title("Flikken Maastricht - Afl. 3: De val") == "Flikken Maastricht"
    assert tmdb.norm("Wie is de Mol?") == tmdb.norm("wie is de mol")
    assert tmdb.norm("De Luizenmoeder") == tmdb.norm("Luizenmoeder")
    assert tmdb.norm("Café de Wereld") == "cafe de wereld"


def test_wat_niet_opgezocht_wordt():
    assert tmdb.kind_for(ev("Geen informatie")) is None
    assert tmdb.kind_for(ev("Teletekst")) is None
    assert tmdb.kind_for(ev("NOS Journaal")) == "tv"
    assert tmdb.kind_for(ev("Studio Sport", genre=[0x40])) == "tv"
    assert tmdb.local_only(ev("Studio Sport", genre=[0x40]))
    assert tmdb.local_only(ev("Op1", genre=[0x81]))                           # talkshow / maatschappij
    assert tmdb.local_only(ev("NOS Journaal"))                               # aan de titel te zien
    assert not tmdb.local_only(ev("Olivier en de piraten"))                  # 'live' in Olivier telt niet
    assert not tmdb.local_only(ev("Alles is liefde", genre=[0x10]))
    assert tmdb.kind_for(ev("Alles is liefde", mins=120, genre=[0x10])) == "movie"
    assert tmdb.kind_for(ev("Flikken Maastricht", season=17, genre=[0x10])) == "tv"


def test_zekere_match_en_twijfel():
    tm, fake = client()
    r = tm.lookup(ev("Flikken Maastricht - Afl. 4", season=17))
    assert r and r["id"] == 11 and os.path.exists(r["img"]) and "Maastricht" in r["text"]
    # twee series met dezelfde naam en geen jaartal: twijfel -> niets
    assert tm.lookup(ev("Dubbel")) is None
    # jaartal beslist
    assert tm.lookup(ev("Dubbel", year=2019))["id"] == 21
    # film: twee met dezelfde titel, jaartal kiest de goede
    r = tm.lookup(ev("Film: Alles is liefde", mins=120, genre=[0x10], year=2007))
    assert r["id"] == 30
    # onbekend: niets, en dat wordt onthouden (geen tweede zoekopdracht)
    n = len(fake.searches())
    assert tm.lookup(ev("Een programma dat niet bestaat")) is None
    m = len(fake.searches())
    assert m > n
    assert tm.lookup(ev("Een programma dat niet bestaat")) is None
    assert len(fake.searches()) == m


def test_nieuws_en_sport_alleen_nederlands_of_vlaams():
    tm, _ = client()
    assert tm.lookup(ev("NOS Journaal", genre=[0x20]))["id"] == 40
    assert tm.lookup(ev("Sportjournaal", genre=[0x40]))["id"] == 42          # de Duitse telt niet mee
    assert tm.lookup(ev("Op1", genre=[0x81])) is None                        # alleen een Amerikaanse: niets


def test_seizoen_en_aflevering_uit_de_gids():
    assert tmdb.episode_numbers(ev("X", season=3, epnum=7)) == (3, 7)
    assert tmdb.episode_numbers(ev("X", onscreen="S03E07")) == (3, 7)
    assert tmdb.episode_numbers(ev("X", onscreen="3x07")) == (3, 7)
    assert tmdb.episode_numbers(ev("X", subtitle="Seizoen 2, aflevering 5: De val")) == (2, 5)
    assert tmdb.episode_numbers(ev("X", season=3)) == (0, 0)                 # alleen seizoen: niet genoeg
    assert tmdb.episode_numbers(ev("X", onscreen="7/12")) == (0, 0)


def test_notatie_met_punt_en_eigen_notatie():
    for txt in ("s03.e07", "S03.E07", "S03 - E07", "s3_e7"):
        assert tmdb.episode_numbers(ev("X", onscreen=txt)) == (3, 7), txt
    own = "Seizoen {S} - Afl. {E}"
    assert tmdb.episode_numbers(ev("X", onscreen="Seizoen 12 - Afl. 4"), own) == (12, 4)
    assert tmdb.episode_numbers(ev("X", onscreen="[7/3]"), "[{E}/{S}]") == (3, 7)    # andere volgorde
    assert tmdb.episode_numbers(ev("X", subtitle="De val (s17.e04)")) == (17, 4)
    assert tmdb.template_regex("geen haakjes") is None and tmdb.template_regex("{S}{S}{E}") is None
    tm, fake = client()
    tm.ep_format = "Afl. {E} van seizoen {S}"
    r = tm.lookup(ev("Flikken Maastricht", onscreen="Afl. 4 van seizoen 17"))
    assert r["ep_name"] == "De val"


def test_notatie_instellen():
    app = demo.fake_app()
    app.open_field_input("tmdb_ep_format")
    app.phone_text("s{S}.e", True)
    assert app.overlay == "setup" and "{E}" in app.su["msg"]
    app.phone_text("s{S}.e{E}", True)
    assert app.settings["tmdb_ep_format"] == "s{S}.e{E}" and app.menu()[app.set_sec][0] == "Programma-info"
    app.epg = {"u1": [ev("Flikken Maastricht", onscreen="s17.e04")]}
    app._ep_example = None
    items = dict(app.menu())["Programma-info"]
    row = next(i for i in items if i["label"] == "Voorbeeld uit je gids")
    assert row["value"].endswith("S17E04") and "s17.e04" in row["value"]
    nota = next(i for i in items if i["label"] == "Notatie seizoen en aflevering")
    assert nota["value"] == "s{S}.e{E}"


def test_aflevering():
    tm, fake = client()
    r = tm.lookup(ev("Flikken Maastricht", season=17, epnum=4))
    assert r["id"] == 11 and r["ep_name"] == "De val" and "getuige" in r["text"]
    assert os.path.basename(r["img"]) == "ep-11-s17e4.jpg"
    assert Image.open(r["img"]).width == 780                                  # grote still verkleind
    # zelfde serie, andere aflevering: de serie wordt niet opnieuw gezocht
    n = len(fake.searches())
    r = tm.lookup(ev("Flikken Maastricht", onscreen="S17E05"))
    assert len(fake.searches()) == n
    assert r["ep_name"] == "" and "burgemeester" in r["text"]                 # "Aflevering 5" zegt niets
    # aflevering zonder beeld: beeld van de serie, tekst van de aflevering
    r = tm.lookup(ev("Flikken Maastricht", season=17, epnum=6))
    assert os.path.basename(r["img"]) == "tv-11.jpg" and r["ep_name"] == "Schaduw"
    # onbekende aflevering: gewoon de serie, en niet steeds opnieuw vragen
    r = tm.lookup(ev("Flikken Maastricht", season=99, epnum=1))
    assert os.path.basename(r["img"]) == "tv-11.jpg" and r["ep_name"] == "" and "Maastricht" in r["text"]
    n = len(fake.calls)
    tm.lookup(ev("Flikken Maastricht", season=99, epnum=1))
    assert len(fake.calls) == n
    # telt als één programma; afleveringen gaan mee als de serie wordt opgeruimd
    assert tm.usage()[0] == 1
    tm.cleanup(now=time.time() + 30 * DAY)
    assert tm.index == {} and os.listdir(os.path.join(tm.folder, "img")) == []


def test_eenmaal_opgezocht_blijft_bewaard():
    tm, fake = client()
    tm.lookup(ev("Wie is de Mol?"))
    n = len(fake.calls)
    again = tmdb.Tmdb(KEY, tm.folder, opener=fake)                           # ook na herstart
    assert again.lookup(ev("Wie is de Mol?"))["id"] == 12
    assert len(fake.calls) == n


def test_opruimen_na_14_dagen_behalve_opnames():
    tm, _ = client()
    now = time.time()
    old = int(now - 20 * DAY)
    tm.lookup(ev("Flikken Maastricht", start=old, season=1), now=old)
    tm.lookup(ev("Wie is de Mol?", start=old), now=old)
    tm.lookup(ev("Dubbel", start=int(now), year=2019), now=now)
    assert tm.usage()[0] == 3
    removed = tm.cleanup(keep_titles=["Wie is de Mol?"], now=now)
    assert removed == 1
    left = {e["id"] for e in tm.index.values()}
    assert left == {12, 21}
    assert sorted(os.listdir(os.path.join(tm.folder, "img"))) == ["tv-12.jpg", "tv-21.jpg"]


def test_nooit_groter_dan_het_maximum():
    tm, _ = client()
    now = time.time()
    for i, t in enumerate(["Flikken Maastricht", "Wie is de Mol?"]):
        tm.lookup(ev(t, season=1), now=now - 100 + i)                        # Flikken het langst niet gebruikt
    size = tm.usage()[1]
    tm.cleanup(now=now, max_bytes=size - 1)
    assert [e["id"] for e in tm.index.values()] == [12]


def test_wissen():
    tm, _ = client()
    tm.lookup(ev("Wie is de Mol?"))
    tm.clear()
    assert tm.usage() == (0, 0) and os.listdir(os.path.join(tm.folder, "img")) == []


def drain(app, wait=0.3):
    time.sleep(wait)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def test_in_de_app():
    app = demo.fake_app()
    fake = FakeTmdb()
    real_init = tmdb.Tmdb.__init__
    tmdb.Tmdb.__init__ = lambda self, key, folder, opener=None, **kw: real_init(self, key, folder, opener=fake, **kw)
    try:
        e = ev("Wie is de Mol?")
        # uit (standaard): niets opzoeken
        app.open_proginfo(e)
        drain(app)
        assert not fake.calls and app.pi["img"] is None
        app.close_overlay()
        # aan, maar zonder sleutel: melding, nog steeds niets
        app.set_tmdb(True)
        app.open_proginfo(e)
        drain(app)
        assert not fake.calls
        app.close_overlay()
        # sleutel intypen via de telefoon; een foute sleutel wordt geweigerd
        app.open_tmdb_key_input()
        app.phone_text("geen-sleutel", True)
        assert app.overlay == "setup" and "32 tekens" in app.su["msg"]
        app.phone_text(KEY.upper(), True)
        drain(app)
        assert app.settings["tmdb_key"] == KEY
        assert app.overlay == "settings" and app.menu()[app.set_sec][0] == "Programma-info"
        # nu wel: plaatje en tekst uit TMDB, met bronvermelding
        app.open_proginfo(e)
        drain(app)
        assert app.pi["img"] == "tmdb:12:tv-12.jpg" and app.pi["tmdb"]
        vm = app._vm_pinfo(time.time())
        assert vm["tmdb"] and vm["text"] == "Spelprogramma."
        from tvclient.ui import Painter
        p = Painter(1280, 720, icons=demo.FakeIcons())
        p.pi_imgs = app._pi_imgs
        img = p.render(app.build_vm())
        assert img is not None
        img.save("/tmp/pinfo-tmdb.png")
        # aflevering: naam uit TMDB als de gids geen ondertitel heeft
        app.close_overlay()
        app.open_proginfo(ev("Flikken Maastricht", season=17, epnum=4))
        drain(app)
        vm = app._vm_pinfo(time.time())
        assert vm["subtitle"] == "De val" and "getuige" in vm["text"] and app.pi["img"].endswith("s17e4.jpg")
        # gids heeft zelf een plaatje: dan niet naar TMDB
        n = len(fake.calls)
        app.close_overlay()
        app.open_proginfo(ev("Flikken Maastricht", season=2, image="http://tvh/plaatje.jpg"))
        drain(app)
        assert not [c for c in fake.calls[n:] if "Flikken" in c]
        # instellingen tonen het gebruik en wissen werkt
        app._tmdb_usage = None
        items = dict((s, i) for s, i in app.menu())["Programma-info"]
        assert any(i["label"] == "Opgeslagen" and i["value"].startswith("2 programma") for i in items)
        app.tmdb_clear()
        app._tmdb_usage = None
        assert app.tmdb_usage() == (0, 0)
    finally:
        tmdb.Tmdb.__init__ = real_init


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
