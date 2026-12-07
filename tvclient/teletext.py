"""Teletekst: leest de teletekstdata uit de MPEG-TS-stream van tvheadend.

Een tweede verbinding met tvheadend levert dezelfde zender; hieruit halen we
de teletekst-PES-pakketten (ETS 300 472 / ETS 300 706) en bouwen pagina's op.
"""
import threading
import time

REV = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))

# Nationale tekensets op posities 23 24 40 5B 5C 5D 5E 5F 60 7B 7C 7D 7E
NAT_POS = [0x23, 0x24, 0x40, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F, 0x60, 0x7B, 0x7C, 0x7D, 0x7E]
NATIONAL = {
    0: "£$@←½→↑#—¼‖¾÷",      # Engels
    1: "#$§ÄÖÜ^_°äöüß",      # Duits
    2: "#¤ÉÄÖÅÜ_éäöåü",      # Zweeds/Fins
    3: "£$é°ç→↑#ùàòèì",      # Italiaans
    4: "éïàëêùî#èâôûç",      # Frans
    5: "ç$¡áéíóú¿üñèà",      # Spaans/Portugees
}
# Voor Nederlandse zenders is ASCII het meest leesbaar
NEUTRAL = "#$@[\\]^_`{|}~"


def ham84(b):
    """Hamming 8/4 (byte is al omgedraaid): data-bits staan op posities 1, 3, 5 en 7."""
    return ((b >> 1) & 1) | ((b >> 2) & 2) | ((b >> 3) & 4) | ((b >> 4) & 8)


def page_label(page):
    return f"{page:03X}"


def valid_page(page):
    return (page & 0xF) <= 9 and ((page >> 4) & 0xF) <= 9


class Page:
    __slots__ = ("number", "sub", "rows", "links", "charset", "time")

    def __init__(self, number, sub, charset):
        self.number = number
        self.sub = sub
        self.rows = [bytearray(b" " * 40) for _ in range(25)]
        self.links = [None] * 6
        self.charset = charset
        self.time = time.time()


class TeletextDecoder:
    """Bouwt pagina's op uit teletekst-pakketten. Draadveilig genoeg voor één schrijver."""

    def __init__(self, on_page=None):
        self.pages = {}          # nummer -> {sub: Page}
        self.current = {}        # magazine -> Page in opbouw
        self.header = bytearray(b" " * 32)
        self.on_page = on_page
        self.lock = threading.Lock()

    def _commit(self, mag):
        p = self.current.pop(mag, None)
        if p is None or not valid_page(p.number):
            return
        with self.lock:
            subs = self.pages.setdefault(p.number, {})
            subs[p.sub] = p
            if len(subs) > 60:
                del subs[min(subs, key=lambda k: subs[k].time)]
        if self.on_page:
            self.on_page(p.number)

    def packet(self, data):
        """data: 42 bytes (MRAG + 40), al bit-omgedraaid."""
        m1, m2 = ham84(data[0]), ham84(data[1])
        mag = m1 & 7 or 8
        row = (m1 >> 3) | (m2 << 1)
        d = data[2:]
        if row == 0:
            units, tens = ham84(d[0]), ham84(d[1])
            s1, s2, s3, s4 = ham84(d[2]), ham84(d[3]), ham84(d[4]), ham84(d[5])
            c7_10, c11_14 = ham84(d[6]), ham84(d[7])
            serial = c11_14 & 1
            charset = (c11_14 >> 1) & 7
            if serial:
                for m in list(self.current):
                    self._commit(m)
            else:
                self._commit(mag)
            if units > 9 or tens > 9:
                return               # opvulpagina: niets opbouwen
            number = ((mag & 7 or 8) << 8) | (tens << 4) | units
            sub = ((s4 & 3) << 12) | (s3 << 8) | ((s2 & 7) << 4) | s1
            p = Page(number, sub, charset)
            hdr = bytes(b & 0x7F for b in d[8:40])
            p.rows[0][8:40] = hdr
            self.header[:] = hdr
            self.current[mag] = p
            _ = c7_10
        elif 1 <= row <= 24:
            p = self.current.get(mag)
            if p is not None:
                p.rows[row][:] = bytes(b & 0x7F for b in d[:40])
        elif row == 27:
            p = self.current.get(mag)
            if p is None or ham84(d[0]) != 0:
                return
            for i in range(6):
                o = 1 + i * 6
                u, t = ham84(d[o]), ham84(d[o + 1])
                s2, s4 = ham84(d[o + 3]), ham84(d[o + 5])
                lmag = (mag & 7) ^ (((s2 >> 3) & 1) | (((s4 >> 2) & 3) << 1))
                if u <= 9 and t <= 9:
                    p.links[i] = ((lmag or 8) << 8) | (t << 4) | u

    # -- opvragen ------------------------------------------------------------
    def get(self, number, sub=None):
        with self.lock:
            subs = self.pages.get(number)
            if not subs:
                return None, []
            keys = sorted(subs)
            if sub in subs:
                return subs[sub], keys
            return max(subs.values(), key=lambda p: p.time), keys

    def sub_total(self, number):
        """Hoeveel subpagina's heeft deze pagina? Zenders zetten dat vaak zelf op de pagina
        ("2/5" bovenin of onderaan). Subpagina's komen langzaam voorbij (vaak om de 15 à 30 s),
        dus wat al binnen is, is vaak nog niet alles."""
        import re
        with self.lock:
            subs = list(self.pages.get(number, {}).values())
        best = len(subs)
        for p in subs:
            for r in (1, 2, 3, 22, 23, 24):
                txt = bytes(p.rows[r]).decode("latin-1", "replace")
                # alleen rechts op de regel (zoals " 2/5"), zodat een datum of uitslag niet meetelt
                for m in re.finditer(r"(?<![\d/.])(\d{1,2})\s?/\s?(\d{1,2})(?![\d/.])", txt):
                    a, b = int(m.group(1)), int(m.group(2))
                    if m.start() >= 28 and 1 <= a <= b <= 60 and b >= 2:
                        best = max(best, b)
        return best

    def numbers(self):
        with self.lock:
            return sorted(n for n in self.pages if valid_page(n))


