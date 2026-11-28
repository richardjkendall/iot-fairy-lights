# iot-fairy-lights

WS2811 fairy lights driven by an ESP-01, controlled over MQTT and managed by
[iot-hub](https://github.com/richardjkendall/iot-hub). A worked example of the
iot-hub ecosystem: firmware, a web controller, release tooling and a PCB.

![board](hardware/images/iso.png)

| Folder | What |
|---|---|
| `iot-fairy-lights.ino` | Device firmware (ESP8266 / ESP-01) |
| `tools/ota.py`, `Makefile` | Build, flash, and over-the-air release with rollback |
| `webapp/` | Flask web UI: auto-discovers devices over MQTT, patterns, sequences ([README](webapp/README.md)) |
| `hardware/` | 2-layer through-hole controller PCB, KiCad + gerbers ([README](hardware/README.md)) |
| `example-config.json`, `christmas-config.json` | Device configs to register on iot-hub |

## How it fits together

1. A blank ESP-01 is flashed with [iot-base](https://github.com/richardjkendall/iot-base),
   which asks for Wi-Fi and the hub address through a setup portal and saves
   them to `/config.json`.
2. The device is registered on iot-hub with a config (see below) whose `code`
   names this firmware's image; iot-base downloads it over the air.
3. This firmware reads `/config.json`, fetches its config from the hub
   (MQTT broker, topic prefix, LED count, patterns), connects to MQTT and runs
   the default pattern.
4. The web controller finds the device from its MQTT status messages and
   offers pattern, brightness and power controls.

## Firmware

Reads Wi-Fi and hub settings from `/config.json` on LittleFS (written by
iot-base). For a device that was never set up through iot-base, copy
`secrets.h.example` to `secrets.h` (git-ignored) as a fallback – its values are
saved to `/config.json` on first boot.

LEDs: WS2811 on GPIO2, driven by NeoPixelBus over UART1 so Wi-Fi interrupts
don't glitch the data stream. Wi-Fi modem sleep is disabled for the same
reason.

MQTT topics under the device's `topicprefix`:

| Topic | |
|---|---|
| `<prefix>/pattern/set` | Pattern id to show |
| `<prefix>/brightness/set` | 0–255 |
| `<prefix>/power/set` | `on` / `off` |
| `<prefix>/reset` | Any message restarts the device (never publish it retained) |
| `<prefix>/status` | Retained JSON every 30 s: `version`, `mac`, `code` (image MD5), `uptime`, `fh`, `pattern`, `power`, `brightness`, `ledCount`, `patternCount` |
| `<prefix>/pattern`, `/brightness`, `/power` | Current state, retained |

Pattern types: `static`, `fade`, `chase`, `twinkle`, `sparkle`, `rainbow`,
`alternate` – see `example-config.json`. Up to 20 patterns and 300 LEDs.

## Building and releasing

Needs `arduino-cli` (or Arduino IDE 2) – `make deps` installs the ESP8266
core and libraries. Clone into a folder named `iot-fairy-lights` (the
default): Arduino requires the folder to match the sketch name.

Copy your network settings into a git-ignored `local.mk`:

```make
HUB       = http://192.168.1.10     # iot-hub
MQTT_HOST = 192.168.1.20            # MQTT broker
HUB_LOGS  = kubectl -n default logs deploy/iothub   # optional, for OTA-loop detection
```

| Command | |
|---|---|
| `make` / `make flash` | Build / build and upload over serial |
| `make monitor` | Serial log at 115200 |
| `make release` | Build and upload to iot-hub as `<FIRMWARE_VERSION>.bin` – bump `FIRMWARE_VERSION` first |
| `make deploy DEVICE=<mac>` | Point the device at that image, restart it over MQTT, wait for it to report the new version; rolls back to the previous image if it doesn't |

The board settings (1 MB flash, 64 KB LittleFS) must match iot-base so both use
the same LittleFS partition.

## Registering a device

Register it on iot-hub with a config like `example-config.json`, using the
device's MAC (shown on the iot-base setup page, dash form):

```sh
curl -X POST -H 'Content-Type: application/json' \
  --data @example-config.json http://<hub>/dev/AA-BB-CC-DD-EE-FF
```

Give each device its own `broker.clientname` and `topicprefix`.

## Power

At full white each pixel draws ~60 mA at 5 V, so 100 LEDs can pull 6 A. Keep
brightness moderate or size the supply accordingly, and for longer strings
inject +5V **and GND** at the far end – the board has an `INJECT` terminal for
this. The PCB README covers the ESP-01 power requirements (pull-ups and a bulk
capacitor at VCC, without which OTA updates can reset mid-flash).

## License

MIT – see [LICENSE](LICENSE).
