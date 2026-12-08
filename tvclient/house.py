"""Samen met andere Wyses in huis.

Elke Wyse luistert (als "Samen met andere Wyses" aan staat) op UDP-poort 8340 in het thuisnetwerk:
- "WV-HUIS?"   -> antwoordt wat er hier speelt (zender, opname met positie, stand-by)
- "WV-POS?"    -> antwoordt waar je in elke opname was, met het tijdstip
- {"type": "pos", ...} -> een andere Wyse meldt een nieuwe plek in een opname

Zo kun je meekijken met een andere kamer, en verder kijken waar je in een andere kamer was gebleven.
Alleen lezen en melden: een andere Wyse kan via deze weg niets bedienen.
"""
import json
import secrets
import socket
import threading
import time

PORT = 8340
ASK_STATUS = b"WV-HUIS?"
ASK_POS = b"WV-POS?"
BROADCAST = ("255.255.255.255", PORT)


def room_name(hostname):
    """wysevision-woonkamer -> Woonkamer; wysevision -> Wysevision."""
    h = (hostname or "").split(".")[0]
    if h.startswith("wysevision-"):
        h = h[len("wysevision-"):]
    h = h.replace("-", " ").strip()
    return (h[:1].upper() + h[1:]) if h else "Wysevision"


class House:
    """status(): dict met wat hier speelt; positions(): {uuid: [pos, t]}; on_pos(uuid, pos, t, room)."""

    def __init__(self, status, positions, on_pos, name, port=PORT):
        self.status, self.positions, self.on_pos = status, positions, on_pos
        self.name, self.port = name, port
        self.id = secrets.token_hex(4)          # eigen berichten herkennen
        self.sock = None

    def start(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind(("0.0.0.0", self.port))
        except OSError:
            return False
        s.settimeout(1.0)                       # zo merkt de luisteraar snel dat hij moet stoppen
        self.sock = s
        self.thread = threading.Thread(target=self._run, args=(s,), daemon=True)
        self.thread.start()
        return True

    def stop(self):
        s, self.sock = self.sock, None
        if s:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass
        if getattr(self, "thread", None):
            self.thread.join(timeout=2)         # pas klaar als de poort echt vrij is

    def _reply(self, addr, data):
        sock = self.sock
        if sock is None:
            return
        try:
            sock.sendto(json.dumps(data).encode("utf-8"), addr)
        except OSError:
            pass

    def _run(self, sock):
        while sock is self.sock:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                if data.startswith(ASK_STATUS):
                    asker = data[len(ASK_STATUS):].decode() or ""
                    if asker != self.id:
                        self._reply(addr, {"type": "status", "id": self.id, "name": self.name,
                                           "room": room_name(self.name), "watch": self.status()})
                elif data.startswith(ASK_POS):
                    asker = data[len(ASK_POS):].decode() or ""
                    if asker != self.id:
                        self._reply(addr, {"type": "positions", "id": self.id, "room": room_name(self.name),
                                           "items": self.positions()})
                elif data[:1] == b"{":
                    msg = json.loads(data)
                    if msg.get("type") == "pos" and msg.get("id") != self.id:
                        self.on_pos(str(msg["uuid"]), int(msg["pos"]), float(msg["t"]), str(msg.get("room", "")))
            except (ValueError, KeyError, TypeError, UnicodeDecodeError):
                continue

    # -- vragen en melden ------------------------------------------------------
    def _ask(self, question, timeout, targets):
        """Vraag stellen aan alle Wyses; antwoorden van anderen teruggeven."""
        out = []
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(0.2)
            for t in targets or [BROADCAST]:
                s.sendto(question + self.id.encode(), t if targets else (BROADCAST[0], self.port))
            end = time.time() + timeout
            while time.time() < end:
                try:
                    data, addr = s.recvfrom(65535)
                except socket.timeout:
                    continue
                try:
                    msg = json.loads(data)
                except ValueError:
                    continue
                if msg.get("id") != self.id:
                    msg["ip"] = addr[0]
                    out.append(msg)
        except OSError:
            pass
        finally:
            s.close()
        return out

    def ask_status(self, timeout=0.8, targets=None):
        seen, out = set(), []
        for m in self._ask(ASK_STATUS, timeout, targets):
            if m.get("type") == "status" and m["id"] not in seen:
                seen.add(m["id"])
                out.append(m)
        return sorted(out, key=lambda m: m.get("room", ""))

    def ask_positions(self, timeout=0.6, targets=None):
        return [m for m in self._ask(ASK_POS, timeout, targets) if m.get("type") == "positions"]

    def tell_pos(self, uuid, pos, t, targets=None):
        msg = json.dumps({"type": "pos", "id": self.id, "room": room_name(self.name), "uuid": uuid,
                          "pos": int(pos), "t": t}).encode("utf-8")
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for tg in targets or [(BROADCAST[0], self.port)]:
                s.sendto(msg, tg)
        except OSError:
            pass
        finally:
            s.close()
