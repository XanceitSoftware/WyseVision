"""Spotify: de poller leest /status van een nep-go-librespot en meldt alleen wijzigingen."""
import http.server
import json
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tvclient.spotify as sp  # noqa: E402

STATE = {"body": {"stopped": True, "track": None, "username": "anna"}}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = json.dumps(STATE["body"]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def main():
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sp.API = f"http://127.0.0.1:{srv.server_port}"
    sp.installed = lambda: True
    q = queue.Queue()
    sp.SpotifyPoller(q)
    kind, st = q.get(timeout=5)
    assert kind == "spotify" and st["stopped"], st
    STATE["body"] = {"stopped": False, "paused": False, "track": {"name": "Radar Love", "artist_names": ["Golden Earring"]}}
    kind, st = q.get(timeout=5)
    assert st["track"]["name"] == "Radar Love"
    try:
        q.get(timeout=2.2)
        raise AssertionError("geen wijziging, toch een bericht")
    except queue.Empty:
        pass
    srv.shutdown()
    srv.server_close()
    kind, st = q.get(timeout=6)
    assert st is None, st                    # dienst weg
    assert sp.mmss(245000) == "4:05"
    print("spotify ok")


if __name__ == "__main__":
    main()
