"""Jellyfin: inloggen, bladeren, afspelen met voortgang, omzetten door de server, zoeken, gezien."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo  # noqa: E402
from fake_jellyfin import FakeJellyfin, TOKEN  # noqa: E402
from tvclient import jellyfin  # noqa: E402

SHOTS = os.environ.get("JF_SHOTS", "/tmp")


def drain(app, wait=0.25, rounds=8):
    for _ in range(rounds):
        time.sleep(wait / rounds)
        while not app.events.empty():
            app.handle(*app.events.get_nowait())


def make_app(fake=None, logged_in=False):
    app = demo.fake_app()
    app.jf_opener = fake or FakeJellyfin()
    if logged_in:
        app.settings.data.update(jf_server="http://10.0.0.5:8096", jf_token=TOKEN, jf_user_id="u1", jf_user="Gezin", jf_server_name="Thuisserver")
    played = []
    app.player.play = lambda url, opts=None, scale=True: played.append((url, opts))
    app.player.set = lambda *a: None
    app.player.seek = lambda *a: None
    app.played = played
    return app


def render(app, name):
    from tvclient.ui import Painter
    p = Painter(1280, 720, icons=demo.FakeIcons())
    p.jf_images = app.jf_images
    img = p.render(app.build_vm())
    assert img is not None
    img.save(os.path.join(SHOTS, name))


def test_hulpjes():
    assert jellyfin.clean_server("192.168.1.10") == "http://192.168.1.10:8096"
    assert jellyfin.clean_server("https://jf.mijnhuis.nl") == "https://jf.mijnhuis.nl"
    assert jellyfin.clean_server("jf.local:8920/") == "http://jf.local:8920"
    prof = jellyfin.device_profile()
    hevc = next(c for c in prof["CodecProfiles"] if c["Codec"] == "hevc")
    assert {"Property": "VideoBitDepth", "Value": "8"}.items() <= next(
        x for x in hevc["Conditions"] if x["Property"] == "VideoBitDepth").items()
    assert prof["TranscodingProfiles"][0]["VideoCodec"] == "h264"
    it = jellyfin.norm({"Id": "e1", "Type": "Episode", "Name": "De sluis", "SeriesId": "s1", "SeriesName": "Het Kanaal",
                        "ParentIndexNumber": 1, "IndexNumber": 3, "RunTimeTicks": 2400 * jellyfin.TICKS,
                        "UserData": {"PlaybackPositionTicks": 600 * jellyfin.TICKS}, "ImageTags": {"Primary": "x"},
                        "ParentBackdropItemId": "s1"})
    assert jellyfin.ep_label(it) == "S01E03" and abs(it["pct"] - 0.25) < 1e-6
    assert it["wide"] == ("e1", "Primary") and it["poster"] == ("s1", "Primary")
    assert jellyfin.runtime_label(5400) == "1 u 30" and jellyfin.runtime_label(2760) == "46 min"


def test_inloggen_met_quick_connect():
    fake = FakeJellyfin()
    app = make_app(fake)
    jellyfin.discover = lambda timeout=2.0: [{"name": "Thuisserver", "address": "http://10.0.0.5:8096", "id": "srv1"}]
    app.open_jellyfin()
    drain(app)
    lg = app.jf["login"]
    assert app.jf["view"] == "login" and lg["step"] == "server" and lg["found"][0]["name"] == "Thuisserver"
    render(app, "jf-login-server.png")
    app.on_key("OK")                                          # gevonden server kiezen
    drain(app)
    assert app.settings["jf_server"] == "http://10.0.0.5:8096"
    assert lg["step"] == "qc" and lg["code"] == "482913"
    render(app, "jf-login-qc.png")
    # de app vraagt elke 2 s of de code is goedgekeurd; de tweede keer wel
    for _ in range(3):
        app.jf["login"]["checked"] = 0
        app.jf_tick(time.time())
        drain(app)
        if app.settings["jf_token"]:
            break
    assert app.settings["jf_token"] == TOKEN and app.settings["jf_user"] == "Gezin"
    assert app.jf["view"] == "home"
    drain(app)
    titles = [r["title"] for r in app.jf["rows"]]
    assert titles == ["Verder kijken", "Volgende afleveringen", "Bibliotheken", "Nieuw in Films", "Nieuw in Series"]
    libs = next(r for r in app.jf["rows"] if r["title"] == "Bibliotheken")
    assert [i["name"] for i in libs["items"]] == ["Films", "Series"]      # muziek niet
    # de Authorization-kop zoals Jellyfin 10.11 hem wil
    auth = fake.calls[-1][4]
    assert auth.startswith('MediaBrowser Client="Wysevision"') and f'Token="{TOKEN}"' in auth and "DeviceId=" in auth


def test_naam_en_wachtwoord_als_quick_connect_uit_staat():
    fake = FakeJellyfin(quick_connect=False)
    app = make_app(fake)
    app.settings.data["jf_server"] = "http://10.0.0.5:8096"
    app.open_jellyfin()
    drain(app)
    assert app.jf["login"]["step"] == "name"
    render(app, "jf-login-naam.png")
    app.on_key("OK")
    assert app.overlay == "setup" and app.su["field"] == "jf_user"
    app.phone_text("Gezin", True)
    assert app.su["field"] == "jf_pass"
    assert app._vm_setup()["input"] == ""
    app.phone_text("fout", False)
    assert app._vm_setup()["input"] == "••••"                 # wachtwoord niet leesbaar op tv
    app.phone_text("fout", True)
    drain(app)
    assert app.jf["login"]["step"] == "error" and "klopt niet" in app.jf["login"]["msg"]
    assert "fout" not in str(app.settings.data)                # wachtwoord nergens bewaard
    app.jf["login"]["step"] = "name"
    app.on_key("OK")
    app.phone_text("Gezin", True)
    app.phone_text("goed", True)
    drain(app)
    assert app.settings["jf_token"] == TOKEN and "goed" not in str(app.settings.data)


def test_bladeren():
    app = make_app(logged_in=True)
    app.open_jellyfin()
    drain(app, 0.6)
    render(app, "jf-home.png")
    vm = app._vm_jellyfin()
    assert vm["focus"]["title"] == "De Vuurtoren" and len(vm["rows"]) == 2
    # naar Bibliotheken, Films openen
    app.on_key("DOWN")
    app.on_key("DOWN")
    assert app._vm_jellyfin()["focus"]["title"] == "Films"
    app.on_key("OK")
    drain(app, 0.4)
    g = app.jf["grid"]
    assert app.jf["view"] == "grid" and g["total"] == 17 and g["items"][0]["name"] == "Avond in Amsterdam"
    render(app, "jf-films.png")
    for _ in range(9):
        app.on_key("RIGHT")
    assert g["sel"] == 9
    app.on_key("JF_SORT")                                       # groen: nieuw toegevoegd
    drain(app)
    assert g["sort"] == "new" and g["items"][0]["name"] == "Rode Lantaarn" and g["sel"] == 0
    app.on_key("INFO")
    assert app.jf["view"] == "detail"
    render(app, "jf-detail.png")
    app.on_key("BACK")
    app.on_key("BACK")
    assert app.jf["view"] == "home"
    # serie: seizoenen en afleveringen; de eerste nog niet geziene is geselecteerd
    app.on_key("DOWN")
    app.on_key("DOWN")                                          # Nieuw in Series: Het Kanaal
    assert app._vm_jellyfin()["focus"]["title"] == "Het Kanaal"
    app.on_key("OK")
    drain(app, 0.4)
    s = app.jf["series"]
    assert app.jf["view"] == "series" and [x["name"] for x in s["seasons"]] == ["Seizoen 1", "Seizoen 2"]
    assert s["sel"] == 2 and s["eps"][2]["name"] == "Nachtvaart"
    render(app, "jf-serie.png")
    app.on_key("RIGHT")
    drain(app)
    assert s["season"] == 1 and len(s["eps"]) == 4
    app.on_key("BACK")
    app.on_key("BACK")
    assert app.overlay == "apps"


def test_afspelen_met_voortgang():
    fake = FakeJellyfin()
    app = make_app(fake, logged_in=True)
    app.open_jellyfin()
    drain(app, 0.6)
    app.on_key("OK")                                            # Verder kijken: De Vuurtoren, 41 min
    drain(app)
    rec = app.rec_play
    assert rec and rec["kind"] == "jellyfin" and rec["uuid"] == "jf:m0"
    url, opts = app.played[-1]
    assert "/Videos/m0/stream?" in url and "static=true" in url and f"ApiKey={TOKEN}" in url
    assert "sub-files-append" in opts and "Stream.srt" in opts and "ApiKey" in opts
    assert app.pending_seek == 41 * 60                          # verder waar je was
    assert fake.reports[0][0] == "/Sessions/Playing" and fake.reports[0][1]["PlayMethod"] == "DirectPlay"
    # elke 10 s de positie doorgeven
    app.pos = 2500.0
    app.jf_last_report = 0
    app.jf_tick(time.time())
    drain(app)
    prog = [r for r in fake.reports if r[0] == "/Sessions/Playing/Progress"]
    assert prog and prog[-1][1]["PositionTicks"] == 2500 * jellyfin.TICKS
    # stoppen: positie naar de server, terug in Jellyfin
    app.pos = 2600.0
    app.stop_recording_playback()
    drain(app)
    stop = [r for r in fake.reports if r[0] == "/Sessions/Playing/Stopped"]
    assert stop and stop[-1][1]["PositionTicks"] == 2600 * jellyfin.TICKS
    assert app.overlay == "jellyfin"
    time.sleep(1.7)
    drain(app)                                                   # lijsten zijn vernieuwd
    assert any(c[1] == "/UserItems/Resume" for c in fake.calls[-8:])


def test_omzetten_door_de_server_en_vanaf_begin():
    fake = FakeJellyfin()
    app = make_app(fake, logged_in=True)
    app.open_jellyfin()
    drain(app, 0.6)
    it = jellyfin.norm(fake.apply(fake.movies[2]))
    app.jf_play(it)
    drain(app)
    url, opts = app.played[-1]
    assert "master.m3u8" in url and url.lower().count("apikey=") == 1
    assert "zet deze video om" in app.toast["title"]
    app.stop_recording_playback(finished=True)
    drain(app)
    assert fake.deleted and fake.deleted[0]["playSessionId"] == "ps-m2"
    assert it["played"]
    # verder kijken overslaan: vanaf het begin
    first = jellyfin.norm(fake.apply(fake.movies[0]))
    app.jf["detail"] = {"item": first, "btn": 1}
    app.jf_push("detail")
    assert [b for _, b in app.jf_detail_buttons(first)][:2] == ["Verder vanaf 41:00", "Vanaf het begin"]
    app.on_key("OK")
    drain(app)
    assert app.rec_play["uuid"] == "jf:m0" and not app.pending_seek


def test_gezien_zoeken_en_uitgelogd():
    fake = FakeJellyfin()
    app = make_app(fake, logged_in=True)
    app.open_jellyfin()
    drain(app, 0.6)
    app.on_key("DOWN")
    app.on_key("OK")                                             # volgende aflevering speelt
    drain(app)
    assert app.rec_play["uuid"] == "jf:s2-1-e1"
    app.pos = 300.0                                              # na 5 minuten gestopt: nog niet gezien
    app.stop_recording_playback()
    drain(app)
    # geel: gezien
    app.on_key("INFO")
    app.on_key("JF_PLAYED")
    drain(app)
    assert fake.played.get("s2-1-e1") is True
    app.on_key("BACK")
    # zoeken met de telefoon
    app.phone_text("molen", True)
    drain(app)
    sr = app.jf["search"]
    assert app.jf["view"] == "search" and [i["name"] for i in sr["items"]] == ["De Molenaar"]
    render(app, "jf-zoeken.png")
    app.on_key("BACK")
    # de server kent ons niet meer: opnieuw inloggen
    fake.reject = True
    app.jf_load_home()
    drain(app)
    assert app.settings["jf_token"] == "" and app.jf["view"] == "login"


def test_instellingen_en_back_up():
    app = make_app(logged_in=True)
    items = dict(app.menu())["Jellyfin"]
    labels = [i["label"] for i in items]
    assert labels[:2] == ["Server", "Ingelogd als"] and "Uitloggen" in labels
    from tvclient.backup import NOT_IN_BACKUP
    assert {"jf_token", "jf_device_id", "jf_user_id"} <= set(NOT_IN_BACKUP)
    app.jf_logout()
    assert not app.settings["jf_token"]
    assert "Uitloggen" not in [i["label"] for i in dict(app.menu())["Jellyfin"]]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
