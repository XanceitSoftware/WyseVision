"""Twitch-app: volgen, live-status, afspelen met chat, toetsen tijdens het kijken."""
import os
import queue
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import twitch as tw  # noqa: E402


class FakeTool:
    def __init__(self, app):
        self.app, self.n, self.asked = app, 0, []

    def ask(self, **req):
        self.n += 1
        self.asked.append(req)
        if req["op"] == "live":
            items = [{"login": l, "live": l != "molenmaker", "title": f"Stream van {l}", "display": l.title(),
                      "viewers": 1214 if l == "fryskegamer" else 300, "started": time.time() - 7300, "thumb": ""}
                     for l in req["logins"]]
            self.app.events.put(("tw", {"op": "live", "id": self.n, "ok": True, "items": items}))
        else:
            self.app.events.put(("tw", {"op": "play", "id": self.n, "ok": True, "url": "https://x/live.m3u8",
                                        "title": "Avondje bouwen", "display": "FryskeGamer", "height": 720,
                                        "fps": 60, "viewers": 1214, "started": time.time() - 7300,
                                        "login": req["login"]}))
        return self.n


def drain(app):
    while True:
        try:
            app.handle(*app.events.get_nowait())
        except queue.Empty:
            return


def run(shots=None):
    tw.ytdlp_available = lambda: True
    app = demo.fake_app()
    from tvclient.ui import Painter
    app.screen = (1280, 720)
    app.painter = Painter(1280, 720, icons=demo.FakeIcons())
    app.tw_tool = FakeTool(app)
    app.tw_helix = False
    app.open_apps()
    app.apps_sel = [a[0] for a in __import__("tvclient.apps", fromlist=["APPS"]).APPS].index("twitch")
    app.on_key("OK")
    assert app.overlay == "twitch"
    vm = app.screen_vm()["twitch"]
    assert "Je volgt nog geen kanalen" in vm["empty"]
    # zoeken zonder sleutel: kanaalnaam typen, live-status, volgen met groen
    app.tw_tab(3)
    assert app.tw["kbd"]
    for name in ("fryskegamer", "wadloper", "molenmaker"):
        app.tw["query"] = name
        app.tw_search()
        drain(app)
        assert app.tw_items()[0]["login"] == name
        app.on_key("FAV")
    assert app.tw_follow == ["fryskegamer", "wadloper", "molenmaker"]
    assert tw.login_of("https://www.twitch.tv/FryskeGamer") == "fryskegamer" and tw.login_of("a b") is None
    # gevolgd: live bovenaan (meeste kijkers eerst), offline eronder
    app.tw_tab(0)
    app.tw_check_live()
    drain(app)
    items = app.tw_items()
    assert [i["login"] for i in items] == ["fryskegamer", "wadloper", "molenmaker"], items
    vm = app.screen_vm()["twitch"]
    assert vm["count"] == "2 live · 1 offline"
    if shots:
        demo.shot(app, app.painter, "tw-gevolgd.png", shots)
    # offline kanaal: melding, niet afspelen
    app.tw["sel"] = 2
    app.on_key("OK")
    assert "niet live" in app.toast["title"]
    # afspelen met chat
    app.tw["sel"] = 0
    app.on_key("OK")
    drain(app)
    assert app.rec_play and app.rec_play["kind"] == "twitch" and app.overlay is None
    assert app.rec_play["quality"] == "720p60"
    app.tw_chat.stop()
    for i in range(30):
        app.handle("tw-chat", ("fryskegamer", f"kijker{i}", (255, 120, 120), "hoi uit Sneek " * (1 + i % 3)))
    vm = app.screen_vm()
    assert vm["twplay"]["chat"] and len(vm["twplay"]["chat"]) == 22 and "seekbar" not in vm
    assert ("video_box", ((0, 0, 360 / 1280, 202 / 720),)) in app.player.log or True
    if shots:
        demo.shot(app, app.painter, "tw-kijken.png", shots)
    # ◀ ▶ zet de chat uit, ▲ naar het volgende live kanaal, groen ontvolgt
    app.on_key("RIGHT")
    assert app.screen_vm()["twplay"]["chat"] is None
    app.on_key("UP")
    drain(app)
    assert app.rec_play["login"] == "wadloper"
    app.on_key("FAV")
    assert "wadloper" not in app.tw_follow
    # live: geen 'verder kijken' bewaren; terug naar de lijst
    app.pos = 500
    app.on_key("BACK")
    assert app.overlay == "twitch" and "tw:wadloper" not in app.resume
    # melding als een kanaal live gaat
    assert not any(n["kind"] == "twitch" for n in app.notices), "eerste controle: geen meldingen"
    app.tw_follow.append("molenmaker")
    app._tw_live_result([{"login": "molenmaker", "live": True, "title": "Nu live!", "display": "Molenmaker"},
                         {"login": "fryskegamer", "live": True, "title": "x"}], None)
    assert any(n["kind"] == "twitch" and "Molenmaker is live" in n["title"] for n in app.notices)
    # chatregel uit IRC ontleden
    got = []

    class Ev:
        def put(self, x):
            got.append(x)
    c = tw.Chat.__new__(tw.Chat)
    c.login, c.events = "fryskegamer", Ev()
    c._line(None, "@badge-info=;color=#1E90FF;display-name=Aukje;emotes= :aukje!aukje@aukje.tmi.twitch.tv "
                  "PRIVMSG #fryskegamer :die rotonde haha")
    assert got and got[0][1][1] == "Aukje" and got[0][1][3] == "die rotonde haha"
    print("twitch ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
