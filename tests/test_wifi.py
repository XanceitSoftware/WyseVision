"""Test van de nmcli-verwerking met verzonnen uitvoer (geen echte wifi nodig)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tvclient import wifi  # noqa: E402

LIST = r"""*:Thuis\:5G:82:WPA2:5180 MHz
 :Thuis\:5G:40:WPA2:2412 MHz
 :Buren:55:WPA1 WPA2:2437 MHz
 :Gast:31::2462 MHz
 ::20:WPA2:2412 MHz
 :Back\\slash:66:WPA3:5500 MHz
"""
CONNS = "Thuis:5G:802-11-wireless\nWired connection 1:802-3-ethernet\n".replace("Thuis:5G", r"Thuis\:5G")
DEVS = "wlan0:wifi:connected:Thuis\\:5G\nenp1s0:ethernet:unavailable:\nlo:loopback:unmanaged:\n"
calls = []


def fake(args, timeout=15):
    calls.append(args)
    if args[-1] == "device" and "DEVICE,TYPE,STATE,CONNECTION" in args:
        return 0, DEVS, ""
    if "list" in args:
        return 0, LIST, ""
    if args[:2] == ["-f", "NAME,TYPE"]:
        return 0, CONNS, ""
    if args[:3] == ["device", "wifi", "connect"]:
        return (0, "ok", "") if args[-1] == "goedwachtwoord" else (4, "", "Error: Connection activation failed: Secrets were required, but not provided.")
    return 0, "", ""


def main():
    assert wifi.split_t(r"a\:b:c\\d:") == ["a:b", "c\\d", ""]
    wifi._run = fake
    wifi.available = lambda: True
    nets = wifi.scan()
    names = [n["ssid"] for n in nets]
    assert names == ["Thuis:5G", "Back\\slash", "Buren", "Gast"], names
    assert nets[0]["in_use"] and nets[0]["band"] == "5 GHz" and nets[0]["signal"] == 82
    assert not nets[3]["secure"] and nets[2]["band"] == "2,4 GHz"
    assert wifi.known() == {"Thuis:5G"}
    assert wifi.wifi_device() == "wlan0"
    st = wifi.status()
    assert st["kind"] == "wifi" and "Thuis:5G" in st["text"] and "82%" in st["text"], st
    ok, msg = wifi.connect("Buren", "foutje123")
    assert not ok and msg == "Wachtwoord klopt niet", msg
    ok, msg = wifi.connect("Buren", "goedwachtwoord")
    assert ok, msg
    ok, _ = wifi.connect("Thuis:5G")
    assert ["connection", "up", "id", "Thuis:5G"] in calls
    print("wifi ok")


if __name__ == "__main__":
    main()
