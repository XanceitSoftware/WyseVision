"""Onderweg kijken via Tailscale: koppelen, server zoeken, wisselen tussen thuis en onderweg."""
import http.server
import json
import os
import queue
import stat
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import onderweg as ow  # noqa: E402

STATUS = {"BackendState": "Running",
          "Self": {"HostName": "wysevision-woonkamer", "TailscaleIPs": ["100.64.0.7", "fd7a::7"],
                   "KeyExpiry": "2027-06-01T10:00:00Z"},
          "Peer": {"k1": {"HostName": "tvserver", "DNSName": "tvserver.tail1234.ts.net.",
                          "TailscaleIPs": ["127.0.0.1"], "Online": True, "OS": "linux"},
                   "k2": {"HostName": "telefoon", "TailscaleIPs": ["127.0.0.9"], "Online": False, "OS": "android"}}}


def fake_tailscale(folder):
    """Een nep-'tailscale': status geeft STATUS, up toont een inlog-url en slaagt."""
    path = os.path.join(folder, "tailscale")
    state = os.path.join(folder, "state.json")
    with open(state, "w") as f:
        json.dump(dict(STATUS, BackendState="NeedsLogin"), f)
    with open(path, "w") as f:
        f.write(f"""#!/usr/bin/env python3
import json, sys, time
state = {state!r}
if sys.argv[1] == "status":
    print(open(state).read())
elif sys.argv[1] == "up":
    print("\\nTo authenticate, visit:\\n\\n\\thttps://login.tailscale.com/a/1a2b3c4d\\n", flush=True)
    time.sleep(0.3)
    json.dump({STATUS!r}, open(state, "w"))
    print("Success.")
elif sys.argv[1] == "logout":
    d = json.load(open(state)); d["BackendState"] = "NeedsLogin"; json.dump(d, open(state, "w"))
""")
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    return path


class TvhHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/serverinfo"):
            body = json.dumps({"sw_version": "4.3-test", "api_version": 19}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


def until(app, cond, secs=8):
    end = time.time() + secs
    while time.time() < end:
        try:
            app.handle(*app.events.get(timeout=0.05))
        except queue.Empty:
            pass
        if cond():
            return True
    raise AssertionError("niet op tijd")


def run(shots=None):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), TvhHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    # -- losse onderdelen --------------------------------------------------------
    assert ow.with_host("http://192.168.1.10:9981/tvh", "100.64.0.3") == "http://100.64.0.3:9981/tvh"
    assert ow.split_url("tvserver.local:9981")[1:3] == ("tvserver.local", 9981)
    assert ow.is_tvheadend(f"http://127.0.0.1:{port}")
    assert not ow.is_tvheadend("http://127.0.0.1:9")                     # niets op die poort
    home = f"http://192.0.2.10:{port}"                                    # thuisadres, nu onbereikbaar
    found = ow.find_servers([{"name": "tvserver", "ip": "127.0.0.1", "online": True},
                             {"name": "nas", "ip": "127.0.0.9", "online": True},
                             {"name": "telefoon", "ip": "127.0.0.8", "online": False}], home, None)
    assert [(f["name"], f["url"]) for f in found] == [("tvserver", f"http://127.0.0.1:{port}")], found
    real = ow.is_tvheadend, ow.internet_check
    ow.is_tvheadend = lambda url, auth=None, timeout=4.0: "192.0.2" not in url
    assert ow.pick_route(home, "http://100.64.0.3:9981", None, True) == ("onderweg", "http://100.64.0.3:9981")
    ow.is_tvheadend = lambda url, auth=None, timeout=4.0: False
    ow.internet_check = lambda: "portal"
    assert ow.pick_route(home, "http://100.64.0.3:9981", None, True) == ("portal", "")
    ow.is_tvheadend, ow.internet_check = real
    assert ow.qr_image("https://login.tailscale.com/a/1a2b3c4d") is not None

    # -- in de app: koppelen ---------------------------------------------------------
    tmp = tempfile.mkdtemp()
    ow.TS = fake_tailscale(tmp)
    app = demo.fake_app()
    from tvclient.ui import Painter
    app.screen = (1280, 720)
    app.painter = Painter(1280, 720, icons=demo.FakeIcons())
    app.settings.set("tvh_url", home)
    app.ts = ow.ts_status()
    assert app.ts["state"] == "NeedsLogin" and not app.ts_running()
    names = [n for n, _ in app.menu()]
    assert "Onderweg" in names
    items = dict(app.menu())["Onderweg"]
    assert [i["id"] for i in items][-1] == "ts_link"
    app.ts_link()
    assert app.overlay == "tslogin"
    until(app, lambda: app.ts_login and app.ts_login["url"])
    assert app.ts_login["url"] == "https://login.tailscale.com/a/1a2b3c4d" and app.ts_login["qr"] is not None
    vm = app.screen_vm()["tslogin"]
    assert vm["qr"] and "inlogt" in vm["msg"]
    if shots:
        demo.shot(app, app.painter, "onderweg-koppelen.png", shots)
    # inloggen gelukt: server wordt vanzelf gezocht en ingesteld
    until(app, lambda: app.settings["tvh_remote"])
    assert app.settings["tvh_remote"] == f"http://127.0.0.1:{port}"
    assert app.settings["tvh_remote_name"] == "tvserver"
    assert app.overlay is None and app.ts_running()
    items = {i["id"]: i for i in dict(app.menu())["Onderweg"]}
    assert "tvserver" in items["info-Server onderweg"]["value"] and "ts_unlink" in items
    assert items["info-Koppeling verloopt"]["value"] == "01-06-2027"

    # -- thuis onbereikbaar: over op Tailscale ---------------------------------------------
    app.handle("channels-error", OSError("weg"))
    until(app, lambda: app.route == "onderweg")
    assert app.tvh.base == f"http://127.0.0.1:{port}"
    cur = next(c for c in app.channels if c.uuid == app.current)
    assert app.stream_badges(cur)[-1] == ("away", "ONDERWEG")
    assert app.toast["title"] == "Onderweg kijken", app.toast
    items = {i["id"]: i for i in dict(app.menu())["Onderweg"]}
    assert items["info-Nu verbonden via"]["value"] in ("Tailscale (onderweg)", "–")
    if shots:
        app.toast = None
        app.until["infobar"] = time.time() + 30
        app.video_h, app.audio_ch = 1080, 2
        demo.shot(app, app.painter, "onderweg-infobalk.png", shots)

    # -- weer thuis ------------------------------------------------------------------------
    app.settings.set("tvh_url", f"http://localhost:{port}")
    app.route_last = 0
    app.route_check()
    until(app, lambda: app.route == "thuis")
    assert app.tvh.base == f"http://localhost:{port}"

    # -- hotel-wifi met inlogpagina ----------------------------------------------------------
    app.settings.set("tvh_url", home)
    ow.is_tvheadend = lambda url, auth=None, timeout=4.0: False
    ow.internet_check = lambda: "portal"
    app.route_last = 0
    app.route_check()
    until(app, lambda: app.toast and "inloggen" in app.toast["title"])
    ow.is_tvheadend, ow.internet_check = real

    # -- ontkoppelen ----------------------------------------------------------------------
    app.ts_unlink()
    assert app.settings["tvh_remote"] == ""
    until(app, lambda: app.ts and app.ts["state"] == "NeedsLogin")
    # zonder onderweg-adres verandert er niets aan het oude gedrag
    app.route_busy = False
    app.route_check(force=True)
    assert not app.route_busy
    srv.shutdown()
    print("onderweg ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
