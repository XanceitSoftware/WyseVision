"""Instellingen: opslag en de inhoud van het instellingenscherm."""
from . import onderweg as onderweg_mod
from . import taal
import json
import os
import socket
import time

from . import apps, wifi
from . import devname
from .keys import ACTIONS, DEFAULT_MAP


def device_desc():
    h = devname.current_hostname()
    return f"In het netwerk: {h}  ·  inloggen: beheer@{h}.local"


def font_choices(current):
    from .fonts import choices
    ch = choices()
    if not any(k == current for k, _ in ch):
        ch.append((current, current.replace("user:", "") + " (niet gevonden)"))
    return ch


def font_desc(current):
    from .fonts import USER_DIR, describe
    d = describe(current)
    return (d + " · " if d else "") + "Eigen lettertype: zet het in " + USER_DIR

def _read_version():
    try:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return open(os.path.join(here, "VERSION")).read().strip()
    except OSError:
        return "?"


VERSION = _read_version()
UPDATE_STATUS = "/var/lib/tvclient/update.json"

ACCENTS = [("#4fd1c5", "Turkoois"), ("#f5a524", "Oranje"), ("#7aa7ff", "Blauw"),
           ("#ff7a90", "Roze"), ("#7bd88f", "Groen")]

# stijlen van het startscherm (homestyles.py)
HOME_STYLES = [("klassiek", "Klassiek"), ("live", "Live"), ("rijen", "Rijen")]
HOME_DESC = {"klassiek": "Acht grote tegels", "live": "Nu op tv groot, knoppen als rij",
             "rijen": "Favorieten, opnames en apps in rijen"}

# stijlen van de infobalk (tekenen: ui.draw_infobar en infobar_ui.py)
INFOBAR_STYLES = [("klassiek", "Klassiek"), ("beeld", "Op het beeld"), ("lagen", "Twee lagen"),
                  ("tijdlijn", "Tijdlijn"), ("compact", "Compact"), ("zijbalk", "Zijbalk"),
                  ("rand", "Smalle rand"), ("kaarten", "Kaarten"), ("teletekst", "Teletekst"),
                  ("rond", "Rond"), ("gidsstrook", "Gidsstrook")]
INFOBAR_DESC = {"klassiek": "Het vertrouwde paneel", "beeld": "Zonder kader, rustig op het beeld",
                "lagen": "Zender boven, programma onder", "tijdlijn": "Nu en straks op één lijn",
                "compact": "Eén kleine pil linksonder", "zijbalk": "Links, met nu, straks en daarna",
                "rand": "Eén regel helemaal onderaan", "kaarten": "Nu, straks en daarna naast elkaar",
                "teletekst": "Blokletters zoals vroeger", "rond": "Voortgang als ring om het logo",
                "gidsstrook": "Ook de zenders ervoor en erna"}

DEFAULTS = {
    "zapruis": False,             # paaseitjes: allemaal standaard uit (eggs.py, zapruis.py)
    "egg_999": False,
    "egg_credits": False,
    "egg_testcard": False,
    "egg_pixel": False,
    "egg_seasons": False,
    "infobar_style": "klassiek",
    "home_style": "klassiek",
    "home_tips": True,
    "signal": True,
    "weather_area": "",
    "weather_min": "geel",
    "signal_pct": False,
    "signal_warn": True,
    "ss": False,
    "ss_after": 5,
    "ss_style": "hoes",
    "ss_night": 23,
    "ss_night_style": "zwart",
    "ss_song": True,
    "airplay": True,
    "airplay_name": "Wysevision",
    "airplay_switch": "auto",
    "airplay_volume": "volgen",
    "custom_themes": {},
    "cd_lookup": True,
    "jf_server": "",
    "jf_token": "",
    "jf_user_id": "",
    "jf_user": "",
    "jf_server_name": "",
    "jf_device_id": "",
    "ntfy": False,
    "ntfy_server": "https://ntfy.sh",
    "ntfy_topics": "",
    "ntfy_token": "",
    "ntfy_quiet": "uit",
    "ntfy_min_watch": 3,
    "ntfy_pause": True,
    "tmdb": False,
    "tmdb_key": "",
    "tmdb_ep_format": "",
    "theme": "nacht",
    "keyboard": "qwerty",
    "arrows": "minigids",
    "notify_rec": True,
    "long_press": True,
    "key_dedupe": "normaal",
    "spotify": True,
    "yt_quality": 1080,
    "tw_quality": 720,
    "tw_chat": True,
    "tw_notify": True,
    "spotify_name": "Wysevision",
    "spotify_switch": "auto",
    "long_press_time": 0.7,
    "long_keys": {},
    "notify_disk": True,
    "notify_server": True,
    "logo_accent": True,
    "animations": "vol",
    "font": "inter",
    "language": "nl",
    "device_name": "",
    "anim_speed": "normaal",
    "ui_quality": "fast",
    "accent": "#4fd1c5",
    "infobar_seconds": 5,
    "clock_always": False,
    "show_numbers": True,
    "show_logos": True,
    "hwdec": "vaapi",
    "deinterlace": True,
    "render": "licht",
    "aspect": "auto",
    "zoom": 0,
    "audio_device": "auto",
    "start_volume": 70,
    "audio_delay": 0,
    "night_mode": False,
    "start_channel": "last",
    "zap_scope": "all",
    "zap_radio_scope": "all",
    "hidden_tags": [],
    "epg_hours": 48,
    "timeshift": "mem",
    "skip_ads": "auto",
    "remote_profile": "auto",
    "simple_mode": False,
    "phone_remote": False,
    "phone_token": "",
    "cec": True,
    "cec_standby": True,
    "share_house": True,
    "reminder_lead": 2,
    "start_buffer": 1.5,
    "ttx_national": False,
    "auto_update": True,
    "tvh_url": "",
    "tvh_user": "",
    "tvh_pass": "",
    "tvh_auth": "",
    "tvh_remote": "",
    "tvh_remote_name": "",
    "profile": "pass",
    "sleep": 0,
    "keys": {},
}


