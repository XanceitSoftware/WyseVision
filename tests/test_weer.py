"""Weerwaarschuwingen: MeteoAlarm-feed lezen, provincie kiezen, strook op het startscherm, overzicht."""
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
import tvclient.weather as wx  # noqa: E402

NOW = time.time()


def iso(h):
    return (datetime.now(timezone.utc) + timedelta(hours=h)).isoformat(timespec="seconds")


def entry(area, level, color, typ, tname, onset, expires, ident, msg="Alert"):
    return f"""<entry>
  <cap:areaDesc>{area}</cap:areaDesc>
  <cap:event>{tname} warning</cap:event>
  <cap:awareness_level>{level}; {color}; Moderate</cap:awareness_level>
  <cap:awareness_type>{typ}; {tname}</cap:awareness_type>
  <cap:effective>{iso(-1)}</cap:effective>
  <cap:onset>{onset}</cap:onset>
  <cap:expires>{expires}</cap:expires>
  <cap:identifier>{ident}</cap:identifier>
  <cap:message_type>{msg}</cap:message_type>
  <id>https://feeds.meteoalarm.org/api/v1/warnings/feeds-netherlands/{ident}</id>
  <link href="https://feeds.meteoalarm.org/api/v1/warnings/feeds-netherlands/{ident}" type="application/cap+xml"/>
  <title>{color.capitalize()} {tname} Warning issued for Netherlands - {area}</title>
</entry>"""


FEED = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
  <id>https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-netherlands</id>
  <title>MeteoAlarm - Alerting Europe for Extreme Weather</title>
  {entry("Friesland", 3, "orange", 1, "Wind", iso(9), iso(17), "w1")}
  {entry("Friesland", 2, "yellow", 2, "snow-ice", iso(-2), iso(10), "w2")}
  {entry("Noord-Holland", 4, "red", 1, "Wind", iso(9), iso(17), "w3")}
  {entry("Friesland", 2, "yellow", 4, "fog", iso(-10), iso(-1), "verlopen")}
  {entry("Friesland", 2, "yellow", 3, "thunderstorm", iso(1), iso(5), "ingetrokken", "Cancel")}
  {entry("Waddeneilanden", 3, "orange", 1, "Wind", iso(8), iso(18), "w4")}
</feed>"""

CAP = """<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>w1</identifier>
  <info><language>en-GB</language><event>Wind</event><headline>Severe gusts</headline>
    <description>English text</description></info>
  <info><language>nl-NL</language><event>Wind</event><headline>Zware windstoten</headline>
    <description>In de ochtend zijn windstoten van 90 tot 110 km/u mogelijk. Er kunnen bomen omwaaien.</description>
  </info>
