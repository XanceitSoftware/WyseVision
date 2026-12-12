"""Back-up van de instellingen naar een USB-stick, en terugzetten.

Een back-up is één bestand (tar.gz) in de map Wysevision-backup op de stick:
  manifest.json   wat, wanneer, van welke Wyse
  settings.json   alle instellingen, zonder de kamernaam en de koppelcode van de telefoon
  state.json      favorieten, herinneringen, waar je was in opnames, enz.
  extra/fonts/…, extra/twitch/…, extra/talen/…   eigen lettertypes, Twitch-sleutel, eigen vertalingen
Niet mee: Spotify-inlog, Tailscale-koppeling en de kamernaam (die horen bij het apparaat).
"""
import io
import json
import os
import re
import subprocess
import tarfile
import time
from datetime import datetime

HELPER = "/usr/local/sbin/wysevision-usb"
FOLDER = "Wysevision-backup"
SUFFIX = ".wvbackup"
EXTRA_ROOT = "/var/lib/tvclient"
EXTRA_DIRS = ("fonts", "twitch", "talen")
FILESYSTEMS = ("vfat", "exfat", "ntfs", "ext2", "ext3", "ext4")
NOT_IN_BACKUP = ("device_name", "phone_token", "jf_device_id", "jf_token", "jf_user_id")
MAX_FILE = 20 * 1024 * 1024
MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]


class BackupError(Exception):
    pass


# == de stick ==================================================================================
def find_sticks():
    """USB-sticks met een bruikbaar bestandssysteem: [{"dev", "label", "size", "fs"}]."""
    try:
        out = subprocess.run(["lsblk", "-J", "-o", "NAME,PATH,TRAN,FSTYPE,LABEL,SIZE,TYPE"],
                             capture_output=True, text=True, timeout=10).stdout
        tree = json.loads(out).get("blockdevices", [])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    found = []
    for disk in tree:
        if disk.get("tran") != "usb":
            continue
        for part in (disk.get("children") or [disk]):
            if (part.get("fstype") or "") in FILESYSTEMS:
                found.append({"dev": part.get("path") or "/dev/" + part["name"],
                              "label": part.get("label") or "USB-stick", "size": part.get("size") or "",
                              "fs": part["fstype"]})
    return found


def mount(dev):
    r = subprocess.run(["sudo", "-n", HELPER, "mount", dev], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise BackupError((r.stderr or r.stdout or "koppelen mislukt").strip().splitlines()[-1][:80])
    return r.stdout.strip().splitlines()[-1]


def umount():
    subprocess.run(["sudo", "-n", HELPER, "umount"], capture_output=True, text=True, timeout=60)


def with_stick(fn):
    """Eerste stick koppelen, fn(map op de stick, stick) uitvoeren, altijd weer loskoppelen."""
    sticks = find_sticks()
    if not sticks:
        raise BackupError("geen stick")
    stick = sticks[0]
    mnt = mount(stick["dev"])
    try:
        return fn(os.path.join(mnt, FOLDER), stick)
    finally:
        umount()


# == maken ======================================================================================
def label_for(manifest):
    """'Woonkamer · 8 dec 16:30'."""
    t = datetime.fromtimestamp(manifest.get("created", 0))
    return f"{manifest.get('room') or 'Wysevision'} · {t.day} {MONTHS[t.month - 1]} {t:%H:%M}"


def make(settings_path, state_path, manifest, extra_root=None):
    """De back-up als bytes."""
    extra_root = extra_root or EXTRA_ROOT
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        def add(name, data):
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), int(time.time()), 0o644
            tar.addfile(info, io.BytesIO(data))
        add("manifest.json", json.dumps(manifest, indent=1).encode())
        try:
            with open(settings_path) as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        for k in NOT_IN_BACKUP:
            st.pop(k, None)
        add("settings.json", json.dumps(st, indent=1).encode())
        try:
            with open(state_path, "rb") as f:
                add("state.json", f.read())
        except OSError:
            pass
        for d in EXTRA_DIRS:
            folder = os.path.join(extra_root, d)
            for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                path = os.path.join(folder, name)
                if os.path.isfile(path) and os.path.getsize(path) <= MAX_FILE:
                    with open(path, "rb") as f:
                        add(f"extra/{d}/{name}", f.read())
    return buf.getvalue()


def file_name(room, created):
    slug = re.sub(r"[^a-z0-9]+", "-", (room or "wysevision").lower()).strip("-") or "wysevision"
    return f"wysevision-{slug}-{datetime.fromtimestamp(created):%Y-%m-%d-%H%M}{SUFFIX}"


def write_to(folder, data, name):
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(folder, name))
    return name


# == lezen en terugzetten =========================================================================
def _members(data):
    """Alleen de verwachte, gewone bestanden uit een back-up: {naam: bytes}."""
    ok = re.compile(r"^(manifest\.json|settings\.json|state\.json|extra/(%s)/[^/\\]+)$" % "|".join(EXTRA_DIRS))
    out = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for m in tar.getmembers():
                name = m.name.lstrip("./")
                if not m.isfile() or not ok.match(name) or m.size > MAX_FILE or ".." in name:
                    continue
                out[name] = tar.extractfile(m).read()
    except (tarfile.TarError, OSError, EOFError):
        raise BackupError("geen geldige back-up")
    return out


def read(data):
    """Manifest van een back-up, of BackupError."""
    files = _members(data)
    try:
        man = json.loads(files["manifest.json"])
    except (KeyError, ValueError):
        raise BackupError("geen geldige back-up")
    if man.get("kind") != "wysevision-backup":
        raise BackupError("geen back-up van Wysevision")
    return man


def list_folder(folder):
    """Back-ups in een map, nieuwste eerst: [{"name", "data", "manifest", "label"}]."""
    out = []
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if not name.endswith(SUFFIX):
            continue
        try:
            with open(os.path.join(folder, name), "rb") as f:
                data = f.read(MAX_FILE * 4)
            man = read(data)
        except (OSError, BackupError):
            continue
        out.append({"name": name, "data": data, "manifest": man, "label": label_for(man)})
    out.sort(key=lambda b: b["manifest"].get("created", 0), reverse=True)
    return out


def apply(data, settings_path, state_path, keep, extra_root=None):
    """Back-up terugzetten. keep: instellingen die van deze Wyse blijven (kamernaam, koppelcode)."""
    extra_root = extra_root or EXTRA_ROOT
    read(data)
    files = _members(data)
    try:
        st = json.loads(files.get("settings.json", b"{}"))
    except ValueError:
        raise BackupError("instellingen in de back-up zijn beschadigd")
    for k in NOT_IN_BACKUP:
        st.pop(k, None)
    st.update({k: v for k, v in keep.items() if v is not None})

    def write(path, raw):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
    write(settings_path, json.dumps(st, indent=1).encode())
    if "state.json" in files:
        json.loads(files["state.json"])                 # moet geldig zijn, anders liever niet
        write(state_path, files["state.json"])
    n_extra = 0
    for name, raw in files.items():
        if name.startswith("extra/"):
            _, d, base = name.split("/", 2)
            try:
                write(os.path.join(extra_root, d, os.path.basename(base)), raw)
                n_extra += 1
            except OSError:
                pass                                    # map niet schrijfbaar: de rest gaat gewoon door
    return n_extra
