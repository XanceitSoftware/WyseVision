"""Audio-uitgang: de tv (via DisplayPort), koptelefoon of een USB-geluidskaart, met insteken en uittrekken.

De Wyse 3040 heeft twee DisplayPort-uitgangen; de geluidschip noemt die (zoals bij Intel gebruikelijk)
"HDMI 0/1/2". Welke er echt een scherm heeft, staat in de ELD-bestanden van de kaart.

mpv ziet een USB-kaart die je later insteekt niet altijd, dus Wysevision kijkt zelf elke paar seconden
in /proc/asound. Keuzes in Instellingen → Geluid → Audio-uitgang:
  auto  = zoals altijd: de tv
  usb   = een USB-geluidskaart als die er is, anders de tv
  <apparaat> = een vaste uitgang; is die weg, dan valt het geluid terug op de tv in plaats van stil te vallen.
"""
import os
import re

ROOT = "/proc/asound"
SCAN_EVERY = 3.0


def scan(root=ROOT):
    """Geluidskaarten met hun afspeel-apparaten:
    [{"index": 1, "id": "Device", "name": "USB Audio Device", "usb": True, "pcms": [(0, "USB Audio")]}]"""
    cards = {}
    try:
        with open(os.path.join(root, "cards")) as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    for i, line in enumerate(lines):
        m = re.match(r"\s*(\d+)\s+\[(\S+)\s*\]:\s*(\S+)\s+-\s+(.*)", line)
        if not m:
            continue
        idx, cid, driver, short = int(m.group(1)), m.group(2), m.group(3), m.group(4).strip()
        cards[idx] = {"index": idx, "id": cid, "name": short, "driver": driver,
                      "usb": "usb" in driver.lower(), "pcms": [], "elds": read_elds(root, idx)}
    try:
        with open(os.path.join(root, "pcm")) as f:
            for line in f:
                m = re.match(r"(\d+)-(\d+):\s*([^:]*):[^:]*:(.*)", line)
                if m and "playback" in m.group(4) and int(m.group(1)) in cards:
                    cards[int(m.group(1))]["pcms"].append((int(m.group(2)), m.group(3).strip()))
    except OSError:
        pass
    return [cards[k] for k in sorted(cards)]


def read_elds(root, idx):
    """Per beeldscherm-uitgang: (aangesloten, naam van het scherm), in volgorde. [] als het niet te lezen is."""
    d = os.path.join(root, f"card{idx}")
    try:
        names = sorted(n for n in os.listdir(d) if n.startswith("eld#"))
    except OSError:
        return []
    out = []
    for n in names:
        present, mon = False, ""
        try:
            with open(os.path.join(d, n)) as f:
                for line in f:
                    k, _, v = line.partition("\t")
                    v = v.strip()
                    if k.strip() == "monitor_present":
                        present = v == "1"
                    elif k.strip() == "monitor_name":
                        mon = v
        except OSError:
            pass
        out.append((present, mon))
    return out


def kind_of(card, pcm_name=""):
    if card["usb"]:
        return "usb"
    txt = (pcm_name + " " + card["name"] + " " + card["id"]).lower()
    if "hdmi" in txt or "displayport" in txt or " dp" in txt:
        return "hdmi"
    return "analog"


def outputs(cards):
    """Uitgangen met een duidelijke naam: [(mpv-apparaat, naam, soort, kaart-id)]."""
    out = []
    for c in cards:
        for dev, pname in c["pcms"]:
            out.append((f"alsa/plughw:CARD={c['id']},DEV={dev}", c, dev, pname, kind_of(c, pname)))
    hdmis = [o for o in out if o[4] == "hdmi"]
    result = []
    for value, c, dev, pname, kind in out:
        if kind == "usb":
            n = len([o for o in out if o[1] is c])
            label = "USB: " + c["name"] + (f" ({dev + 1})" if n > 1 else "")
        elif kind == "hdmi":
            # beeldscherm-uitgang (DisplayPort); met de naam van het scherm als dat bekend is
            mine = [o for o in hdmis if o[1] is c]
            i = mine.index((value, c, dev, pname, kind))
            elds = c.get("elds") or []
            present, mon = elds[i] if i < len(elds) else (None, "")
            if present and mon:
                label = "Scherm: " + mon
            elif present:
                label = "Scherm-uitgang " + str(i + 1)
            elif elds:
                label = f"Scherm-uitgang {i + 1} (geen scherm)"
            else:
                label = "Scherm-uitgang" + (f" {i + 1}" if len(hdmis) > 1 else "")
        else:
            label = "Koptelefoon / analoog"
        result.append((value, label, kind, c["id"]))
    return result


def card_of(device):
    m = re.search(r"CARD=([^,]+)", device or "")
    return m.group(1) if m else None


def present(device, cards):
    """Is deze uitgang aangesloten? Apparaten zonder kaartnaam (pulse, pipewire) tellen als aanwezig."""
    cid = card_of(device)
    return cid is None or any(c["id"] == cid for c in cards)


class AudioOutMixin:
    def _init_audioout(self):
        self.snd_cards = scan()
        self.snd_next = 0.0
        self.snd_applied = None          # wat mpv nu als audio-device heeft

    def snd_usb(self):
        return [o for o in outputs(self.snd_cards) if o[2] == "usb"]

    def audio_target(self):
        """Het apparaat dat mpv nu moet gebruiken, afgeleid uit de instelling en wat er aangesloten is."""
        want = self.settings["audio_device"]
        if want == "usb":
            usb = self.snd_usb()
            return usb[0][0] if usb else "auto"
        if want == "auto" or not want:
            return "auto"
        return want if present(want, self.snd_cards) else "auto"

    def audio_label(self, device=None):
        device = self.audio_target() if device is None else device
        if device == "auto":
            return "Tv"
        for value, label, _, cid in outputs(self.snd_cards):
            if value == device or (card_of(device) == cid and card_of(device)):
                return label
        for d in self.audio_devices:
            if d.get("name") == device:
                return d.get("description") or device
        return device

    def apply_audio_device(self, announce=False):
        target = self.audio_target()
        if target == self.snd_applied:
            return
        old = self.snd_applied
        self.snd_applied = target
        if self.player:
            self.player.set("audio-device", target)
        if announce and old is not None:
            if target == "auto" and old != "auto":
                self.notice("sound", "Geluid via de tv", "De gekozen uitgang is er niet meer")
            else:
                self.notice("sound", "Geluid via " + self.audio_label(target), "")

    def audio_tick(self, t):
        if t < self.snd_next:
            return
        self.snd_next = t + SCAN_EVERY
        cards = scan()
        if [(c["id"], c["pcms"]) for c in cards] != [(c["id"], c["pcms"]) for c in self.snd_cards]:
            self.snd_cards = cards
            self.apply_audio_device(announce=True)
            self.dirty = True

    def audio_choices(self):
        """Keuzes voor Instellingen → Geluid → Audio-uitgang."""
        out = [("auto", "Automatisch (de tv)"), ("usb", "USB als die er is, anders de tv")]
        seen = set()
        for value, label, kind, _ in outputs(self.snd_cards):
            out.append((value, label))
            seen.add(value)
        want = self.settings["audio_device"]
        if want not in ("auto", "usb") and want not in seen:
            desc = next((d.get("description") for d in self.audio_devices if d.get("name") == want), None)
            out.append((want, (desc or want) + (" (niet aangesloten)" if not present(want, self.snd_cards) else "")))
        return out

    # snelmenu: TV of USB
    def qm_output_choices(self):
        return [("auto", "Tv"), ("usb", "USB")] if self.snd_usb() or self.settings["audio_device"] == "usb" else []
