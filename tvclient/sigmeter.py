"""Signaalsterkte van de zender waar je naar kijkt, uit tvheadend (/api/status/inputs).

Streepjes in het bronlabel van de infobalk, een waarschuwing bij een zwak signaal, en een paneel met de
details (via het snelmenu, of een lange druk die je zelf instelt). Alleen tuners (kabel, antenne, satelliet)
geven een signaal; bij IPTV laten we bitrate en haperingen zien.
"""
import time
from collections import deque

POLL_FAST = 2        # s, als de infobalk of het paneel open is
POLL_SLOW = 10       # s, anders (genoeg om een zwak signaal op te merken)
HISTORY = 60         # metingen in het lijntje (2 minuten bij 2 s)
WARN_AFTER = 3       # zoveel zwakke metingen op rij voor een waarschuwing
WARN_AGAIN = 15 * 60  # zelfde zender niet vaker dan eens per kwartier waarschuwen

# kwaliteit (SNR in dB) per soort ontvangst: (ondergrens, ruim voldoende)
SNR_RANGE = {"DVB-C": (24.0, 34.0), "DVB-T": (16.0, 26.0), "DVB-S": (6.0, 14.0), "ATSC": (16.0, 26.0)}

VERDICTS = {
    4: ("Uitstekend", "Niets aan doen: dit is een sterk, schoon signaal."),
    3: ("Goed", "Prima om naar te kijken."),
    2: ("Matig", "Het beeld kan af en toe haperen."),
    1: ("Zwak", "Het beeld hapert waarschijnlijk. Kijk of de kabel goed vastzit, of richt de antenne beter."),
}


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def system_of(name):
    """DVB-C, DVB-T, DVB-S of '' uit de naam van een tuneringang, zoals 'TBS 6281 #0 : DVB-T #0'."""
    up = (name or "").upper().replace("DVB-T2", "DVB-T").replace("DVB-S2", "DVB-S")
    for s in ("DVB-C", "DVB-T", "DVB-S", "ATSC"):
        if s in up:
            return s
    return ""


def measure(entry):
    """Eén ingang uit /api/status/inputs omzetten naar gewone getallen.

    tvheadend geeft signaal en SNR met een schaal: 0 = onbekend, 1 = relatief (0..65535), 2 = in 0,001 dB(m).
    """
    sys_ = system_of(entry.get("input"))
    out = {"input": entry.get("input") or "", "stream": entry.get("stream") or "", "system": sys_,
           "strength": None, "snr_db": None, "quality": None, "bps": int(entry.get("bps") or 0),
           "unc": int(entry.get("unc") or 0), "ber": int(entry.get("ber") or 0),
           "te": int(entry.get("te") or 0), "cc": int(entry.get("cc") or 0)}
    sig, ss = entry.get("signal"), int(entry.get("signal_scale") or 0)
    if sig is not None and ss == 1:
        out["strength"] = round(_clamp(sig / 65535) * 100)
    elif sig is not None and ss == 2:
        out["strength"] = round(_clamp((sig / 1000 + 85) / 50) * 100)      # -85 dBm = 0 %, -35 dBm = 100 %
    snr, ns = entry.get("snr"), int(entry.get("snr_scale") or 0)
    if snr is not None and ns == 1:
        out["quality"] = round(_clamp(snr / 65535) * 100)
    elif snr is not None and ns == 2:
        db = snr / 1000
        out["snr_db"] = round(db, 1)
        lo, good = SNR_RANGE.get(sys_, (14.0, 28.0))
        out["quality"] = round(_clamp((db - lo) / (good - lo)) * 100)
    return out


def score(m):
    """0..100: vooral de kwaliteit (SNR), anders de sterkte. None als er niets te meten valt (IPTV)."""
    if m.get("quality") is not None and m.get("strength") is not None:
        return round(0.75 * m["quality"] + 0.25 * m["strength"])
    if m.get("quality") is not None:
        return m["quality"]
    return m.get("strength")


