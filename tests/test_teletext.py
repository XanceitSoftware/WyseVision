"""Bouwt een nep-MPEG-TS met teletekst en controleert de decoder."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tvclient.teletext import REV, TeletextDecoder, TSDemux, render  # noqa: E402


def ham(n):
    b = ((n & 1) << 1) | ((n & 2) << 2) | ((n & 4) << 3) | ((n & 8) << 4)
    return REV[b]


def par(c):
    c &= 0x7F
    if bin(c).count("1") % 2 == 0:
        c |= 0x80
    return REV[c]


def line(mag, row, payload40):
    m1 = (mag & 7) | ((row & 1) << 3)
    m2 = row >> 1
    return bytes([0x02, 0x2C, 0xE4 & 0xFF, 0xE4, ham(m1), ham(m2)]) + payload40


def header(mag, page, sub=0, text="NOS TT  zo 6 dec  10:15:00", charset=0):
    tens, units = (page >> 4) & 0xF, page & 0xF
    d = [ham(units), ham(tens), ham(sub & 0xF), ham((sub >> 4) & 7), ham(0), ham(0), ham(0),
         ham(charset << 1)]
    d += [par(ord(c)) for c in text.ljust(32)[:32]]
    return line(mag, 0, bytes(d))


def row(mag, n, data):
    b = bytes(par(c) for c in data.ljust(40, b" ")[:40])
    return line(mag, n, b)


def links(mag, pages):
    d = [ham(0)]
    for p in pages + [0x8FF] * (6 - len(pages)):
        pm = (p >> 8) & 7
        x = pm ^ (mag & 7)
        d += [ham(p & 0xF), ham((p >> 4) & 0xF), ham(0xF), ham(7 | ((x & 1) << 3)), ham(3),
              ham(((x >> 1) & 3) << 2)]
    d += [ham(0)] * (40 - len(d))
    return line(mag, 27, bytes(d))


def pes(units):
    data = bytes([0x10]) + b"".join(units)
    hdr = bytes([0x80, 0x80, 0x05, 0x21, 0, 1, 0, 1])
    body = hdr + data
    return b"\x00\x00\x01\xBD" + len(body).to_bytes(2, "big") + body


def ts(pid, payload, pusi, cc):
    out = b""
    first = True
    while payload or first:
        chunk = payload[:184]
        payload = payload[184:]
        hdr = bytes([0x47, (0x40 if (pusi and first) else 0) | (pid >> 8), pid & 0xFF, 0x10 | (cc & 0xF)])
        out += hdr + chunk.ljust(184, b"\xFF")
        cc += 1
        first = False
    return out, cc


def psi(table):
    return b"\x00" + table


def pat():
    sec = bytes([0x00, 0xB0, 13, 0, 1, 0xC1, 0, 0, 0, 1, 0xE1, 0x00]) + b"\0\0\0\0"
    return psi(sec)


def pmt():
    es = bytes([0x06, 0xE1, 0x01, 0xF0, 7, 0x56, 5]) + b"dut" + bytes([0x09, 0x00])
    body = bytes([0x00, 0x01, 0xC1, 0, 0, 0xE1, 0x01, 0xF0, 0x00]) + es
    sec = bytes([0x02, 0xB0, len(body) + 4]) + body + b"\0\0\0\0"
    return psi(sec)


def build_stream():
    blocks = []
    p, _ = ts(0, pat(), True, 0)
    blocks.append(p)
    p, _ = ts(0x100, pmt(), True, 0)
    blocks.append(p)
    page_units = [
        header(1, 0x00),
        row(1, 1, b"\x01\x1d\x07  NOS Teletekst          100  "),
        row(1, 2, b"\x0dGroot nieuws vandaag"),
        row(1, 4, b"\x03Binnenland .............. 101"),
        row(1, 5, b"\x06Sport .................... 601"),
        row(1, 7, b"\x12\x7f\x7f\x2c\x2c\x1a\x7f\x23 mozaiek"),
        row(1, 24, b"\x01Nieuws \x02Sport \x03Weer \x06Index"),
        links(1, [0x101, 0x601, 0x702, 0x100]),
        header(6, 0x01, text="NOS TT  zo 6 dec  10:15:01"),
        row(6, 1, b"\x02Sportnieuws"),
        header(1, 0x01, text="NOS TT  zo 6 dec  10:15:02"),
        row(1, 1, b"Binnenland"),
        header(1, 0x02),
    ]
    cc = 0
    for i in range(0, len(page_units), 4):
        p, cc = ts(0x101, pes(page_units[i:i + 4]), True, cc)
        blocks.append(p)
    p, cc = ts(0x101, pes([header(8, 0xFF), header(6, 0x02)]), True, cc)
    blocks.append(p)
    p, cc = ts(0x101, pes([header(8, 0xFF)]), True, cc)
    blocks.append(p)
    return b"".join(blocks)


def main():
    got = []
    dec = TeletextDecoder(got.append)
    dmx = TSDemux(dec)
    data = build_stream()
    for i in range(0, len(data), 1000):       # in stukjes, zoals over het netwerk
        dmx.feed(data[i:i + 1000])
    assert dmx.ttx_pid == 0x101, dmx.ttx_pid
    nums = dec.numbers()
    assert 0x100 in nums and 0x601 in nums and 0x101 in nums, [hex(n) for n in nums]
    page, subs = dec.get(0x100)
    text = bytes(page.rows[4]).decode()
    assert "Binnenland" in text, text
    assert page.links[:4] == [0x101, 0x601, 0x702, 0x100], page.links
    cells = render(page, dec.header, "100")
    assert cells[1][1][2] == 1 and cells[1][5][2] == 1, "achtergrond moet rood zijn na 0x01 0x1d"
    assert cells[3] is None, "rij onder dubbele hoogte moet leeg zijn"
    mos = [c for c in cells[7] if c[3] is not None]
    assert mos and any(c[4] for c in mos), "mozaiek en gescheiden mozaiek verwacht"
    print("teletekst ok:", [f"{n:X}" for n in nums])
    return dec


if __name__ == "__main__":
    main()
