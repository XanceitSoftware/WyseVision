"""Back-up naar USB-stick en terugzetten: in Instellingen → Systeem, en in het welkomstscherm."""
import os
import socket
import time

from . import backup
from .house import room_name


def _version():
    try:
        from .settings import _read_version
        return _read_version()
    except Exception:
        return ""


class BackupMixin:
    def _init_backup(self):
        self.backup_busy = False
        self.restart_at = None
        self.restoring = False            # na terugzetten niets meer over de bestanden heen schrijven

    def backup_paths(self):
        return self.settings.path, os.path.join(self.state_dir, "state.json")

    def backup_manifest(self):
        host = socket.gethostname()
        return {"kind": "wysevision-backup", "version": _version(), "created": int(time.time()),
                "hostname": host, "room": self.settings["device_name"] or room_name(host)}

    # == maken ==================================================================================
    def backup_to_usb(self):
        if self.backup_busy:
            return
        self.backup_busy = True
        self._save_state()                 # favorieten enz. eerst op schijf
        sp, stp = self.backup_paths()
        man = self.backup_manifest()
        self.flash("Back-up maken…", "Laat de stick erin zitten", seconds=3)

        def job():
            return backup.with_stick(lambda folder, stick: (
                stick["label"], backup.write_to(folder, backup.make(sp, stp, man),
                                                backup.file_name(man["room"], man["created"]))))
        self._bg(job, "backup")

    # == terugzetten ============================================================================
    def restore_from_usb(self):
        if self.backup_busy:
            return
        self.backup_busy = True
        self.flash("USB-stick lezen…", seconds=2)
        self._bg(lambda: backup.with_stick(lambda folder, stick: (stick["label"], backup.list_folder(folder))),
                 "restore-list")

    def restore_apply(self, entry):
        """Back-up terugzetten; geeft True als het lukte. Daarna moet Wysevision opnieuw starten."""
        sp, stp = self.backup_paths()
        keep = {"device_name": self.settings["device_name"], "phone_token": self.settings["phone_token"]}
        try:
            backup.apply(entry["data"], sp, stp, keep)
        except (backup.BackupError, OSError, ValueError) as exc:
            self.flash("Terugzetten mislukt", str(exc)[:80], seconds=4)
            return False
        self.restoring = True
        try:                               # in het geheugen meteen de teruggezette instellingen
            import json
            with open(sp) as f:
                self.settings.data.update({k: v for k, v in json.load(f).items() if k in self.settings.data})
        except (OSError, ValueError):
            pass
        return True

    def _restore_pick(self, items, stick):
        choices = [(i, b["label"], f"Wysevision {b['manifest'].get('version', '?')}") for i, b in enumerate(items)]

        def picked(i):
            b = items[i]

            def sure(ans):
                if ans != "yes":
                    return
                if self.restore_apply(b):
                    self.flash("Back-up teruggezet", "Wysevision start opnieuw…", color=self.painter_accent(),
                               seconds=4)
                    self.restart_at = time.time() + 2.5
            self.open_picker("Deze back-up terugzetten?", b["label"] + " · alle instellingen worden vervangen",
                             [("yes", "Ja, terugzetten", "Wysevision start daarna opnieuw"),
                              ("no", "Annuleren", "")], sure, back="settings", sel=1)
        self.open_picker("Terugzetten van USB-stick", f"Back-ups op {stick}", choices, picked, back="settings")

    # == welkomstscherm ===========================================================================
    def setup_usb_probe(self):
        def probe():                       # stil: geen stick of geen back-up is gewoon "niets"
            if not backup.find_sticks():
                return None
            try:
                return backup.with_stick(lambda folder, stick: (stick["label"], backup.list_folder(folder)))
            except (backup.BackupError, OSError):
                return None
        self._bg(probe, "setup-usb")

    def setup_restore_items(self):
        su = self.su
        stick, items = su.get("usb") or ("", [])
        out = [{"label": b["label"], "sub": f"Wysevision {b['manifest'].get('version', '?')}", "action": ("restore", i)}
               for i, b in enumerate(items[:4])]
        out.append({"label": "Nee, opnieuw instellen", "sub": "", "action": ("skip", None)})
        return out

    def key_setup_restore(self, key):
        su = self.su
        items = self.setup_restore_items()
        if key in ("UP", "DOWN"):
            su["sel"] = (su["sel"] + (1 if key == "DOWN" else -1)) % len(items)
        elif key == "OK":
            act, val = items[su["sel"]]["action"]
            if act == "skip":
                self.start_scan()
                return
            stick, backups = su["usb"]
            if self.restore_apply(backups[val]):
                su["after"] = "restart"              # na de kamer opnieuw starten
                su.update(step="room", sel=0, msg="Back-up teruggezet. Nog één vraag:")
        elif key == "BACK":
            su.update(step="lang", sel=0)

    # == gebeurtenissen en tik =================================================================
    def handle_backup(self, kind, data):
        if kind == "backup":
            self.backup_busy = False
            stick, name = data
            self.flash(f"Back-up gemaakt op {stick}", f"{name} · de stick mag eruit", color=self.painter_accent(),
                       seconds=5)
            return True
        if kind in ("backup-error", "restore-list-error"):
            self.backup_busy = False
            if str(data) == "geen stick":
                self.flash("Geen USB-stick gevonden", "Steek een stick in de Wyse (FAT32, exFAT of NTFS)", seconds=4)
            else:
                self.flash("Back-up mislukt" if kind == "backup-error" else "Stick lezen mislukt", str(data)[:80],
                           seconds=4)
            return True
        if kind == "restore-list":
            self.backup_busy = False
            stick, items = data
            if not items:
                self.flash("Geen back-up op de stick", f"Wysevision zoekt in de map {backup.FOLDER}", seconds=4)
            else:
                self._restore_pick(items, stick)
            return True
        if kind == "setup-usb":
            su = getattr(self, "su", None)
            if su and su.get("first") and data and data[1]:
                su["usb"] = data
            return True
        if kind == "setup-usb-error":
            return True
        return False

    def backup_tick(self, t):
        if self.restart_at and t >= self.restart_at:
            self.restart_at = None
            self.restart_app()
