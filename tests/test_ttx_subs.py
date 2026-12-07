"""Teletekst: alle subpagina's bereikbaar, ook die nog niet voorbij zijn gekomen."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.teletext import Page, TeletextDecoder, sub_code  # noqa: E402


def put(d, sub, text, other=""):
    p = Page(0x101, sub, 0)
    p.time = time.time()
    p.rows[1][:] = (" " * 33 + text).ljust(40)[:40].encode()
    p.rows[5][:] = other.ljust(40)[:40].encode()
    d.pages.setdefault(0x101, {})[sub] = p


def run():
    d = TeletextDecoder()
    put(d, 0x0001, " 1/5", "Uitslag 2/3 op 7/12")
    put(d, 0x0002, " 2/5")
    assert d.sub_total(0x101) == 5                    # datum/uitslag midden op de pagina telt niet mee
    app = demo.fake_app()

    class R:
        decoder = d
    app.ttx, app.ttx_page, app.ttx_sub = R(), 0x101, None
    app.ttx_input, app.ttx_mix, app.ttx_error, app.overlay = "", False, "", "teletext"
    assert app._vm_teletext()["subs"].startswith("2/5")
    for want in (3, 4, 5, 1, 2):
        app.key_teletext("RIGHT")
        assert app.ttx_sub == sub_code(want), (want, app.ttx_sub)
    app.key_teletext("RIGHT")
    assert "komt eraan" in app._vm_teletext()["subs"]
    put(d, 0x0003, " 3/5")
    assert app._vm_teletext()["subs"] == "3/5 · 3 binnen"
    # zonder aanduiding op de pagina: gewoon door wat er is
    d2 = TeletextDecoder()
    for c in (0x0001, 0x0002, 0x0003):
        p = Page(0x200, c, 0)
        p.time = time.time()
        d2.pages.setdefault(0x200, {})[c] = p
    assert d2.sub_total(0x200) == 3
    # na sluiten blijft de lezer nog even lopen
    app.ttx_stop_at = None
    app.close_overlay()
    assert app.ttx is not None and app.ttx_stop_at
    print("teletekst-subpagina's ok")


if __name__ == "__main__":
    run()
