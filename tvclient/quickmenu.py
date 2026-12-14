"""Snelmenu (Opties-toets): audiotaal, ondertitels, beeld, slaaptimer, opnemen en favoriet."""
import math
import time

ASPECT_MODES = [("orig", "Origineel"), ("fill", "Vullen"), ("zoom", "Zoomen"), ("stretch", "Rekken")]
ASPECT_HINT = {"orig": "zoals uitgezonden", "fill": "scherm vol, randen vallen weg",
               "zoom": "voor 4:3 met balken", "stretch": "uitrekken tot schermvullend"}
SLEEP_CHOICES = [0, 15, 30, 60, 90, "prog"]
REC_CHOICES = [("one", "Dit programma"), ("series", "Hele serie"), ("manual", "Handmatig…")]
QM_ROWS = ["audio", "subs", "aspect", "sleep", "rec", "fav"]
LANGS = {"dut": "Nederlands", "nld": "Nederlands", "nl": "Nederlands", "eng": "Engels", "en": "Engels",
         "ger": "Duits", "deu": "Duits", "de": "Duits", "fre": "Frans", "fra": "Frans", "fr": "Frans",
         "fry": "Fries", "spa": "Spaans", "ita": "Italiaans", "tur": "Turks", "ara": "Arabisch",
         "nar": "Audiodescriptie", "qad": "Audiodescriptie", "qaa": "Originele taal", "mul": "Meertalig"}
CODECS = {"ac3": "AC-3", "eac3": "E-AC-3", "aac": "AAC", "aac_latm": "AAC", "mp2": "MPEG", "mp3": "MP3",
          "dts": "DTS", "opus": "Opus"}


def lang_label(t, n):
    if t is None:
        return "Uit"
    lang = (t.get("lang") or "").lower()
    if t.get("visual-impaired"):
        return "Audiodescriptie"
    return LANGS.get(lang) or (t.get("title") or "").strip()[:24] or (lang.upper() if lang else f"Spoor {n}")