</alert>"""


def run(shots=None):
    ws = wx.parse_feed(FEED)
    assert len(ws) == 6 and ws[0]["area"] == "Friesland" and ws[0]["level"] == 3 and ws[0]["type"] == 1
    assert ws[0]["type_name"] == "Wind" and ws[1]["type_name"] == "Sneeuw en gladheid"
    assert ws[0]["link"].endswith("/w1") and ws[0]["id"] == "w1"
    assert abs(ws[0]["onset"] - (NOW + 9 * 3600)) < 5

    fr = wx.relevant(ws, "friesland", 2, NOW)
    assert [w["id"] for w in fr] == ["w1", "w2"], "zwaarste eerst; verlopen en ingetrokken weg"
    assert [w["id"] for w in wx.relevant(ws, "friesland", 3, NOW)] == ["w1"]
    assert wx.relevant(ws, "friesland", 4, NOW) == []
    assert [w["id"] for w in wx.relevant(ws, "waddeneilanden", 2, NOW)] == ["w4"]
    assert wx.relevant(ws, "", 2, NOW) == []
    assert wx.area_matches("Fryslân", "friesland") and not wx.area_matches("Groningen", "friesland")

    cap = wx.parse_cap(CAP)
    assert cap["headline"] == "Zware windstoten" and "bomen" in cap["description"]

    # tijden in gewone woorden
    base = datetime(2026, 12, 14, 20, 0).timestamp()
    assert wx.when(base + 10 * 3600, base + 18 * 3600, base) == "Morgen 06:00 tot 14:00"
    assert wx.when(base + 2 * 3600, base + 13 * 3600, base) == "Vandaag 22:00 tot morgen 09:00"
    assert wx.when(base - 3600, base + 2 * 3600, base) == "Nu tot vandaag 22:00"
    assert wx.when(base + 50 * 3600, base + 54 * 3600, base) == "Overmorgen 22:00 tot donderdag 02:00"

    # in de app
    app = demo.fake_app()
    feeds = []
    wx.fetch = lambda url, opener=None: (feeds.append(url), CAP if url.endswith("/w1") else FEED)[1]
    app.wx_next = 0
    app.weather_tick(time.time())
    assert feeds == [], "uit tot je een provincie kiest"
    app.open_home()
    assert app.screen_vm()["home"]["warn"] is None
    menu = dict(app.menu())["Weer"]
    assert [i["id"] for i in menu] == ["weather_area", "weather_demo"]
    menu[0]["on_set"]("friesland")
    app.weather_tick(time.time())
    demo.drain(app)
    assert feeds[0] == wx.FEED and any(u.endswith("/w1") for u in feeds), "uitleg alleen voor Friesland opgehaald"
    assert not any(u.endswith("/w3") for u in feeds)
    h = app.screen_vm()["home"]
    w = h["warn"]
    assert w["level"] == 3 and w["title"] == "Code oranje voor Friesland: wind" and w["more"] == 1
    assert "Zware windstoten" in w["sub"]
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "weer-startscherm.png", shots)

    # navigeren: van de onderste tegels omlaag naar de strook, OK opent het overzicht
    app.home_sel = 5
    app.on_key("DOWN")
    assert app.home_sel == wx.WARN_SEL
    app.on_key("OK")
    assert app.overlay == "weather"
    v = app.screen_vm()["weather"]
    assert [i["code"] for i in v["items"]] == ["Code oranje", "Code geel"]
    assert v["items"][0]["head"] == "Zware windstoten" and "Friesland" in v["sub"]
    if shots:
        demo.shot(app, app.painter, "weer-overzicht.png", shots)
    app.on_key("DOWN")
    assert app.screen_vm()["weather"]["sel"] == 1
    app.on_key("BACK")
    assert app.overlay == "home" and app.home_sel == wx.WARN_SEL
    app.on_key("UP")
    assert app.home_sel == 4
    app.open_home()

    # alleen oranje en hoger: geel telt niet mee
    app.settings.set("weather_min", "oranje")
    assert app.screen_vm()["home"]["warn"]["more"] == 0
    app.settings.set("weather_min", "rood")
    assert app.screen_vm()["home"]["warn"] is None
    app.home_sel = 5
    app.on_key("DOWN")
    assert app.home_sel != wx.WARN_SEL, "geen strook, dan ook niet erheen"
    app.settings.set("weather_min", "geel")

    # instellingen met provincie: ook Tonen vanaf en de stand van nu
    ids = [i["id"] for i in dict(app.menu())["Weer"]]
    assert ids[:2] == ["weather_area", "weather_min"] and "weather_demo" in ids
    nu = next(i for i in dict(app.menu())["Weer"] if i["label"] == "Nu")
    assert nu["value"] == "2 waarschuwingen"

    # MeteoAlarm even weg: oude lijst blijft, later opnieuw
    app.handle("weather-error", "timeout")
    assert app.wx_error and app.wx_next > time.time()
    assert app.screen_vm()["home"]["warn"] is not None

    # proefwaarschuwing, ook zonder provincie
    app.settings.set("weather_area", "")
    app.weather_demo()
    assert app.overlay == "home" and app.home_sel == wx.WARN_SEL
    h = app.screen_vm()["home"]["warn"]
    assert h["demo"] and h["title"].startswith("Code oranje voor jouw provincie")
    app.on_key("OK")
    assert app.screen_vm()["weather"]["demo"]
    app.wx_demo_until = 0
    app.open_home()
    assert app.screen_vm()["home"]["warn"] is None and app.home_sel != wx.WARN_SEL

    # met andere kamers erbij past alles nog, en tekenen gaat in alle talen
    from tvclient import taal
    from tvclient.ui import Painter
    p = Painter(1280, 720, "#4fd1c5", demo.FakeIcons())
    app.painter = p
    app.settings.set("weather_area", "friesland")
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        app.open_home()
        p.render(app.screen_vm())
        app.open_weather()
        p.render(app.screen_vm())
    taal.set_language("nl")
    print("weer ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
