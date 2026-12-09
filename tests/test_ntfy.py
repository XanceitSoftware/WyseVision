"""Meldingen van ntfy: prioriteit, plaatjes, links, stille uren, kijken, wachtrij en de verbinding."""
import io
import json
import os
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image  # noqa: E402

import demo  # noqa: E402
from tvclient import ntfy  # noqa: E402


def at_hour(h):
    lt = list(time.localtime())
    lt[3], lt[4], lt[5] = h, 0, 0
    return time.mktime(tuple(lt))


def msg(prio=3, title="Wasmachine", text="De was is klaar", **kw):
    m = {"id": "m%d" % (time.time() * 1e6), "event": "message", "topic": "huis", "priority": prio,
         "title": title, "message": text}
    m.update(kw)
    return m


def app_with_ntfy(**settings):
    app = demo.fake_app()
    app.settings.data.update(ntfy=True, ntfy_topics="huis", ntfy_quiet="uit", ntfy_min_watch=1, ntfy_pause=True)
    app.settings.data.update(settings)
    app._ntfy_started = True                        # geen echte verbinding in deze tests
    calls = []
    app.player.set = lambda k, v: calls.append((k, v))
    app.played = []
    app.play_recording = lambda rec: app.played.append(rec)
    return app, calls


def drain(app, wait=0.3):
    time.sleep(wait)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def test_hulpjes():
    assert ntfy.parse_topics("deurbel, huis;tuin  x/y") == ["deurbel", "huis", "tuin"]
    assert ntfy.clean_server("ntfy.mijnhuis.nl/") == "https://ntfy.mijnhuis.nl"
    assert ntfy.clean_server("http://10.0.0.5:8080") == "http://10.0.0.5:8080"
    assert ntfy.plain("**Let op**: [camera](http://x) staat aan") == "Let op: camera staat aan"
    assert ntfy.link_of({"actions": [{"action": "http", "url": "a"}, {"action": "view", "url": "b"}]}) == "b"
    assert ntfy.link_of({"click": "c", "actions": [{"action": "view", "url": "b"}]}) == "c"
    assert ntfy.playable("rtsp://cam.local/stream1")
    assert ntfy.playable("http://cam/live.m3u8")
    assert ntfy.playable("http://192.168.1.20/mjpeg")
    assert not ntfy.playable("https://www.buienradar.nl")
    assert ntfy.in_quiet("23-07", at_hour(23)) and ntfy.in_quiet("23-07", at_hour(3))
    assert not ntfy.in_quiet("23-07", at_hour(12)) and not ntfy.in_quiet("uit", at_hour(3))
    assert ntfy.in_quiet("00-08", at_hour(5)) and not ntfy.in_quiet("00-08", at_hour(9))


def test_klein_normaal_groot():
    app, _ = app_with_ntfy()
    app.ntfy_message(msg(prio=1))
    app.ntfy_message(msg(prio=3))
    assert [n["kind"] for n in app.notices] == ["ntfy", "ntfy"]
    short, normal = (n["until"] - time.time() for n in app.notices)
    assert short < normal
    app.ntfy_message(msg(prio=4, title="Deur open"))
    assert app.ntfy_cur["title"] == "Deur open" and len(app.notices) == 2
    vm = app.screen_vm()
    assert vm["ntfy"]["title"] == "Deur open" and len(vm["notices"]) == 2


def test_wachtrij_en_toetsen():
    app, _ = app_with_ntfy()
    app.ntfy_message(msg(prio=4, title="Eén"))
    app.ntfy_message(msg(prio=5, title="Twee"))
    assert app.ntfy_cur["title"] == "Eén" and app.screen_vm()["ntfy"]["more"] == 1
    app.on_key("UP")                                 # andere toetsen werken gewoon door
    assert app.ntfy_cur["title"] == "Eén"
    app.on_key("BACK")
    assert app.ntfy_cur["title"] == "Twee"
    app.on_key("OK")
    assert app.ntfy_cur is None and not app.played


def test_links():
    app, _ = app_with_ntfy()
    app.ntfy_message(msg(prio=4, title="Deurbel", click="rtsp://deurbel.local/stream"))
    assert app.screen_vm()["ntfy"]["playable"]
    app.on_key("OK")
    assert app.played and app.played[0]["play_url"] == "rtsp://deurbel.local/stream"
    app.ntfy_message(msg(prio=4, title="Weer", actions=[{"action": "view", "url": "https://www.buienradar.nl"}]))
    app.on_key("OK")
    assert len(app.played) == 1 and "niet openen" in app.toast["title"]