# == MPEG-TS =================================================================
class TSDemux:
    """Zoekt de teletekst-PID via PAT/PMT en levert de teletekstpakketten aan de decoder."""

    def __init__(self, decoder):
        self.dec = decoder
        self.pmt_pid = None
        self.ttx_pid = None
        self.pes = bytearray()
        self.buf = bytearray()

    def feed(self, chunk):
        self.buf += chunk
        i = 0
        n = len(self.buf)
        while i + 188 <= n:
            if self.buf[i] != 0x47:
                i += 1
                continue
            self._packet(self.buf[i:i + 188])
            i += 188
        del self.buf[:i]

    def _packet(self, pkt):
        pusi = pkt[1] & 0x40
        pid = ((pkt[1] & 0x1F) << 8) | pkt[2]
        afc = (pkt[3] >> 4) & 3
        if afc in (0, 2):
            return
        off = 4 + (pkt[4] + 1 if afc == 3 else 0)
        if off >= 188:
            return
        payload = pkt[off:]
        if pid == 0 and pusi:
            self._pat(payload[1 + payload[0]:])
        elif pid == self.pmt_pid and pusi and pid is not None:
            self._pmt(payload[1 + payload[0]:])
        elif pid == self.ttx_pid and pid is not None:
            if pusi:
                if self.pes:
                    self._pes(bytes(self.pes))
                self.pes = bytearray(payload)
            elif self.pes:
                self.pes += payload

    def _pat(self, s):
        if len(s) < 12 or s[0] != 0x00:
            return
        length = ((s[1] & 0x0F) << 8) | s[2]
        end = min(3 + length - 4, len(s))
        for i in range(8, end, 4):
            prog = (s[i] << 8) | s[i + 1]
            pid = ((s[i + 2] & 0x1F) << 8) | s[i + 3]
            if prog != 0:
                if pid != self.pmt_pid:
                    self.pmt_pid = pid
                    self.ttx_pid = None
                return

    def _pmt(self, s):
        if len(s) < 16 or s[0] != 0x02:
            return
        length = ((s[1] & 0x0F) << 8) | s[2]
        end = min(3 + length - 4, len(s))
        pil = ((s[10] & 0x0F) << 8) | s[11]
        i = 12 + pil
        while i + 5 <= end:
            pid = ((s[i + 1] & 0x1F) << 8) | s[i + 2]
            eil = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
            j, dend = i + 5, i + 5 + eil
            while j + 2 <= dend and j + 2 <= len(s):
                if s[j] in (0x56, 0x46):
                    self.ttx_pid = pid
                    return
                j += 2 + s[j + 1]
            i = dend

    def _pes(self, p):
        if len(p) < 10 or p[0:3] != b"\x00\x00\x01" or p[3] != 0xBD:
            return
        data = p[9 + p[8]:]
        if not data or not (0x10 <= data[0] <= 0x1F):
            return
        i = 1
        while i + 2 <= len(data):
            uid, ulen = data[i], data[i + 1]
            unit = data[i + 2:i + 2 + ulen]
            if uid in (0x02, 0x03) and ulen == 0x2C and len(unit) == 44:
                self.dec.packet(unit[2:44].translate(REV))
            i += 2 + ulen


