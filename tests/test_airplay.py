"""AirPlay: metadata van Shairport Sync lezen, overschakelen, bedienen en terug naar tv."""
import base64
import io
import os
import queue
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
import tvclient.airplay as ap  # noqa: E402
from PIL import Image  # noqa: E402


def item(typ, code, data=None):
    h = lambda s: s.encode().hex()  # noqa: E731
    if data is None:
        return f"<item><type>{h(typ)}</type><code>{h(code)}</code><length>0</length></item>\n"
    if isinstance(data, str):
        data = data.encode()
    b64 = base64.b64encode(data).decode()
    return (f"<item><type>{h(typ)}</type><code>{h(code)}</code><length>{len(data)}</length>\n"
            f"<data encoding=\"base64\">\n{b64}</data></item>\n")


def cover_bytes():
    im = Image.new("RGB", (300, 300), (200, 60, 40))
    out = io.BytesIO()
    im.save(out, "JPEG")
    return out.getvalue()


def track(title, artist, album):
    return (item("ssnc", "mdst") + item("core", "minm", title) + item("core", "asar", artist)
            + item("core", "asal", album) + item("ssnc", "mden"))


def run(shots=None):
    # -- de metadata uit elkaar halen, ook als een blok in stukken binnenkomt --
    stream = item("ssnc", "snam", "iPhone van Anna") + item("ssnc", "pbeg") + track("Radar Love", "Golden Earring",
                                                                                      "Moontan")
    stream += item("ssnc", "PICT", cover_bytes()) + item("ssnc", "prgr", "1000/221500/10585000")
    got, buf = [], ""
    for i in range(0, len(stream), 97):
        items, buf = ap.parse_items(buf + stream[i:i + 97])
        got += items
    assert buf.strip() == "" and len(got) == 9, (len(got), buf[:80])
    assert got[0] == ("ssnc", "snam", b"iPhone van Anna") and got[1] == ("ssnc", "pbeg", b"")
    assert got[3] == ("core", "minm", b"Radar Love")

    s = ap.Session()
    changes = [s.feed(*g, now=100.0) for g in got]
    assert changes.count("start") == 1 and "track" in changes and "cover" in changes and "progress" in changes
    assert (s.title, s.artist, s.album, s.sender) == ("Radar Love", "Golden Earring", "Moontan", "iPhone van Anna")
    assert s.cover is not None and s.cover.size == (300, 300)
    assert abs(s.duration() - 240.0) < 0.01 and abs(s.position(100.0) - 5.0) < 0.01
    assert abs(s.position(110.0) - 15.0) < 0.01                    # loopt door
    assert s.feed("ssnc", "pfls", b"", now=110.0) == "pause" and s.paused
    assert abs(s.position(130.0) - 15.0) < 0.01                    # staat stil tijdens pauze
    assert s.feed("ssnc", "prsm", b"", now=130.0) == "resume" and not s.paused
    assert s.feed("ssnc", "mdst", b"") is None
    assert s.feed("core", "minm", b"Radar Love") is None and s.feed("ssnc", "mden", b"") is None   # niets nieuw
    # RTP-tijd die over 2^32 heen loopt
    assert s.feed("ssnc", "prgr", b"4294960000/4294967000/4406000") == "progress"
    assert 0 < s.duration() < 200
    assert s.feed("ssnc", "pend", b"") == "stop" and not s.active and s.title == ""
    assert s.feed("ssnc", "pend", b"") is None

    # -- config --
    txt = ap.config_text('Wy"se\\vision')
    assert 'name = "Wysevision";' in txt and 'output_backend = "pipe";' in txt and ap.META in txt

    # -- iPhone-volume volgen of negeren; de naam veranderen laat die keuze staan --
    assert "ignore_volume_control" not in ap.config_text("W") and 'ignore_volume_control = "yes";' in ap.config_text("W", True)
    tmp = tempfile.mkdtemp()
    old = (ap.STATE, ap.CONF, ap.service)
    ap.STATE, ap.CONF, ap.service = tmp, os.path.join(tmp, "shairport-sync.conf"), lambda action: None
    assert ap.current_config() == (None, False)
    ap.set_device_name("Wysevision", True)
    assert ap.current_config() == ("Wysevision", True)
    ap.set_device_name("Wysevision Woonkamer")
    assert ap.current_config() == ("Wysevision Woonkamer", True)
    ap.set_device_name("Wysevision Woonkamer", False)
    assert ap.current_config() == ("Wysevision Woonkamer", False)
    ap.STATE, ap.CONF, ap.service = old

    # -- de lezer leest een echte FIFO --
    d = tempfile.mkdtemp()
    fifo = os.path.join(d, "metadata")
    os.mkfifo(fifo)
    q = queue.Queue()
    ap.MetaReader(q, fifo)
    with open(fifo, "w") as f:
        f.write(item("ssnc", "pbeg") + track("Hotel California", "Eagles", "Hotel California"))
    kinds = []
    deadline = time.time() + 5
    while time.time() < deadline and len(kinds) < 6:
        try:
            kind, items = q.get(timeout=1)
        except queue.Empty:
            continue
        assert kind == "airplay-meta"
        kinds += items
    assert ("core", "minm", b"Hotel California") in kinds

    # -- in de app --
    sent = []
    ap.remote_async = lambda cmd, events=None: sent.append(cmd)
    ap.installed = lambda: True
    ap.version = lambda: ("4.3.7", True)
    ap.service_state = lambda: "active"
    app = demo.fake_app()
    app.tune("u2")
    before = app.current
    app.player.log.clear()
    feed = lambda txt: app.handle("airplay-meta", ap.parse_items(txt)[0])  # noqa: E731
    feed(item("ssnc", "snam", "iPhone van Anna") + item("ssnc", "pbeg") + track("Radar Love", "Golden Earring",
                                                                                "Moontan")
         + item("ssnc", "PICT", cover_bytes()) + item("ssnc", "prgr", "0/441000/10584000"))
    assert app.ap_on, "meteen overschakelen"
    assert any(c[0] == "command" and ap.FIFO in c[1] for c in app.player.log)
    vm = app.screen_vm()
    assert vm["airplay"]["name"] == "Radar Love" and vm["airplay"]["from"] == "iPhone van Anna"
    assert vm["airplay"]["cover"].startswith("airplay:") and vm["airplay"]["cover"] in app.sp_covers
    assert vm["airplay"]["dur"] == "4:00"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        p.sp_covers = app.sp_covers
        demo.shot(app, p, "airplay.png", shots)
    app.on_key("OK")
    app.on_key("RIGHT")
    app.on_key("LEFT")
    assert sent == ["PlayPause", "Next", "Previous"]
    # iPhone laat bedienen niet toe: dan zegt het scherm dat
    app.handle("airplay-remote-fail", "Next")
    assert app.screen_vm()["airplay"]["remote"] is False
    # mpv las de FIFO leeg terwijl er nog muziek is: opnieuw aansluiten
    app.player.log.clear()
    app.on_airplay_end_file()
    assert app.ap_on and any(ap.FIFO in c[1] for c in app.player.log if c[0] == "command")
    # iPhone stopt: terug naar de zender van daarvoor
    feed(item("ssnc", "pend"))
    assert not app.ap_on and app.current == before

    # Terug: zelf terug naar tv, iPhone krijgt pauze
    sent.clear()
    feed(item("ssnc", "pbeg"))
    assert app.ap_on
    app.on_key("BACK")
    assert not app.ap_on and sent == ["Pause"] and app.current == before
    feed(item("ssnc", "pend"))

    # Eerst vragen: melding, en OK schakelt over
    app.settings.set("airplay_switch", "ask")
    feed(item("ssnc", "pbeg") + track("Ode to Joy", "Beethoven", ""))
    assert not app.ap_on and app.ap_offer and any(n["kind"] == "airplay" for n in app.notices)
    app.on_key("OK")
    assert app.ap_on
    # Spotify neemt het over: AirPlay stopt netjes
    app.spotify_take_over()
    assert not app.ap_on and app.sp_on
    app.spotify_leave(resume_tv=True, pause=False)
    feed(item("ssnc", "pend"))

    # zappen tijdens AirPlay: iPhone op pauze
    app.settings.set("airplay_switch", "auto")
    feed(item("ssnc", "pbeg"))
    sent.clear()
    app.on_key("CHUP")
    assert not app.ap_on and "Pause" in sent

    # instellingen
    sec = dict(app.menu())["AirPlay"]
    ids = [i["id"] for i in sec]
    assert ids[:4] == ["airplay", "airplay_name", "airplay_switch", "airplay_volume"]
    vol = next(i for i in sec if i["id"] == "airplay_volume")
    got = []
    ap.set_device_name = lambda n, ignore=None: got.append((n, ignore))
    vol["on_set"]("negeren")
    assert app.settings["airplay_volume"] == "negeren" and got == [(app.settings["airplay_name"], True)]
    status = next(i for i in sec if i["label"] == "Status")
    assert "AirPlay 2" in status["desc"]
    # kamernaam geeft ook AirPlay een naam (zolang die nog standaard is)
    named = []
    ap.set_device_name = lambda n: named.append(n)
    import tvclient.devname as dn
    dn.apply = lambda label: (True, label)
    app.set_device_name("Woonkamer")
    demo.drain(app)
    assert app.settings["airplay_name"] == "Wysevision Woonkamer" and named == ["Wysevision Woonkamer"]
    print("airplay ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