class Settings:
    def __init__(self, path, cfg):
        self.path = path
        self.data = dict(DEFAULTS)
        player = cfg.get("player", {})
        for k in DEFAULTS:
            if k in cfg:
                self.data[k] = cfg[k]
        for src, dst in (("hwdec", "hwdec"), ("deinterlace", "deinterlace"),
                         ("volume", "start_volume"), ("audio_device", "audio_device")):
            if src in player:
                self.data[dst] = player[src]
        if cfg.get("tvheadend", {}).get("profile"):
            self.data["profile"] = cfg["tvheadend"]["profile"]
        try:
            with open(path) as f:
                saved = json.load(f)
            self.data.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data[k]

    def set(self, k, v):
        self.data[k] = v
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path)


# -- systeeminformatie ------------------------------------------------------
_CACHE = {}


def cached(seconds):
    """Uitkomst een paar seconden onthouden: het menu wordt bij elke toetsdruk opnieuw opgebouwd."""
    def wrap(fn):
        def inner():
            hit = _CACHE.get(fn.__name__)
            if hit and time.time() - hit[0] < seconds:
                return hit[1]
            val = fn()
            _CACHE[fn.__name__] = (time.time(), val)
            return val
        inner.__name__ = fn.__name__
        return inner
    return wrap


@cached(10)
def ip_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))   # stuurt niets, kiest alleen de route
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "geen netwerk"


def sp_status(app, st):
    if app.sp is not None:
        return "speelt nu" if app.sp_playing() else "klaar, kies de Wyse in de Spotify-app"
    if not st["spotify"]:
        return "uit"
    state = (app.sp_diag or ("", ""))[0]
    return {"active": "draait, maar antwoordt niet", "failed": "gestopt met een fout",
            "inactive": "draait niet", "activating": "start op…", "": "start op…"}.get(state, state)


def sp_detail(app):
    if app.sp and app.sp.get("username"):
        return "Gekoppeld aan " + app.sp["username"]
    if app.sp is None and app.sp_diag and app.sp_diag[1]:
        return app.sp_diag[1]
    return ""


def wifi_status():
    return wifi.cached_status().get("text", "")


@cached(5)
def cpu_temp():
    temps = []
    for p in os.listdir("/sys/class/thermal") if os.path.isdir("/sys/class/thermal") else []:
        try:
            temps.append(int(open(f"/sys/class/thermal/{p}/temp").read()) / 1000)
        except (OSError, ValueError):
            pass
    return f"{max(temps):.0f} °C" if temps else "onbekend"


@cached(5)
def memory():
    try:
        info = dict(line.split(":", 1) for line in open("/proc/meminfo"))
        total = int(info["MemTotal"].split()[0]) // 1024
        avail = int(info["MemAvailable"].split()[0]) // 1024
        return f"{total - avail} van {total} MB in gebruik"
    except (OSError, KeyError, ValueError):
        return "onbekend"


@cached(5)
def uptime():
    try:
        s = float(open("/proc/uptime").read().split()[0])
        return f"{int(s // 3600)} u {int(s % 3600 // 60)} min"
    except (OSError, ValueError):
        return "onbekend"


# -- menu --------------------------------------------------------------------
def choice(id_, label, desc, choices, value, on_set):
    return {"id": id_, "kind": "choice", "label": label, "desc": desc,
            "choices": choices, "value": value, "on_set": on_set}


def action(id_, label, desc, on_ok, value=""):
    return {"id": id_, "kind": "action", "label": label, "desc": desc, "on_ok": on_ok, "value": value}


def info(label, value, desc=""):
    return {"id": "info-" + label, "kind": "info", "label": label, "desc": desc, "value": value}


ONOFF = [(True, "Aan"), (False, "Uit")]


