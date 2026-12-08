"""Samen met andere Wyses: meekijken, verder kijken waar je in een andere kamer was, en het leeftijdslabel."""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import house  # noqa: E402


def drain(app, wait=0.25):
    time.sleep(wait)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def wyse(name, port):
    app = demo.fake_app()
    app.settings.data["share_house"] = False
    app.house = house.House(app.house_status, app.house_positions, app.house_on_pos, name, port=port)
    assert app.house.start()
    return app


def test_room_name():
    assert house.room_name("wysevision-woonkamer") == "Woonkamer"
    assert house.room_name("wysevision-logeer-kamer.local") == "Logeer kamer"
    assert house.room_name("wysevision") == "Wysevision"


def test_meekijken_en_verder_kijken():
    p1 = random.randint(30000, 39000)
    p2 = p1 + 1
    a = wyse("wysevision-woonkamer", p1)
    b = wyse("wysevision-slaapkamer", p2)
    try:
        # B kijkt naar zender 10; A vraagt het op
        b.tune("u9")
        st = a.house.ask_status(timeout=0.5, targets=[("127.0.0.1", p2)])
        assert len(st) == 1 and st[0]["room"] == "Slaapkamer" and st[0]["watch"]["kind"] == "tv"
        a.events.put(("house-status", st))
        drain(a, 0)
        a.open_home()
        a.house_list = st                                 # (open_home vraagt opnieuw; antwoord van hierboven)
        vm = a.build_vm()["home"]
        assert vm["house"][0]["room"] == "Slaapkamer" and vm["house"][0]["line"].endswith(a.chan("u9").name)
        a.home_sel = 5
        a.on_key("DOWN")                                  # van de onderste rij tegels naar de strook
        assert a.home_sel == 8
        a.on_key("OK")                                    # meekijken
        assert a.current == "u9" and a.overlay is None and "Slaapkamer" in a.toast["title"]

        # B kijkt een opname tot 12:30 en stopt; A hoort het en gaat daar verder
        rec = {"uuid": "r1", "title": "Het Grote Raadsel", "duration": 3300, "url": "dvrfile/r1"}
        b.play_recording(rec)
        b.pos = 750
        st = a.house.ask_status(timeout=0.5, targets=[("127.0.0.1", p2)])
        assert st[0]["watch"]["kind"] == "rec" and st[0]["watch"]["pos"] == 750
        b.house.tell_pos = (lambda orig: lambda u, p, t, targets=None: orig(u, p, t, [("127.0.0.1", p1)]))(
            b.house.tell_pos)
        b.stop_recording_playback(reopen=False)
        drain(a)
        assert a.resume.get("r1") == 750 and a.resume_from.get("r1") == "Slaapkamer"
        a.play_recording(rec)
        assert a.pending_seek == 750 and "Slaapkamer" in a.toast["sub"]

        # A kijkt verder tot 20:00; later vraagt B alle plekken op en neemt de nieuwste over
        a.pos = 1200
        a.house.tell_pos = lambda *x, **k: None           # bericht "kwijt": B moet het zelf vragen
        a.stop_recording_playback(reopen=False)
        assert b.resume.get("r1") == 750
        got = b.house.ask_positions(timeout=0.5, targets=[("127.0.0.1", p1)])
        b.events.put(("house-positions", got))
        drain(b, 0)
        assert b.resume.get("r1") == 1200

        # uitgekeken in A: ook in B weg
        a.play_recording(rec)
        a.stop_recording_playback(finished=True, reopen=False)
        got = b.house.ask_positions(timeout=0.5, targets=[("127.0.0.1", p1)])
        b.events.put(("house-positions", got))
        drain(b, 0)
        assert "r1" not in b.resume
        # oudere berichten veranderen niets
        assert not b.merge_pos("r1", 99, 1.0)
    finally:
        a.house.stop()
        b.house.stop()


def test_uitzetten_is_helemaal_uit():
    import socket
    app = demo.fake_app()
    app.settings.data["share_house"] = True
    app.house_apply()
    assert app.house and app.house.sock
    port = app.house.port
    app.change_setting("share_house", False)
    assert app.house is None and app.house_list == []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", port))                     # niemand luistert meer: de poort is vrij
    s.close()
    app.open_home()
    assert app.build_vm()["home"]["house"] == []
    sent = []
    orig = house.House.tell_pos
    house.House.tell_pos = lambda *a, **k: sent.append(a)
    try:
        app.play_recording({"uuid": "r1", "title": "x", "duration": 3000, "url": "dvrfile/r1"})
        app.pos = 600
        app.stop_recording_playback(reopen=False)
    finally:
        house.House.tell_pos = orig
    assert not sent                                 # niets verstuurd


def test_leeftijdslabel():
    app = demo.fake_app()
    now = app.now_next("u3")[0]
    now.age = 12
    badges = app.stream_badges(app.chan("u3"))
    assert ("age", "12+") in badges
    now.age = 0
    assert not any(b[0] == "age" for b in app.stream_badges(app.chan("u3")))


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("samen: ok")


if __name__ == "__main__":
    run()