class TeletextReader:
    """Haalt de stream op in een eigen draad zolang teletekst open is."""

    def __init__(self, url, session, on_page, on_error):
        self.url = url
        self.session = session
        self.decoder = TeletextDecoder(on_page)
        self.demux = TSDemux(self.decoder)
        self.on_error = on_error
        self.stopped = False
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.stopped = True

    def _run(self):
        try:
            with self.session.get(self.url, stream=True, timeout=10) as r:
                r.raise_for_status()
                for chunk in r.iter_content(188 * 200):
                    if self.stopped:
                        return
                    self.demux.feed(chunk)
        except Exception as exc:
            if not self.stopped:
                self.on_error(exc)


# == weergave ================================================================
def sub_index(code):
    """Subcode (0x0001, 0x0002 … 0x0010) naar volgnummer 1, 2 … 10; anders None."""
    try:
        n = int(f"{code:X}")
    except ValueError:
        return None
    return n if 1 <= n <= 99 else None


def sub_code(index):
    return int(str(index), 16)


def render(page, header=None, label="", national=False):
    """Zet een pagina om in cellen: lijst van rijen met (teken, voorgrond, achtergrond,
    mozaïek-bits of None, gescheiden, dubbele hoogte)."""
    rows = []
    subset = NATIONAL.get(page.charset) if national else None
    skip_next = False
    for r in range(25):
        if skip_next:
            skip_next = False
            rows.append(None)        # wordt bedekt door dubbele hoogte erboven
            continue
        data = bytearray(page.rows[r])
        if r == 0:
            if header is not None:
                data[8:40] = header
            data[0:8] = (" P" + label).ljust(8)[:8].encode()
        fg, bg, gfx, sep, hold, dh = 7, 0, False, False, False, False
        held = None
        cells = []
        row_dh = False
        for c in range(40):
            b = data[c] & 0x7F
            nfg, ngfx, ndh, release = fg, gfx, dh, False
            if b < 0x20:
                if b <= 0x07:
                    nfg, ngfx = b, False
                    held = None
                elif 0x10 <= b <= 0x17:
                    nfg, ngfx = b - 0x10, True
                elif b == 0x0C:
                    dh = ndh = False
                elif b == 0x0D:
                    ndh = True
                elif b == 0x1C:
                    bg = 0
                elif b == 0x1D:
                    bg = fg
                elif b == 0x19:
                    sep = False
                elif b == 0x1A:
                    sep = True
                elif b == 0x1E:
                    hold = True
                elif b == 0x1F:
                    release = True
                if hold and gfx and held:
                    cells.append((" ", fg, bg, held[0], held[1], dh))
                else:
                    cells.append((" ", fg, bg, None, False, dh))
                fg, gfx, dh = nfg, ngfx, ndh
                if dh:
                    row_dh = True
                if release:
                    hold = False
                continue
            if gfx and (b & 0x20):
                bits = (b & 0x1F) | ((b & 0x40) >> 1)
                held = (bits, sep)
                cells.append((" ", fg, bg, bits, sep, dh))
            else:
                ch = chr(b)
                if b in NAT_POS:
                    ch = (subset or NEUTRAL)[NAT_POS.index(b)]
                elif b == 0x7F:
                    ch = "■"
                cells.append((ch, fg, bg, None, False, dh))
        rows.append(cells)
        if row_dh and r < 23:
            skip_next = True
    return rows