def build_menu(app):
    """Geeft [(sectietitel, [items])] terug, opgebouwd uit de huidige toestand."""
    st = app.settings
    s = lambda k: (lambda v: app.change_setting(k, v))  # noqa: E731

    from .themes import get as theme_get
    weergave = [
        choice("language", "Taal", "Taal van de menu's", taal.LANGS, st["language"], s("language")),
        action("theme", "Thema", "Kiezen met voorbeeld, accentkleur aanpassen of een eigen thema maken",
               app.open_themes, theme_get(st["theme"])["name"]),
        choice("infobar_seconds", "Infobalk tonen", "Hoe lang de infobalk blijft staan na zappen",
               [(3, "3 seconden"), (5, "5 seconden"), (8, "8 seconden"), (12, "12 seconden"),
                (0, "Niet tonen")], st["infobar_seconds"], s("infobar_seconds")),
        choice("infobar_style", "Stijl infobalk", "Hoe de infobalk eruitziet; OK laat een voorbeeld zien",
               INFOBAR_STYLES, st["infobar_style"], s("infobar_style")),
        choice("home_style", "Startscherm", "Hoe het startscherm eruitziet; OK laat een voorbeeld zien",
               HOME_STYLES, st["home_style"], s("home_style")),
        choice("home_tips", "Tips voor vanavond", "Bij het startscherm Rijen: een rij met programma's uit de gids "
               "die bij je passen, op basis van wat je kijkt en opneemt", ONOFF, st["home_tips"], s("home_tips")),
    ] + [
        choice("clock_always", "Klok altijd in beeld", "Ook als er geen infobalk is",
               ONOFF, st["clock_always"], s("clock_always")),
        choice("signal", "Signaal meten", "Uit als je alleen IPTV kijkt, of als het je niet interesseert",
               ONOFF, st["signal"], s("signal")),
    ]
    if st["signal"]:
        weergave += [
            choice("signal_pct", "Percentage in de infobalk", "Naast de streepjes ook het getal",
                   ONOFF, st["signal_pct"], s("signal_pct")),
            choice("signal_warn", "Waarschuwen bij zwak signaal", "Een melding als het signaal een tijdje zwak is",
                   ONOFF, st["signal_warn"], s("signal_warn")),
        ]
    weergave += [
        choice("ui_quality", "Menu's tekenen", "Snel tekent op 720p en laat de grafische chip vergroten",
               [("fast", "Snel"), ("sharp", "Scherp (trager)")], st["ui_quality"], s("ui_quality")),
        choice("show_logos", "Zenderlogo's", "Logo's uit tvheadend tonen",
               ONOFF, st["show_logos"], s("show_logos")),
        choice("show_numbers", "Zendernummers", "Nummers tonen in lijst en gids",
               ONOFF, st["show_numbers"], s("show_numbers")),
        choice("logo_accent", "Kleur van de zender", "Infobalk en zenderlijst kleuren mee met het zenderlogo",
               ONOFF, st["logo_accent"], s("logo_accent")),
        choice("font", "Lettertype", font_desc(st["font"]), font_choices(st["font"]), st["font"], s("font")),
        choice("animations", "Animaties", "Menu's schuiven in beeld; Vol laat schermen ook vervagen",
               [("uit", "Uit"), ("subtiel", "Subtiel (schuiven)"), ("vol", "Vol")], st["animations"], s("animations")),
        choice("anim_speed", "Snelheid animaties", "Hoe vlot menu's in en uit beeld komen",
               [("rustig", "Rustig"), ("normaal", "Normaal"), ("vlot", "Vlot")], st["anim_speed"], s("anim_speed")),
        choice("keyboard", "Schermtoetsenbord", "Volgorde van de letters bij zoeken en typen",
               [("qwerty", "QWERTY"), ("qwertz", "QWERTZ"), ("abc", "ABC")], st["keyboard"], s("keyboard")),
    ]

    beeld = [
        choice("hwdec", "Hardwaredecoding", "VAAPI ontlast de Atom; uit alleen bij problemen",
               [("vaapi", "VAAPI"), ("vaapi-copy", "VAAPI (kopie)"), ("no", "Uit (software)")],
               st["hwdec"], s("hwdec")),
        choice("deinterlace", "Deinterlacing", "Nodig voor 1080i/576i; Licht hapert minder bij HD",
               [(False, "Uit"), (True, "Beste kwaliteit"), ("bob", "Licht (bob)")],
               st["deinterlace"], s("deinterlace")),
        choice("render", "Beeldverwerking", "Licht: eenvoudiger schalen, geeft de Atom lucht bij 1080",
               [("licht", "Licht"), ("mooi", "Mooi")], st["render"], s("render")),
        choice("aspect", "Beeldverhouding", "Forceer als een zender verkeerd wordt weergegeven",
               [("auto", "Automatisch"), ("16:9", "16:9"), ("4:3", "4:3")], st["aspect"], s("aspect")),
        choice("zoom", "Inzoomen", "Zwarte randen wegwerken",
               [(0, "Uit"), (5, "5 %"), (10, "10 %"), (15, "15 %")], st["zoom"], s("zoom")),
        info("Decoder nu", app.hwdec_current or "–", "Wat mpv op dit moment gebruikt"),
        info("Beeld", app.video_desc() or "–"),
        info("Schermresolutie", f"{app.screen[0]} × {app.screen[1]}"),
        info("Schermfrequentie", f"{app.display_fps:.2f} Hz".replace(".", ",") if app.display_fps else "–",
             "Zenders zenden 50 beelden per seconde; 60 Hz geeft schokjes"),
    ]

    a_tracks = [(t["id"], app.track_label(t)) for t in app.tracks if t.get("type") == "audio"]
    s_tracks = [("no", "Uit")] + [(t["id"], app.track_label(t)) for t in app.tracks if t.get("type") == "sub"]
    devices = app.audio_choices()
    geluid = [
        choice("aid", "Audiospoor", "Taal of geluidsspoor van deze zender",
               a_tracks or [(None, "Geen")], app.aid, lambda v: app.player_set("aid", v)),
        choice("sid", "Ondertiteling", "Ondertiteling of teletekst-ondertitels van deze zender",
               s_tracks, app.sid if app.sid not in (None, False) else "no",
               lambda v: app.player_set("sid", v)),
        choice("audio_device", "Audio-uitgang", "Nu: " + app.audio_label(),
               devices, st["audio_device"], s("audio_device")),
        choice("start_volume", "Volume bij opstarten", "",
               [(v, f"{v}") for v in range(30, 101, 10)], st["start_volume"], s("start_volume")),
        choice("audio_delay", "Audiovertraging", "Als het geluid niet gelijk loopt met het beeld",
               [(v, f"{v:+d} ms" if v else "0 ms") for v in range(-500, 501, 50)],
               st["audio_delay"], s("audio_delay")),
        choice("night_mode", "Nachtmodus", "Harde geluiden zachter, zachte geluiden harder",
               ONOFF, st["night_mode"], s("night_mode")),
    ]

    kijken = [
        choice("arrows", "Pijltjestoetsen", "Minigids: ▲ ▼ bladert door zenders en ◀ ▶ door programma's, "
                                            "OK kijkt. Zappen: ▲ ▼ zapt meteen",
               [("minigids", "Minigids"), ("zappen", "Zappen")], st["arrows"], s("arrows")),
        choice("timeshift", "Pauzeren en terugspoelen", "Buffer voor live tv; geldt vanaf de volgende zender",
               [("off", "Uit"), ("mem", "Geheugen · ca. 5 min"), ("disk2", "Schijf 2 GB · ca. 30 min"),
                ("disk4", "Schijf 4 GB · ca. 1 uur")], st["timeshift"], s("timeshift")),
        info("Vrije schijfruimte", disk_free(), "Nodig voor de schijfbuffer"),
        choice("skip_ads", "Reclame in opnames", "Als de server reclame markeert (Comskip, zie het handboek)",
               [("auto", "Automatisch overslaan"), ("ask", "Vragen"), ("off", "Uit")],
               st["skip_ads"], s("skip_ads")),
        choice("start_buffer", "Startbuffer bij zappen", "Iets later beginnen, zodat het beeld daarna niet even bevriest",
               [(0, "Uit (snelst)"), (1, "1 seconde"), (1.5, "1,5 seconde"), (2, "2 seconden"),
                (3, "3 seconden")], st["start_buffer"], s("start_buffer")),
        choice("reminder_lead", "Herinnering vooraf", "Hoe lang voor het begin je een melding krijgt",
               [(0, "Bij het begin"), (1, "1 minuut"), (2, "2 minuten"), (5, "5 minuten"),
                (10, "10 minuten")], st["reminder_lead"], s("reminder_lead")),
        choice("ttx_national", "Teletekst-tekens", "Nationale tekens (ä, é, £) of gewone tekens",
               [(False, "Standaard"), (True, "Nationaal")], st["ttx_national"], s("ttx_national")),
        info("Herinneringen", f"{len(app.reminders)} gepland"),
    ]

    tv_tags = [t for t in app.tags if "radio" not in t["name"].lower()]
    zenders = [
        choice("start_channel", "Bij opstarten", "", [("last", "Laatst bekeken zender"),
                                                       ("first", "Eerste zender")],
               st["start_channel"], s("start_channel")),
        choice("zap_scope", "Zappen tv", "Waar ▲ ▼ doorheen gaat tijdens tv kijken",
               [("all", "Alle zenders"), ("favs", "Alleen favorieten")], st["zap_scope"], s("zap_scope")),
        choice("zap_radio_scope", "Zappen radio", "",
               [("all", "Alle zenders"), ("favs", "Alleen favorieten")],
               st["zap_radio_scope"], s("zap_radio_scope")),
        choice("epg_hours", "Gids vooruit", "Hoe ver vooruit de gids wordt opgehaald",
               [(6, "6 uur"), (12, "12 uur"), (24, "1 dag"), (48, "2 dagen"), (72, "3 dagen")],
               st["epg_hours"], s("epg_hours")),
    ]
    for t in tv_tags:
        zenders.append(choice("tag-" + t["uuid"], "Lijst: " + t["name"],
                              "Tag uit tvheadend als tabblad in de zenderlijst",
                              [(True, "Tonen"), (False, "Verbergen")],
                              t["uuid"] not in st["hidden_tags"],
                              lambda v, u=t["uuid"]: app.toggle_tag(u, v)))
    zenders += [
        action("refresh", "Zenders en gids verversen", "Haalt alles opnieuw op bij tvheadend",
               app.refresh_all),
        action("clear_favs", "Favorieten wissen", "Druk twee keer op OK om te bevestigen",
               app.clear_favs, f"{len(app.favs)} zenders"),
    ]

    profiles = app.profiles or [st["profile"]]
    if st["profile"] not in profiles:
        profiles = [st["profile"]] + profiles
    tvh = [
        action("setup", "Server", "OK om een andere tvheadend te kiezen of te zoeken", app.open_setup,
               app.tvh.base.replace("http://", "") or "niet ingesteld"),
        info("Verbinding", app.server_status),
        info("Zenders", f"{len([c for c in app.channels if not c.radio])} tv · "
                        f"{len([c for c in app.channels if c.radio])} radio"),
        info("Bronnen", ", ".join(app.all_sources()) or "–", "Netwerken in tvheadend, zoals Ziggo en IPTV"),
        info("Radio herkend via", app.tvh.radio_source or "–", "HTSP gebruikt de indeling van tvheadend zelf"),
        choice("profile", "Streamprofiel", "‘pass’ stuurt alles ongewijzigd door; kies een transcodeerprofiel "
                                           "voor zenders die de Wyse niet aankan",
               [(p, p) for p in profiles], st["profile"], s("profile")),
        info("Gids", app.epg_status()),
    ]

    from .remote import PROFILES, PROFILE_NAMES, detect_profile
    seen = [PROFILE_NAMES[p] for p in sorted({detect_profile(d) for d in app.input_devices()} - {""})]
    phone_on = bool(app.phone and app.phone.running)
    remote = [
        info("Invoerapparaten", ", ".join(app.input_devices()) or "geen gevonden",
             "Toetsenborden en afstandsbedieningen die nu zijn aangesloten"),
        action("remotewiz", "Afstandsbediening instellen", "De belangrijkste knoppen één voor één aanleren",
               app.open_remotewiz, "wizard"),
        action("keytest", "Wat doet deze knop?", "Druk een knop en zie of wijzig meteen wat hij doet",
               app.open_keytest),
        choice("remote_profile", "Soort afstandsbediening",
               ("Herkend: " + ", ".join(seen)) if seen else "Bekende afstandsbedieningen krijgen vanzelf de goede toetsen",
               [("auto", "Automatisch herkennen")] + [(p[0], p[1]) for p in PROFILES] + [("none", "Geen (standaard)")],
               st["remote_profile"], s("remote_profile")),
        choice("simple_mode", "Bediening", "Eenvoudig: alleen zenders, volume, OK, Terug, gids en cijfers",
               [(False, "Volledig"), (True, "Eenvoudig")], st["simple_mode"], s("simple_mode")),
        choice("phone_remote", "Telefoon als afstandsbediening",
               "Webserver op de Wyse; alleen telefoons met de koppelcode mogen bedienen",
               ONOFF, st["phone_remote"], s("phone_remote")),
    ]
    if st["phone_remote"]:
        remote += [
            action("phoneqr", "QR-code tonen", "Scan met je telefoon; die moet op hetzelfde netwerk zitten",
                   app.open_phoneqr, app.phone.url(with_token=False) if phone_on else "start niet"),
            action("phone_token", "Nieuwe koppelcode", "Gekoppelde telefoons moeten daarna opnieuw scannen",
                   app.phone_new_token),
        ]
    remote += [
        action("find_wyses", "Toetsen ophalen van andere Wyse",
               "Neemt de toetsindeling over van een Wyse waarop de telefoon-webserver aan staat",
               app.find_wyses),
        choice("cec", "Tv-afstandsbediening (HDMI-CEC)", "Met een USB-CEC-adapter tussen Wyse en tv",
               ONOFF, st["cec"], s("cec")),
        info("HDMI-CEC", app.cec_status(), "Status van de CEC-adapter"),
        choice("cec_standby", "Mee uit met de tv", "Gaat de tv uit, dan gaat Wysevision in stand-by (via CEC)",
               ONOFF, st["cec_standby"], s("cec_standby")),
        info("Laatste toets", app.last_raw_key or "–", "Handig om te zien wat je afstandsbediening stuurt"),
    ]
    for act, label in ACTIONS:
        keys = app.keys_for(act)
        remote.append({"id": "learn-" + act, "kind": "learn", "label": "Toets: " + label,
                       "desc": "OK en dan de toets op je afstandsbediening indrukken",
                       "value": ", ".join(k.replace("KEY_", "") for k in keys[:3]) or "–",
                       "action": act})
    drops = getattr(app, "key_drops", None) or []
    remote.append(choice("key_dedupe", "Dubbele toetsen tegengaan",
                         "Voor afstandsbedieningen die een druk soms twee keer doorgeven",
                         [("uit", "uit"), ("normaal", "normaal"), ("sterk", "sterk")], st["key_dedupe"],
                         lambda v: app.set_key_dedupe(v)))
    if drops:
        d0 = drops[0]
        from .remote import key_label
        remote.append(info("Laatst tegengehouden", f"{key_label(d0['name'])} · {d0['why']} ({d0['ms']} ms)",
                           f"Van {d0['dev'][:40]} · {len(drops)} keer sinds het opstarten"
                           if len(drops) < 20 else f"Van {d0['dev'][:40]} · 20 keer of meer"))
    from .longpress import LONG_ACTIONS, LONG_KEYS, LONG_DEFAULTS
    remote.append(choice("long_press", "Lang indrukken", "Een tweede functie onder een toets door hem vast te houden",
                         ONOFF, st["long_press"], s("long_press")))
    if st["long_press"]:
        remote.append(choice("long_press_time", "Hoe lang vasthouden", "Tot de tweede functie start",
                             [(0.5, "0,5 s"), (0.7, "0,7 s"), (1.0, "1 s"), (1.5, "1,5 s")],
                             st["long_press_time"], s("long_press_time")))
        cur = dict(LONG_DEFAULTS)
        cur.update(st["long_keys"] or {})

        def set_long(k):
            def apply(v):
                m = dict(st["long_keys"] or {})
                m[k] = v
                app.change_setting("long_keys", m)
            return apply
        for k, label in LONG_KEYS:
            remote.append(choice("long-" + k, f"Lang op {label}",
                                 "Alleen tijdens het kijken" if k in ("OK", "INFO", "REC", "0") else "Overal",
                                 LONG_ACTIONS, cur.get(k, ""), set_long(k)))
    remote.append(action("reset_keys", "Toetsen terugzetten", "Alle geleerde toetsen wissen",
                         app.reset_keys, f"{len(st['keys'])} geleerd"))

    left = ""
    if app.sleep_at:
        left = f"nog {max(0, int((app.sleep_at - time.time()) // 60))} min"
    systeem = [
        choice("sleep", "Slaaptimer", left or "Gaat na deze tijd naar stand-by",
               [(0, "Uit"), (15, "15 min"), (30, "30 min"), (60, "1 uur"), (90, "1,5 uur"),
                (120, "2 uur")], st["sleep"], s("sleep")),
        action("standby", "Stand-by", "Beeld en geluid uit; druk op een toets om verder te kijken",
               app.enter_standby),
        info("Aan/uit-knop", "kort: stand-by · vasthouden: menu", "Ook via het startmenu → Aan/uit"),
        choice("device_name", "Naam van dit apparaat", device_desc(), devname.choices(st["device_name"]),
               st["device_name"], app.set_device_name),
        action("device_name_custom", "Eigen naam typen", "Voor een kamer die niet in de lijst staat",
               lambda: app.open_devname_input()),
        action("backup_usb", "Back-up naar USB-stick", "Instellingen, favorieten en toetsen op een stick zetten",
               app.backup_to_usb),
        action("restore_usb", "Terugzetten van USB-stick", "Een back-up terugzetten; Wysevision start daarna opnieuw",
               app.restore_from_usb),
        choice("share_house", "Samen met andere Wyses",
               "Meekijken met andere kamers en verder kijken waar je daar was in een opname",
               ONOFF, st["share_house"], s("share_house")),
        info("IP-adres", ip_address()),
        info("Temperatuur", cpu_temp()),
        info("Geheugen", memory()),
        info("Aan sinds", uptime()),
        info("Versie", "Wysevision " + VERSION),
        action("restart_app", "Wysevision herstarten", "", app.restart_app),
        action("reboot", "Wyse herstarten", "Druk twee keer op OK om te bevestigen", app.reboot),
        action("poweroff", "Uitschakelen", "Druk twee keer op OK om te bevestigen", app.poweroff),
    ]

    ws = wifi_status()
    netwerk = [
        info("Verbinding", ws or "kabel", "Een kabel heeft altijd voorrang op wifi"),
        info("IP-adres", ip_address()),
    ]
    if wifi.available():
        netwerk.append(action("wifi", "Wifi", "OK om netwerken te zoeken en te verbinden",
                              lambda: app.open_wifi(return_to="settings"),
                              "aanwezig" if wifi.cached_has_wifi() else "geen wifi gevonden"))
    else:
        netwerk.append(info("Wifi", "nog niet geïnstalleerd", "Werk Wysevision bij om wifi te gebruiken"))

    ts = app.ts
    running = app.ts_running()
    onderweg = [
        info("Tailscale", onderweg_mod.state_label(ts) + (f" als {ts['name']}" if running and ts.get("name") else ""),
             "Veilige verbinding met je tvheadend thuis, ook op vakantie"),
    ]
    if onderweg_mod.ts_available():
        if running:
            servers = [(f["url"], f"{f['name']} ({f['ip']})") for f in app.ts_found]
            cur = st["tvh_remote"]
            if cur and cur not in [u for u, _ in servers]:
                servers.insert(0, (cur, (st["tvh_remote_name"] or onderweg_mod.split_url(cur)[1])))
            if len(servers) > 1:
                onderweg.append(choice("tvh_remote", "Server onderweg", "Welk apparaat in Tailscale tvheadend draait",
                                       servers, cur, app.ts_choose))
            else:
                onderweg.append(info("Server onderweg", servers[0][1] if servers else "nog niet gevonden",
                                     "Het Tailscale-adres van je tvheadend-server"))
            onderweg.append(action("ts_find", "Server zoeken", "Zoekt tvheadend tussen je Tailscale-apparaten",
                                   app.ts_find, "zoeken…" if app.ts_finding else ""))
            onderweg.append(info("Nu verbonden via", {"onderweg": "Tailscale (onderweg)", "thuis": "thuisnetwerk"}
                                 .get(app.route, "thuisnetwerk") if app.server_status.startswith("verbonden") else "–",
                                 "Thuis gaat het altijd rechtstreeks; Tailscale alleen als thuis niet lukt"))
            onderweg.append(info("Koppeling verloopt", onderweg_mod.expiry_label(ts),
                                 "Zet 'key expiry' uit voor deze Wyse op login.tailscale.com"))
            onderweg.append(action("ts_unlink", "Ontkoppelen", "Druk twee keer op OK om te bevestigen", app.ts_unlink))
        else:
            onderweg.append(action("ts_link", "Koppelen", "Toont een QR-code; scan die met je telefoon", app.ts_link))
    else:
        onderweg.append(info("Installeren", "werk Wysevision bij", "Tailscale komt mee met de volgende update"))

    up = update_status()
    youtube = [
        choice("yt_quality", "Kwaliteit", "720p start sneller, 1080p is scherper",
               [(720, "720p"), (1080, "1080p")], st["yt_quality"], s("yt_quality")),
        info("Rekenhulp", "Deno (snel)" if apps.js_runtime().startswith("deno") else "QuickJS (traag)",
             "Lost de puzzel van YouTube op; Deno wordt bij de update geïnstalleerd"),
    ]
    from . import twitch as tw
    twitch = [
        choice("tw_quality", "Kwaliteit", "720p is lichter voor de Wyse; 1080p60 is scherper maar zwaarder",
               [(480, "480p"), (720, "720p"), (1080, "1080p")], st["tw_quality"], s("tw_quality")),
        choice("tw_chat", "Chat naast het beeld", "Anoniem meelezen; tijdens het kijken zet ◀ ▶ de chat aan of uit",
               ONOFF, st["tw_chat"], s("tw_chat")),
        choice("tw_notify", "Melding als een kanaal live gaat", "Wysevision kijkt elke 5 minuten naar je gevolgde kanalen",
               ONOFF, st["tw_notify"], s("tw_notify")),
        info("Gevolgde kanalen", str(len(app.tw_follow)), "Volgen en ontvolgen met groen in de Twitch-app"),
        info("Twitch-sleutel", "ingevuld" if app.tw_api() else "niet ingevuld",
             "Nodig voor Populair, Categorieën en zoeken; zet hem in " + tw.KEYFILE),
    ]
    n_tmdb, b_tmdb = app.tmdb_usage()
    tmdb_items = [
        choice("tmdb", "Plaatjes van TMDB", "Als de gids er geen heeft · stuurt de titel naar TMDB",
               ONOFF, st["tmdb"], lambda v: app.set_tmdb(v)),
        action("tmdb_key", "TMDB-sleutel", "Gratis op themoviedb.org · typen kan met je telefoon",
               lambda: app.open_tmdb_key_input(), "ingevuld" if st["tmdb_key"] else "niet ingevuld"),
        action("tmdb_test", "Sleutel testen", "Kijkt of TMDB de sleutel accepteert",
               lambda: app.tmdb_test(), ""),
        action("tmdb_ep_format", "Notatie seizoen en aflevering",
               "Automatisch, of een eigen notatie met {S} en {E}",
               lambda: app.open_field_input("tmdb_ep_format"), st["tmdb_ep_format"] or "automatisch"),
    ]
    ex = app.tmdb_ep_example()
    if ex:
        tmdb_items.append(info("Voorbeeld uit je gids", f"{ex[0][:30]}  →  {ex[1]}",
                               "Zo leest de Wyse seizoen en aflevering in jouw gids"))
    tmdb_items += [
        info("Opgeslagen", f"{n_tmdb} programma's · {b_tmdb / 1e6:.1f} MB".replace(".", ","),
             "Na 14 dagen weg, opnames blijven · max. 50 MB"),
        action("tmdb_clear", "Opgeslagen plaatjes wissen", "Alles van TMDB van deze Wyse verwijderen",
               lambda: app.tmdb_clear(), ""),
        info("Gebruikt de TMDB API", "TMDB", "Niet goedgekeurd of gecertificeerd door TMDB"),
    ]
    jf_items = [
        info("Server", st["jf_server"].replace("http://", "").replace("https://", "") or "nog niet gekozen"),
        info("Ingelogd als", st["jf_user"] if st["jf_token"] else "niet ingelogd"),
        action("jf_server", "Server kiezen", "Een andere Jellyfin-server: adres invullen",
               lambda: app.open_field_input("jf_server"), ""),
        action("jf_open", "Jellyfin openen", "Ook te vinden onder Apps", lambda: app.open_jellyfin(), ""),
    ]
    if st["jf_token"]:
        jf_items.append(action("jf_logout", "Uitloggen", "Deze Wyse afmelden bij de server",
                               lambda: app.jf_logout(), ""))
    cd_state = {"nodrive": "geen cd-speler gevonden", "none": "geen schijf", "open": "lade open",
                "busy": "schijf wordt gelezen…", "data": "geen audio-cd", "audio": "audio-cd"}
    cd_items = [
        info("Cd-speler", cd_state.get(app.cd["status"], app.cd["status"]),
             app.cd["drive"] or "Sluit een USB-cd- of dvd-speler aan"),
        choice("cd_lookup", "Titels opzoeken", "Album, nummers en hoes bij MusicBrainz; anders de CD-Text van de schijf",
               ONOFF, st["cd_lookup"], s("cd_lookup")),
        action("cd_open", "Cd-speler openen", "Ook te vinden onder Apps", lambda: app.open_cd(), ""),
    ]
    state_nl = {"uit": "uit", "onvolledig": "server of topic ontbreekt", "verbinden": "verbinden…",
                "ok": "verbonden", "down": "geen verbinding", "auth": "toegang geweigerd"}
    ntfy_items = [
        choice("ntfy", "Meldingen van ntfy", "Berichten van je ntfy-topics in beeld · iedereen die kijkt ziet ze",
               ONOFF, st["ntfy"], lambda v: app.ntfy_set("ntfy", v)),
        info("Verbinding", state_nl.get(app.ntfy_state, app.ntfy_state)),
        action("ntfy_server", "Server", "ntfy.sh of je eigen server",
               lambda: app.open_field_input("ntfy_server"), st["ntfy_server"].replace("https://", "")),
        action("ntfy_topics", "Topics", "Een of meer, gescheiden door komma's · bijvoorbeeld deurbel, huis",
               lambda: app.open_field_input("ntfy_topics"), st["ntfy_topics"] or "geen"),
        action("ntfy_token", "Toegangstoken", "Alleen nodig bij een beveiligde server of topic",
               lambda: app.open_field_input("ntfy_token"), "ingevuld" if st["ntfy_token"] else "geen"),
        choice("ntfy_min_watch", "Tijdens het kijken", "Welke meldingen over het beeld mogen komen",
               [(1, "alles"), (2, "vanaf prioriteit 2"), (3, "vanaf prioriteit 3"), (4, "alleen hoog en dringend"),
                (5, "alleen dringend")], st["ntfy_min_watch"], lambda v: app.ntfy_set("ntfy_min_watch", v)),
        choice("ntfy_quiet", "Stille uren", "Dan komen alleen dringende meldingen (prioriteit 5) door",
               [("uit", "uit"), ("22-07", "22:00–07:00"), ("23-07", "23:00–07:00"), ("00-08", "00:00–08:00")],
               st["ntfy_quiet"], lambda v: app.ntfy_set("ntfy_quiet", v)),
        choice("ntfy_pause", "Pauzeren bij dringend", "Bij prioriteit 5 pauzeert het beeld tot je OK of Terug drukt",
               ONOFF, st["ntfy_pause"], lambda v: app.ntfy_set("ntfy_pause", v)),
        action("ntfy_test", "Testmelding", "Laat zien hoe een belangrijke melding eruitziet",
               lambda: app.ntfy_test(), ""),
    ]
    from . import spotify as sp
    if sp.installed():
        spot = [
            choice("spotify", "Spotify Connect", "Wysevision verschijnt als speaker in de Spotify-app (Premium nodig)",
                   ONOFF, st["spotify"], lambda v: (app.change_setting("spotify", v), sp.service("on" if v else "off"))),
            choice("spotify_name", "Naam in Spotify", "Zo heet de Wyse in de lijst met apparaten",
                   [(n, n) for n in sp.NAMES] + ([] if st["spotify_name"] in sp.NAMES
                                                 else [(st["spotify_name"], st["spotify_name"])]), st["spotify_name"],
                   lambda v: (app.change_setting("spotify_name", v), sp.set_device_name(v))),
            choice("spotify_switch", "Als iemand Spotify start", "Meteen overschakelen, of eerst vragen",
                   [("auto", "Meteen overschakelen"), ("ask", "Eerst vragen")], st["spotify_switch"],
                   s("spotify_switch")),
            info("Status", sp_status(app, st), sp_detail(app)),
            action("spotify_restart", "Opnieuw starten", "Spotify-dienst herstarten",
                   lambda: (sp.service("restart"), app.flash("Spotify wordt herstart", seconds=2)), ""),
        ]
    else:
        spot = [info("Spotify Connect", "nog niet geïnstalleerd", "Werk Wysevision bij om Spotify te gebruiken")]

    from .screensaver import STYLES, NIGHT_STYLES
    schermbev = [
        choice("ss", "Schermbeveiliging", "Bij radio, Spotify, AirPlay en cd, als je even niets indrukt",
               ONOFF, st["ss"], s("ss")),
        choice("ss_after", "Na", "Hoe lang er niets ingedrukt is",
               [(2, "2 minuten"), (5, "5 minuten"), (10, "10 minuten"), (20, "20 minuten")], st["ss_after"],
               s("ss_after")),
        choice("ss_style", "Stijl", "Zwevende hoes, grote klok of bijna zwart", STYLES, st["ss_style"], s("ss_style")),
        choice("ss_night", "'s Avonds donkerder", "Vanaf dit tijdstip de avondstijl, tot 7:00",
               [(None, "Uit"), (22, "Vanaf 22:00"), (23, "Vanaf 23:00"), (0, "Vanaf 00:00")], st["ss_night"],
               s("ss_night")),
        choice("ss_night_style", "Avondstijl", "Wat je 's avonds ziet", NIGHT_STYLES, st["ss_night_style"],
               s("ss_night_style")),
        choice("ss_song", "Nieuw nummer tonen", "Titel en hoes een paar seconden in beeld", ONOFF, st["ss_song"],
               s("ss_song")),
        action("ss_try", "Nu bekijken", "Laat de gekozen stijl meteen zien; een toets maakt weer wakker",
               app.ss_try, ""),
    ]
    from .weather import AREAS
    weer = [
        choice("weather_area", "Weerwaarschuwingen", "Van het KNMI, op het startscherm. Kies je provincie",
               [("", "Uit")] + AREAS, st["weather_area"],
               lambda v: (app.change_setting("weather_area", v), setattr(app, "wx_next", 0))),
    ]
    if st["weather_area"]:
        n = len(app.weather_now())
        weer += [
            choice("weather_min", "Tonen vanaf", "Welke codes je op het startscherm ziet",
                   [("geel", "Code geel"), ("oranje", "Code oranje"), ("rood", "Alleen code rood")],
                   st["weather_min"], s("weather_min")),
            info("Nu", app.wx_error or ("Geen waarschuwingen" if not n else
                                        "1 waarschuwing" if n == 1 else f"{n} waarschuwingen"),
                 "Bron: KNMI via MeteoAlarm, elke 10 minuten"),
        ]
    weer.append(action("weather_demo", "Proefwaarschuwing tonen",
                       "Twee minuten op het startscherm, om te zien hoe het eruitziet", app.weather_demo, ""))
    from . import airplay as apl
    if apl.installed():
        ver, ap2 = apl.version()
        ap_items = [
            choice("airplay", "AirPlay", "Wysevision verschijnt als speaker op je iPhone, iPad of Mac",
                   ONOFF, st["airplay"], lambda v: (app.change_setting("airplay", v), apl.service("on" if v else "off"),
                                                    app.start_airplay_reader() if v else None)),
            choice("airplay_name", "Naam in AirPlay", "Zo heet de Wyse in het AirPlay-menu",
                   [(n, n) for n in sp.NAMES] + ([] if st["airplay_name"] in sp.NAMES
                                                 else [(st["airplay_name"], st["airplay_name"])]), st["airplay_name"],
                   lambda v: (app.change_setting("airplay_name", v), apl.set_device_name(v))),
            choice("airplay_switch", "Als iemand AirPlay start", "Meteen overschakelen, of eerst vragen",
                   [("auto", "Meteen overschakelen"), ("ask", "Eerst vragen")], st["airplay_switch"],
                   s("airplay_switch")),
            choice("airplay_volume", "Volume van de iPhone",
                   "Volgen: de schuif op je iPhone telt mee · Negeren: altijd vol, je regelt het met de afstandsbediening",
                   [("volgen", "Volgen"), ("negeren", "Negeren")], st["airplay_volume"],
                   lambda v: (app.change_setting("airplay_volume", v),
                              apl.set_device_name(st["airplay_name"], v == "negeren"))),
            info("Status", app.ap_status(),
                 ("AirPlay 2: ongeveer een halve seconde vertraging" if ap2
                  else "AirPlay (klassiek): ongeveer twee seconden vertraging") + (f" · Shairport Sync {ver}" if ver else "")),
            action("airplay_restart", "Opnieuw starten", "AirPlay-dienst herstarten",
                   lambda: (apl.service("restart"), app.flash("AirPlay wordt herstart", seconds=2)), ""),
        ]
    else:
        ap_items = [info("AirPlay", "nog niet geïnstalleerd", "Werk Wysevision bij om AirPlay te gebruiken")]

    meldingen = [
        choice("notify_rec", "Opnames", "Gestart, klaar, mislukt en nieuwe afleveringen van series",
               ONOFF, st["notify_rec"], s("notify_rec")),
        choice("notify_disk", "Schijfruimte", "Waarschuwing als de schijf van de server bijna vol is",
               ONOFF, st["notify_disk"], s("notify_disk")),
        choice("notify_server", "Server", "Als tvheadend niet bereikbaar is, en weer terug",
               ONOFF, st["notify_server"], s("notify_server")),
        action("notify_test", "Testmelding", "OK om te zien hoe een melding eruitziet",
               lambda: app.notice("series", "Zo ziet een melding eruit", "Wysevision · testmelding"), ""),
    ]

    updates = [
        info("Versie", "Wysevision " + VERSION),
        info("Bron", (up.get("source") or default_source() or "niet ingesteld").replace("https://", ""),
             "Waar nieuwe versies vandaan komen"),
        info("Status", up.get("message") or "nog niet gecontroleerd"),
        info("Laatst gecontroleerd", up.get("checked") or "–"),
        choice("auto_update", "Automatisch bijwerken", "Elke nacht rond 04:30 zoeken en installeren",
               ONOFF, st["auto_update"], s("auto_update")),
        action("check_update", "Nu zoeken naar updates", "Installeert meteen als er een nieuwe versie is",
               app.check_update),
    ]

    from .eggs import EGGS
    geheim = [choice(key, label, desc, ONOFF, st[key], s(key)) for key, label, desc in EGGS]

    return [("Weergave", weergave), ("Schermbeveiliging", schermbev), ("Weer", weer), ("Beeld", beeld), ("Geluid", geluid), ("Kijken", kijken), ("Programma-info", tmdb_items),
            ("Zenders & gids", zenders), ("Tvheadend", tvh),
            ("Afstandsbediening", remote), ("Netwerk", netwerk), ("Onderweg", onderweg), ("YouTube", youtube), ("Twitch", twitch), ("Spotify", spot), ("AirPlay", ap_items), ("Meldingen", meldingen), ("ntfy", ntfy_items), ("Jellyfin", jf_items), ("Cd-speler", cd_items), ("Updates", updates), ("Systeem", systeem),
            ("Paaseitjes", geheim)]


