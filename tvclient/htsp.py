"""Minimale HTSP-client (het protocol dat ook Kodi's pvr.hts gebruikt).

Alleen gebruikt om de zenderindeling op te halen: per zender geeft
tvheadend het type van de services door ("Radio", "SDTV", "HDTV", ...),
precies zoals tvheadend het zelf bepaalt (DVB-servicetype, de handmatige
overschrijving in tvheadend, of voor IPTV: alleen geluid = radio).
"""
import hashlib
import socket
import struct

T_MAP, T_S64, T_STR, T_BIN, T_LIST, T_DBL, T_BOOL, T_UUID = 1, 2, 3, 4, 5, 6, 7, 8


# -- binaire htsmsg-codering --------------------------------------------------
def _enc_value(v):
    if isinstance(v, bool):
        return T_S64, _enc_s64(int(v))
    if isinstance(v, int):
        return T_S64, _enc_s64(v)
    if isinstance(v, str):
        return T_STR, v.encode("utf-8")
    if isinstance(v, (bytes, bytearray)):
        return T_BIN, bytes(v)
    if isinstance(v, dict):
        return T_MAP, _enc_fields(v.items())
    if isinstance(v, (list, tuple)):
        return T_LIST, _enc_fields(("", x) for x in v)
    raise TypeError(f"kan {type(v)} niet coderen")


def _enc_s64(n):
    out = bytearray()
    n &= 0xFFFFFFFFFFFFFFFF
    while n:
        out.append(n & 0xFF)
        n >>= 8
    return bytes(out)


def _enc_fields(items):
    out = bytearray()
    for name, value in items:
        t, data = _enc_value(value)
        nb = name.encode("utf-8")
        out += struct.pack(">BBI", t, len(nb), len(data)) + nb + data
    return bytes(out)


def encode(msg):
    body = _enc_fields(msg.items())
    return struct.pack(">I", len(body)) + body


def _dec_fields(buf, as_list=False):
    out = [] if as_list else {}
    i = 0
    while i + 6 <= len(buf):
        t, nl, dl = struct.unpack_from(">BBI", buf, i)
        i += 6
        name = buf[i:i + nl].decode("utf-8", "replace")
        i += nl
        data = buf[i:i + dl]
        i += dl
        if t == T_MAP:
            v = _dec_fields(data)
        elif t == T_LIST:
            v = _dec_fields(data, as_list=True)
        elif t == T_S64:
            v = int.from_bytes(data, "little", signed=False) if data else 0
            if dl == 8 and v >= 1 << 63:
                v -= 1 << 64
        elif t == T_STR:
            v = data.decode("utf-8", "replace")
        elif t == T_BOOL:
            v = bool(data and data[0])
        elif t == T_DBL:
            v = struct.unpack("<d", data)[0] if len(data) == 8 else 0.0
        else:
            v = bytes(data)
        if as_list:
            out.append(v)
        else:
            out[name] = v
    return out


def decode(body):
    return _dec_fields(body)


# -- verbinding -----------------------------------------------------------------
class HTSPClient:
    def __init__(self, host, port=9982, timeout=8):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.seq = 0

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _recv_exact(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("verbinding met tvheadend (HTSP) verbroken")
            buf += chunk
        return bytes(buf)

    def recv(self):
        (length,) = struct.unpack(">I", self._recv_exact(4))
        return decode(self._recv_exact(length))

    def send(self, msg):
        self.seq += 1
        msg = dict(msg, seq=self.seq)
        self.sock.sendall(encode(msg))
        return self.seq

    def call(self, msg):
        seq = self.send(msg)
        while True:
            reply = self.recv()
            if reply.get("seq") == seq:
                if reply.get("error"):
                    raise PermissionError(str(reply["error"]))
                return reply

    def login(self, username="", password="", client="Wysevision", version="1"):
        hello = self.call({"method": "hello", "htspversion": 25, "clientname": client,
                           "clientversion": version})
        if username:
            digest = hashlib.sha1(password.encode("utf-8") + bytes(hello.get("challenge", b""))).digest()
            self.call({"method": "authenticate", "username": username, "digest": digest})
        return hello

    def channels(self):
        """Alle zenders met hun services, via de begin-synchronisatie van HTSP."""
        self.send({"method": "enableAsyncMetadata", "epg": 0})
        chans = {}
        while True:
            m = self.recv()
            method = m.get("method")
            if method in ("channelAdd", "channelUpdate"):
                cid = m.get("channelId")
                chans.setdefault(cid, {}).update(m)
            elif method == "initialSyncCompleted":
                return list(chans.values())


def channel_types(host, port=9982, username="", password=""):
    """Geeft {(naam, nummer): {"Radio", "HDTV", ...}} voor alle zenders."""
    c = HTSPClient(host, port)
    try:
        c.login(username, password)
        out = {}
        for ch in c.channels():
            types = {s.get("type", "") for s in ch.get("services", []) if isinstance(s, dict)}
            out[(ch.get("channelName", ""), int(ch.get("channelNumber", 0) or 0))] = types
        return out
    finally:
        c.close()


# -- reclame in opnames ---------------------------------------------------------
# tvheadend leest markeringen uit bestanden naast de opname (Comskip .txt, .edl, VDR-marks) en geeft ze
# via HTSP door. Soort 0 = knippen (zo schrijft Comskip een .edl), 3 = reclame; 1 en 2 (dempen, scène)
# laten we staan.
SKIP_TYPES = (0, 3)


def short_id(uuid):
    """HTSP-nummer van een opname: de eerste 4 bytes van de uuid (zoals tvheadend's idnode_get_short_uuid)."""
    return int.from_bytes(bytes.fromhex(uuid[:8]), "little") & 0x7FFFFFFF


def _segments(reply, min_len=5.0):
    segs = []
    for cp in reply.get("cutpoints") or []:
        if not isinstance(cp, dict) or int(cp.get("type", 0)) not in SKIP_TYPES:
            continue
        a, b = int(cp.get("start", 0)) / 1000.0, int(cp.get("end", 0)) / 1000.0
        if b - a >= min_len:
            segs.append([a, b])
    segs.sort()
    out = []
    for a, b in segs:                       # overlappende of aansluitende blokken samenvoegen
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(x) for x in out]


def dvr_cutpoints(host, port=9982, username="", password="", uuid="", title="", start=0):
    """Reclameblokken van een opname als [(begin, eind), ...] in seconden; [] als er geen zijn."""
    c = HTSPClient(host, port)
    try:
        c.login(username, password)
        if uuid and len(uuid) >= 8:
            try:
                return _segments(c.call({"method": "getDvrCutpoints", "id": short_id(uuid)}))
            except PermissionError:
                pass                        # onbekend nummer: zoek de opname op naam en begintijd
        c.send({"method": "enableAsyncMetadata", "epg": 0})
        best = None
        while True:
            m = c.recv()
            method = m.get("method")
            if method in ("dvrEntryAdd", "dvrEntryUpdate") and m.get("title") == title:
                d = abs(int(m.get("start", 0)) - int(start or 0))
                if d < 1800 and (best is None or d < best[0]):
                    best = (d, m.get("id"))
            elif method == "initialSyncCompleted":
                break
        if best is None:
            return []
        return _segments(c.call({"method": "getDvrCutpoints", "id": best[1]}))
    finally:
        c.close()
