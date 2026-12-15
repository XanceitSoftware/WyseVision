"""Onderweg kijken: via Tailscale bij tvheadend thuis komen.

Thuis praat Wysevision gewoon met het adres uit het welkomstscherm. Is dat
adres niet bereikbaar en is de Wyse gekoppeld met Tailscale, dan neemt hij
het Tailscale-adres van de server ("onderweg"). Aan de stream zelf verandert
niets: dezelfde zenders, hetzelfde streamprofiel.

De Wyse draait tailscaled (zie install.sh); gebruiker tv is daar operator van,
dus koppelen en ontkoppelen gaan zonder sudo.
"""
import getpass
import json
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timezone

import requests

TS = "tailscale"
CHECK_URL = "http://connectivitycheck.gstatic.com/generate_204"
AWAY_RECHECK = 120          # onderweg: zo vaak kijken of het thuisadres er weer is
EXPIRY_WARN_DAYS = 14
URL_RE = re.compile(r"https://\S+")


# == Tailscale zelf ===========================================================
def ts_available():
    return shutil.which(TS) is not None


def ts_status():
    """Toestand van tailscaled als dict, of None als het niet draait of niet geïnstalleerd is."""
    if not ts_available():
        return None
    try:
        out = subprocess.run([TS, "status", "--json"], capture_output=True, text=True, timeout=6).stdout
        st = json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    me = st.get("Self") or {}
    peers = []
    for p in (st.get("Peer") or {}).values():
        ips = p.get("TailscaleIPs") or []
        ip4 = next((ip for ip in ips if "." in ip), ips[0] if ips else "")
        if ip4:
            peers.append({"name": p.get("HostName") or (p.get("DNSName") or "").split(".")[0],
                          "ip": ip4, "online": bool(p.get("Online")), "os": p.get("OS") or ""})
    ips = me.get("TailscaleIPs") or []
    return {"state": st.get("BackendState") or "", "name": me.get("HostName") or "",
            "ip": next((ip for ip in ips if "." in ip), ""), "expiry": _parse_time(me.get("KeyExpiry")),
            "peers": sorted(peers, key=lambda p: (not p["online"], p["name"].lower()))}


def _parse_time(text):
    if not text or text.startswith("0001"):
        return 0
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return 0


def state_label(st):
    if st is None:
        return "niet geïnstalleerd" if not ts_available() else "start niet"
    return {"Running": "gekoppeld", "NeedsLogin": "niet gekoppeld", "NeedsMachineAuth": "wacht op goedkeuring",
            "Stopped": "uitgezet", "Starting": "bezig…", "NoState": "bezig…"}.get(st["state"], st["state"].lower())


# == bereikbaarheid ===========================================================
def split_url(url):
    p = urllib.parse.urlsplit(url if "://" in url else "http://" + url)
    return p.scheme or "http", p.hostname or "", p.port or (443 if p.scheme == "https" else 9981), p.path.rstrip("/")


def with_host(url, host):
    """Zelfde adres (schema, poort, pad), andere host: thuisadres → Tailscale-adres."""
    scheme, _, port, path = split_url(url)
    return f"{scheme}://{host}:{port}{path}"