def accent_choices(current):
    from .themes import THEMES
    out = list(ACCENTS)
    for t in THEMES.values():
        if t["accent"] not in [a for a, _ in out]:
            out.append((t["accent"], "Van thema " + t["name"]))
    if current not in [a for a, _ in out]:
        out.append((current, "Eigen kleur"))
    return out


def default_source():
    try:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return open(os.path.join(here, "UPDATE_SOURCE")).readline().strip()
    except OSError:
        return ""


STEP_NAMES = {"Pakketbronnen": "pakketlijsten ophalen", "Pakketten": "pakketten installeren (duurt het langst)",
              "Wifi": "wifi instellen", "YouTube": "YouTube-onderdelen installeren", "Gebruiker": "gebruiker instellen",
              "Opstartscherm": "opstartscherm bijwerken", "Programma": "programma kopiëren"}


@cached(5)
def update_status():
    try:
        with open(UPDATE_STATUS) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return {}
    if str(st.get("message", "")).startswith("Bezig"):
        # laten zien welke stap bezig is, uit het logboek
        try:
            with open(UPDATE_STATUS.replace("update.json", "update.log"), "rb") as f:
                f.seek(max(0, os.path.getsize(f.name) - 20000))
                lines = [l for l in f.read().decode(errors="replace").splitlines() if l.startswith("==> ")]
            if lines:
                step = lines[-1][4:].strip()
                name = next((v for k, v in STEP_NAMES.items() if step.startswith(k)), step[:40].lower())
                st["message"] = "Bezig: " + name
                started = os.path.getmtime(UPDATE_STATUS)
                st["message"] += f" ({int((time.time() - started) // 60)} min)"
        except OSError:
            pass
    return st


@cached(5)
def disk_free():
    try:
        st = os.statvfs(os.path.expanduser("~"))
        return f"{st.f_bavail * st.f_frsize / 1e9:.1f} GB"
    except OSError:
        return "onbekend"


def default_keys_for(action_):
    return [k for k, a in DEFAULT_MAP.items() if a == action_]
