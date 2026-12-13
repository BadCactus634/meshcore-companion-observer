#!/usr/bin/env python3
"""Flash and configure a MeshCore companion observer on an ESP32 board.

Usage:
  python flash_and_configure.py --port COM5 --bin tbeam-obs-it-v1.19.0-merged.bin --config observer.ini
  python flash_and_configure.py --port COM5 --config observer.ini --config-only

Needs: pip install esptool pyserial
Steps: detect the chip (ESP32, 4 or 16 MB), ask for confirmation, ERASE the whole
flash, write the merged image at 0x0, wait for the console, apply every setting
(retrying until the node answers OK), reboot and check WiFi and MQTT.
Passwords are never printed.
"""
import argparse, subprocess, sys, time, re
import serial

SETTINGS = [  # (config key, set command, get command, expected substring of the reply or None, secret?)
    ("wifi_ssid", "set wifi.ssid {}", "get wifi.ssid", "{}", False),
    ("wifi_password", "set wifi.pwd {}", "get wifi.pwd", "{}", True),
    ("mqtt_iata", "set mqtt.iata {}", "get mqtt.iata", "{}", False),
    ("mqtt_server_preset", "set mqtt1.preset custom", "get mqtt1.preset", "custom", False),
    ("mqtt_server", "set mqtt1.server {}", "get mqtt1.server", "{host}", False),
    ("mqtt_username", "set mqtt1.username {}", "get mqtt1.username", "{}", False),
    ("mqtt_password", "set mqtt1.password {}", "get mqtt1.password", "{}", True),
    ("node_name", "set mqtt.origin {}", "get mqtt.origin", "{}", False),
    ("mqtt_tx", "set mqtt.tx on", "get mqtt.tx", "on", False),
    ("mqtt2_off", "set mqtt2.preset none", "get mqtt2.preset", "none", False),  # the default 2nd broker is a public analyzer
    ("timezone", "set timezone {}", "get timezone", "{}", False),
]


def expected_for(cfg, key, tpl):
    v = cfg.get(key, "")
    if tpl == "{host}":                       # mqtt://host:port -> host
        return re.sub(r"^\w+://", "", v).split(":")[0]
    return v if tpl == "{}" else tpl


def verify_all(con, cfg, label):
    """Read every value back with `get`; returns the keys that do not match (secrets never printed)."""
    bad = []
    for key, _, get_cmd, tpl, _ in SETTINGS:
        want = expected_for(cfg, key, tpl)
        for _ in range(3):
            if want in con.ask(get_cmd, raw=True):
                break
            time.sleep(1.5)
        else:
            bad.append(key)
    print("verify %s: %s" % (label, "ALL OK" if not bad else "MISMATCH " + ", ".join(bad)))
    return bad
REQUIRED = ["wifi_ssid", "wifi_password", "mqtt_server", "mqtt_username", "mqtt_password"]


def load_config(path):
    cfg = {"mqtt_iata": "MXP", "node_name": "Observer", "timezone": "Europe/Rome",
           "mqtt_server_preset": "x", "mqtt_tx": "x", "mqtt2_off": "x"}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    missing = [k for k in REQUIRED if not cfg.get(k)]
    if missing:
        sys.exit("Missing in config: " + ", ".join(missing))
    return cfg


def esptool(port, *args, baud=None):
    cmd = [sys.executable, "-m", "esptool", "--chip", "esp32", "--port", port]
    if baud:
        cmd += ["--baud", str(baud)]
    return subprocess.run(cmd + list(args), capture_output=True, text=True)


class Console:
    def __init__(self, port, secrets):
        self.ser = serial.Serial(port, 115200, timeout=0.3)
        self.secrets = [s for s in secrets if s]

    def ask(self, cmd, wait=1.5, raw=False):
        self.ser.reset_input_buffer()
        self.ser.write((cmd + "\r").encode())
        time.sleep(wait)
        out = self.ser.read(4000).decode(errors="ignore")
        if raw:                                # only for in-memory comparisons, never printed
            return out
        for s in self.secrets:
            out = out.replace(s, "***")
        return out.replace("\r", " ").strip()

    def wait_ready(self, seconds=120):
        end = time.time() + seconds
        while time.time() < end:
            if "build" in self.ask("ver", 1.2).lower():
                return True
            time.sleep(2)
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True, help="serial port, e.g. COM5 or /dev/ttyUSB0")
    ap.add_argument("--config", required=True, help="ini file (see observer.example.ini)")
    ap.add_argument("--bin", help="merged firmware image to write at 0x0")
    ap.add_argument("--config-only", action="store_true", help="skip the flash, only apply settings")
    ap.add_argument("--yes", action="store_true", help="do not ask before erasing")
    a = ap.parse_args()
    cfg = load_config(a.config)

    if not a.config_only:
        if not a.bin:
            sys.exit("--bin is required unless --config-only")
        info = esptool(a.port, "flash_id").stdout
        m = re.search(r"Detected flash size:\s*(\d+)MB", info)
        if "ESP32" not in info or not m or int(m.group(1)) not in (4, 16):
            sys.exit("Not recognised as an ESP32 with 4/16 MB flash; nothing erased. "
                     "If it does not answer, hold BOOT while plugging the cable and retry.")
        if not a.yes and input(f"This ERASES ALL of {a.port}. Type ERASE to continue: ").strip() != "ERASE":
            sys.exit("Cancelled, nothing erased.")
        for step, args in (("erase", ["erase_flash"]),
                           ("write", ["write_flash", "0x0", a.bin])):
            print(step + "...")
            r = esptool(a.port, *args, baud=460800 if step == "write" else None)
            if r.returncode:
                sys.exit(step + " failed:\n" + r.stdout[-600:] + r.stderr[-600:])
        print("Flashed, waiting for the first boot...")
        time.sleep(5)

    con = Console(a.port, [cfg["wifi_password"], cfg["mqtt_password"]])
    if not con.wait_ready():
        sys.exit("The node does not answer on the console (is it the observer firmware?).")
    for key, tpl, _g, _e, secret in SETTINGS:
        cmd = tpl.format(cfg.get(key, ""))
        for attempt in range(6):
            out = con.ask(cmd)
            if "OK" in out:
                break
            time.sleep(2)
        else:
            sys.exit(f"Setting failed: {tpl.split(' {}')[0]} -> {out[-100:]}")
        print("ok  ", tpl.split(" {}")[0])
    if verify_all(con, cfg, "before reboot"):
        sys.exit("Settings not written (see above)")
    con.ser.write(b"reboot\r")      # a real restart: the board re-reads its config from flash
    time.sleep(1)
    con.ser.close()
    print("Rebooting...")
    time.sleep(10)
    con = Console(a.port, [cfg["wifi_password"], cfg["mqtt_password"]])
    if not con.wait_ready():
        sys.exit("The node does not answer after the reboot")
    if verify_all(con, cfg, "AFTER reboot (read back from flash)"):
        sys.exit("The configuration does NOT survive a reboot: do not install this board")
    for _ in range(6):
        w = con.ask("get wifi.status")
        if "connected, IP" in w:
            break
        time.sleep(5)
    print(w[-120:])
    print(con.ask("get mqtt.status")[-120:])
    print("Done. WiFi must show an IP and MQTT '1: custom (ok)'.")


if __name__ == "__main__":
    main()