def test_stil_en_kijken():
    app, _ = app_with_ntfy(ntfy_quiet="23-07", ntfy_min_watch=4)
    app.ntfy_message(msg(prio=4), now=at_hour(23))
    assert app.ntfy_cur is None                      # stille uren: alleen 5
    app.ntfy_message(msg(prio=5, title="Rookmelder"), now=at_hour(2))
    assert app.ntfy_cur["title"] == "Rookmelder"
    app.ntfy_dismiss()
    app.current = app.channels[0].uuid
    app.overlay = None
    app.ntfy_message(msg(prio=3), now=at_hour(12))  # tijdens het kijken: pas vanaf 4
    assert not app.notices
    app.open_guide()
    app.ntfy_message(msg(prio=3), now=at_hour(12))  # in de gids kijk je niet: wel tonen
    assert app.notices
    app.close_overlay()
    app.standby = True
    app.ntfy_message(msg(prio=5), now=at_hour(12))  # stand-by: niets
    assert app.ntfy_cur is None


def test_dringend_pauzeert_en_gaat_verder():
    app, calls = app_with_ntfy()
    app.live_seekable = lambda: True
    app.paused = False
    app.ntfy_message(msg(prio=5, title="Deurbel"))
    assert app.paused and ("pause", True) in calls
    app.on_key("BACK")
    assert not app.paused and calls[-1] == ("pause", False)
    # uit te zetten
    app.settings.data["ntfy_pause"] = False
    app.ntfy_message(msg(prio=5))
    assert not app.paused


def test_plaatje_in_beeld():
    app, _ = app_with_ntfy()
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    m = msg(prio=5, title="Er staat iemand voor de deur", text="Voordeur · camera 1",
            click="rtsp://deurbel.local/stream")
    app.ntfy_message(m)
    foto = Image.new("RGBA", (640, 480), (90, 110, 130, 255))
    app.handle("ntfy-img", (m["id"], foto))
    app.ntfy_message(msg(prio=2, title="Wasmachine klaar", id="w1"))
    app.handle("ntfy-img", ("w1", foto))
    img = p.render(app.screen_vm())
    assert img is not None
    img.save("/tmp/ntfy-groot.png")


class FakeResp:
    def __init__(self, lines):
        self.lines = lines
        self.closed = False

    def __iter__(self):
        for ln in self.lines:
            yield (json.dumps(ln) + "\n").encode()
        time.sleep(0.2)

    def read(self, n=-1):
        b = io.BytesIO()
        Image.new("RGB", (200, 150), (200, 50, 50)).save(b, "JPEG")
        return b.getvalue()

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_verbinding():
    app, _ = app_with_ntfy(ntfy_token="tk_geheim")
    seen = []

    def opener(req, timeout=0):
        seen.append((req.full_url, req.get_header("Authorization")))
        if "/json" not in req.full_url:
            return FakeResp([])                       # plaatje
        if len(seen) == 1:
            return FakeResp([{"event": "open"}, {"event": "keepalive"},
                             msg(prio=3, title="Hallo", id="a1"),
                             msg(prio=3, title="Foto", id="a2",
                                 attachment={"type": "image/jpeg", "url": "https://ntfy.sh/file/a2.jpg",
                                             "size": 1000})])
        raise urllib.error.URLError("weg")
    app.ntfy_opener = opener
    app.ntfy_restart()
    deadline = time.time() + 5
    while time.time() < deadline and len(app.notices) < 2:
        drain(app, 0.1)
    drain(app, 0.3)
    assert [n["title"] for n in app.notices] == ["Hallo", "Foto"]
    assert "a2" in app.ntfy_imgs
    assert seen[0] == ("https://ntfy.sh/huis/json", "Bearer tk_geheim")
    # na een verbroken verbinding: verder waar we waren, niets dubbel
    deadline = time.time() + 6
    while time.time() < deadline and not any("since=a2" in u for u, _ in seen):
        time.sleep(0.1)
    assert any("since=a2" in u for u, _ in seen)
    drain(app)
    assert app.ntfy_state == "down"
    app.ntfy_set("ntfy", False)
    assert app.ntfy_listener is None and app.ntfy_state == "uit"


def test_instellingen_en_invullen():
    app, _ = app_with_ntfy()
    items = dict(app.menu())["ntfy"]
    assert [i["label"] for i in items][:3] == ["Meldingen van ntfy", "Verbinding", "Server"]
    app.open_field_input("ntfy_topics")
    app.phone_text("deur/bel", True)
    assert app.overlay == "setup" and "letters" in app.su["msg"]
    app.ntfy_opener = lambda req, timeout=0: FakeResp([])
    app.phone_text("deurbel tuin", True)
    assert app.settings["ntfy_topics"] == "deurbel, tuin"
    assert app.overlay == "settings" and app.menu()[app.set_sec][0] == "ntfy"
    app.open_field_input("ntfy_server")
    app.phone_text("ntfy.mijnhuis.nl", True)
    assert app.settings["ntfy_server"] == "https://ntfy.mijnhuis.nl"
    app.ntfy_set("ntfy", False)
    app.ntfy_test()
    assert app.ntfy_cur["title"] == "Testmelding"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
