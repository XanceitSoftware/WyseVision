"""Afstandsbediening: profielen, wizard, knop-eerst, dubbel gebruik, eenvoudige bediening,
toetsen delen, telefoon-webserver en HDMI-CEC."""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import cec, phone, remote  # noqa: E402


def app_():
    app = demo.fake_app()
    class Reader:                             # lang indrukken werkt alleen met echte toetsen
        def names(self):
            return ["flirc.tv flirc"]
    app.keyreader = Reader()
    return app


def drain(app):
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def test_profiles():
    assert remote.detect_profile("flirc.tv flirc Keyboard") == "flirc"
    assert remote.detect_profile("Media Center Ed. eHome Infrared Remote Transceiver (1784:0008)") == "mce"
    assert remote.detect_profile("G20S PRO Air Mouse") == "airmouse"
    assert remote.detect_profile("AT Translated Set 2 keyboard") == ""
    app = app_()
    assert app.action_of("KEY_R", "flirc.tv flirc") == "REW"          # Kodi-indeling
    assert app.action_of("KEY_R", "AT Translated Set 2 keyboard") == "REC"
    app.settings.set("remote_profile", "none")
    assert app.action_of("KEY_R", "flirc.tv flirc") == "REC"
    app.settings.set("remote_profile", "auto")
    app.on_raw_key("KEY_DOWN", False, "flirc.tv flirc")
    assert app.toast and app.toast["title"] == "Afstandsbediening herkend"


def test_learn_warns_when_key_is_taken():
    app = app_()
    app.open_settings()
    app.learning = "GUIDE"
    app.on_raw_key("KEY_F")                    # F = Favoriet
    assert app.learn_confirm and app.learn_confirm["old"] == "FAV"
    vm = app.build_vm()
    assert vm["keyconfirm"]["old"] == "Favoriet"
    app.on_raw_key("KEY_ESC")                  # Terug: laten
    assert not app.learn_confirm and "KEY_F" not in app.settings["keys"]
    app.learning = "GUIDE"
    app.on_raw_key("KEY_F")
    app.on_raw_key("KEY_ENTER")                # OK: vervangen
    assert app.settings["keys"]["KEY_F"] == "GUIDE"
    # vrije knop: meteen
    app.learning = "SEARCH"
    app.on_raw_key("KEY_F14")
    assert app.settings["keys"]["KEY_F14"] == "SEARCH" and not app.learn_confirm


def test_orphan_warning():
    app = app_()
    for k in app.keys_with("BACK"):
        if k != "KEY_ESC":
            app.save_key(k, "NONE")
    assert app.orphans_if("KEY_ESC", "GUIDE") == "BACK"
    assert app.orphans_if("KEY_G", "INFO") is None          # Gids is niet onmisbaar


def test_keytest_and_hold_ok_to_change():
    app = app_()
    app.open_keytest()
    app.on_raw_key("KEY_G")
    vm = app.build_vm()["keytest"]
    assert vm["key"] == "G" and vm["action"] == "Gids" and vm["source"] == "Standaard"
    assert app.overlay == "keytest" and app.current == "u3"            # er gebeurde niets
    app.handle("rawkey-up", "KEY_G")
    app.on_raw_key("KEY_ENTER")                                         # OK vasthouden …
    app.kt["down_t"] -= 1.2
    app.remote_tick(time.time())
    assert app.overlay == "picker" and app.picker["title"].endswith("G")
    app.handle("rawkey-up", "KEY_ENTER")
    sel = [v for v, _l, _d in app.picker["items"]].index("SEARCH")
    app.picker["sel"] = sel
    app.on_key("OK")
    assert app.settings["keys"]["KEY_G"] == "SEARCH" and app.overlay == "keytest"
    app.on_raw_key("KEY_ESC")                                           # Terug vasthouden: stoppen
    app.kt["down_t"] -= 1.2
    app.remote_tick(time.time())
    assert app.overlay is None


def test_wizard():
    app = app_()
    app.open_remotewiz()
    app.on_raw_key("KEY_ESC")                    # Terug op het beginscherm: annuleren
    assert app.overlay is None
    app.open_remotewiz()
    app.on_raw_key("KEY_F20")                    # beginnen
    names = [f"KEY_F{n}" for n in range(1, 13)]
    for i, act in enumerate(remote.WIZ_STEPS[:12]):
        app.on_raw_key(names[i])
    app.on_raw_key(names[0])                    # dubbel: blijft staan met melding
    assert "al ‘Omhoog’" in app.wz["msg"]
    app.wz["deadline"] = time.time() - 1         # Info overslaan (wachten)
    app.remote_tick(time.time())
    app.on_raw_key("KEY_F24")                    # Opnemen
    assert app.wz["done"] and app.wz["skipped"] == ["INFO"]
    vm = app.build_vm()["remotewiz"]
    assert vm["done"] and ("Omhoog", "F1") in vm["got"]
    app.on_raw_key(app.wz["got"]["OK"])          # OK zoals net geleerd: opslaan
    assert app.settings["keys"]["KEY_F1"] == "UP" and app.settings["keys"]["KEY_F5"] == "OK"
    assert app.overlay is None


def test_unknown_keys_offer_wizard():
    app = app_()
    for k in ("KEY_B", "KEY_F21", "KEY_SLASH"):      # gewone toetsenbordtoetsen: niets
        app.on_raw_key(k)
    assert app.overlay != "remotewiz"
    for k in ("KEY_PROG1", "KEY_PROG2", "KEY_PROG3"):
        app.on_raw_key(k)
    assert app.overlay == "remotewiz" and app.wz["reason"]