def tcp_ok(host, port, timeout=2.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def is_tvheadend(url, auth=None, timeout=4.0):
    """Echt tvheadend daar (en niet toevallig iets anders op die poort in een hotelnetwerk)?"""
    scheme, host, port, _ = split_url(url)
    if not host or not tcp_ok(host, port, min(timeout, 2.0)):
        return False
    try:
        r = requests.get(url.rstrip("/") + "/api/serverinfo", auth=auth, timeout=timeout)
        return r.status_code == 200 and "sw_version" in r.json()
    except (requests.RequestException, ValueError):
        return False


def internet_check():
    """'ok', 'portal' (wifi wil eerst inloggen, zoals in hotels) of 'offline'."""
    try:
        r = requests.get(CHECK_URL, timeout=4, allow_redirects=False)
    except requests.RequestException:
        return "offline"
    return "ok" if r.status_code == 204 else "portal"


def pick_route(home, away, auth, ts_running):
    """Waarheen nu? Geeft (soort, adres): thuis, onderweg, of geen (met de reden: portal/offline/…)."""
    if home and is_tvheadend(home, auth):
        return "thuis", home
    if away and ts_running and is_tvheadend(away, auth, timeout=6.0):
        return "onderweg", away
    net = internet_check()
    if net != "ok":
        return net, ""
    if not away:
        return "geen-server", ""
    return "ts-uit" if not ts_running else "server-weg", ""


def find_servers(peers, home_url, auth):
    """Tailscale-apparaten waar tvheadend op draait (op dezelfde poort als thuis)."""
    found, lock = [], threading.Lock()

    def probe(p):
        url = with_host(home_url, p["ip"])
        if is_tvheadend(url, auth, timeout=5.0):
            with lock:
                found.append({"name": p["name"], "ip": p["ip"], "url": url})

    threads = [threading.Thread(target=probe, args=(p,), daemon=True) for p in peers if p["online"]]
    for t in threads:
        t.start()
    for t in threads:
        t.join(9)
    return sorted(found, key=lambda f: f["name"].lower())


def qr_image(text, box=6):
    """QR-code als PIL-beeld (zwart op wit), of None zonder python3-qrcode."""
    try:
        import qrcode
    except ImportError:
        return None
    q = qrcode.QRCode(border=2, box_size=box, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(text)
    q.make(fit=True)
    return q.make_image(fill_color="black", back_color="white").get_image().convert("RGB")


# == in de app =================================================================
class OnderwegMixin:
    def _init_onderweg(self):
        self.route = ""                 # "", "thuis" of "onderweg"
        self.route_busy = False
        self.route_last = 0.0
        self.ts = None                  # laatste ts_status()
        self.ts_at = 0.0
        self.ts_login = None            # {"url", "qr", "msg", "proc"} tijdens koppelen
        self.ts_found = []
        self.ts_finding = False
        self.ts_warned = ""

    # -- adressen -----------------------------------------------------------
    def home_url(self):
        return (self.tvh_config().get("url") or "").rstrip("/")

    def away_url(self):
        return (self.settings["tvh_remote"] or "").rstrip("/")

    def tvh_auth(self):
        return self.tvh.session.auth

    # -- toestand van Tailscale (in de achtergrond) ---------------------------
    def ts_refresh(self):
        self.ts_at = time.time()
        self._bg(ts_status, "ts-status")

    def ts_running(self):
        return bool(self.ts and self.ts["state"] == "Running")

    # -- kiezen tussen thuis en onderweg -----------------------------------------
    def route_check(self, force=False):
        """Na een verbindingsfout (of periodiek onderweg): opnieuw kiezen. Alleen als er een
        onderweg-adres is ingesteld; anders blijft alles zoals het altijd was."""
        if self.route_busy or not self.away_url():
            return
        t = time.time()
        if not force and t - self.route_last < 15:
            return
        self.route_busy, self.route_last = True, t
        home, away, auth = self.home_url(), self.away_url(), self.tvh_auth()

        def job():
            st = ts_status()
            return st, pick_route(home, away, auth, bool(st and st["state"] == "Running"))
        self._bg(job, "route")

    def route_apply(self, kind, url):
        before = self.route
        if kind in ("thuis", "onderweg"):
            self.route = kind
            if url != self.tvh.base:
                self.tvh.base = url
                self.server_status = "verbinden…"
                self.refresh_all()
                if self.current and not self.standby and not self.rec_play:
                    self.tune(self.current, show_info=False)
            if kind != before and before:
                if kind == "onderweg":
                    self.flash("Onderweg kijken", "Verbonden met tvheadend thuis via Tailscale",
                               color=self.painter_accent(), seconds=5)
                else:
                    self.flash("Weer thuis", "Verbonden via het thuisnetwerk", color=self.painter_accent())
            elif kind == "onderweg" and not before:
                self.flash("Onderweg kijken", "Verbonden met tvheadend thuis via Tailscale",
                           color=self.painter_accent(), seconds=5)
            self.dirty = True
            return
        why = {"portal": ("Deze wifi vraagt om inloggen",
                          "Dat kan de Wyse niet zelf. Gebruik de hotspot van je telefoon of een reisrouter"),
               "offline": ("Geen internet", "Controleer de wifi onder Instellingen → Verbinding"),
               "ts-uit": ("Tailscale is niet gekoppeld", "Instellingen → Verbinding → Koppelen"),
               "server-weg": ("Server thuis niet bereikbaar via Tailscale",
                              "Staat de server aan, met Tailscale ingelogd?")}.get(kind)
        if why:
            self.toast = {"title": why[0], "sub": why[1]}
            self.dirty = True

    # -- koppelen ---------------------------------------------------------------
    def ts_link(self):
        if not ts_available():
            return self.flash("Tailscale is niet geïnstalleerd", "Werk Wysevision bij en probeer het opnieuw")
        self.ts_login = {"url": "", "qr": None, "msg": "Koppeling aanvragen…", "proc": None, "done": False}
        self.close_overlay()
        self.overlay = "tslogin"
        self.dirty = True
        host = socket.gethostname()

        def run():
            try:
                proc = subprocess.Popen([TS, "up", "--reset", "--hostname=" + host, "--accept-dns=false",
                                         "--operator=" + getpass.getuser()],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            except OSError as exc:
                self.events.put(("ts-login-error", exc))
                return
            self.events.put(("ts-proc", proc))
            for line in proc.stdout:
                m = URL_RE.search(line)
                if m:
                    url = m.group(0)
                    self.events.put(("ts-url", (url, qr_image(url))))
            code = proc.wait()
            self.events.put(("ts-login", code))
        threading.Thread(target=run, daemon=True).start()

    def ts_cancel(self):
        lg = self.ts_login
        if lg and lg.get("proc") and lg["proc"].poll() is None:
            try:
                lg["proc"].terminate()
            except OSError:
                pass
        self.ts_login = None

    def ts_unlink(self):
        def job():
            subprocess.run([TS, "logout"], capture_output=True, timeout=15)
            return ts_status()
        self._bg(job, "ts-status")
        self.settings.set("tvh_remote", "")
        self.settings.set("tvh_remote_name", "")
        self.ts_found = []
        if self.route == "onderweg":
            self.route_apply("thuis", self.home_url())
        self.route = ""
        self.flash("Tailscale ontkoppeld", "Onderweg kijken staat uit")

    def ts_find(self):
        if not self.ts_running():
            return self.flash("Eerst koppelen", "Instellingen → Verbinding → Koppelen")
        if self.ts_finding:
            return
        self.ts_finding = True
        self.flash("Server zoeken…", "Alle apparaten in je Tailscale-netwerk langs", color=self.painter_accent())
        peers, home, auth = self.ts["peers"], self.home_url(), self.tvh_auth()
        self._bg(lambda: find_servers(peers, home, auth), "ts-found")

    def ts_choose(self, url):
        hit = next((f for f in self.ts_found if f["url"] == url), None)
        self.settings.set("tvh_remote", url or "")
        self.settings.set("tvh_remote_name", hit["name"] if hit else "")
        self.dirty = True

    # -- toetsen en beeld -------------------------------------------------------
    def key_tslogin(self, key):
        if key in ("BACK", "HOME", "OK") and (key != "OK" or (self.ts_login or {}).get("done")):
            self.ts_cancel()
            self.close_overlay()
            self.open_settings()
            names = [name for name, _ in self.menu()]
            if "Onderweg" in names:
                self.set_sec = names.index("Onderweg")

    def _vm_tslogin(self):
        lg = self.ts_login or {}
        return {"url": lg.get("url", ""), "qr": id(lg.get("qr")) if lg.get("qr") else 0,
                "msg": lg.get("msg", ""), "done": lg.get("done", False), "name": socket.gethostname()}

    def handle_onderweg(self, kind, data):
        if kind == "ts-status":
            self.ts = data
            self.dirty = True
        elif kind == "ts-status-error":
            self.ts = None
        elif kind == "route":
            st, (where, url) = data
            self.route_busy = False
            self.ts = st
            self.route_apply(where, url)
        elif kind == "route-error":
            self.route_busy = False
        elif kind == "ts-proc":
            if self.ts_login:
                self.ts_login["proc"] = data
            else:
                try:
                    data.terminate()
                except OSError:
                    pass
        elif kind == "ts-url":
            if self.ts_login:
                self.ts_login.update(url=data[0], qr=data[1], msg="Wachten tot je inlogt…")
                if self.painter is not None:
                    self.painter.ts_qr = data[1]
                self.dirty = True
        elif kind == "ts-login":
            lg = self.ts_login
            if lg:
                if data == 0:
                    lg.update(done=True, msg="Gekoppeld! Wysevision zoekt nu je server.")
                else:
                    lg.update(msg="Koppelen is niet gelukt. Druk op Terug en probeer het opnieuw.")
                self.dirty = True
            if data == 0:
                def job():
                    for _ in range(10):        # even wachten tot de andere apparaten bekend zijn
                        st = ts_status()
                        if st and st["state"] == "Running" and st["peers"]:
                            return st
                        time.sleep(1)
                    return ts_status()
                self._bg(job, "ts-linked")
        elif kind == "ts-linked":
            self.ts = data
            if not self.away_url():
                self.ts_find()
            self.dirty = True
        elif kind == "ts-login-error":
            if self.ts_login:
                self.ts_login["msg"] = f"Lukt niet: {data}"[:90]
                self.dirty = True
        elif kind == "ts-found":
            self.ts_finding = False
            self.ts_found = data
            if not data:
                self.flash("Geen server gevonden",
                           "Installeer Tailscale op de tvheadend-server en log in met hetzelfde account", seconds=6)
            else:
                if self.away_url() not in [f["url"] for f in data]:
                    self.ts_choose(data[0]["url"])
                names = ", ".join(f["name"] for f in data)
                self.flash("Server gevonden", names if len(data) > 1 else f"{data[0]['name']} · onderweg kijken staat klaar",
                           color=self.painter_accent(), seconds=5)
            if self.overlay == "tslogin":
                self.ts_cancel()
                self.close_overlay()
            self.dirty = True
        elif kind == "ts-found-error":
            self.ts_finding = False
        else:
            return False
        return True

    def onderweg_tick(self, t):
        if not ts_available():
            return
        if t - self.ts_at > (5 if self.overlay == "settings" else 600):
            self.ts_refresh()
        if self.route == "onderweg" and t - self.route_last > AWAY_RECHECK:
            self.route_check()                       # thuisadres weer bereikbaar? dan terug
        exp = (self.ts or {}).get("expiry") or 0
        if exp and self.ts_running() and exp - t < EXPIRY_WARN_DAYS * 86400:
            day = time.strftime("%Y-%m-%d")
            if self.ts_warned != day and not self.overlay:
                self.ts_warned = day
                days = max(0, int((exp - t) // 86400))
                self.notice("server", "Tailscale-koppeling verloopt",
                            f"over {days} dagen. Zet 'key expiry' uit voor deze Wyse op login.tailscale.com")

    def onderweg_badge(self):
        return [("away", "ONDERWEG")] if self.route == "onderweg" else []


def expiry_label(st):
    exp = (st or {}).get("expiry") or 0
    if not exp:
        return "verloopt niet" if st and st.get("state") == "Running" else "–"
    return time.strftime("%d-%m-%Y", time.localtime(exp))
