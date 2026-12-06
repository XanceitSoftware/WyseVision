#!/usr/bin/env python3
"""Warme yt-dlp voor Wysevision.

Draait met de Python van /opt/wysevision-ytdlp en blijft draaien: yt-dlp hoeft dan niet per video
opnieuw te starten, en de speler-code van YouTube blijft in het geheugen. Eén verzoek per regel op
stdin (JSON: {"id": "...", "url": "..."}), één antwoord per regel op stdout.

Gebruik: ytresolver.py <js-runtime-argument> <formaat>
"""
import json
import sys
import traceback

import yt_dlp


def main():
    js, fmt = sys.argv[1], sys.argv[2]
    opts = yt_dlp.parse_options(["--js-runtimes", js, "-f", fmt, "--no-warnings", "-q", "--no-playlist",
                                 "--ignore-config", "--no-progress"]).ydl_opts
    opts["logger"] = Quiet()
    opts["ignoreerrors"] = False          # fouten als uitzondering, zodat we de reden kunnen melden
    ydl = yt_dlp.YoutubeDL(opts)
    print(json.dumps({"ready": True, "version": yt_dlp.version.__version__}), flush=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        out = {"id": req.get("id")}
        try:
            info = ydl.extract_info(req["url"], download=False)
            if not info:
                raise RuntimeError("geen informatie gevonden")
            fmts = info.get("requested_formats") or [info]
            video = next((f for f in fmts if f.get("vcodec") not in (None, "none")), fmts[0])
            audio = next((f for f in fmts if f is not video and f.get("acodec") not in (None, "none")), None)
            out.update(ok=True, video=video["url"], audio=audio["url"] if audio else "",
                       ua=(video.get("http_headers") or {}).get("User-Agent", ""),
                       duration=info.get("duration") or 0, title=info.get("title") or "",
                       height=video.get("height") or 0, live=bool(info.get("is_live")))
        except Exception as exc:  # noqa: BLE001 - alles terugmelden, nooit stoppen
            msg = str(exc).strip().splitlines()
            out.update(ok=False, error=(msg[-1] if msg else type(exc).__name__)[:200])
            traceback.print_exc(file=sys.stderr)
        print(json.dumps(out), flush=True)


class Quiet:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        print(msg, file=sys.stderr)


if __name__ == "__main__":
    main()
