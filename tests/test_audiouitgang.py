"""Audio-uitgang: USB-geluidskaart insteken en uittrekken, vaste uitgang met terugval, snelmenu."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
import tvclient.audioout as ao  # noqa: E402

CARDS_HDMI = """ 0 [PCH            ]: HDA-Intel - HDA Intel PCH
                      HDA Intel PCH at 0x91210000 irq 128
"""
PCM_HDMI = """00-03: HDMI 0 : HDMI 0 : playback 1
00-07: HDMI 1 : HDMI 1 : playback 1
00-08: HDMI 2 : HDMI 2 : playback 1
"""
CARDS_USB = CARDS_HDMI + """ 1 [Device         ]: USB-Audio - USB Audio Device
                      C-Media Electronics Inc. USB Audio Device at usb-0000:00:14.0-2, full speed
"""
PCM_USB = PCM_HDMI + """01-00: USB Audio : USB Audio : playback 1 : capture 1
"""


def write(root, cards, pcm):
    with open(os.path.join(root, "cards"), "w") as f:
        f.write(cards)
    with open(os.path.join(root, "pcm"), "w") as f:
        f.write(pcm)
    # beeldscherm-uitgangen van de Wyse (twee DisplayPorts, drie "HDMI"-pijpen): op de eerste een tv
    d = os.path.join(root, "card0")
    os.makedirs(d, exist_ok=True)
    for i, (present, name) in enumerate(((1, "SAMSUNG"), (0, ""), (0, ""))):
        with open(os.path.join(d, f"eld#0.{i}"), "w") as f:
            f.write(f"monitor_present\t{present}\neld_valid\t{present}\nmonitor_name\t{name}\n")


def run(shots=None):
    root = tempfile.mkdtemp()
    write(root, CARDS_USB, PCM_USB)
    cards = ao.scan(root)
    assert [c["id"] for c in cards] == ["PCH", "Device"] and cards[1]["usb"] and not cards[0]["usb"]
    assert cards[1]["pcms"] == [(0, "USB Audio")] and len(cards[0]["pcms"]) == 3
    outs = ao.outputs(cards)
    assert [o[1] for o in outs] == ["Scherm: SAMSUNG", "Scherm-uitgang 2 (geen scherm)",
                                    "Scherm-uitgang 3 (geen scherm)", "USB: USB Audio Device"]
    os.rename(os.path.join(root, "card0"), os.path.join(root, "card0-weg"))      # geen ELD te lezen
    assert [o[1] for o in ao.outputs(ao.scan(root))][:2] == ["Scherm-uitgang 1", "Scherm-uitgang 2"]
    os.rename(os.path.join(root, "card0-weg"), os.path.join(root, "card0"))
    assert outs[-1][0] == "alsa/plughw:CARD=Device,DEV=0"
    assert ao.present("alsa/hdmi:CARD=PCH,DEV=0", cards) and not ao.present("alsa/x:CARD=Weg", cards)
    assert ao.present("pipewire", cards)
    assert ao.scan(os.path.join(root, "bestaat-niet")) == []

    # in de app: eerst alleen HDMI
    write(root, CARDS_HDMI, PCM_HDMI)
    ao.ROOT = root
    real_scan = ao.scan
    ao.scan = lambda r=None: real_scan(root)
    app = demo.fake_app()
    app.tune("u1")
    app.player.log.clear()

    def tick():
        app.snd_next = 0
        app.audio_tick(time.time())

    def mpv_device():
        sets = [c[1] for c in app.player.log if c[0] == "set" and c[1] and c[1][0] == "audio-device"]
        return sets[-1][1] if sets else None

    tick()
    assert app.audio_target() == "auto" and app.audio_label() == "Tv"
    app.open_quickmenu()
    assert "output" not in app.qm_keys()                 # geen USB: geen regel in het snelmenu
    app.close_overlay()

    # kiezen: USB als die er is (nog niet): blijft HDMI
    app.change_setting("audio_device", "usb")
    assert app.audio_target() == "auto"
    # USB-kaart insteken: meteen erheen, met melding
    write(root, CARDS_USB, PCM_USB)
    tick()
    assert mpv_device() == "alsa/plughw:CARD=Device,DEV=0"
    assert any(n["kind"] == "sound" and "USB Audio Device" in n["title"] for n in app.notices)
    # uittrekken: terug naar HDMI
    write(root, CARDS_HDMI, PCM_HDMI)
    tick()
    assert mpv_device() == "auto"
    assert any(n["kind"] == "sound" and n["title"] == "Geluid via de tv" for n in app.notices)

    # vaste uitgang die verdwijnt: terugval, en weer terug als hij er is
    write(root, CARDS_USB, PCM_USB)
    tick()
    app.change_setting("audio_device", "alsa/plughw:CARD=Device,DEV=0")
    assert mpv_device() == "alsa/plughw:CARD=Device,DEV=0"
    write(root, CARDS_HDMI, PCM_HDMI)
    tick()
    assert mpv_device() == "auto", "niet stil vallen"
    ch = dict(app.audio_choices())
    assert "niet aangesloten" in ch["alsa/plughw:CARD=Device,DEV=0"]
    write(root, CARDS_USB, PCM_USB)
    tick()
    assert mpv_device() == "alsa/plughw:CARD=Device,DEV=0"

    # instellingen: duidelijke namen
    item = next(i for i in dict(app.menu())["Geluid"] if i["id"] == "audio_device")
    labels = [lab for _, lab in item["choices"]]
    assert labels[:2] == ["Automatisch (de tv)", "USB als die er is, anders de tv"]
    assert "USB: USB Audio Device" in labels and "Scherm: SAMSUNG" in labels
    assert item["desc"] == "Nu: USB: USB Audio Device"

    # snelmenu: Geluid via TV / USB
    app.change_setting("audio_device", "auto")
    app.open_quickmenu()
    keys = app.qm_keys()
    assert keys[1] == "output"
    app.qm["row"] = 1
    app.on_key("RIGHT")
    assert app.settings["audio_device"] == "usb" and mpv_device() == "alsa/plughw:CARD=Device,DEV=0"
    row = next(r for r in app.qm_values() if r[0] == "output")
    assert row[2] == "USB: USB Audio Device" and row[4] == ["Tv", "USB"] and row[5] == 1
    app.on_key("LEFT")
    assert app.settings["audio_device"] == "auto" and mpv_device() == "auto"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        demo.shot(app, p, "snelmenu-geluid.png", shots)

    # tekenen met acht regels (geluid + signaal) gaat goed
    from tvclient.ui import Painter
    p = Painter(1280, 720, "#4fd1c5", demo.FakeIcons())
    app.painter = p
    app.sig = {"level": 4, "score": 90, "cc_min": 0}
    p.render(app.screen_vm())
    ao.scan = real_scan
    print("audio-uitgang ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
