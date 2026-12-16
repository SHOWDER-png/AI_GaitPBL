#!/usr/bin/env python3
"""Join the FRDM-i.MX95 to a WPA2-Personal Wi-Fi network over the USB debug cable (Mac side).
Usage: python3 nxp-edge/vision/board/wifi_join.py   (needs pyserial; see CONNECT_AND_CONTROL.md)
The password is typed here, on the Mac, and never leaves it: only the derived WPA key
(PBKDF2, what wpa_passphrase would compute) is written to the board."""
import getpass, hashlib, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imx_serial as imx  # serial helper in this folder (logs in, runs commands)

imx.login()
imx.run("stty echo", 5)
imx.run("ip link set mlan0 up", 10)
def decode_iw(name):
    # iw prints non-printable/space bytes as \xNN (e.g. a trailing space -> "\x20")
    raw = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]), name.encode())
    return raw
found = {}
for _ in range(3):  # a single scan often misses phone hotspots
    out, _ = imx.run("iw dev mlan0 scan 2>/dev/null | sed -n 's/^[[:space:]]*SSID: //p'", 30)
    for line in out.splitlines():
        line = line.rstrip("\r")
        if line and not line.startswith(("echo", "iw dev", "# echo")) and "__E" not in line:
            raw = decode_iw(line)
            found[raw] = raw.decode(errors="replace")
ssids = sorted(found)
print("\nNetworks the board can see:")
for i, raw in enumerate(ssids, 1):
    shown = found[raw]
    note = "   (name ends with a space)" if shown != shown.rstrip() else ""
    print(f"  {i}. {shown!r}{note}")
choice = input("\nNumber of the network to join: ").strip()
ssid = ssids[int(choice) - 1]          # raw bytes, exactly as broadcast
pw = getpass.getpass(f"Password for {found[ssid]!r} (not shown): ")
psk = hashlib.pbkdf2_hmac("sha1", pw.encode(), ssid, 4096, 32).hex()
del pw
conf = ("ctrl_interface=/var/run/wpa_supplicant\nupdate_config=1\n"
        f"network={{\n  ssid={ssid.hex()}\n  psk={psk}\n}}\n")
cmd = ("umask 077; mkdir -p /etc/wpa_supplicant; cat > /etc/wpa_supplicant/wpa_supplicant-mlan0.conf <<'WPAEOF'\n"
       + conf + "WPAEOF\n"
       "cp /etc/wpa_supplicant/wpa_supplicant-mlan0.conf /etc/wpa_supplicant-mlan0.conf; "
       "killall udhcpc 2>/dev/null; "
       "if [ -f /etc/systemd/system/gait-wifi-dhcp.service ]; then "
       "systemctl restart wpa_supplicant@mlan0.service gait-wifi-dhcp.service; sleep 15; "
       "else killall wpa_supplicant 2>/dev/null; sleep 1; "
       "wpa_supplicant -B -D nl80211 -i mlan0 -c /etc/wpa_supplicant/wpa_supplicant-mlan0.conf && sleep 6 && "
       "udhcpc -i mlan0 -n -q -t 8 >/dev/null 2>&1; fi; ip -4 -br addr show mlan0")
out, rc = imx.run(cmd, 90)
m = re.search(r"mlan0\s+\S+\s+(\d+\.\d+\.\d+\.\d+)", out)
if m:
    print(f"\nConnected. Board IP address: {m.group(1)}")
else:
    print("\nNo IP address yet: wrong password, or the network blocks new devices. Run again to retry.")
