"""Wifi via NetworkManager (nmcli). Alles is ook zonder wifi-hardware veilig aan te roepen."""
import shutil
import subprocess
import time

NMCLI = shutil.which("nmcli") or "/usr/bin/nmcli"


def split_t(line):
    """Een regel van ‘nmcli -t -e yes’ in velden splitsen (\\: en \\\\ zijn ontsnapt)."""
    out, cur, i = [], "", 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i + 1]
            i += 2
            continue
        if c == ":":
            out.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    out.append(cur)
    return out


def _run(args, timeout=15):
    try:
        p = subprocess.run([NMCLI, "-t", "-e", "yes"] + args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
    return p.returncode, p.stdout, p.stderr


_avail = None


def available():
    global _avail
    if _avail is None:
        _avail = shutil.which("nmcli") is not None
    return _avail


# -- achtergrondpeiling: de interface leest alleen deze waarden, roept zelf nooit nmcli aan --
_cache = {"has": False, "status": {"kind": "", "text": ""}}


def poll_once():
    if not available():
        return
    _cache["has"] = wifi_device() is not None
    _cache["status"] = status()


def start_poller(interval=10):
    import threading

    def loop():
        global _avail
        while True:
            _avail = None                    # nmcli kan door een update erbij gekomen zijn
            try:
                poll_once()
            except Exception:
                pass
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True).start()


def cached_has_wifi():
    return _cache["has"]


def cached_status():
    return _cache["status"]


_dev_cache = (0.0, None)


def devices():
    """[(apparaat, type, toestand, verbinding)] van alle netwerkapparaten."""
    global _dev_cache
    if time.time() - _dev_cache[0] < 3 and _dev_cache[1] is not None:
        return _dev_cache[1]
    code, out, _ = _run(["-f", "DEVICE,TYPE,STATE,CONNECTION", "device"], timeout=5)
    devs = [tuple(split_t(l)[:4]) for l in out.splitlines() if l] if code == 0 else []
    _dev_cache = (time.time(), devs)
    return devs


def wifi_device():
    return next((d[0] for d in devices() if d[1] == "wifi"), None)


def has_wifi():
    return available() and wifi_device() is not None


def status():
    """Korte omschrijving van de verbinding: kabel, wifi (met naam) of geen."""
    if not available():
        return {"kind": "", "text": ""}
    eth = next((d for d in devices() if d[1] == "ethernet" and d[2].startswith("connected")), None)
    wifi = next((d for d in devices() if d[1] == "wifi"), None)
    if wifi and wifi[2].startswith("connected"):
        sig = next((n["signal"] for n in scan(rescan=False) if n["in_use"]), None) if not eth else None
        text = f"wifi · {wifi[3]}" + (f" · {sig}%" if sig is not None else "")
        if eth:
            text = "kabel (wifi " + wifi[3] + " als reserve)"
        return {"kind": "eth" if eth else "wifi", "text": text, "ssid": wifi[3]}
    if eth:
        return {"kind": "eth", "text": "kabel"}
    if wifi:
        return {"kind": "none", "text": "niet verbonden" if not wifi[2].startswith("connecting") else "verbinden…"}
    return {"kind": "none", "text": "geen netwerk"}


def known():
    code, out, _ = _run(["-f", "NAME,TYPE", "connection", "show"], timeout=5)
    if code != 0:
        return set()
    return {f[0] for f in (split_t(l) for l in out.splitlines() if l) if len(f) > 1 and "wireless" in f[1]}


def scan(rescan=True):
    """Netwerken in de buurt, sterkste eerst; elk netwerk één keer."""
    args = ["-f", "IN-USE,SSID,SIGNAL,SECURITY,FREQ", "device", "wifi", "list"]
    code, out, _ = _run(args + ["--rescan", "yes" if rescan else "no"], timeout=25 if rescan else 8)
    if code != 0 and rescan:                   # te snel opnieuw zoeken mag niet; dan de vorige lijst
        code, out, _ = _run(args + ["--rescan", "no"], timeout=10)
    nets = {}
    for line in out.splitlines():
        f = split_t(line)
        if len(f) < 5 or not f[1]:
            continue
        try:
            sig = int(f[2])
        except ValueError:
            sig = 0
        sec = f[3].strip()
        freq = f[4].split()[0] if f[4] else ""
        n = {"ssid": f[1], "signal": sig, "secure": sec not in ("", "--"), "security": sec,
             "in_use": f[0].strip() == "*", "band": "5 GHz" if freq.startswith("5") else ("6 GHz" if freq.startswith("6")
                                                                                         else "2,4 GHz")}
        old = nets.get(n["ssid"])
        if not old or n["in_use"] or (n["signal"] > old["signal"] and not old["in_use"]):
            nets[n["ssid"]] = n
    return sorted(nets.values(), key=lambda n: (not n["in_use"], -n["signal"]))


def _err(err, out):
    msg = (err or out or "").strip().splitlines()
    text = msg[-1] if msg else "onbekende fout"
    if "Secrets were required" in text or "password" in text.lower() or "802-1x" in text:
        return "Wachtwoord klopt niet"
    if "No network with SSID" in text:
        return "Netwerk niet gevonden"
    if "Not authorized" in text or "not authorized" in text:
        return "Geen toestemming (installeer de update opnieuw)"
    return text.replace("Error: ", "")[:90]


def connect(ssid, password=None):
    """Verbinden; geeft (gelukt, melding)."""
    if ssid in known() and not password:
        code, out, err = _run(["connection", "up", "id", ssid], timeout=45)
    else:
        if ssid in known():
            _run(["connection", "delete", "id", ssid], timeout=10)
        args = ["device", "wifi", "connect", ssid]
        if password:
            args += ["password", password]
        code, out, err = _run(args, timeout=45)
    if code == 0:
        global _dev_cache
        _dev_cache = (0.0, None)
        return True, f"Verbonden met {ssid}"
    return False, _err(err, out)


def forget(ssid):
    code, out, err = _run(["connection", "delete", "id", ssid], timeout=10)
    return code == 0, ("Netwerk vergeten" if code == 0 else _err(err, out))
