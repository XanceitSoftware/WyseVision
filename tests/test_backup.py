"""Back-up naar USB-stick en terugzetten, ook vanuit het welkomstscherm."""
import io
import json
import os
import sys
import tarfile
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import backup  # noqa: E402


def drain(app, wait=0.3):
    time.sleep(wait)
    while not app.events.empty():
        app.handle(*app.events.get_nowait())


def fake_stick():
    """Een map als 'USB-stick', en een map als /var/lib/tvclient."""
    stick, extra = tempfile.mkdtemp(), tempfile.mkdtemp()
    for d in backup.EXTRA_DIRS:
        os.makedirs(os.path.join(extra, d))
    backup.EXTRA_ROOT = extra
    backup.find_sticks = lambda: [{"dev": "/dev/sdz1", "label": "STICK", "size": "8G", "fs": "vfat"}]
    backup.mount = lambda dev: stick
    backup.umount = lambda: None
    return stick, extra


def test_find_sticks_parses_lsblk():
    out = json.dumps({"blockdevices": [
        {"name": "mmcblk0", "path": "/dev/mmcblk0", "tran": None, "fstype": None, "children": [
            {"name": "mmcblk0p2", "path": "/dev/mmcblk0p2", "tran": None, "fstype": "ext4"}]},
        {"name": "sda", "path": "/dev/sda", "tran": "usb", "fstype": None, "children": [
            {"name": "sda1", "path": "/dev/sda1", "tran": None, "fstype": "vfat", "label": "BACKUP", "size": "14,9G"}]},
        {"name": "sdb", "path": "/dev/sdb", "tran": "usb", "fstype": "iso9660", "label": "Wysevision"}]})
    import subprocess
    orig = subprocess.run
    subprocess.run = lambda *a, **k: type("R", (), {"stdout": out})()
    try:
        got = backup.find_sticks.__wrapped__() if hasattr(backup.find_sticks, "__wrapped__") else _real_find()
    finally:
        subprocess.run = orig
    assert got == [{"dev": "/dev/sda1", "label": "BACKUP", "size": "14,9G", "fs": "vfat"}], got


_real_find = backup.find_sticks


def test_make_read_apply_and_safety():
    d = tempfile.mkdtemp()
    extra = os.path.join(d, "var")
    for x in backup.EXTRA_DIRS:
        os.makedirs(os.path.join(extra, x))
    open(os.path.join(extra, "fonts", "Mijn.ttf"), "wb").write(b"font")
    sp, stp = os.path.join(d, "settings.json"), os.path.join(d, "state.json")
    json.dump({"theme": "zand", "device_name": "Woonkamer", "phone_token": "geheim", "tvh_url": "http://s"},
              open(sp, "w"))
    json.dump({"favs": ["u1"]}, open(stp, "w"))
    man = {"kind": "wysevision-backup", "version": "1.29.0", "created": 1765207800, "room": "Woonkamer"}
    data = backup.make(sp, stp, man, extra_root=extra)
    files = backup._members(data)
    st = json.loads(files["settings.json"])
    assert "device_name" not in st and "phone_token" not in st and st["theme"] == "zand"
    assert files["extra/fonts/Mijn.ttf"] == b"font"
    assert backup.label_for(man).startswith("Woonkamer · ")
    # terugzetten op een andere Wyse: kamer en koppelcode van die Wyse blijven
    d2 = tempfile.mkdtemp()
    extra2 = os.path.join(d2, "var")
    for x in backup.EXTRA_DIRS:
        os.makedirs(os.path.join(extra2, x))
    sp2, stp2 = os.path.join(d2, "settings.json"), os.path.join(d2, "state.json")
    n = backup.apply(data, sp2, stp2, {"device_name": "Zolder", "phone_token": "nieuw"}, extra_root=extra2)
    st2 = json.load(open(sp2))
    assert n == 1 and st2["theme"] == "zand" and st2["device_name"] == "Zolder" and st2["phone_token"] == "nieuw"
    assert json.load(open(stp2)) == {"favs": ["u1"]}
    assert open(os.path.join(extra2, "fonts", "Mijn.ttf"), "rb").read() == b"font"
    # een kwaadaardig bestand: alleen de verwachte bestanden komen eruit
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        def add(name, raw, kind=tarfile.REGTYPE):
            info = tarfile.TarInfo(name)
            info.size, info.type = len(raw), kind
            tar.addfile(info, io.BytesIO(raw))
        add("manifest.json", json.dumps(man).encode())
        add("settings.json", b"{}")
        add("../../etc/passwd", b"x")
        add("/etc/shadow", b"x")
        add("extra/fonts/../../evil", b"x")
        add("extra/onbekend/a", b"x")
        info = tarfile.TarInfo("extra/fonts/link")
        info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(info)
    assert set(backup._members(buf.getvalue())) == {"manifest.json", "settings.json"}
    try:
        backup.read(b"geen tar")
        raise AssertionError("onzin geaccepteerd")
    except backup.BackupError:
        pass


