#!/usr/bin/env python3
"""Twitch-hulp voor Wysevision, met de yt-dlp uit /opt/wysevision-ytdlp.

Blijft draaien; één verzoek per regel op stdin (JSON), één antwoord per regel op stdout:
  {"op": "live", "id": n, "logins": ["kanaal", ...]}  ->  per kanaal: live of niet, titel, kijkers
  {"op": "play", "id": n, "login": "kanaal", "height": 720}  ->  het stream-adres
Werkt zonder Twitch-account of -sleutel.
"""
import json
import sys

import yt_dlp


class Quiet:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        print(msg, file=sys.stderr)


def ydl(fmt=None):
    args = ["--no-warnings", "-q", "--ignore-config", "--no-progress"]
    if fmt:
        args += ["-f", fmt]
    opts = yt_dlp.parse_options(args).ydl_opts
    opts["logger"] = Quiet()
    opts["ignoreerrors"] = False
    return yt_dlp.YoutubeDL(opts)


def live(d, login):
    try:
        info = d.extract_info(f"https://www.twitch.tv/{login}", download=False, process=False)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        offline = "not currently live" in msg or "offline" in msg.lower()
        return {"login": login, "live": False, "error": "" if offline else msg.strip().splitlines()[-1][:160]}
    if not info or not info.get("is_live", True):
        return {"login": login, "live": False, "error": ""}
    thumb = info.get("thumbnail") or ""
    if not thumb:
        thumbs = info.get("thumbnails") or []
        thumb = thumbs[-1]["url"] if thumbs else ""
    return {"login": login, "live": True, "title": info.get("description") or "",
            "display": info.get("uploader") or login, "viewers": info.get("view_count") or 0,
            "started": info.get("timestamp") or 0, "thumb": thumb}


def main():
    probe = ydl()
    players = {}
    print(json.dumps({"ready": True, "version": yt_dlp.version.__version__}), flush=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        out = {"op": req.get("op"), "id": req.get("id")}
        try:
            if req.get("op") == "live":
                out["items"] = [live(probe, l) for l in req.get("logins", [])]
                out["ok"] = True
            elif req.get("op") == "play":
                h = int(req.get("height") or 720)
                if h not in players:
                    players[h] = ydl(f"best[height<={h}]/best")
                info = players[h].extract_info(f"https://www.twitch.tv/{req['login']}", download=False)
                out.update(ok=True, url=info["url"], title=info.get("description") or "",
                           display=info.get("uploader") or req["login"], height=info.get("height") or 0,
                           fps=info.get("fps") or 0, viewers=info.get("view_count") or 0,
                           started=info.get("timestamp") or 0, login=req["login"])
        except Exception as exc:  # noqa: BLE001 - altijd antwoorden
            msg = str(exc).strip().splitlines()
            out.update(ok=False, error=(msg[-1] if msg else type(exc).__name__)[:200], login=req.get("login"))
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