def level(sc, unc_recent=0):
    """1..4 streepjes. Onherstelbare fouten in de laatste minuut houden het op hooguit 'matig'."""
    if sc is None:
        return None
    lv = 4 if sc >= 75 else 3 if sc >= 55 else 2 if sc >= 35 else 1
    if unc_recent > 50:
        lv = 1
    elif unc_recent > 0:
        lv = min(lv, 2)
    return lv


def pick_input(subs, inputs, channel_name):
    """Welke tuneringang speelt deze zender? Via de abonnementen van tvheadend: 'Netwerk/Mux/Service'."""
    sub = next((s for s in subs if s.get("channel") == channel_name and s.get("service")), None)
    if not sub:
        return None, None
    parts = [p.strip() for p in sub["service"].split("/")]
    net = parts[0] if parts else ""
    mux = parts[1] if len(parts) > 2 else ""
    busy = [e for e in inputs if int(e.get("subs") or 0) > 0]
    entry = None
    if mux:
        entry = next((e for e in busy if mux in (e.get("stream") or "")), None)
    if entry is None and len(busy) == 1:
        entry = busy[0]
    return sub, entry if entry is not None else None


class SignalMixin:
    def _init_signal(self):
        self.sig = None              # laatste meting (dict) voor de huidige zender
        self.sig_uuid = None
        self.sig_next = 0.0
        self.sig_busy = False
        self.sig_hist = deque(maxlen=HISTORY)    # (tijd, score, onherstelbaar erbij)
        self.sig_errs = deque(maxlen=40)          # (tijd, unc, te, cc) om fouten per minuut te tellen
        self.sig_weak = 0
        self.sig_warned = {}

    def sig_wanted(self):
        return (self.settings["signal"] and self.current and not self.rec_play and not self.standby
                and self.svc in ("tv", "radio") and not getattr(self, "sp_on", False)
                and not getattr(self, "ap_on", False) and not getattr(self, "cd_on", False)
                and not getattr(self, "ir_on", False) and self.tvh is not None)

    def signal_tick(self, t):
        if not self.sig_wanted():
            if self.sig is not None:
                self.sig, self.sig_uuid = None, None
                self.dirty = True
            if self.overlay == "signal":
                self.close_overlay()
            return
        if self.current != self.sig_uuid:                       # andere zender: opnieuw beginnen
            self.sig, self.sig_uuid, self.sig_weak = None, self.current, 0
            self.sig_hist.clear()
            self.sig_errs.clear()
            self.sig_next = t + 1.5                               # even laten afstemmen
        fast = self.overlay == "signal" or self.visible("infobar")
        if self.sig_busy or t < self.sig_next:
            if fast and self.sig_next - t > POLL_FAST:
                self.sig_next = t + POLL_FAST
            return
        self.sig_busy = True
        self.sig_next = t + (POLL_FAST if fast else POLL_SLOW)
        c = self.chan(self.current)
        if not c:
            self.sig_busy = False
            return
        uuid, name = c.uuid, c.name
        self._bg(lambda: (uuid, self.tvh.signal_status(name)), "signal")

    def handle_signal(self, kind, data):
        if kind == "signal-error":
            self.sig_busy = False
            return True
        if kind != "signal":
            return False
        self.sig_busy = False
        uuid, raw = data
        if uuid != self.current or not raw:
            return True
        t = time.time()
        sub, entry = raw.get("sub") or {}, raw.get("input")
        m = measure(entry) if entry else {"input": "", "stream": "", "system": "", "strength": None,
                                           "snr_db": None, "quality": None, "bps": 0, "unc": 0, "ber": 0,
                                           "te": 0, "cc": 0}
        if not m["bps"] and sub.get("in"):
            m["bps"] = int(sub.get("in") or 0) * 1000             # kb/s van het abonnement
        m["sub_errors"] = int(sub.get("errors") or 0)
        m["net"], m["mux"] = raw.get("net") or "", raw.get("mux") or ""
        # fouten in de laatste minuut: de tellers van tvheadend lopen op, dus het verschil
        self.sig_errs.append((t, m["unc"], m["te"] + m["cc"], m["sub_errors"]))
        old = next((e for e in self.sig_errs if t - e[0] <= 62), self.sig_errs[0])
        def delta(i):
            d = self.sig_errs[-1][i] - old[i]
            return d if d >= 0 else self.sig_errs[-1][i]          # teller opnieuw begonnen
        m["unc_min"], m["cc_min"], m["err_min"] = delta(1), delta(2), delta(3)
        sc = score(m)
        m["score"] = sc
        m["level"] = level(sc, m["unc_min"])
        self.sig = m
        self.sig_hist.append((t, sc))
        self.dirty = True
        self.sig_check_weak(t, m)
        return True

    def sig_check_weak(self, t, m):
        weak = (m["level"] is not None and m["level"] <= 1) or m["unc_min"] > 50 \
            or (m["level"] is None and m["cc_min"] > 30)
        self.sig_weak = self.sig_weak + 1 if weak else 0
        if not weak or self.sig_weak < WARN_AFTER or not self.settings["signal_warn"]:
            return
        if t - self.sig_warned.get(self.current, 0) < WARN_AGAIN or self.overlay == "signal":
            return
        self.sig_warned[self.current] = t
        c = self.chan(self.current)
        self.notice("signal", "Zwak signaal op " + (c.name if c else "deze zender"),
                    "Hapert het beeld? Kijk in het snelmenu bij Signaal")

    def sig_badge(self):
        """(streepjes, percentage, kleurniveau) voor het bronlabel, of None."""
        m = self.sig
        if not m or not self.settings["signal"] or m.get("level") is None:
            return None
        return m["level"], (m["score"] if self.settings["signal_pct"] else None)

    # -- paneel --
    def open_signal(self):
        if not self.sig_wanted():
            return
        self.close_overlay()
        self.overlay = "signal"
        self.sig_next = 0
        self.dirty = True

    def key_signal(self, key):
        if key in ("BACK", "OK", "INFO", "SIGNAL"):
            self.close_overlay()
        elif key in ("CHUP", "CHDN", "UP", "DOWN"):
            self.zap(1 if key in ("CHUP", "UP") else -1)          # paneel blijft open: zenders vergelijken
            self.overlay = "signal"
            self.sig = None                                       # meteen "wordt gemeten", niet de vorige zender
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        elif key == "HOME":
            self.close_overlay()
            self.open_home()
        self.dirty = True

    def _vm_signal(self, t):
        c = self.chan(self.current)
        m = self.sig
        v = {"name": c.name if c else "", "ready": m is not None}
        if not m:
            return v
        src = getattr(self, "source", "") or m.get("net") or ""
        where = " · ".join(x for x in (src + (f" ({m['system']})" if m["system"] else ""), m["input"], m["mux"])
                           if x)
        lv = m["level"]
        if lv is None:
            verdict, desc = ("Goed", "Via internet: hier is geen antennesignaal om te meten.") if not m["cc_min"] \
                else ("Haperingen", "Via internet: er gingen stukjes verloren. Kijk naar je netwerk of wifi.")
        else:
            verdict, desc = VERDICTS[lv]
        rows = []
        if m["strength"] is not None:
            rows.append(("Sterkte", f"{m['strength']}%", m["strength"] / 100))
        if m["quality"] is not None:
            val = f"{m['snr_db']:.1f} dB".replace(".", ",") if m["snr_db"] is not None else f"{m['quality']}%"
            rows.append(("Kwaliteit (SNR)", val, m["quality"] / 100))
        if m["bps"]:
            mb = m["bps"] / 1e6
            rows.append(("Bitrate", f"{mb:.1f} Mbit/s".replace(".", ","), min(1.0, mb / 15)))
        total = m["unc_min"] + m["cc_min"]
        detail = f"Onherstelbaar {m['unc_min']} · Bitfouten {m['ber']} · Haperingen {m['cc_min']}"
        hist = [s for _, s in self.sig_hist if s is not None]
        return {**v, "where": where, "verdict": verdict, "desc": desc, "level": lv, "rows": rows,
                "errors": total, "detail": detail, "hist": hist[-HISTORY:]}
