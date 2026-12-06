# MeshCore companion observer (ESP32 + MQTT bridge)

Firmware based on MeshCore v1.19.0 companion radio. It listens to the LoRa mesh and publishes
every packet to an MQTT broker (for example a CoreScope instance), and it also keeps the
companion WiFi interface on TCP port 5000. Tested on the LilyGO T-Beam v1.2 (SX1262).

The release image `tbeam-obs-it-v1.19.0-merged.bin` is built for the Italian narrow preset:
869.618 MHz, BW 62.5 kHz, SF8, CR 4/8, 22 dBm. For another region rebuild the `Tbeam_obs_it`
PlatformIO environment with your own `LORA_FREQ`, `LORA_BW`, `LORA_SF`, `LORA_CR`.

## Install and configure

1. Install the tools: `pip install esptool pyserial`.
2. Download the `.bin` from the release, plus `flash_and_configure.py` and `observer.example.ini`.
3. Copy `observer.example.ini` to `observer.ini` and fill in your values (never share this file):

   | Key | Meaning |
   |---|---|
   | `wifi_ssid`, `wifi_password` | 2.4 GHz WiFi the node joins |
   | `mqtt_server` | broker URL, e.g. `mqtt://broker.example.org:1883` |
   | `mqtt_username`, `mqtt_password` | broker credentials |
   | `mqtt_iata` | three-letter region code shown by the analyzer |
   | `node_name` | observer name shown by the analyzer |
   | `timezone` | e.g. `Europe/Rome` |

4. Plug the board with its antenna attached (never power a LoRa board without antenna).
5. Run:

   ```
   python flash_and_configure.py --port COM5 --bin tbeam-obs-it-v1.19.0-merged.bin --config observer.ini
   ```

   It checks the chip, asks for `ERASE` (the whole flash is wiped), writes the image, waits for
   the console, applies each setting (retrying until the node answers OK), reboots and prints the
   WiFi and MQTT status. Passwords are never printed. If the board does not answer, hold BOOT while
   plugging the cable. `--config-only` skips the flash; `--yes` skips the question.

Success looks like: WiFi `connected, IP: ...` and MQTT `1: custom (ok)`.

## Manual console

Serial 115200, line ending CR. Useful commands: `ver`, `get wifi.status`, `get mqtt.status`,
`set wifi.ssid ...`, `set wifi.pwd ...`, `set mqtt1.server ...`, `set mqtt1.username ...`,
`set mqtt1.password ...`, `set mqtt2.preset none` (the second slot defaults to a public analyzer),
`reboot`. Changes are saved to flash.

## Limits

No OTA yet (updates need the cable). Compared with the v1.17 fork, direct/flood retry, repeater
and room observers and other boards are not ported yet.