def test_simple_mode():
    app = app_()
    app.settings.set("simple_mode", True)
    app.on_raw_key("KEY_R")                       # opnemen: geblokkeerd
    assert app.toast["title"].startswith("Deze knop doet niets")
    app.open_guide()
    app.toast = None
    app.on_raw_key("KEY_RED")                     # kleurknop in de gids: ook niet
    assert app.toast["title"].startswith("Deze knop doet niets") and not app.planned
    app.close_overlay()
    assert app.long_for("OK") == ""
    assert app.arrow_mode() == "zappen"
    app.on_raw_key("KEY_PAGEUP")                  # zender + werkt
    assert app.current != "u3"
    app.close_overlay()
    app.on_raw_key("KEY_ESC")                     # Terug 5 s vasthouden: Instellingen
    app.simple_hold = ("KEY_ESC", time.time() - 5.1)
    app.remote_tick(time.time())
    assert app.overlay == "settings" and app.menu()[app.set_sec][0] == "Afstandsbediening"
    app.close_overlay()
    app.on_raw_key("KEY_ESC")
    app.handle("rawkey-up", "KEY_ESC")            # kort: gewoon Terug
    assert app.simple_hold is None


def test_phone_server_and_key_sharing():
    app = app_()
    app.phone_apply()
    assert app.phone is None                       # staat standaard uit
    import random
    phone.PORT = random.randint(20000, 40000)
    app.icons = demo.FakeIcons()
    app.phone = phone.PhoneServer(app.events, app.phone_state, app.keys_export, app.phone_token(),
                                  name="wysevision-test", port=phone.PORT, logo=app.phone_logo,
                                  guide=app.phone_guide)
    assert app.phone.start()
    base = f"http://127.0.0.1:{phone.PORT}"
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "Wysevision" in page and "/api/key" in page

        def post(path, body, tok):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(),
                                         headers={"X-Token": tok, "Content-Type": "application/json"})
            return urllib.request.urlopen(req).status
        try:
            post("/api/key", {"k": "CHUP"}, "fout")
            raise AssertionError("zonder koppelcode mag het niet")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        tok = app.settings["phone_token"]
        assert post("/api/hello", {}, tok) == 200
        assert post("/api/key", {"k": "CHUP"}, tok) == 200
        assert post("/api/zap", {"uuid": "u9"}, tok) == 200
        assert post("/api/text", {"text": "journaal"}, tok) == 200
        time.sleep(0.1)
        drain(app)
        assert app.current == "u9" and app.overlay == "search" and app.s_text == "journaal"
        st = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/status",
                                                                      headers={"X-Token": tok})).read())
        assert st["now"].startswith("10 ") and any(c["uuid"] == "u9" for c in st["channels"])
        assert st["uuid"] == "u9"
        # logo's: alleen met koppelcode, PNG; zender zonder logo geeft 404
        png = urllib.request.urlopen(base + f"/logo/u3.png?t={tok}").read()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        for path in ("/logo/u3.png?t=fout", f"/logo/u9.png?t={tok}", f"/logo/onbekend.png?t={tok}"):
            try:
                urllib.request.urlopen(base + path)
                raise AssertionError(path)
            except urllib.error.HTTPError as e:
                assert e.code in (403, 404), (path, e.code)
        # gids op de telefoon
        g = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/guide?uuid=u5",
                                                                     headers={"X-Token": tok})).read())
        assert g["channel"]["name"] and sum(e["now"] for e in g["events"]) == 1
        later = next(e for e in g["events"] if not e["now"] and not e["past"])
        assert later["day"] in ("Vandaag", "Morgen") and later["time"] and not later["rec"]
        app.tvh.record_event = lambda eid: {}
        for what in ("rec", "remind", "watch"):
            assert post("/api/do", {"do": what, "uuid": "u5", "event": later["id"]}, tok) == 200
        try:
            post("/api/do", {"do": "wis-alles", "uuid": "u5", "event": 1}, tok)
            raise AssertionError("onbekende actie")
        except urllib.error.HTTPError as e:
            assert e.code == 400
        time.sleep(0.1)
        drain(app)
        assert later["id"] in app.planned and str(later["id"]) in app.reminders and app.current == "u5"
        g = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/guide?uuid=u5",
                                                                     headers={"X-Token": tok})).read())
        e2 = next(e for e in g["events"] if e["id"] == later["id"])
        assert e2["rec"] and e2["remind"]
        # toetsen delen: andere Wyse haalt ze op
        app.save_key("KEY_F13", "GUIDE")
        got = phone.fetch_keys("127.0.0.1", phone.PORT)
        assert got["keys"]["KEY_F13"] == "GUIDE"
        other = app_()
        assert other.keys_import(got) >= 1 and other.action_of("KEY_F13") == "GUIDE"
        # nieuwe koppelcode: oude telefoon eruit
        app.phone_new_token()
        try:
            post("/api/key", {"k": "OK"}, tok)
            raise AssertionError("oude code werkt nog")
        except urllib.error.HTTPError as e:
            assert e.code == 403
    finally:
        app.phone.stop()


def test_cec_parsing_and_defaults():
    assert cec.parse_line("TRAFFIC: [  4021]\t>> 01:44:01") == ("press", "CEC_UP")
    assert cec.parse_line("TRAFFIC: [  4100]\t>> 01:45") == ("release", None)
    assert cec.parse_line("TRAFFIC: [  4200]\t>> 0f:36") == ("standby", None)
    assert cec.parse_line(">> 01:44:22") == ("press", "CEC_2")
    assert cec.parse_line("NOTICE: something") is None
    app = app_()
    assert app.action_of("CEC_EXIT") == "BACK" and app.action_of("CEC_EPG") == "GUIDE"
    app.on_raw_key("CEC_CHANNEL_UP", False, cec.DEVICE)
    assert app.current != "u3"


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("afstandsbediening: ok")


if __name__ == "__main__":
    run()
