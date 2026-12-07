"""Naam van dit apparaat: elke Wyse in huis een eigen netwerknaam (wysevision-woonkamer)."""
import re
import socket
import subprocess
import unicodedata

ROOMS = ["Woonkamer", "Slaapkamer", "Keuken", "Zolder", "Kinderkamer", "Logeerkamer", "Kantoor",
         "Hobbykamer", "Garage", "Tuinhuis", "Caravan"]
HELPER = "/usr/local/sbin/wysevision-hostname"


def slug(label):
    s = unicodedata.normalize("NFKD", label or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:40].strip("-")


def hostname_for(label):
    s = slug(label)
    return "wysevision-" + s if s else "wysevision"


def current_hostname():
    try:
        return socket.gethostname()
    except OSError:
        return "wysevision"


def apply(label):
    """Zet de netwerknaam; geeft (gelukt, melding)."""
    name = hostname_for(label)
    try:
        r = subprocess.run(["sudo", "-n", HELPER, name], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if r.returncode != 0:
        return False, (r.stderr or r.stdout or "mislukt").strip().splitlines()[-1][:80]
    return True, name


def choices(current):
    out = [("", "Geen (wysevision)")] + [(r, r) for r in ROOMS]
    if current and current not in ROOMS:
        out.append((current, current))
    return out
