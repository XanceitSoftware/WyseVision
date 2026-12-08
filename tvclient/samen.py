"""Samen met andere Wyses: meekijken met een andere kamer, en verder kijken waar je daar was."""
import socket
import time

from .house import House, room_name

HOUSE_REFRESH = 15          # seconden: zo vaak de strook in het startmenu bijwerken


def clock(seconds):
    seconds = int(seconds or 0)
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class SamenMixin:
    def _init_samen(self, saved):
        self.house = None
        self.house_list = []            # wat er in de andere kamers speelt (laatste antwoord)
        self.house_at = 0.0
        self.house_busy = False
        self.resume_t = dict(saved.get("resume_t", {}))      # uuid -> wanneer die plek is opgeslagen
        self.resume_from = {}                                  # uuid -> kamer waar je was
        self.rec_started = 0.0

    def _samen_state(self):
        return {"resume_t": {k: v for k, v in self.resume_t.items() if not k.startswith(("yt:", "tw:"))}}

    # == aan en uit ===========================================================================
    def house_apply(self):
        on = self.settings["share_house"]
        if on and not self.house:
            self.house = House(self.house_status, self.house_positions, self.house_on_pos, socket.gethostname())
            if not self.house.start():
                self.house = None
        elif not on and self.house:
            self.house.stop()
            self.house = None
            self.house_list = []

    # == wat andere Wyses van ons te zien krijgen (draait in de luister-thread) ==============
    def house_status(self):
        if self.standby:
            return {"kind": "standby"}
        rec = self.rec_play
        if rec:
            kind = rec.get("kind")
            if kind in ("youtube", "twitch"):
                return {"kind": kind, "title": str(rec.get("title", ""))}
            return {"kind": "rec", "uuid": rec.get("uuid"), "title": str(rec.get("title", "")),
                    "pos": int(self.pos or 0), "dur": int(self.duration or rec.get("duration") or 0)}
        c = self.chan(self.current) if self.current else None
        if not c:
            return {"kind": "none"}
        now = self.now_next(c.uuid)[0]
        return {"kind": "tv", "uuid": c.uuid, "channel": c.name, "number": c.number, "radio": bool(c.radio),
                "title": now.title if now else ""}

    def house_positions(self):
        out = {}
        for uuid, t in list(self.resume_t.items()):
            if uuid.startswith(("yt:", "tw:")):
                continue
            out[uuid] = [int(self.resume.get(uuid, -1)), t]      # -1: uitgekeken of weggehaald
        return out

    def house_on_pos(self, uuid, pos, t, room):
        self.events.put(("house-pos", (uuid, pos, t, room)))      # verder op de hoofdthread

    # == plekken in opnames ==================================================================
    def note_resume(self, uuid, pos):
        """Plek in een opname opgeslagen (pos None = uitgekeken): onthouden wanneer, en de anderen vertellen."""
        if not uuid or uuid.startswith(("yt:", "tw:")):
            return
        t = time.time()
        self.resume_t[uuid] = t
        if self.house:
            self.house.tell_pos(uuid, -1 if pos is None else int(pos), t)

    def merge_pos(self, uuid, pos, t, room=""):
        """Nieuwere plek van een andere Wyse overnemen. Geeft True als er iets veranderde."""
        if t <= self.resume_t.get(uuid, 0):
            return False
        self.resume_t[uuid] = t
        if pos < 0:
            self.resume.pop(uuid, None)
        else:
            self.resume[uuid] = pos
            if room:
                self.resume_from[uuid] = room
        return True

    def house_fetch_positions(self):
        if self.house:
            house = self.house
            self._bg(lambda: house.ask_positions(), "house-positions")

    def house_late_seek(self, uuid):
        """Kwam er net na het starten een nieuwere plek binnen? Dan daarheen springen."""
        rec = self.rec_play
        if not rec or rec.get("uuid") != uuid or time.time() - self.rec_started > 20:
            return
        pos = self.resume.get(uuid)
        if pos is None or abs(pos - (self.pos or 0)) < 30:
            return
        dur = self.duration or rec.get("duration") or 0
        if dur and pos > dur - 60:
            return
        if self.player:
            self.player.seek(pos, "absolute")
        room = self.resume_from.get(uuid, "")
        self.flash("Verder vanaf " + clock(pos), f"Waar je in de {room} was" if room else "",
                   color=self.painter_accent(), seconds=3)

    # == meekijken =============================================================================
    def house_refresh(self, force=False):
        if not self.house or self.house_busy:
            return
        if not force and time.time() - self.house_at < HOUSE_REFRESH:
            return
        self.house_busy = True
        house = self.house
        self._bg(lambda: house.ask_status(), "house-status")

    def house_cards(self):
        out = []
        for m in self.house_list[:4]:
            w = m.get("watch") or {}
            kind = w.get("kind")
            if kind == "tv":
                line = f"{w.get('number') or ''} {w.get('channel', '')}".strip()
                sub = w.get("title", "")
            elif kind == "rec":
                line = "Opname: " + w.get("title", "")
                sub = clock(w.get("pos")) + (f" van {clock(w.get('dur'))}" if w.get("dur") else "")
            elif kind in ("youtube", "twitch"):
                line = ("YouTube: " if kind == "youtube" else "Twitch: ") + w.get("title", "")
                sub = ""
            elif kind == "standby":
                line, sub = "Stand-by", ""
            else:
                line, sub = "Niets aan", ""
            out.append({"room": m.get("room", "?"), "line": line, "sub": sub, "uuid": w.get("uuid", ""),
                        "kind": kind, "can": kind in ("tv", "rec")})
        return out

    def house_take(self, idx):
        """Overnemen wat er in die kamer speelt."""
        cards = self.house_cards()
        if idx >= len(cards):
            return
        card, m = cards[idx], self.house_list[idx]
        w = m.get("watch") or {}
        if not card["can"]:
            self.flash(f"In de {card['room']} speelt niets om over te nemen", seconds=2.5)
            return
        self.close_overlay()
        if card["kind"] == "tv":
            if not self.chan(w.get("uuid")):
                self.flash("Die zender is hier niet bekend", seconds=2.5)
                return
            self.tune(w["uuid"])
            self.flash(f"Je kijkt mee met de {card['room']}", color=self.painter_accent(), seconds=2.5)
            return
        uuid, pos = w.get("uuid"), int(w.get("pos") or 0)
        self.resume[uuid] = pos
        self.resume_t[uuid] = time.time()
        self.resume_from[uuid] = card["room"]
        recs = (self.rec_data or {}).get("done") or []
        rec = next((r for r in recs if r.get("uuid") == uuid), None)
        if rec:
            self.play_recording(rec)
        else:
            self.flash("Opname ophalen…", seconds=2)
            self._bg(lambda: next((r for r in self.tvh.recordings() if r.get("uuid") == uuid), None), "house-rec")

    # == gebeurtenissen =========================================================================
    def handle_samen(self, kind, data):
        if kind == "house-status":
            self.house_busy = False
            self.house_at = time.time()
            self.house_list = data or []
            if self.overlay == "home":
                n = 8 + len(self.house_cards())
                self.home_sel = min(self.home_sel, n - 1)
            self.dirty = True
            return True
        if kind == "house-status-error":
            self.house_busy = False
            self.house_at = time.time()
            return True
        if kind == "house-pos":
            uuid, pos, t, room = data
            if self.merge_pos(uuid, pos, t, room):
                self._save_state()
                self.house_late_seek(uuid)
            return True
        if kind == "house-positions":
            changed = False
            for m in data or []:
                for uuid, (pos, t) in (m.get("items") or {}).items():
                    changed |= self.merge_pos(uuid, int(pos), float(t), m.get("room", ""))
            if changed:
                self._save_state()
                if self.rec_play:
                    self.house_late_seek(self.rec_play.get("uuid"))
                self.dirty = True
            return True
        if kind == "house-positions-error":
            return True
        if kind == "house-rec":
            if data:
                self.play_recording(data)
            else:
                self.flash("Die opname staat niet (meer) op de server", seconds=3)
            return True
        if kind == "house-rec-error":
            self.flash("Opname ophalen mislukt", str(data)[:80])
            return True
        return False

    def samen_tick(self, t):
        if self.overlay == "home" and self.house:
            self.house_refresh()


__all__ = ["SamenMixin", "room_name"]
