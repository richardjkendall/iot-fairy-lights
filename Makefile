# Command-line build/flash for the fairy-lights firmware (ESP-01), via arduino-cli.
# Board settings must match iot-base so both use the same LittleFS partition.
#
#   make            build -> build/iot-fairy-lights.ino.bin
#   make flash      build + upload over serial
#   make factory    build + upload with full flash erase (wipes /config.json - device will
#                   then need secrets.h or a reflash of iot-base to get WiFi settings)
#   make monitor    serial monitor at 115200
#   make deps       install ESP8266 core + libraries
#   make ports      list serial ports
#   make release    build + upload to iothub as <FIRMWARE_VERSION>.bin (bump the version first)
#   make deploy DEVICE=<mac>   OTA that image to a device, with automatic rollback
#
# Override anything on the command line, e.g. `make flash PORT=/dev/cu.usbserial-110`.

SKETCH      := iot-fairy-lights
BUILD_DIR   := build
BIN         := $(BUILD_DIR)/$(SKETCH).ino.bin

# Prefer arduino-cli on PATH (brew install arduino-cli), fall back to the copy
# bundled inside Arduino IDE 2. Both use ~/Library/Arduino15 and
# ~/Documents/Arduino, so cores/libraries are shared with the IDE.
IDE_CLI     := /Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli
ARDUINO_CLI ?= $(shell command -v arduino-cli 2>/dev/null || { [ -x "$(IDE_CLI)" ] && printf '%s' "$(IDE_CLI)" | sed 's/ /\\ /g'; })

ESP8266_URL := https://arduino.esp8266.com/stable/package_esp8266com_index.json

# Generic ESP8266, 1MB flash with 64KB LittleFS -> ~470KB max OTA image.
BOARD_OPTS  ?= eesz=1M64,FlashMode=dout,ResetMethod=nodemcu,baud=115200
FQBN        ?= esp8266:esp8266:generic:$(BOARD_OPTS)

PORT        ?= $(firstword $(wildcard /dev/cu.usbserial-* /dev/cu.wchusbserial* /dev/cu.SLAB_USBtoUART*))
MONITOR_BAUD ?= 115200

# --- OTA release (tools/ota.py) ---------------------------------------------
# make release              build, upload to iothub as <FIRMWARE_VERSION>.bin
# make deploy DEVICE=<mac>  assign that image, restart the device, wait for it
#                           to report the new version; roll back on failure
#
# Put your own settings in local.mk (git-ignored), e.g.
#   HUB       = http://192.168.1.10
#   MQTT_HOST = 192.168.1.20
#   HUB_LOGS  = kubectl -n default logs deploy/iothub
-include local.mk
VERSION     := $(shell sed -n 's/^\#define FIRMWARE_VERSION *"\(.*\)".*/\1/p' $(SKETCH).ino)
IMAGE       ?= $(VERSION).bin
HUB         ?= http://192.168.1.10
MQTT_HOST   ?= 192.168.1.20
# Optional: a command that prints iot-hub's logs (must accept --since-time);
# used only to spot OTA loops. Empty = rely on the timeout alone.
HUB_LOGS    ?=
PYTHON      ?= $(if $(wildcard webapp/venv/bin/python),webapp/venv/bin/python,python3)

.PHONY: all build flash factory monitor deps ports clean check-cli check-port release deploy

all: build

# Always invoke the compiler (arduino-cli caches internally). Make's timestamp
# check can't see removed files like secrets.h, which would leave a stale .bin.
build: check-cli
	$(ARDUINO_CLI) compile --fqbn $(FQBN) --output-dir $(BUILD_DIR) --warnings default .
	@ls -l $(BIN)

flash: build check-port
	$(ARDUINO_CLI) upload --fqbn $(FQBN) --port $(PORT) --input-dir $(BUILD_DIR) .

# wipe=all makes esptool erase the whole chip first, removing /config.json.
factory: check-cli check-port
	$(ARDUINO_CLI) compile --fqbn $(FQBN),wipe=all --output-dir $(BUILD_DIR) --warnings default .
	$(ARDUINO_CLI) upload --fqbn $(FQBN),wipe=all --port $(PORT) --input-dir $(BUILD_DIR) .

# DTR/RTS off so the monitor doesn't hold the ESP-01 in reset/bootloader.
monitor: check-port
	$(ARDUINO_CLI) monitor --port $(PORT) --config baudrate=$(MONITOR_BAUD),dtr=off,rts=off

deps: check-cli
	$(ARDUINO_CLI) core update-index --additional-urls $(ESP8266_URL)
	$(ARDUINO_CLI) core install esp8266:esp8266 --additional-urls $(ESP8266_URL)
	$(ARDUINO_CLI) lib install ArduinoJson@7.4.2 PubSubClient@2.8 "NeoPixelBus by Makuna@2.8.4"

ports: check-cli
	$(ARDUINO_CLI) board list

release: build
	@[ -n "$(VERSION)" ] || { echo "Could not read FIRMWARE_VERSION from $(SKETCH).ino"; exit 1; }
	$(PYTHON) tools/ota.py upload --hub $(HUB) --file $(BIN) --name $(IMAGE) --version $(VERSION)

deploy:
	@[ -n "$(DEVICE)" ] || { echo "Usage: make deploy DEVICE=AA-BB-CC-DD-EE-FF [IMAGE=name.bin]"; exit 1; }
	$(PYTHON) tools/ota.py deploy --hub $(HUB) --mqtt $(MQTT_HOST) --device $(DEVICE) \
	  --image $(IMAGE) --version $(basename $(IMAGE)) --hub-logs "$(HUB_LOGS)"

clean:
	rm -rf $(BUILD_DIR)

check-cli:
	@[ -n "$(ARDUINO_CLI)" ] || { echo "arduino-cli not found: brew install arduino-cli (or install Arduino IDE 2)"; exit 1; }

check-port: check-cli
	@[ -n "$(PORT)" ] || { echo "No USB serial port found. Plug in the adapter or pass PORT=/dev/cu.xxx"; exit 1; }
