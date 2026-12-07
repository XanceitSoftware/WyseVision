"""Naam van dit apparaat: kamer kiezen bij de eerste installatie en in de instellingen."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import devname  # noqa: E402


def run():
    applied = []
    devname.apply = lambda label: applied.append(label) or (True, devname.hostname_for(label))
    app = demo.fake_app()
    app._bg = lambda fn, kind: app.events.put((kind, fn()))
    done = []
    app.setup_done = lambda *a: done.append(a)
    # eerste installatie: na verbinden eerst de kamer
    app.open_setup(first=True)
    app.settings.set("device_name", "")
    app.handle_setup("setup-test", ("http://x:9981", "", "", True, "digest"))
    assert app.su["step"] == "room" and not done
    app.on_key("OK")                              # Woonkamer
    while not app.events.empty():
        app.handle(*app.events.get_nowait())
    assert applied[-1] == "Woonkamer" and done and app.settings["device_name"] == "Woonkamer"
    assert app.settings["spotify_name"] == "Wysevision Woonkamer"
    assert "wysevision-woonkamer" in app.toast["sub"]
    # eigen naam vanuit de instellingen
    app.open_devname_input()
    app.su["text"] = ""
    for ch in "Studio":
        app.setup_type(ch)
    app.setup_submit()
    while not app.events.empty():
        app.handle(*app.events.get_nowait())
    assert applied[-1] == "Studio" and app.overlay is None
    assert devname.hostname_for("Kamer van Anna") == "wysevision-kamer-van-anna"
    # het helper-script weigert rare namen
    import subprocess
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run(["sh", os.path.join(here, "tools/set-hostname.sh"), "evil;rm"], capture_output=True)
    assert r.returncode == 2
    print("apparaatnaam ok")


if __name__ == "__main__":
    run()
