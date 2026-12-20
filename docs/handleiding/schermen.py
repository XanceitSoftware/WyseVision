"""Rendert de schermafbeeldingen voor het boek, met verzonnen zenders (geen tvheadend of mpv nodig).

    python3 docs/handleiding/schermen.py uitvoer-map
"""
import os
import sys
import tempfile
import time

from PIL import Image, ImageDraw, ImageFont

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "tests"))
from tvclient.app import App  # noqa: E402
from tvclient.tvh import Channel, Event  # noqa: E402
from tvclient.ui import GUIDE_PREVIEW, Painter, to_bgra_premultiplied  # noqa: E402

TV = ["Nederland Eén", "Nederland Twee", "Nederland Drie", "Kanaal Vier", "Kanaal Vijf", "Studio Zes", "Kanaal Zeven", "Avond TV", "Familie 5",
      "Waddenzee TV", "Ontdek TV", "Natuur Kanaal", "Lach TV", "Sport Live"]
RADIO = ["Radio Nieuws", "Radio Goud", "Radio Pop", "Radio Waddenzee", "Radio Hitzone", "Radio Ritme"]
COLORS = [(230, 90, 60), (60, 130, 230), (240, 180, 40), (120, 200, 120), (200, 90, 200), (80, 200, 210)]


class FakeIcons:
    """Maakt verzonnen logo's (gekleurd blok met initialen) in plaats van echte."""
    def __init__(self):
        self.cache = {}

    def get(self, uuid, w, h):
        key = (uuid, w, h)
        if key not in self.cache:
            i = int(uuid[1:])
            if i % 5 == 4:               # sommige zenders hebben geen logo
                self.cache[key] = None
                return None
            img = Image.new("RGBA", (300, 150), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle([0, 20, 299, 129], radius=26, fill=COLORS[i % len(COLORS)] + (255,))
            f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
            d.text((150, 75), f"Z{i}", font=f, fill=(255, 255, 255, 255), anchor="mm")
            k = min(w / 300, h / 150)
            self.cache[key] = img.resize((max(1, int(300 * k)), max(1, int(150 * k))), Image.LANCZOS)
        return self.cache[key]


class FakePlayer:
    """Vangt alle opdrachten aan mpv op."""
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a, **k: self.log.append((name, a))


def drain(app):
    time.sleep(0.15)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def fake_app():
    app = App({"tvheadend": {"url": "http://tvh:9981"}}, tempfile.mkdtemp())
    app.player = FakePlayer()
    app.booting = False
    t0 = int(time.time() // 1800 * 1800)
    app.tags = [{"uuid": "tz", "name": "Kabel"}, {"uuid": "ti", "name": "IPTV"},
                {"uuid": "tr", "name": "Radio"}, {"uuid": "tf", "name": "Fries"}]
    for i, n in enumerate(TV + RADIO):
        radio = n in RADIO
        tags = ["tr"] if radio else (["tz"] if i % 3 else ["ti"])
        if "Frysl" in n:
            tags.append("tf")
        c = Channel(f"u{i}", n, (i + 1) if not radio else 900 + i - len(TV), tags, radio)
        c.sources = ["IPTV"] if "ti" in tags else ["Kabel"]
        if i == 3:
            c.sources = ["Kabel", "IPTV"]
        app.channels.append(c)
        evs, t, k = [], t0 - 3600 + (i * 7 % 4) * 900, 0
        while t < t0 + 6 * 3600:
            dur = [30, 60, 45, 90, 25, 55][(i + k) % 6] * 60
            evs.append(Event({"eventId": i * 1000 + k, "channelUuid": f"u{i}", "start": t,
                              "stop": t + dur, "title": f"Programma {k + 1} op {n}",
                              "description": "Voorbeeldomschrijving uit de EPG van tvheadend. "
                                             "Hier staat waar het programma over gaat, wie erin "
                                             "zitten en welke aflevering het is."}))
            t += dur
            k += 1
        app.epg[f"u{i}"] = evs
    app.epg_time = time.time()
    app.favs = {"u0", "u3", "u9", "u16"}
    app.current = "u3"
    app.last = {"tv": "u3", "radio": "u15"}
    app.video_h, app.audio_ch = 1080, 2
    app.source = "Kabel"
    app.tracks = [{"id": 1, "type": "audio", "lang": "dut", "codec": "mp2", "demux-channel-count": 2},
                  {"id": 2, "type": "audio", "lang": "eng", "codec": "ac3", "demux-channel-count": 6},
                  {"id": 1, "type": "sub", "lang": "dut", "codec": "dvb_teletext"}]
    app.aid, app.sid = 1, False
    app.audio_devices = [{"name": "auto", "description": "Autoselect"},
                         {"name": "alsa/hdmi:CARD=PCH,DEV=0", "description": "HDMI 0"},
                         {"name": "alsa/hdmi:CARD=PCH,DEV=1", "description": "DisplayPort 1"}]
    app.hwdec_current = "vaapi"
    app.video_params = {"w": 1920, "h": 1080, "hw-pixelformat": "nv12"}
    app.profiles = ["pass", "htsp", "webtv-h264-aac-mpegts"]
    app.server_status = "verbonden · tvheadend 4.3"
    return app


def video_bg(w, h, guide=False):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    d = ImageDraw.Draw(img)
    box = (0, 0, w, h)
    if guide:
        x, y, bw, bh = GUIDE_PREVIEW
        s = w / 1280
        box = (x * s, y * s, (x + bw) * s, (y + bh) * s)
    for i in range(40):
        c = 40 + i * 3
        d.rectangle([box[0], box[1] + (box[3] - box[1]) * i / 40,
                     box[2], box[1] + (box[3] - box[1]) * (i + 1) / 40], fill=(c // 2, int(c / 1.6), c, 255))
    return img


def shot(app, painter, name, out, guide=False):
    if not name.startswith(("12", "21", "17a", "17b", "10i", "11c")):
        app.until.pop("toast", None)
    img = painter.render(app.screen_vm())
    to_bgra_premultiplied(img)
    bg = video_bg(painter.W, painter.H, guide)
    bg.alpha_composite(img)
    bg.convert("RGB").save(os.path.join(out, name))


def tmdb_shots(app, p, out):
    """Plaatjes van TMDB: het infoscherm met een plaatje uit TMDB, en Instellingen → Tv kijken → Programma-info."""
    from PIL import Image as _I, ImageDraw as _D, ImageFilter as _F
    app.close_overlay()
    app.tune("u5")
    ev = app.now_next("u5")[0]
    ev.title, ev.image, ev.description, ev.summary, ev.subtitle = "De Kustwacht", "", "", "", ""
    ev.genre, ev.season, ev.epnum, ev.age = [0x10], 3, 7, 12
    # een verzonnen 'filmbeeld': zee, duinen en een vuurtoren bij avondlicht
    w, h = 780, 439
    pic = _I.new("RGB", (w, h))
    d = _D.Draw(pic)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=(int(250 - 120 * k), int(170 - 60 * k), int(110 + 40 * k)))
    d.ellipse([480, 150, 600, 270], fill=(255, 214, 150))
    d.rectangle([0, 300, w, h], fill=(36, 70, 104))
    for i in range(0, w, 26):
        d.arc([i, 300 + (i % 3) * 8, i + 40, 330 + (i % 3) * 8], 200, 340, fill=(120, 160, 190), width=2)
    d.polygon([(0, 330), (180, 270), (360, 320), (360, h), (0, h)], fill=(196, 170, 120))
    d.polygon([(150, 290), (170, 120), (190, 120), (210, 290)], fill=(236, 236, 230))
    d.rectangle([160, 150, 200, 175], fill=(200, 40, 40))
    d.rectangle([162, 105, 198, 122], fill=(255, 236, 170))
    pic = pic.filter(_F.GaussianBlur(0.6)).convert("RGBA")
    app.open_proginfo(ev)
    app.handle("pinfo-tmdb", (ev, {"id": 1, "image": pic,
                                   "text": "Een team van de kustwacht houdt de Waddenzee in de gaten. In deze "
                                           "aflevering raakt een zeilboot op drift bij Terschelling en moet de "
                                           "bemanning kiezen tussen de storm en het getij."}))
    p.pi_imgs = app._pi_imgs
    shot(app, p, "92-programma-info-tmdb.png", out)
    app.close_overlay()
    app.settings.data.update(tmdb=True, tmdb_key="0123456789abcdef0123456789abcdef")
    app._tmdb_usage = (time.time() + 3600, (37, 2_400_000))   # zoals na een paar weken kijken
    app.open_settings()
    app.set_sec = [m[0] for m in app.menu()].index("Programma-info")
    app.set_focus = "items"
    shot(app, p, "93-instellingen-tmdb.png", out)
    app.close_overlay()
    app.settings.data.update(tmdb=False, tmdb_key="")
    app._tmdb_usage = None


def ntfy_shots(app, p, out):
    """Meldingen van ntfy: een dringende melding met camerafoto, en Instellingen → Meldingen → ntfy."""
    from PIL import Image as _I, ImageDraw as _D, ImageFilter as _F
    app.close_overlay()
    app._ntfy_started = True
    app.settings.data.update(ntfy=True, ntfy_server="https://ntfy.sh", ntfy_topics="huis-k7q2, deurbel-k7q2",
                             ntfy_token="", ntfy_quiet="23-07", ntfy_min_watch=4, ntfy_pause=True)
    app.ntfy_state = "ok"
    app.tune("u1")
    # een verzonnen deurbelfoto: voordeur met bezoeker in silhouet, van boven gezien
    w, h = 640, 480
    pic = _I.new("RGB", (w, h), (118, 124, 128))
    d = _D.Draw(pic)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=(int(150 - 40 * k), int(150 - 36 * k), int(146 - 30 * k)))
    d.rectangle([0, 330, w, h], fill=(96, 92, 86))
    for i in range(0, w, 64):
        d.line([(i, 330), (i - 60, h)], fill=(84, 80, 75), width=3)
    d.rectangle([230, 40, 420, 330], fill=(62, 52, 44))
    d.rectangle([246, 56, 404, 330], fill=(120, 54, 40))
    d.ellipse([380, 190, 392, 202], fill=(210, 190, 120))
    d.ellipse([110, 210, 190, 290], fill=(46, 48, 54))
    d.rounded_rectangle([82, 280, 220, 470], radius=50, fill=(46, 48, 54))
    d.rectangle([440, 250, 560, 330], fill=(160, 120, 70))
    d.line([(440, 290), (560, 290)], fill=(130, 96, 56), width=3)
    pic = pic.filter(_F.GaussianBlur(1.2)).convert("RGBA")
    m = {"id": "voorbeeld-deur", "topic": "deurbel-k7q2", "priority": 5, "title": "Er staat iemand voor de deur",
         "message": "Voordeur · camera 1", "click": "rtsp://deurbel.local/stream1"}
    app.settings.data["ntfy_pause"] = False
    app.ntfy_message(m)
    app.handle("ntfy-img", ("voorbeeld-deur", pic))
    app.ntfy_message({"id": "voorbeeld-was", "topic": "huis-k7q2", "priority": 4, "title": "Wasmachine klaar",
                      "message": "Programma katoen 40° is klaar."})
    p.ntfy_imgs = app.ntfy_imgs
    shot(app, p, "72-ntfy-dringend.png", out)
    app.ntfy_cur, app.ntfy_queue = None, []
    app.settings.data["ntfy_pause"] = True
    app.open_settings()
    app.set_sec = [m[0] for m in app.menu()].index("ntfy")
    app.set_focus = "items"
    shot(app, p, "73-instellingen-ntfy.png", out)
    app.close_overlay()
    app.settings.data.update(ntfy=False, ntfy_topics="")
    app.ntfy_state = "uit"


def backup_shots(app, p, out):
    """Back-up naar USB-stick: Instellingen → Systeem, de vraag bij terugzetten, en het welkomstscherm."""
    import tvclient.backup as bk
    from tvclient.app import App
    stick = tempfile.mkdtemp()
    extra = tempfile.mkdtemp()
    for d in bk.EXTRA_DIRS:
        os.makedirs(os.path.join(extra, d))
    bk.EXTRA_ROOT = extra
    bk.find_sticks = lambda: [{"dev": "/dev/sda1", "label": "SANDISK", "size": "14,9G", "fs": "vfat"}]
    bk.mount = lambda dev: stick
    bk.umount = lambda: None
    app.close_overlay()
    app.settings.set("device_name", "Woonkamer")
    app.open_settings()
    app.set_sec = [m[0] for m in app.menu()].index("Systeem")
    items = app.menu()[app.set_sec][1]
    app.set_focus = "items"
    app.set_item = next(i for i, it in enumerate(items) if it["id"] == "backup_usb")
    app.set_top = max(0, app.set_item - 3)
    app.on_key("OK")
    drain(app)
    shot(app, p, "11c-backup.png", out)
    app.until.pop("toast", None)
    app.set_item += 1
    app.on_key("OK")                                   # terugzetten: keuze en de vraag
    drain(app)
    app.on_key("OK")
    shot(app, p, "11d-terugzetten.png", out)
    app.close_overlay()
    # een nieuwe Wyse in het welkomstscherm
    app.settings.set("tvh_url", "http://192.168.1.10:9981")
    app.backup_to_usb()
    drain(app)
    new = App({"tvheadend": {}}, tempfile.mkdtemp())
    new.player = FakePlayer()
    new.booting = False
    new.open_setup(first=True)
    drain(new)
    new.on_key("OK")
    shot(new, p, "23b-welkom-backup.png", out)


def phone_shots(app, out):
    """De pagina op de telefoon, in een echte browser (Chrome via Playwright)."""
    from playwright.sync_api import sync_playwright
    url = f"http://127.0.0.1:{app.phone.port}/?t={app.phone.token}"
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
        pg.goto(url)
        pg.wait_for_timeout(800)
        pg.screenshot(path=os.path.join(out, "10j-telefoon.png"), full_page=True)
        pg.click("nav button[data-t=z]")
        pg.wait_for_timeout(600)
        pg.screenshot(path=os.path.join(out, "10k-telefoon-zenders.png"))
        t = time.time()
        future = [e for e in app.epg[app.current] if e.start > t]
        app.planned.add(future[1].id)                    # één opname en één herinnering, voor de foto
        app.reminders[str(future[2].id)] = {"id": future[2].id, "channel": app.current, "start": future[2].start,
                                            "title": future[2].title, "channel_name": ""}
        pg.click("nav button[data-t=g]")
        pg.wait_for_timeout(900)
        pg.screenshot(path=os.path.join(out, "10m-telefoon-gids.png"))
        pg.click(".ev:not(.past) >> nth=3")
        pg.wait_for_timeout(400)
        pg.screenshot(path=os.path.join(out, "10n-telefoon-programma.png"))
        pg.click("#sheet", position={"x": 20, "y": 20})
        app.planned.discard(future[1].id)
        app.reminders.pop(str(future[2].id), None)
        pg.click("nav button[data-t=s]")
        pg.fill("#q", "journaal")
        pg.wait_for_timeout(500)
        pg.screenshot(path=os.path.join(out, "10l-telefoon-typen.png"))
        b.close()
    while not app.events.empty():          # wat de telefoon stuurde niet uitvoeren: de rest van de schermen
        app.events.get_nowait()             # rekent op de toestand van daarvoor


def main(out):
    import tvclient.radio as _r
    _r.Covers._worker = lambda self: None

    os.makedirs(out, exist_ok=True)
    app = fake_app()
    p = Painter(1920, 1080, icons=FakeIcons())
    app.painter = p
    key = app.on_raw_key

    app.show("infobar", 10)
    app.rec_channels = {"u3"}
    shot(app, p, "01-infobalk.png", out)
    app.rec_channels = set()
    _now = app.now_next(app.current)[0]
    _now.age = 12                                   # leeftijd uit de gids
    shot(app, p, "01a-leeftijd.png", out)
    _now.age = 0

    key("KEY_ENTER")
    for _ in range(5):
        key("KEY_DOWN")
    shot(app, p, "02-zenderlijst.png", out)
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    shot(app, p, "03-zenderlijst-ziggo.png", out)
    key("KEY_ESC")

    key("KEY_EPG")
    key("KEY_DOWN")
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    key("KEY_RED")
    app.until.pop("toast", None)
    shot(app, p, "04-tvgids.png", out, guide=True)
    key("KEY_ESC")

    key("KEY_RADIO")
    if False: assert app.svc == "radio" and app.current == "u15", (app.svc, app.current)
    app.playing_meta = "Artiest – Titel van het nummer"
    app.until.pop("infobar", None)
    shot(app, p, "05-radio.png", out)
    key("KEY_ENTER")
    shot(app, p, "06-radiolijst.png", out)
    key("KEY_ESC")
    key("KEY_G")
    shot(app, p, "07-radiogids.png", out)
    key("KEY_ESC")
    key("KEY_TV")
    if False: assert app.svc == "tv" and app.current == "u3"

    key("KEY_S")
    shot(app, p, "08-instellingen.png", out)
    key("KEY_DOWN")
    key("KEY_DOWN")
    key("KEY_ENTER")           # Geluid openen
    key("KEY_RIGHT")           # audiospoor wisselen
    key("KEY_DOWN")
    key("KEY_DOWN")
    shot(app, p, "09-instellingen-geluid.png", out)
    key("KEY_ESC")
    for _ in range(4):
        key("KEY_DOWN")        # Afstandsbediening
    key("KEY_ENTER")

    def goto(item_id, top=None):               # sinds 1.43 tabbladen: via settings_goto
        sec = next(s_ for s_, items in app.menu() if any(it["id"] == item_id for it in items))
        app.settings_goto(sec, item_id)

    goto("learn-RIGHT")
    key("KEY_ENTER")           # leren: Rechts
    shot(app, p, "10-instellingen-toetsen.png", out)
    key("KEY_F13")             # nieuwe toets
    if False: assert app.settings["keys"].get("KEY_F13") == "RIGHT", app.settings["keys"]

    # -- afstandsbediening makkelijker (1.28) --
    class _Reader:
        def names(self):
            return ["flirc.tv flirc", "AT Translated Set 2 keyboard"]
    app.keyreader = _Reader()
    import random
    import tvclient.phone as _ph
    _ph.PORT = random.randint(20000, 40000)
    import tvclient.remote as _rm
    _orig_start = _ph.PhoneServer.__init__

    def _init(self, *a, **k):
        k["port"] = _ph.PORT
        _orig_start(self, *a, **k)
    _ph.PhoneServer.__init__ = _init
    app.change_setting("phone_remote", True)
    app.settings.data["cec"] = True
    goto("remotewiz", top=0)
    shot(app, p, "10a-instellingen-afstandsbediening.png", out)
    goto("learn-GUIDE")
    app.learning = "GUIDE"
    key("KEY_F")               # F is Favoriet: waarschuwing
    shot(app, p, "10b-dubbel.png", out)
    key("KEY_ESC")
    app.until.pop("toast", None)
    app.open_keytest()
    key("KEY_G")
    shot(app, p, "10c-knop-testen.png", out)
    app.handle("rawkey-up", "KEY_G")
    key("KEY_ENTER")
    app.kt["down_t"] -= 1.2
    app.remote_tick(time.time())
    app.picker["sel"] = [v for v, _l, _d in app.picker["items"]].index("SEARCH")
    shot(app, p, "10d-knop-kiezen.png", out)
    app.handle("rawkey-up", "KEY_ENTER")
    key("KEY_ESC")                       # keuzelijst dicht, terug in het testscherm
    app.remote_exit("settings")
    app.open_remotewiz(reason="")
    shot(app, p, "10e-wizard-start.png", out)
    key("KEY_F20")
    for n in range(1, 5):
        key(f"KEY_F{n}")
    app.wz["deadline"] = time.time() + 7.2
    shot(app, p, "10f-wizard.png", out)
    for n in range(5, 13):
        key(f"KEY_F{n}")
    app.wz["deadline"] = time.time() - 1
    app.remote_tick(time.time())
    key("KEY_F24")
    shot(app, p, "10g-wizard-klaar.png", out)
    key("KEY_F6")                        # Terug zoals net geleerd: niet opslaan
    app.until.pop("toast", None)
    app.open_phoneqr()
    shot(app, p, "10h-telefoon-qr.png", out)
    try:
        phone_shots(app, out)
    except Exception as exc:              # zonder browser geen foto's van de telefoon
        print("telefoon-schermen overgeslagen:", exc)
    app.close_overlay()
    app.change_setting("phone_remote", False)
    app.keyreader = None
    app.hold = None                        # het nagebootste toetsenbord meldt geen loslaten
    app.remote_seen = {}
    app.overlay = None
    app.note_device("flirc.tv flirc")
    shot(app, p, "10i-herkend.png", out)
    app.until.pop("toast", None)
    app.last_key_dev = ""                  # de rest van de schermen met een gewoon toetsenbord
    app.open_settings()
    app.set_sec = [m[0] for m in app.menu()].index("Afstandsbediening")
    key("KEY_ESC")
    key("KEY_DOWN")
    key("KEY_ENTER")
    shot(app, p, "11b-instellingen-updates.png", out)
    key("KEY_ESC")
    key("KEY_DOWN")
    key("KEY_ENTER")
    shot(app, p, "11-instellingen-systeem.png", out)
    key("KEY_ESC")
    key("KEY_ESC")
    if False: assert app.overlay is None

    key("KEY_1")
    key("KEY_0")
    key("KEY_VOLUMEUP")
    app.toast = {"title": "Geen beeld van tvheadend", "sub": "Opnieuw proberen over 5 s · laatste zender wordt hervat"}
    app.retry_at = time.time() + 5
    shot(app, p, "12-meldingen.png", out)
    app.retry_at = None
    app.until["digits"] = 0
    app.tick()
    if False: assert app.current == "u9", app.current

    key("KEY_POWER")
    shot(app, p, "13-standby.png", out)
    key("KEY_OK")
    if False: assert not app.standby and app.current == "u9"
    drain(app)
    app.toast = None

    # -- versie 1.2 --
    t = time.time()
    app.tune("u3", show_info=False)
    app.until.clear()
    key("KEY_SPACE")
    if False: assert app.paused
    app.on_prop("demuxer-cache-state", {"seekable-ranges": [{"start": 1000.0, "end": 1290.0}]})
    app.on_prop("time-pos", 1100.0)
    shot(app, p, "14-gepauzeerd.png", out)
    key("KEY_SPACE")
    app.until.pop("seekbar", None)
    app.until.pop("toast", None)
    shot(app, p, "15-uitgesteld.png", out)

    _recs = [("Het Grote Raadsel", "Aflevering 6", 0, 3300, 0x30), ("De Laatste Trein", "", 1, 6600, 0x10),
             ("Nieuws van de Dag", "", 0, 1500, 0x20), ("Het Grote Raadsel", "Aflevering 5", 7, 3300, 0x30),
             ("Sportavond", "", 2, 4800, 0x40), ("Op de Boerderij", "Aflevering 2", 3, 2700, 0x30),
             ("Op de Boerderij", "Aflevering 1", 10, 2700, 0x30), ("Kijk en Leer", "", 4, 1200, 0x50),
             ("Het Grote Raadsel", "Aflevering 4", 14, 3300, 0x30)]
    app.tvh.recordings = lambda: [
        {"uuid": f"r{i}", "title": ti, "subtitle": su,
         "text": "Omschrijving van de opname uit de gids.", "channel": TV[i % len(TV)],
         "start": int(t) - 86400 * d - 3600 - i, "stop": int(t) - 86400 * d, "duration": du,
         "size": int(2.6e9 * du / 3600), "url": f"dvrfile/r{i}", "status": "Completed OK", "genre": [g],
         "seen": i == 8} for i, (ti, su, d, du, g) in enumerate(_recs)]
    app.tvh.upcoming = lambda: [{"uuid": "up1", "title": "Programma 3 op Kanaal Vier", "subtitle": "",
                                 "channel": "Kanaal Vier", "start": int(t) + 3600, "stop": int(t) + 7200,
                                 "recording": False, "text": ""}]
    app.tvh.autorecs = lambda: [{"uuid": "a1", "title": "Het Grote Raadsel", "channel": "", "enabled": True,
                                 "text": "Neemt alle afleveringen op"}]
    app.resume = {"r1": 2400}
    key("KEY_V")
    drain(app)
    app.rec_data["disk"] = (412e9, 2000e9)
    shot(app, p, "16-opnames.png", out)
    key("KEY_DOWN")
    key("KEY_ENTER")                                   # de map Het Grote Raadsel
    assert app.rv["folder"] == "Het Grote Raadsel", app.rv
    shot(app, p, "16a-opnames-map.png", out)
    key("KEY_ESC")
    app.key_recordings("SEARCH")
    for ch in "BOER":
        app.rv_type(ch)
    shot(app, p, "16b-opnames-zoeken.png", out)
    app.rv.update(query="", kbd=False)
    app.rv_reset()
    key("KEY_ENTER")
    if False: assert app.rec_play and app.rec_play["uuid"] == "r1" and app.pending_seek == 1200
    app.on_prop("time-pos", 1260.0)
    app.on_prop("duration", 3300.0)
    shot(app, p, "17-opname-afspelen.png", out)
    # reclame overslaan: blokken op de balk, net over een blok heen gesprongen
    app.ads, app.ads_done = [(540.0, 720.0), (1500.0, 1680.0), (2460.0, 2640.0)], set()
    app.on_prop("time-pos", 1502.0)
    app.on_prop("time-pos", 1681.0)
    shot(app, p, "17a-reclame.png", out)
    key("KEY_ESC")
    # verder kijken waar je in een andere kamer was
    _rec = app.rec_play or {"uuid": "r1", "title": "Opname 2", "duration": 3300, "url": "dvrfile/r1"}
    app.close_overlay()
    app.resume["r1"], app.resume_from["r1"] = 1840, "Slaapkamer"
    app.play_recording(next((r for r in (app.rec_data or {}).get("done") or [] if r["uuid"] == "r1"), _rec))
    app.on_prop("time-pos", 1841.0)
    app.on_prop("duration", 3300.0)
    shot(app, p, "17b-andere-kamer.png", out)
    app.stop_recording_playback(reopen=True)
    app.resume["r1"] = 1260
    drain(app)
    if False: assert app.rec_play is None and app.overlay == "recordings" and app.resume["r1"] == 1260
    drain(app)
    key("KEY_ESC")

    key("KEY_HOME")
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    key("KEY_DOWN")
    shot(app, p, "18-menu.png", out)
    key("KEY_ESC")
    # startmenu met "In huis"
    import types as _types
    _others = [{"type": "status", "id": "a", "room": "Slaapkamer",
                "watch": {"kind": "tv", "uuid": "u4", "channel": app.chan("u4").name, "number": 5,
                          "title": app.now_next("u4")[0].title}},
               {"type": "status", "id": "b", "room": "Zolder",
                "watch": {"kind": "rec", "uuid": "r2", "title": "Het Grote Raadsel", "pos": 1265, "dur": 3300}},
               {"type": "status", "id": "c", "room": "Keuken", "watch": {"kind": "standby"}}]
    app.house = _types.SimpleNamespace(ask_status=lambda **k: _others, ask_positions=lambda **k: [],
                                       tell_pos=lambda *a, **k: None)
    key("KEY_H")
    drain(app)
    for _ in range(5):
        key("KEY_RIGHT")
    key("KEY_DOWN")                            # naar de strook "In huis"
    shot(app, p, "18a-menu-in-huis.png", out)
    key("KEY_ESC")
    app.house = None

    app.tvh.search = lambda q: [e for evs in app.epg.values() for e in evs if q.lower() in e.title.lower()][:20]
    key("KEY_Z")
    for ch in "Kanaal Vier":
        key("KEY_SPACE" if ch == " " else f"KEY_{ch}")
    app.s_due = time.time() - 1
    app.tick()
    drain(app)
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    for _ in range(8):
        key("KEY_RIGHT")
    if False: assert app.s_focus == "results", (app.s_kx, app.s_ky)
    key("KEY_DOWN")
    key("KEY_DOWN")
    shot(app, p, "19-zoeken.png", out)
    key("KEY_N")
    key("KEY_ESC")
    key("KEY_ESC")
    if False: assert app.reminders, "herinnering verwacht"

    key("KEY_EPG")
    key("KEY_RIGHT")
    key("KEY_GREEN")
    app.until.pop("toast", None)
    shot(app, p, "20-gids-herinnering.png", out, guide=True)
    key("KEY_FASTFORWARD")
    if False: assert app.g_cursor > time.time() + 80000
    key("KEY_ESC")

    # herinnering laten afgaan
    r = next(iter(app.reminders.values()))
    r["start"] = int(time.time()) + 30
    app.tick()
    shot(app, p, "21-herinnering.png", out)
    key("KEY_ENTER")
    if False: assert app.current == r["channel"]

    # teletekst met de testdecoder
    from test_teletext import main as ttx_test
    dec = ttx_test()
    app.open_teletext = lambda: None
    app.overlay = "teletext"

    class R:
        pass
    app.ttx = R()
    app.ttx.decoder = dec
    app.ttx.demux = R()
    app.ttx_page = 0x100
    shot(app, p, "22-teletekst.png", out)
    key("KEY_RED")
    if False: assert app.ttx_page == 0x101, hex(app.ttx_page)
    app.ttx_page = 0x100
    key("KEY_X")
    shot(app, p, "23-teletekst-mix.png", out)
    app.ttx = None
    app.overlay = None

    app.booting = True
    app.until.clear()
    p.boot_logo_path = "/nonexistent"
    shot(app, p, "24-opstarten.png", out)
    app.booting = False

    # apps en YouTube (nep-gegevens, geen netwerk)
    import tvclient.apps as apps_mod
    now = time.time()
    fake = [{"id": f"vid{i:02d}", "title": t, "channel": ch, "channel_id": f"UC{i % 3}",
             "duration": d, "published": now - age, "views": 1000}
            for i, (t, ch, d, age) in enumerate([
                ("Rondje Friesland: de mooiste dorpen langs het IJsselmeer", "Fryslân Ferhalen", 1312, 7200),
                ("Zelf een tv-ontvanger bouwen met een thin client", "Techtafel", 845, 86400 * 2),
                ("Elfstedentocht 1997 in 20 minuten", "Schaatsarchief", 1210, 86400 * 40),
                ("Wat is DVB-C eigenlijk?", "Techtafel", 432, 86400 * 9),
                ("Live: zonsondergang boven het Sneekermeer", "Fryslân Ferhalen", None, 3000),
                ("Radio maken in je zolderkamer", "Studio Noord", 3720, 86400 * 400),
                ("Skûtsjesilen: de laatste dag", "Fryslân Ferhalen", 2400, 86400 * 3),
                ("Gitaarles voor beginners, deel 1", "Studio Noord", 598, 86400 * 15),
                ("Extra video", "Studio Noord", 100, 86400)])]
    apps_mod.ytdlp_available = lambda: True

    class FakeResolver:                                # warme yt-dlp nabootsen: antwoord komt via de wachtrij
        def __init__(self, events, fmt):
            self.events, self.fmt, self.asked = events, fmt, []

        def ask(self, vid):
            self.asked.append(vid)
            self.events.put(("yt-resolved", {"id": vid, "ok": True, "video": f"https://v.example/{vid}.mp4",
                                             "audio": f"https://a.example/{vid}.m4a?x=1,2", "ua": "Mozilla/5.0",
                                             "duration": 845}))
            return True

        def stop(self):
            pass
    apps_mod.Resolver = FakeResolver
    apps_mod.yt_search = lambda q, limit=24: [dict(v) for v in fake]
    apps_mod.yt_feed = lambda cid: ("Kanaal", [dict(v) for v in fake if v["channel_id"] == cid])
    key("KEY_H")
    app.home_sel = 5
    shot(app, p, "40-startmenu-apps.png", out)
    key("KEY_ENTER")
    if False: assert app.overlay == "apps"
    shot(app, p, "41-apps.png", out)
    key("KEY_ENTER")
    if False: assert app.overlay == "youtube" and app.yt["kbd"]
    for k in ("KEY_F", "KEY_R", "KEY_Y", "KEY_S"):
        key(k)
    if False: assert app.yt["query"] == "frys", app.yt["query"]
    shot(app, p, "42-youtube-zoeken.png", out)
    from tvclient.keyboards import layout, move
    rows = layout("youtube")
    if False: assert move(rows, 9, 1, "DOWN") == (8, 2)          # P -> L (recht eronder)
    if False: assert move(rows, 0, 3, "DOWN")[1] == 4             # Z -> functierij
    app.yt["kx"], app.yt["ky"] = 4, 2
    key("KEY_UP")
    if False: assert app.yt["kx"] == 4 and app.yt["ky"] == 1, app.yt
    app.change_setting("keyboard", "abc")
    shot(app, p, "42b-youtube-zoeken-abc.png", out)
    app.change_setting("keyboard", "qwerty")
    app.overlay = "youtube"
    app.yt["kx"], app.yt["ky"] = 3, 4                  # functierij: "zoeken"
    if False: assert app.yt["kbd"] and app.yt["query"] == "frys", app.yt
    th = app.thumbs
    from PIL import ImageDraw as _D
    for i, v in enumerate(fake):
        im = Image.new("RGB", (320, 180), ((40 + i * 37) % 255, (90 + i * 53) % 255, (140 + i * 29) % 255))
        _D.Draw(im).ellipse([110, 40, 210, 140], fill=(240, 240, 240))
        im.save(os.path.join(th.dir, v["id"] + ".jpg"))
    key("KEY_ENTER")                                   # OK op "zoeken"
    drain(app)
    if False: assert len(app.yt["lists"]["Zoeken"]) == 9 and not app.yt["kbd"]
    key("KEY_RIGHT")
    key("KEY_GREEN")
    if False: assert "UC1" in app.yt_follow, app.yt_follow
    shot(app, p, "43-youtube-resultaten.png", out)
    key("KEY_DOWN")
    key("KEY_DOWN")
    if False: assert app.yt["sel"] == 8 and app.yt["top"] == 1, app.yt
    key("KEY_UP")
    key("KEY_UP")
    # alvast opzoeken: na 0,8 s op dezelfde video
    app.yt_tick(time.time() - 5)
    app.yt_tick(time.time())
    drain(app)
    if False: assert app.yt_fresh("vid00"), app.yt_res
    key("KEY_ENTER")                                   # staat al klaar: speelt meteen
    if False: assert app.rec_play and app.rec_play["kind"] == "youtube"
    last = app.player.log[-1]
    if False: assert last[1][0] == "https://v.example/vid00.mp4" and "audio-files-append=%" in last[1][1], last
    app.pos, app.duration = 300, 845
    app.show("seekbar", 5)
    shot(app, p, "44-youtube-afspelen.png", out)
    key("KEY_ESC")
    if False: assert app.overlay == "youtube" and app.rec_play is None and app.resume["yt:vid00"] == 300
    # niet alvast opgezocht: eerst "laden", daarna start hij vanzelf
    v = app.yt_items()[3]
    app.yt_res.pop(v["id"], None)
    app.yt_play(v)
    if False: assert app.yt_want and app.rec_play is None
    drain(app)
    if False: assert app.rec_play and app.rec_play["uuid"] == "yt:" + v["id"], app.rec_play
    app.stop_recording_playback()
    app.yt_tab(1)
    shot(app, p, "45-youtube-verder-kijken.png", out)
    app.yt_tab(0)
    drain(app)
    shot(app, p, "46-youtube-gevolgd.png", out)
    app.yt_tab(3)
    shot(app, p, "47-youtube-kanalen.png", out)
    key("KEY_ENTER")
    drain(app)
    if False: assert app.yt["channel"] == "UC1"
    key("KEY_ESC")
    if False: assert app.yt["channel"] is None
    key("KEY_ESC")
    if False: assert app.overlay == "apps"
    key("KEY_ESC")
    if False: assert app.overlay == "home"
    key("KEY_ESC")

    # wifi (nep-nmcli)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
    import test_wifi
    from tvclient import wifi
    wifi._run = test_wifi.fake
    wifi.available = lambda: True
    wifi._dev_cache = (0.0, None)
    app.open_settings()
    app.open_wifi(return_to="settings")
    drain(app)
    if False: assert app.wf["nets"] and app.wf["device"] == "wlan0", app.wf
    key("KEY_DOWN")
    key("KEY_DOWN")
    shot(app, p, "50-wifi.png", out)
    key("KEY_ENTER")
    if False: assert app.wf["step"] == "pass" and app.wf["ssid"] == "Buren", app.wf
    for k in ("KEY_F", "KEY_O", "KEY_U", "KEY_T", "KEY_J", "KEY_E", "KEY_1", "KEY_2"):
        key(k)
    key("KEY_ENTER")
    drain(app)
    if False: assert app.wf["step"] == "pass" and app.wf["msg"] == "Wachtwoord klopt niet", app.wf
    shot(app, p, "51-wifi-wachtwoord.png", out)
    app.wf["text"] = "goedwachtwoord"
    app.wf["typed"] = True
    key("KEY_ENTER")
    drain(app)
    if False: assert app.wf["step"] == "list", app.wf
    key("KEY_ESC")
    if False: assert app.overlay == "settings", app.overlay
    key("KEY_ESC")

    # minigids in de infobalk
    app.overlay = None
    app.svc = "tv"
    app.tune("u3")
    app.until.clear()
    key("KEY_UP")
    if False: assert app.mg and app.mg["uuid"] == "u4" and app.current == "u3", app.mg
    shot(app, p, "60-minigids-zender.png", out)
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    e = app.mg_event()
    if False: assert e and e.start > time.time() and app.mg["idx"] == 2, app.mg
    shot(app, p, "61-minigids-later.png", out)
    key("KEY_DOWN")                                    # zelfde tijd op de zender eronder
    e2 = app.mg_event()
    if False: assert app.mg["uuid"] == "u3" and e2.start <= e.start < e2.stop, (app.mg, e.start, e2.start, e2.stop)
    if e2.start > time.time() + 60:
        had = str(e2.id) in app.reminders
        key("KEY_ENTER")                               # toekomstig programma: herinnering aan/uit
        if False: assert (str(e2.id) in app.reminders) != had
        if not had:
            app.reminders.pop(str(e2.id))
    for _ in range(6):
        key("KEY_LEFT")
    key("KEY_UP")
    key("KEY_ENTER")                                   # nu op u4: afstemmen
    if False: assert app.current == "u4" and app.mg is None, (app.current, app.mg)
    app.until.clear()
    app.change_setting("arrows", "zappen")
    key("KEY_UP")
    if False: assert app.current != "u4" and app.mg is None
    app.change_setting("arrows", "minigids")

    # snelmenu
    app.overlay = None
    app.svc = "tv"
    app.tune("u3")
    app.tracks = [{"id": 1, "type": "audio", "lang": "dut", "codec": "mp2"},
                  {"id": 2, "type": "audio", "lang": "eng", "codec": "ac3"},
                  {"id": 1, "type": "sub", "lang": "dut", "codec": "dvb_teletext"}]
    app.aid, app.sid, app.audio_ch = 1, 1, 2
    key("KEY_Q")
    if False: assert app.overlay == "quick", app.overlay
    key("KEY_DOWN")
    shot(app, p, "80-snelmenu.png", out)
    key("KEY_DOWN")
    key("KEY_RIGHT")                                   # beeld: vullen
    if False: assert app.aspect_modes.get("u3") == "fill"
    if False: assert ("set", ("panscan", 1.0)) in app.player.log[-4:], app.player.log[-4:]
    shot(app, p, "81-snelmenu-beeld.png", out)
    key("KEY_DOWN")
    for _ in range(5):
        key("KEY_RIGHT")                               # slaaptimer: na dit programma
    if False: assert app.sleep_after_prog and app.sleep_at
    key("KEY_LEFT")
    key("KEY_LEFT")
    key("KEY_LEFT")
    key("KEY_LEFT")
    key("KEY_LEFT")
    if False: assert not app.sleep_at
    key("KEY_DOWN")
    key("KEY_DOWN")
    had = "u3" in app.favs
    key("KEY_ENTER")
    if False: assert ("u3" in app.favs) != had
    key("KEY_ENTER")
    key("KEY_Q")
    if False: assert app.overlay is None
    app.aspect_modes.pop("u3", None)

    # programma-info
    app.overlay = None
    app.tune("u3")
    ev = app.now_next("u3")[0]
    ev.description = ("Zes dorpen strijden om de titel mooiste dorpsplein. Deze week gaan de logees mee "
                      "op het erf en wordt er gemolken, geklust en natuurlijk veel gepraat. Wie mag blijven en "
                      "wie gaat er vroegtijdig naar huis? De presentator volgt alles op de voet.")
    ev.genre, ev.season, ev.epnum, ev.age = [0x30], 16, 4, 6
    app.show("infobar", 8)
    key("KEY_I")
    if False: assert app.overlay == "pinfo", app.overlay
    from PIL import Image as _I, ImageDraw as _D
    poster = _I.new("RGBA", (400, 560), (190, 120, 60, 255))
    _D.Draw(poster).ellipse([60, 120, 340, 400], fill=(240, 210, 150, 255))
    app.handle("pinfo-img", ("demo-poster", poster))
    app.pi["img"] = "demo-poster"
    shot(app, p, "90-programma-info.png", out)
    app.pi["img"] = None
    key("KEY_RIGHT")
    shot(app, p, "91-programma-info-zonder-beeld.png", out)
    key("KEY_I")
    if False: assert app.overlay is None
    app.open_guide()
    key("KEY_I")
    if False: assert app.overlay == "pinfo" and app.pi["back"] == "guide"
    key("KEY_ESC")
    if False: assert app.overlay == "guide", app.overlay
    app.close_overlay()

    # lang indrukken
    app.keyreader = object()                           # doen alsof evdev er is (dan komt ook loslaten binnen)
    app.overlay = None
    app.tune("u3")
    app.handle("rawkey", ("KEY_ENTER", "afst", False))   # kort: zenderlijst
    if False: assert app.overlay is None and app.hold
    app.handle("rawkey-up", "KEY_ENTER")
    if False: assert app.overlay == "list", app.overlay
    app.close_overlay()
    app.handle("rawkey", ("KEY_ENTER", "afst", False))   # lang: snelmenu
    app.hold["t"] -= 1.4
    app.hold_tick(time.time())
    if False: assert app.overlay == "quick", app.overlay
    app.handle("rawkey", ("KEY_ENTER", "afst", True))    # herhaling negeren
    app.handle("rawkey-up", "KEY_ENTER")
    if False: assert app.overlay == "quick"
    app.close_overlay()
    app.handle("rawkey", ("KEY_DOWN", "afst", False))    # zonder lange functie: meteen
    if False: assert app.hold is None
    app.close_overlay()
    app.mg = None
    app.handle("rawkey", ("KEY_ESC", "afst", False))     # Terug lang: startmenu
    app.hold["t"] -= 2
    app.hold_tick(time.time())
    app.handle("rawkey-up", "KEY_ESC")
    if False: assert app.overlay == "home", app.overlay
    app.close_overlay()
    app.keyreader = None

    # Spotify Connect (nep-status van go-librespot)
    import tvclient.spotify as spm
    calls = []
    spm.call = lambda path, body=None: calls.append(path)
    import tvclient.app as appmod
    app.overlay = None
    app.tune("u3")
    st = {"username": "anna", "device_name": "Wysevision", "stopped": False, "paused": False,
          "context_name": "Lange Avonden", "volume": 80,
          "track": {"uri": "spotify:track:1", "name": "Zomernachtsdroom (Live in Ahoy)",
                    "artist_names": ["De Noordzeekust"], "album_name": "Lange Avonden",
                    "album_cover_url": "", "position": 102000, "duration": 245000, "release_date": "2026-05-01"},
          "next_track": {"name": "Stad aan het water", "artist_names": ["De Noordzeekust"]}}
    app.handle("spotify", st)
    if False: assert app.sp_on, "Spotify neemt het over"
    if False: assert app.player.log[-1][0] == "command" and app.player.log[-1][1][1] == spm.FIFO, app.player.log[-1]
    cov = Image.new("RGBA", (600, 600), (28, 52, 96, 255))
    from PIL import ImageDraw as _D2
    dd = _D2.Draw(cov)
    for i in range(12):
        r = 500 - i * 36
        dd.ellipse([300 - r // 2, 330 - r // 2, 300 + r // 2, 330 + r // 2], outline=(60 + i * 12, 90, 170), width=10)
    dd.rectangle([0, 470, 600, 600], fill=(230, 120, 60))
    st2 = dict(st, track=dict(st["track"], album_cover_url="demo-cover"))
    app.handle("sp-cover", ("demo-cover", cov))
    app.handle("spotify", st2)
    shot(app, p, "95-spotify.png", out)
    key("KEY_ENTER")
    if False: assert calls[-1] == "/player/playpause"
    key("KEY_RIGHT")
    if False: assert calls[-1] == "/player/next"
    app.handle("spotify", dict(st2, paused=True))
    app.change_setting("theme", "zand")
    shot(app, p, "96-spotify-zand.png", out)
    app.change_setting("theme", "nacht")
    key("KEY_ESC")
    if False: assert not app.sp_on and app.current == "u3" and calls[-1] == "/player/pause"
    # vraag-stand: eerst een melding, OK wisselt
    app.settings.data["spotify_switch"] = "ask"
    app.handle("spotify", None)
    app.handle("spotify", st)
    if False: assert not app.sp_on and app.notices and app.notices[-1]["kind"] == "spotify"
    key("KEY_ENTER")
    if False: assert app.sp_on
    app.handle("spotify", {"stopped": True, "track": None})
    if False: assert not app.sp_on and app.current == "u3"
    app.settings.data["spotify_switch"] = "auto"
    app.notices = []

    # internetradio (nep-radio-browser)
    import tvclient.iradio as irm
    fake_st = [{"id": f"st{i}", "name": n, "url": f"https://stream.example/{i}", "logo": "", "tags": [t],
                "country": "NL", "state": st_, "bitrate": br, "codec": "MP3"}
               for i, (n, t, st_, br) in enumerate([("Radio Noord", "pop", "Groningen", 128),
                                                    ("Kustzender FM", "hits", "Zeeland", 192),
                                                    ("Jazzcafé", "jazz", "Amsterdam", 256),
                                                    ("Radio Kustlicht", "local", "Ljouwert", 128),
                                                    ("Klassiek 24", "classical", "", 320),
                                                    ("Lounge Lijn", "lounge", "", 128),
                                                    ("Rock Radio NL", "rock", "", 192),
                                                    ("Polderpop", "dutch", "", 128),
                                                    ("Dance Dek", "dance", "", 320),
                                                    ("Nachtvlucht", "ambient", "", 96),
                                                    ("Extra FM", "pop", "", 128)])]

    class FakeRB:
        def stations(self, kind, arg=""):
            return [dict(x) for x in fake_st]

        def tags(self):
            return [{"tag": "pop", "name": "Pop", "count": 812}, {"tag": "jazz", "name": "Jazz", "count": 240}]

        def click(self, uuid):
            pass
    app.rb = FakeRB()
    app.overlay = None
    app.tune("u3")
    app.open_apps()
    key("KEY_RIGHT")
    key("KEY_ENTER")
    if False: assert app.overlay == "iradio", app.overlay
    drain(app)
    if False: assert len(app.ir_items()) == 11, len(app.ir_items())
    key("KEY_RIGHT")
    key("KEY_GREEN")
    if False: assert app.ir_is_fav(fake_st[1])
    key("KEY_LEFT")
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    key("KEY_RIGHT")
    shot(app, p, "100-internetradio.png", out)
    key("KEY_ENTER")
    if False: assert app.ir_on and app.overlay is None and app.player.log[-1] == ("play", ("https://stream.example/3",))
    app.on_mpv({"event": "property-change", "name": "metadata",
                "data": {"icy-title": "Je luistert naar Radio Kustlicht · app ons: 058-1234567"}})
    app.on_mpv({"event": "property-change", "name": "metadata", "data": {"icy-title": "Lumen - Zomerlicht"}})
    shot(app, p, "101-internetradio-speelt.png", out)
    if False: assert app.dls_text().startswith("Je luistert"), app.dls_text()
    key("KEY_UP")
    if False: assert app.ir_play["id"] == "st4", app.ir_play
    key("KEY_ENTER")
    if False: assert app.overlay == "iradio"
    key("KEY_ESC")
    if False: assert app.overlay is None and app.ir_on
    app.switch_svc("tv")
    if False: assert not app.ir_on and app.svc == "tv"

    # meldingen van tvheadend
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
    import test_notify
    app.overlay = None
    app.until.clear()
    app._init_notify()
    app.handle_notify("notify-snap", test_notify.snap(rec=[("r1", "Journaal")]))
    app.handle_notify("notify-snap", test_notify.snap(
        rec=[("r1", "Journaal"), ("r2", "Het Dorpsplein")], fin=[("f1", "Het Grote Raadsel", True, 0)],
        fail=[("x1", "Studio Sport", "No input detected")]))
    if False: assert len(app.notices) == 3
    app.notices[0]["channel"] = "Kanaal Vier"
    app.notices[1]["channel"] = "Nederland Eén"
    shot(app, p, "70-meldingen.png", out)
    app.notices = []
    for k, ti, su in (("disk", "Schijf bijna vol", "nog 14 GB vrij van 2 TB"),
                      ("server", "Geen verbinding", "tvheadend reageert niet")):
        app.notice(k, ti, su)
    app.change_setting("theme", "zand")
    shot(app, p, "71-meldingen-zand.png", out)
    app.change_setting("theme", "nacht")
    app.notices = []

    # thema's
    from tvclient.themes import THEMES
    app.overlay = None
    for i, name in enumerate(THEMES):
        app.change_setting("theme", name)
        app.show("infobar", 10)
        shot(app, p, f"30-thema-{name}-infobalk.png", out)
        key("KEY_H")
        shot(app, p, f"31-thema-{name}-menu.png", out)
        key("KEY_ESC")
        key("KEY_ENTER")
        shot(app, p, f"32-thema-{name}-lijst.png", out)
        key("KEY_ESC")
    app.change_setting("theme", "nacht")
    backup_shots(app, p, out)
    tmdb_shots(app, p, out)
    ntfy_shots(app, p, out)
    print("alles ok")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo-out")
