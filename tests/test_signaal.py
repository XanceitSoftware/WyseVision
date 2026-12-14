"""Signaalsterkte: meten uit tvheadend, streepjes in de infobalk, waarschuwing en paneel."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import sigmeter as sm  # noqa: E402


def entry(signal=60000, snr=36400, unc=0, te=0, cc=0, inp="TBS 6205 #0 : DVB-C #0", stream="Ziggo/474MHz",
          ss=1, ns=2, bps=7_800_000):
    return {"input": inp, "stream": stream, "subs": 1, "signal": signal, "signal_scale": ss, "snr": snr,
            "snr_scale": ns, "unc": unc, "te": te, "cc": cc, "ber": 0, "bps": bps}


def run(shots=None):
    # schalen van tvheadend
    m = sm.measure(entry())
    assert m["system"] == "DVB-C" and m["strength"] == 92 and m["snr_db"] == 36.4 and m["quality"] == 100
    assert sm.level(sm.score(m)) == 4
    assert sm.measure(entry(signal=-50000, ss=2))["strength"] == 70             # -50 dBm
    assert sm.measure(entry(snr=40000, ns=1))["quality"] == 61                  # relatief
    t = sm.measure(entry(inp="Sony CXD2837 : DVB-T #0", snr=21000))
    assert t["system"] == "DVB-T" and t["quality"] == 50                         # 21 dB bij antenne: redelijk
    iptv = sm.measure({"input": "IPTV", "stream": "IPTV/net", "subs": 1, "signal_scale": 0, "snr_scale": 0})
    assert sm.score(iptv) is None and sm.level(None) is None
    assert sm.level(90, unc_recent=3) == 2 and sm.level(90, unc_recent=500) == 1
    assert [sm.level(s) for s in (80, 60, 40, 10)] == [4, 3, 2, 1]
    assert sm.system_of("x : DVB-S2 #1") == "DVB-S"

    # de juiste tuneringang bij de zender
    subs = [{"channel": "NPO 1", "service": "Ziggo/474MHz/NPO 1 HD", "errors": 0, "in": 7800},
            {"channel": "RTL 4", "service": "Ziggo/482MHz/RTL 4 HD"}]
    ins = [entry(stream="Ziggo/482MHz", signal=30000), entry(stream="Ziggo/474MHz"), {"input": "vrij", "subs": 0}]
    sub, e = sm.pick_input(subs, ins, "NPO 1")
    assert sub["channel"] == "NPO 1" and e["stream"] == "Ziggo/474MHz"
    assert sm.pick_input(subs, ins, "Bestaat niet") == (None, None)

    app = demo.fake_app()
    app.tune("u1")
    c = app.chan("u1")
    calls = []
    state = {"e": entry(), "sub": {"channel": c.name, "service": f"Ziggo/474MHz/{c.name}", "errors": 0}}
    app.tvh.signal_status = lambda name: (calls.append(name),
                                          {"sub": state["sub"], "input": state["e"], "net": "Ziggo",
                                           "mux": "474MHz"})[1]
    app.source = "Ziggo"

    def poll(dt=0.0):
        t = time.time() + dt
        app.signal_tick(t)              # bij een nieuwe zender wacht hij eerst even
        app.sig_next = 0
        app.signal_tick(t)
        demo.drain(app)

    poll()
    assert calls == [c.name] and app.sig["level"] == 4
    badge = next(b for b in app.stream_badges(c) if b[0] == "src")
    assert badge[1] == "Ziggo" and badge[3] == 4 and badge[4] is None        # percentage standaard uit
    app.settings.set("signal_pct", True)
    badge = next(b for b in app.stream_badges(c) if b[0] == "src")
    assert badge[4] == 98
    # instellingen: percentage en waarschuwing alleen als meten aan staat
    ids = [i["id"] for i in dict(app.menu())["Weergave"]]
    assert {"signal", "signal_pct", "signal_warn"} <= set(ids)
    app.settings.set("signal", False)
    ids = [i["id"] for i in dict(app.menu())["Weergave"]]
    assert "signal" in ids and "signal_pct" not in ids and "signal_warn" not in ids
    app.settings.set("signal", True)
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        app.show("infobar", 8)
        demo.shot(app, p, "signaal-infobalk.png", shots)

    # zwak signaal: na drie metingen één melding, niet steeds opnieuw
    state["e"] = entry(signal=20000, snr=25000)
    for i in range(3):
        poll()
    assert app.sig["level"] == 1
    warn = [n for n in app.notices if n["kind"] == "signal"]
    assert len(warn) == 1 and c.name in warn[0]["title"]
    poll()
    assert len([n for n in app.notices if n["kind"] == "signal"]) == 1
    # uit te zetten
    app.notices.clear()
    app.sig_warned.clear()
    app.settings.set("signal_warn", False)
    for i in range(4):
        poll()
    assert not [n for n in app.notices if n["kind"] == "signal"]
    app.settings.set("signal_warn", True)

    # onherstelbare fouten: tellers lopen op, we tellen het verschil per minuut
    app.sig_errs.clear()
    state["e"] = entry(unc=100)
    poll()
    state["e"] = entry(unc=103)
    poll()
    assert app.sig["unc_min"] >= 3 and app.sig["level"] == 2

    # snelmenu: regel Signaal, OK opent het paneel
    app.open_quickmenu()
    keys = app.qm_keys()
    assert keys[-1] == "signal"
    app.qm["row"] = len(keys) - 1
    app.on_key("OK")
    assert app.overlay == "signal"
    v = app.screen_vm()["signal"]
    assert v["ready"] and v["verdict"] == "Matig" and v["rows"][0][0] == "Sterkte"
    assert "Ziggo (DVB-C)" in v["where"] and len(v["hist"]) >= 3
    if shots:
        state["e"] = entry()
        for i in range(30):
            poll()
        demo.shot(app, app.painter, "signaal-paneel.png", shots)
    # zappen houdt het paneel open, de meting begint opnieuw
    app.on_key("UP")
    assert app.overlay == "signal" and app.current != "u1" and app.sig is None
    app.on_key("BACK")
    assert app.overlay is None

    # lange druk "Signaal"
    from tvclient.longpress import LONG_ACTIONS
    assert "SIGNAL" in dict(LONG_ACTIONS)
    app.run_long("SIGNAL")
    assert app.overlay == "signal"
    app.close_overlay()

    # IPTV: geen streepjes, wel bitrate
    state["e"] = {"input": "IPTV", "stream": "IPTV/x", "subs": 1, "signal_scale": 0, "snr_scale": 0,
                  "bps": 4_000_000}
    app.tune("u1")
    app.source = "IPTV"
    poll()
    assert app.sig["level"] is None and app.sig_badge() is None
    app.open_signal()
    v = app.screen_vm()["signal"]
    assert v["verdict"] == "Goed" and v["rows"][0][0] == "Bitrate"

    # uitgezet: niets meten, geen streepjes, geen regel in het snelmenu
    app.close_overlay()
    calls.clear()
    app.settings.set("signal", False)
    poll()
    assert calls == [] and app.sig is None and app.sig_badge() is None
    app.open_quickmenu()
    assert "signal" not in app.qm_keys()
    app.run_long("SIGNAL")
    assert app.overlay != "signal"
    app.close_overlay()

    # tekenen in alle talen
    from tvclient import taal
    from tvclient.ui import Painter
    p = Painter(1280, 720, "#4fd1c5", demo.FakeIcons())
    app.painter = p
    app.settings.set("signal", True)
    state["e"] = entry()
    app.source = "Ziggo"
    poll()
    for lang in ("nl", "en", "fy", "de"):
        taal.set_language(lang)
        app.open_signal()
        p.render(app.screen_vm())
        app.open_quickmenu()
        p.render(app.screen_vm())
        app.close_overlay()
        app.show("infobar", 8)
        p.render(app.screen_vm())
    taal.set_language("nl")
    print("signaal ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