class QuickMenuMixin:
    def open_quickmenu(self):
        if not self.current or self.svc != "tv":
            return
        self.close_overlay()
        self.mg = None
        self.until.pop("infobar", None)
        self.overlay = "quick"
        self.qm = {"row": 0, "rec": 0}

    # -- waarden --
    def _tracks(self, kind):
        return [t for t in self.tracks if t.get("type") == kind]

    def aspect_mode(self):
        return self.aspect_modes.get(self.current, "orig")

    def apply_aspect(self, mode=None):
        mode = mode or self.aspect_mode()
        if not self.player:
            return
        self.player.set("keepaspect", mode != "stretch")
        self.player.set("panscan", 1.0 if mode == "fill" else 0.0)
        self.player.set("video-zoom", round(math.log2(4 / 3), 3) if mode == "zoom" else 0.0)

    def sleep_value(self):
        if not self.sleep_at:
            return 0
        if getattr(self, "sleep_after_prog", False):
            return "prog"
        left = (self.sleep_at - time.time()) / 60
        return min(SLEEP_CHOICES[1:-1], key=lambda m: abs(m - left))

    def qm_keys(self):
        return [r[0] for r in self.qm_values()]

    def qm_values(self):
        """[(sleutel, label, waarde, toelichting, keuzes, huidige keuze-index)]"""
        rows = []
        audio = self._tracks("audio")
        cur = next((t for t in audio if t.get("id") == self.aid), audio[0] if audio else None)
        ch = {1: "Mono", 2: "2.0 · Stereo", 6: "5.1", 8: "7.1"}.get(self.audio_ch, "")
        codec = CODECS.get((cur or {}).get("codec", ""), "")
        out_choices = self.qm_output_choices()
        rows_after_audio = []
        if out_choices:
            want = self.settings["audio_device"]
            sel = 1 if want == "usb" or (want not in ("auto",) and self.audio_target() != "auto") else 0
            rows_after_audio.append(("output", "Geluid via", self.audio_label(), "",
                                     [lab for _, lab in out_choices], sel))
        rows.append(("audio", "Audiotaal", lang_label(cur, 1) if cur else "Geen geluid",
                     " · ".join(x for x in (ch, codec) if x),
                     [lang_label(t, i + 1) for i, t in enumerate(audio)], audio.index(cur) if cur in audio else 0))
        rows += rows_after_audio
        subs = self._tracks("sub")
        cur_s = next((t for t in subs if t.get("id") == self.sid), None)
        opts = ["Uit"] + [lang_label(t, i + 1) + (" (TXT)" if t.get("codec") == "dvb_teletext" else "")
                          for i, t in enumerate(subs)]
        hint = "via teletekst" if cur_s and (cur_s.get("codec") == "dvb_teletext") else \
            ("niet beschikbaar op deze zender" if not subs else "")
        rows.append(("subs", "Ondertitels", lang_label(cur_s, 1) if cur_s else "Uit", hint, opts,
                     subs.index(cur_s) + 1 if cur_s else 0))
        am = self.aspect_mode()
        idx = [m for m, _ in ASPECT_MODES].index(am)
        rows.append(("aspect", "Beeld", ASPECT_MODES[idx][1], ASPECT_HINT[am], [n for _, n in ASPECT_MODES], idx))
        sv = self.sleep_value()
        labels = ["Uit", "15 min", "30 min", "60 min", "90 min", "Na dit programma"]
        hint = ""
        if self.sleep_at:
            hint = "stand-by om " + time.strftime("%H:%M", time.localtime(self.sleep_at))
        rows.append(("sleep", "Slaaptimer", labels[SLEEP_CHOICES.index(sv)], hint, labels, SLEEP_CHOICES.index(sv)))
        now, _ = self.now_next(self.current)
        planned = bool(now and now.id in self.planned)
        if self.current_recording():
            rec_label = "Neemt nu op · OK = stoppen"
        else:
            rec_label = "Wordt opgenomen" if planned else REC_CHOICES[self.qm["rec"]][1]
        rows.append(("rec", "Opnemen", rec_label, now.title if now else "geen programma-informatie",
                     [n for _, n in REC_CHOICES], self.qm["rec"]))
        c = self.chan(self.current)
        fav = self.current in self.favs
        rows.append(("fav", "Favoriet", f"{c.name} staat erin" if fav else "Toevoegen aan favorieten",
                     "OK om weg te halen" if fav else "", [], 0))
        if self.sig_wanted():
            m = self.sig
            if not m:
                val = "Wordt gemeten…"
            elif m["level"] is None:
                val = "Via internet" + (" · haperingen" if m["cc_min"] else "")
            else:
                from .sigmeter import VERDICTS
                val = f"{VERDICTS[m['level']][0]} · {m['score']}%"
            rows.append(("signal", "Signaal", val, "OK voor details", [], 0))
        return rows

    # -- toetsen --
    def key_quick(self, key):
        qm = self.qm
        if key in ("BACK", "OPTIONS"):
            self.close_overlay()
            return
        if key == "UP":
            qm["row"] = (qm["row"] - 1) % len(self.qm_keys())
        elif key == "DOWN":
            qm["row"] = (qm["row"] + 1) % len(self.qm_keys())
        elif key in ("LEFT", "RIGHT"):
            self.qm_change(self.qm_keys()[qm["row"]], 1 if key == "RIGHT" else -1)
        elif key == "OK":
            row = self.qm_keys()[qm["row"]]
            if row == "signal":
                return self.open_signal()
            if row == "rec":
                now, _ = self.now_next(self.current)
                if self.current_recording():
                    self.rec_stop_key()                  # loopt al: OK (twee keer) stopt de opname
                elif qm["rec"] == 2 or not now:
                    self.open_mrec(self.current, event=now)
                elif qm["rec"] == 1:
                    self.record_series(now)
                else:
                    self.record(now)
            elif row == "fav":
                u = self.current
                self.favs.symmetric_difference_update({u})
                self._save_state()
            else:
                self.qm_change(row, 1)
        elif key in ("CHUP", "CHDN"):
            self.close_overlay()
            self.zap(1 if key == "CHUP" else -1)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        self.dirty = True

    def qm_change(self, row, step):
        if row == "output":
            vals = [v for v, _ in self.qm_output_choices()]
            if vals:
                cur = 1 if self.settings["audio_device"] == "usb" else 0
                self.change_setting("audio_device", vals[(cur + step) % len(vals)])
            return
        if row == "audio":
            audio = self._tracks("audio")
            if len(audio) > 1:
                ids = [t["id"] for t in audio]
                i = ids.index(self.aid) if self.aid in ids else 0
                self.player_set("aid", ids[(i + step) % len(ids)])
        elif row == "subs":
            ids = ["no"] + [t["id"] for t in self._tracks("sub")]
            if len(ids) > 1:
                cur = self.sid if self.sid not in (None, False) else "no"
                i = ids.index(cur) if cur in ids else 0
                self.player_set("sid", ids[(i + step) % len(ids)])
        elif row == "aspect":
            modes = [m for m, _ in ASPECT_MODES]
            m = modes[(modes.index(self.aspect_mode()) + step) % len(modes)]
            if m == "orig":
                self.aspect_modes.pop(self.current, None)
            else:
                self.aspect_modes[self.current] = m      # per zender onthouden
            self.apply_aspect(m)
            self._save_state()
        elif row == "sleep":
            i = (SLEEP_CHOICES.index(self.sleep_value()) + step) % len(SLEEP_CHOICES)
            v = SLEEP_CHOICES[i]
            self.sleep_after_prog = v == "prog"
            if v == "prog":
                now, _ = self.now_next(self.current)
                mins = max(1, math.ceil((now.stop - time.time()) / 60) + 1) if now else 60
                self.settings.data["sleep"] = mins
                self.sleep_at = time.time() + mins * 60
            else:
                self.settings.data["sleep"] = v
                self.sleep_at = time.time() + v * 60 if v else None
        elif row == "rec":
            self.qm["rec"] = (self.qm["rec"] + step) % len(REC_CHOICES)

    def _vm_quick(self, t):
        c = self.chan(self.current)
        now, _ = self.now_next(self.current, t)
        rows = []
        for i, (key, label, value, hint, choices, ci) in enumerate(self.qm_values()):
            rows.append({"key": key, "label": label, "value": value, "hint": hint, "sel": i == self.qm["row"],
                         "choices": choices, "ci": ci, "fav": key == "fav" and self.current in self.favs,
                         "rec_on": key == "rec" and bool(now and now.id in self.planned)})
        return {"uuid": c.uuid if c else "", "name": c.name if c else "", "now": now.title if now else "",
                "rows": rows}
