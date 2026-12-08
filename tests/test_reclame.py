"""Reclame in opnames: markeringen via HTSP ophalen en overslaan."""
import os
import socket
import sys
import struct
import threading
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tvclient import htsp  # noqa: E402
from tvclient.extras import ExtrasMixin  # noqa: E402

UUID = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"


def test_short_id_is_little_endian_first_4_bytes():
    assert htsp.short_id(UUID) == int.from_bytes(bytes.fromhex("0a1b2c3d"), "little") & 0x7FFFFFFF
    assert htsp.short_id("ffffffff" + "0" * 24) == 0x7FFFFFFF


def test_segments_filters_types_and_merges():
    reply = {"cutpoints": [
        {"start": 600_000, "end": 780_000, "type": 3},
        {"start": 780_500, "end": 800_000, "type": 0},     # sluit aan: samenvoegen
        {"start": 100_000, "end": 101_000, "type": 0},     # te kort
        {"start": 200_000, "end": 260_000, "type": 1},     # dempen: niet overslaan
        {"start": 1_500_000, "end": 1_620_000, "type": 0},
    ]}
    assert htsp._segments(reply) == [(600.0, 800.0), (1500.0, 1620.0)]
    assert htsp._segments({}) == []


def _fake_server(known_ids, sync_entries):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def reply(conn, msg):
        conn.sendall(htsp.encode(msg))

    def run():
        conn, _ = srv.accept()
        buf = b""
        while True:
            while len(buf) < 4 or len(buf) < 4 + struct.unpack(">I", buf[:4])[0]:
                chunk = conn.recv(65536)
                if not chunk:
                    return
                buf += chunk
            n = struct.unpack(">I", buf[:4])[0]
            m, buf = htsp.decode(buf[4:4 + n]), buf[4 + n:]
            seq = m.get("seq")
            if m["method"] == "hello":
                reply(conn, {"seq": seq, "htspversion": 35, "challenge": b"x" * 32})
            elif m["method"] == "getDvrCutpoints":
                if m["id"] in known_ids:
                    reply(conn, {"seq": seq, "cutpoints": [{"start": 60_000, "end": 240_000, "type": 0}]})
                else:
                    reply(conn, {"seq": seq, "error": "Entry not found"})
            elif m["method"] == "enableAsyncMetadata":
                reply(conn, {"seq": seq})
                for e in sync_entries:
                    reply(conn, dict(e, method="dvrEntryAdd"))
                reply(conn, {"method": "initialSyncCompleted"})
    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def test_cutpoints_direct_id():
    port = _fake_server({htsp.short_id(UUID)}, [])
    assert htsp.dvr_cutpoints("127.0.0.1", port, uuid=UUID, title="X", start=0) == [(60.0, 240.0)]


def test_cutpoints_fallback_by_title_and_start():
    port = _fake_server({77}, [{"id": 5, "title": "Journaal", "start": 1000},
                               {"id": 77, "title": "Film", "start": 5000}])
    assert htsp.dvr_cutpoints("127.0.0.1", port, uuid=UUID, title="Film", start=5100) == [(60.0, 240.0)]
    port = _fake_server(set(), [{"id": 5, "title": "Journaal", "start": 1000}])
    assert htsp.dvr_cutpoints("127.0.0.1", port, uuid=UUID, title="Film", start=5100) == []


class FakePlayer:
    def __init__(self):
        self.seeks = []

    def seek(self, s, mode="relative"):
        self.seeks.append((s, mode))


def _app(mode):
    a = types.SimpleNamespace()
    for name in ("ad_at", "ad_check", "skip_ad"):
        setattr(a, name, types.MethodType(getattr(ExtrasMixin, name), a))
    class OnlyItems:                # zoals tvclient.settings.Settings: alleen [], geen .get
        def __getitem__(self, k):
            return {"skip_ads": mode}[k]
    a.settings = OnlyItems()
    a.rec_play = {"uuid": UUID, "title": "Film"}
    a.ads, a.ads_done, a.ad_prompt = [(600.0, 800.0)], set(), None
    a.paused = False
    a.player = FakePlayer()
    a.flashes = []
    a.flash = lambda t, sub="", color=None, seconds=3.5: a.flashes.append((t, sub))
    a.painter_accent = lambda: None
    a.show = lambda *x: None
    return a


def test_auto_skips_once_and_lets_you_go_back():
    a = _app("auto")
    a.pos = 300
    a.ad_check()
    assert a.player.seeks == []
    a.pos = 601
    a.ad_check()
    assert a.player.seeks == [(800.0, "absolute")]
    assert a.flashes[-1][0] == "Reclame overgeslagen"
    a.pos = 770                     # met ◀ terug in het blok: niet opnieuw wegspringen
    a.ad_check()
    assert len(a.player.seeks) == 1


def test_ask_mode_prompts_and_off_does_nothing():
    a = _app("ask")
    a.pos = 650
    a.ad_check()
    assert a.player.seeks == [] and a.ad_prompt == 0 and a.flashes[-1][0] == "Reclame"
    a.ad_check()
    assert len(a.flashes) == 1      # niet blijven melden
    a.skip_ad(a.ad_prompt)
    assert a.player.seeks == [(800.0, "absolute")]
    b = _app("off")
    b.pos = 650
    b.ad_check()
    assert b.player.seeks == [] and b.flashes == []


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("reclame: ok")
