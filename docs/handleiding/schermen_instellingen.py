"""Schermafbeeldingen van de instellingen (tabbladen) en Wat is er nieuw voor het boek.

    python3 docs/handleiding/schermen_instellingen.py      -> docs/handleiding/img/*.jpg
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import demo  # noqa: E402
from PIL import Image  # noqa: E402
from tvclient.ui import Painter  # noqa: E402

IMG = os.path.join(HERE, "img")


def jpg(app, p, name):
    tmp = tempfile.mkdtemp()
    demo.shot(app, p, name + ".png", tmp)
    Image.open(os.path.join(tmp, name + ".png")).convert("RGB").save(os.path.join(IMG, name + ".jpg"), quality=90)


def main():
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    app.settings.set("device_name", "Woonkamer")

    # 08: het tabblad Uiterlijk, op een regel met een schakelaar
    app.settings_goto("Weergave", "clock_always")
    jpg(app, p, "08-instellingen")

    # 10: Toetsen aanpassen
    app.settings_goto("Afstandsbediening", "learn-GUIDE")
    jpg(app, p, "10-instellingen-toetsen")

    # 10a: het tabblad Bediening
    app.settings.set("phone_remote", True)
    app.settings_goto("Afstandsbediening", "phone_remote")
    jpg(app, p, "10a-instellingen-afstandsbediening")
    app.settings.set("phone_remote", False)

    # 11b: het tabblad Systeem, bij Updates
    app.settings_goto("Updates", "auto_update")
    jpg(app, p, "11b-instellingen-updates")

    # 11c: back-up maken (melding na afloop)
    app.settings_goto("Systeem", "backup_usb")
    app.flash("Back-up gemaakt op SANDISK", "wysevision-woonkamer-2026-12-15-0812.wvbackup · de stick mag eruit",
              color=app.painter_accent(), seconds=30)
    jpg(app, p, "11c-backup")
    app.until.pop("toast", None)

    # 11d: Wat is er nieuw, zoals na een update van 1.39
    app.close_overlay()
    app.notices = []
    app.announce_update("1.39")
    app.tune("u1") if hasattr(app, "tune") else None
    app.open_whatsnew("1.39")
    jpg(app, p, "11d-wat-is-er-nieuw")
    app.close_overlay()

    # 73: ntfy
    app._ntfy_started = True
    app.settings.data.update(ntfy=True, ntfy_server="https://ntfy.sh", ntfy_topics="huis-k7q2, deurbel-k7q2",
                             ntfy_quiet="23-07", ntfy_min_watch=4, ntfy_pause=True)
    app.ntfy_state = "ok"
    app.settings_goto("ntfy", "ntfy_topics")
    jpg(app, p, "73-instellingen-ntfy")
    app.settings.data.update(ntfy=False, ntfy_topics="")

    # 93: TMDB
    app.settings.data.update(tmdb=True, tmdb_key="0123456789abcdef0123456789abcdef")
    app._tmdb_usage = (time.time() + 3600, (37, 2_400_000))
    app.settings_goto("Programma-info", "tmdb")
    jpg(app, p, "93-instellingen-tmdb")
    print("klaar")


if __name__ == "__main__":
    main()