def test_backup_and_restore_in_settings():
    stick, extra = fake_stick()
    app = demo.fake_app()
    app.settings.set("theme", "zand")
    app.settings.set("device_name", "Woonkamer")
    app.favs = {"u0", "u3"}
    app.backup_to_usb()
    drain(app)
    files = os.listdir(os.path.join(stick, backup.FOLDER))
    assert len(files) == 1 and files[0].startswith("wysevision-woonkamer-") and files[0].endswith(".wvbackup")
    assert app.toast["title"] == "Back-up gemaakt op STICK"
    # alles anders zetten, dan terugzetten
    app.settings.set("theme", "nacht")
    app.favs = {"u9"}
    app._save_state()
    app.restore_from_usb()
    drain(app)
    assert app.overlay == "picker" and app.picker["title"] == "Terugzetten van USB-stick"
    app.on_key("OK")                              # de back-up kiezen
    assert app.picker["title"] == "Deze back-up terugzetten?" and app.picker["sel"] == 1   # standaard: Annuleren
    app.on_key("UP")
    app.on_key("OK")                              # Ja, terugzetten
    assert app.settings["theme"] == "zand" and app.restart_at
    state = json.load(open(os.path.join(app.state_dir, "state.json")))
    assert sorted(state["favs"]) == ["u0", "u3"]
    app._save_state()                             # mag niets meer overschrijven tot de herstart
    assert sorted(json.load(open(os.path.join(app.state_dir, "state.json")))["favs"]) == ["u0", "u3"]
    restarted = []
    app.restart_app = lambda: restarted.append(1)
    app.backup_tick(time.time() + 5)
    assert restarted


def test_no_stick_and_empty_stick():
    app = demo.fake_app()
    backup.find_sticks = lambda: []
    app.backup_to_usb()
    drain(app)
    assert app.toast["title"] == "Geen USB-stick gevonden"
    fake_stick()
    app.restore_from_usb()
    drain(app)
    assert app.toast["title"] == "Geen back-up op de stick"


def test_welcome_screen_offers_backup():
    stick, extra = fake_stick()
    old = demo.fake_app()
    old.settings.set("tvh_url", "http://oude-server:9981")
    old.settings.set("theme", "zand")
    old.settings.set("device_name", "Woonkamer")
    old.backup_to_usb()
    drain(old)
    # een nieuwe Wyse, eerste start
    import tempfile as tf
    from tvclient.app import App
    new = App({"tvheadend": {}}, tf.mkdtemp())
    new.player = demo.FakePlayer()
    new.set_device_name = lambda label: new.settings.set("device_name", label)
    new.open_setup(first=True)
    drain(new)
    assert new.su.get("usb")
    new.on_key("OK")                              # taal: Nederlands
    assert new.su["step"] == "restore"
    vm = new._vm_setup()
    assert vm["title"] == "Back-up gevonden" and vm["items"][0]["label"].startswith("Woonkamer")
    new.on_key("OK")                              # terugzetten
    assert new.settings["tvh_url"] == "http://oude-server:9981" and new.settings["theme"] == "zand"
    assert new.su["step"] == "room"
    new.su["sel"] = 1                             # Slaapkamer
    new.on_key("OK")
    assert new.settings["device_name"] == "Slaapkamer" and new.restart_at
    # zonder stick: gewoon door naar het zoeken van de server
    backup.find_sticks = lambda: []
    other = App({"tvheadend": {}}, tf.mkdtemp())
    other.player = demo.FakePlayer()
    other.start_scan = lambda: other.su.update(step="scan")
    other.open_setup(first=True)
    drain(other)
    other.on_key("OK")
    assert other.su["step"] == "scan"


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("back-up: ok")


if __name__ == "__main__":
    run()
