#!/usr/bin/env python3
"""
Release firmware to iothub and roll it out to a device over the air.

  ota.py upload --hub URL --file build/x.bin --name iot-fairy-lights-1.2.3.bin --version iot-fairy-lights-1.2.3
  ota.py deploy --hub URL --mqtt HOST --device AA-BB-CC-DD-EE-FF --image iot-fairy-lights-1.2.3.bin \
                --version iot-fairy-lights-1.2.3 [--hub-logs "kubectl ... logs deploy/iothub"]

Normally run via `make release` / `make deploy DEVICE=...` (see Makefile).

deploy: assigns the image to the device on iothub, restarts the device with a
NON-retained message on <topicprefix>/reset (retained would reboot-loop it),
then waits for a live <topicprefix>/status reporting the new version. It
rolls back (re-assigns the previous image) if the device doesn't come back on
the new version in time, or if the hub logs show it downloading the image
over and over (an OTA loop: the device resets mid-flash, e.g. weak 3.3V).
Devices only check for updates at boot, which is why it restarts them.

Needs paho-mqtt for deploy (the webapp venv has it).
"""
import argparse
import datetime
import hashlib
import json
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid


def log(msg):
    print(f"[ota] {msg}", flush=True)


def die(msg):
    print(f"[ota] ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def norm_mac(mac):
    return mac.strip().upper().replace(":", "-")


def http_json(url, data=None, headers=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def hub_bins(hub):
    return http_json(f"{hub}/bin")


def hub_device(hub, mac):
    d = http_json(f"{hub}/", headers={"x-client-mac": mac})
    if d.get("error") or d.get("configured") != "yes":
        die(f"device {mac} is not registered on {hub}: {d}")
    return d


def hub_assign(hub, mac, image):
    body = json.dumps({"code": image}).encode()
    return http_json(f"{hub}/dev/{mac}", data=body, headers={"Content-Type": "application/json"})["code"]


# ---------------------------------------------------------------------------
def cmd_upload(a):
    blob = open(a.file, "rb").read()
    if a.version.encode() not in blob:
        die(f"{a.file} does not contain version string '{a.version}' - stale build?")
    local_md5 = hashlib.md5(blob).hexdigest()
    bins = hub_bins(a.hub)
    if a.name in bins:
        if bins[a.name]["hash"] == local_md5:
            log(f"{a.name} is already on the hub with the same MD5 - nothing to do")
            return
        die(f"{a.name} already exists on the hub with a different MD5. "
            f"Bump FIRMWARE_VERSION in the sketch (the hub never overwrites images).")

    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{a.name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + blob + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{a.hub}/upload", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        reply = r.read().decode().strip()
    if "Saved" not in reply:
        die(f"upload failed: {reply}")
    hub_md5 = hub_bins(a.hub).get(a.name, {}).get("hash")
    if hub_md5 != local_md5:
        die(f"hub MD5 {hub_md5} != local {local_md5}")
    log(f"uploaded {a.name} ({len(blob)} bytes, md5 {local_md5})")
    log(f"roll it out with: make deploy DEVICE=<mac>")


# ---------------------------------------------------------------------------
def hub_update_events(cmd, mac, since):
    """[(time, 'sent'|'match'|...)] for this device from the hub logs since `since`."""
    try:
        out = subprocess.run(shlex.split(cmd) + ["--since-time", since],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception as e:  # logs are only for loop detection; never fatal
        log(f"(could not read hub logs: {e})")
        return None
    events, current = [], None
    for line in out.splitlines():
        if f"checking for updates for {mac}" in line:
            current = [line[11:19], "?"]
            events.append(current)
        elif current is not None and current[1] == "?":
            # check "matches" first: its line is "MD5 matches, so not sending file"
            if "MD5 matches" in line:
                current[1] = "match"
            elif "MD5 does not match" in line:
                current[1] = "sent"
            elif "does not exist" in line:
                current[1] = "missing-bin"
    return events


def cmd_deploy(a):
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        die("deploy needs paho-mqtt (pip install paho-mqtt, or use the webapp venv)")

    mac = norm_mac(a.device)
    if a.image not in hub_bins(a.hub):
        die(f"{a.image} is not on the hub - run `make release` first")
    dev = hub_device(a.hub, mac)
    prefix, previous = dev["topicprefix"], dev.get("code")
    log(f"device {mac} ({prefix}) currently assigned {previous}")
    if previous == a.image:
        log("already assigned this image; restarting it anyway to make sure it is running it")

    statuses = []

    def on_msg(_c, _u, m):
        if m.retain:
            return
        try:
            d = json.loads(m.payload)
        except ValueError:
            return
        statuses.append(d)
        log(f"+{time.time() - t0:5.1f}s status: version={d.get('version')} "
            f"uptime={d.get('uptime', 0) // 1000}s fh={d.get('fh')} leds={d.get('ledCount')}")

    client = mqtt.Client(client_id=f"ota-deploy-{uuid.uuid4().hex[:8]}")
    client.on_message = on_msg
    client.connect(a.mqtt, a.mqtt_port, 30)
    client.subscribe(f"{prefix}/status")
    client.loop_start()

    since = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.time()
    log(f"assigned {hub_assign(a.hub, mac, a.image)}")
    time.sleep(1)
    client.publish(f"{prefix}/reset", "", qos=1, retain=False).wait_for_publish(5)
    log(f"restart sent on {prefix}/reset; waiting up to {a.timeout}s for version {a.version}")

    result, last = None, None
    while time.time() - t0 < a.timeout:
        time.sleep(3)
        if any(s.get("version") == a.version for s in statuses):
            result = "ok"
            break
        if a.hub_logs:
            ev = hub_update_events(a.hub_logs, mac, since)
            if ev is not None and ev != last:
                log(f"+{time.time() - t0:5.1f}s hub: {[tuple(e) for e in ev]}")
                last = ev
                if sum(1 for e in ev if e[1] == "sent") >= 3:
                    result = "loop"
                    break
    else:
        result = "timeout"
    client.loop_stop()

    if result == "ok":
        sent = sum(1 for e in (last or []) if e[1] == "sent")
        log(f"PASS: {mac} is running {a.version} after {time.time() - t0:.0f}s"
            + (f" ({sent} download{'s' if sent != 1 else ''})" if last is not None else ""))
        return
    if previous and previous != a.image:
        log(f"FAIL ({result}) - rolling back to {previous}: assigned {hub_assign(a.hub, mac, previous)}")
        log("the device picks the old image up on its next boot (power-cycle it if it is stuck)")
    else:
        log(f"FAIL ({result}) - no previous image to roll back to")
    sys.exit(2)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload")
    u.add_argument("--hub", required=True)
    u.add_argument("--file", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--version", required=True)
    d = sub.add_parser("deploy")
    d.add_argument("--hub", required=True)
    d.add_argument("--mqtt", required=True)
    d.add_argument("--mqtt-port", type=int, default=1883)
    d.add_argument("--device", required=True)
    d.add_argument("--image", required=True)
    d.add_argument("--version", required=True)
    d.add_argument("--timeout", type=int, default=150)
    d.add_argument("--hub-logs", default="", help="command printing iothub logs (accepts --since-time)")
    a = p.parse_args()
    a.hub = a.hub.rstrip("/")
    try:
        {"upload": cmd_upload, "deploy": cmd_deploy}[a.cmd](a)
    except urllib.error.URLError as e:
        die(f"hub request failed: {e}")


if __name__ == "__main__":
    main()
