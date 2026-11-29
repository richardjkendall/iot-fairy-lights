"""Device state manager for fairy lights."""
import json
import logging
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
from threading import Lock

logger = logging.getLogger(__name__)

# A device is shown as offline if we haven't had a live (non-retained) message
# from it for this long. Devices publish <prefix>/status every 30s.
OFFLINE_AFTER_SECONDS = 300


class DeviceState:
    """Represents the state of a single fairy lights device."""

    def __init__(self, name: str, topic_prefix: str, mac_address: str):
        """
        Initialize device state.

        Args:
            name: Device display name
            topic_prefix: MQTT topic prefix for this device
            mac_address: Device MAC address for fetching patterns
        """
        self.name = name
        self.topic_prefix = topic_prefix
        self.mac_address = mac_address
        self.power: str = "unknown"
        self.brightness: int = 0
        self.pattern: str = "unknown"
        self.status: Dict[str, Any] = {}
        self.patterns: List[Dict[str, Any]] = []
        # Time of the last live message from the device. Retained messages
        # replayed by the broker don't count: they may be days old.
        self.last_updated: Optional[datetime] = None
        self._lock = Lock()

    @property
    def available(self) -> bool:
        """Online if we've heard from the device within OFFLINE_AFTER_SECONDS."""
        last = self.last_updated
        return last is not None and (datetime.now(timezone.utc) - last).total_seconds() < OFFLINE_AFTER_SECONDS

    def _seen(self, retained: bool):
        if not retained:
            self.last_updated = datetime.now(timezone.utc)

    def update_power(self, power: str, retained: bool = False):
        """Update power state."""
        with self._lock:
            self.power = power
            self._seen(retained)
            logger.debug(f"{self.name}: power={power}")

    def update_brightness(self, brightness: int, retained: bool = False):
        """Update brightness level."""
        with self._lock:
            self.brightness = brightness
            self._seen(retained)
            logger.debug(f"{self.name}: brightness={brightness}")

    def update_pattern(self, pattern: str, retained: bool = False):
        """Update current pattern."""
        with self._lock:
            self.pattern = pattern
            self._seen(retained)
            logger.debug(f"{self.name}: pattern={pattern}")

    def update_status(self, status: Dict[str, Any], retained: bool = False):
        """Update full device status."""
        with self._lock:
            self.status = status
            self._seen(retained)

            # Extract individual fields from status if available
            if 'power' in status:
                self.power = status['power']
            if 'brightness' in status:
                self.brightness = status['brightness']
            if 'pattern' in status:
                self.pattern = status['pattern']

            logger.debug(f"{self.name}: status updated")

    def to_dict(self) -> Dict[str, Any]:
        """Convert device state to dictionary."""
        with self._lock:
            return {
                'name': self.name,
                'topic_prefix': self.topic_prefix,
                'mac_address': self.mac_address,
                'power': self.power,
                'brightness': self.brightness,
                'pattern': self.pattern,
                'status': self.status,
                'available': self.available,
                'patterns': self.patterns,
                'last_updated': self.last_updated.isoformat() if self.last_updated else None
            }


class DeviceManager:
    """Manages state for all fairy lights devices."""

    def __init__(self, mqtt_client, api_client, devices_config: List[Dict[str, Any]], sequence_manager=None,
                 discovery_prefix: Optional[str] = None, disabled_prefixes: Optional[List[str]] = None):
        """
        Initialize device manager.

        Args:
            mqtt_client: MQTTClient instance
            api_client: APIClient instance for fetching patterns
            devices_config: List of device configurations from config. With
                discovery, entries without mac_address just provide a display name.
            sequence_manager: Optional SequenceManager instance
            discovery_prefix: If set (e.g. "fairy/"), devices publishing
                "<prefix>+/status" are added automatically.
            disabled_prefixes: Topic prefixes never to add via discovery
        """
        self.mqtt_client = mqtt_client
        self.api_client = api_client
        self.sequence_manager = sequence_manager
        self.devices: Dict[str, DeviceState] = {}
        self._devices_lock = Lock()
        self.discovery_prefix = discovery_prefix
        self._disabled_prefixes = set(disabled_prefixes or [])
        # Display names from config, used when a device is discovered
        self._configured_names = {d['topic_prefix']: d['name'] for d in devices_config if d.get('name')}

        # Initialize devices from config that have a MAC address
        for device_config in devices_config:
            if not device_config.get('mac_address'):
                continue
            name = device_config['name']
            topic_prefix = device_config['topic_prefix']
            mac_address = device_config['mac_address']
            device = DeviceState(name, topic_prefix, mac_address)

            # Fetch patterns for this device
            patterns = api_client.fetch_patterns(mac_address)
            device.patterns = patterns
            logger.info(f"Loaded {len(patterns)} patterns for device: {name}")

            self.devices[topic_prefix] = device

        # Subscribe to all device topics
        for topic_prefix in list(self.devices):
            self._subscribe_to_device(topic_prefix)

        # Discover further devices from their (retained) status messages
        if self.discovery_prefix:
            discovery_topic = f"{self.discovery_prefix}+/status"
            self.mqtt_client.subscribe(discovery_topic, self._on_discovery_message, with_retain=True)
            logger.info(f"Device discovery enabled on {discovery_topic}")

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    @staticmethod
    def _name_from_prefix(topic_prefix: str) -> str:
        """'fairy/living-room' -> 'Living Room'"""
        last = topic_prefix.rstrip('/').split('/')[-1]
        return last.replace('-', ' ').replace('_', ' ').title()

    @staticmethod
    def _normalise_mac(mac: str) -> str:
        """Hub stores MACs upper-case with dashes."""
        return mac.strip().upper().replace(':', '-')

    def _on_discovery_message(self, topic: str, payload: str, retained: bool = False):
        """Handle '<prefix>+/status' - add the device if we haven't seen it."""
        topic_prefix = topic[:-len('/status')]
        if topic_prefix in self._disabled_prefixes:
            return

        try:
            status = json.loads(payload)
        except json.JSONDecodeError:
            logger.warning(f"Ignoring non-JSON status on {topic}")
            return
        if not isinstance(status, dict):
            return

        with self._devices_lock:
            if topic_prefix in self.devices:
                return  # known device; its own /status subscription handles updates
            name = self._configured_names.get(topic_prefix) or self._name_from_prefix(topic_prefix)
            mac = self._normalise_mac(status['mac']) if status.get('mac') else ''
            device = DeviceState(name, topic_prefix, mac)
            device.update_status(status, retained)
            self.devices[topic_prefix] = device

        logger.info(f"Discovered device '{name}' on {topic_prefix}")
        self._subscribe_to_device(topic_prefix)

        # MAC lookup and pattern fetch hit the hub; don't block the MQTT thread
        threading.Thread(target=self._load_discovered_device, args=(device,), daemon=True).start()

    def _load_discovered_device(self, device: DeviceState):
        """Resolve MAC (if needed) and fetch patterns for a discovered device."""
        if not device.mac_address:
            mac = self.api_client.find_mac_by_topic_prefix(device.topic_prefix)
            if not mac:
                logger.warning(f"No MAC known for {device.topic_prefix} (not in status, not on hub); "
                               f"device will have no patterns")
                return
            device.mac_address = mac
        device.patterns = self.api_client.fetch_patterns(device.mac_address)
        logger.info(f"Loaded {len(device.patterns)} patterns for discovered device: {device.name} "
                    f"({device.mac_address})")

    # ------------------------------------------------------------------
    # Per-device subscriptions
    # ------------------------------------------------------------------

    def _subscribe_to_device(self, topic_prefix: str):
        """Subscribe to MQTT topics for one device."""
        device = self.devices[topic_prefix]
        # Subscribe to power state
        self.mqtt_client.subscribe(
            f"{topic_prefix}/power",
            lambda topic, payload, retained, tp=topic_prefix: self._on_power_message(tp, payload, retained),
            with_retain=True
        )

        # Subscribe to brightness
        self.mqtt_client.subscribe(
            f"{topic_prefix}/brightness",
            lambda topic, payload, retained, tp=topic_prefix: self._on_brightness_message(tp, payload, retained),
            with_retain=True
        )

        # Subscribe to pattern
        self.mqtt_client.subscribe(
            f"{topic_prefix}/pattern",
            lambda topic, payload, retained, tp=topic_prefix: self._on_pattern_message(tp, payload, retained),
            with_retain=True
        )

        # Subscribe to full status
        self.mqtt_client.subscribe(
            f"{topic_prefix}/status",
            lambda topic, payload, retained, tp=topic_prefix: self._on_status_message(tp, payload, retained),
            with_retain=True
        )

        logger.info(f"Subscribed to topics for device: {device.name}")

    def _on_power_message(self, topic_prefix: str, payload: str, retained: bool = False):
        """Handle power state message."""
        device = self.devices.get(topic_prefix)
        if device:
            device.update_power(payload, retained)

    def _on_brightness_message(self, topic_prefix: str, payload: str, retained: bool = False):
        """Handle brightness message."""
        device = self.devices.get(topic_prefix)
        if device:
            try:
                brightness = int(payload)
                device.update_brightness(brightness, retained)
            except ValueError:
                logger.error(f"Invalid brightness value: {payload}")

    def _on_pattern_message(self, topic_prefix: str, payload: str, retained: bool = False):
        """Handle pattern message."""
        device = self.devices.get(topic_prefix)
        if device:
            device.update_pattern(payload, retained)

    def _on_status_message(self, topic_prefix: str, payload: str, retained: bool = False):
        """Handle full status message."""
        device = self.devices.get(topic_prefix)
        if device:
            try:
                status = json.loads(payload)
                device.update_status(status, retained)
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON in status message: {payload}")
                return
            # Follow hardware swaps: if a live status reports a different MAC
            # (e.g. the ESP-01 was replaced), patterns must come from the new
            # MAC's config. Ignore retained replays - they may be from a chip
            # that has since been removed.
            if not retained and isinstance(status, dict) and status.get('mac'):
                mac = self._normalise_mac(status['mac'])
                if mac != device.mac_address:
                    logger.info(f"{device.name}: MAC changed {device.mac_address or '(none)'} -> {mac}; "
                                f"reloading patterns")
                    device.mac_address = mac
                    threading.Thread(target=self._reload_patterns, args=(device,), daemon=True).start()

    def _reload_patterns(self, device: DeviceState):
        device.patterns = self.api_client.fetch_patterns(device.mac_address, force_refresh=True)
        logger.info(f"Loaded {len(device.patterns)} patterns for {device.name} ({device.mac_address})")

    def get_device(self, topic_prefix: str) -> Optional[DeviceState]:
        """
        Get device state by topic prefix.

        Args:
            topic_prefix: Device topic prefix

        Returns:
            DeviceState or None if not found
        """
        return self.devices.get(topic_prefix)

    def get_all_devices(self) -> List[Dict[str, Any]]:
        """
        Get state of all devices.

        Returns:
            List of device state dictionaries
        """
        return [device.to_dict() for device in list(self.devices.values())]

    def set_power(self, topic_prefix: str, state: str) -> bool:
        """
        Set power state for a device.

        Args:
            topic_prefix: Device topic prefix
            state: "on" or "off"

        Returns:
            True if command sent successfully
        """
        if state not in ['on', 'off']:
            logger.error(f"Invalid power state: {state}")
            return False

        device = self.get_device(topic_prefix)
        if not device:
            logger.error(f"Device not found: {topic_prefix}")
            return False

        return self.mqtt_client.set_power(topic_prefix, state)

    def set_brightness(self, topic_prefix: str, brightness: int) -> bool:
        """
        Set brightness for a device.

        Args:
            topic_prefix: Device topic prefix
            brightness: Brightness level (0-255)

        Returns:
            True if command sent successfully
        """
        if not 0 <= brightness <= 255:
            logger.error(f"Invalid brightness value: {brightness}")
            return False

        device = self.get_device(topic_prefix)
        if not device:
            logger.error(f"Device not found: {topic_prefix}")
            return False

        return self.mqtt_client.set_brightness(topic_prefix, brightness)

    def set_pattern(self, topic_prefix: str, pattern_id: str, from_sequence: bool = False) -> bool:
        """
        Set pattern for a device.

        Args:
            topic_prefix: Device topic prefix
            pattern_id: Pattern identifier
            from_sequence: If True, don't stop running sequence (internal use)

        Returns:
            True if command sent successfully
        """
        device = self.get_device(topic_prefix)
        if not device:
            logger.error(f"Device not found: {topic_prefix}")
            return False

        # Stop any running sequence when manual pattern change occurs (unless this is from a sequence)
        if not from_sequence and self.sequence_manager and self.sequence_manager.is_sequence_running(topic_prefix):
            logger.info(f"Stopping sequence on {topic_prefix} due to manual pattern change")
            self.sequence_manager.stop_sequence(topic_prefix)

        return self.mqtt_client.set_pattern(topic_prefix, pattern_id)

    def reset_device(self, topic_prefix: str) -> bool:
        """
        Reset/restart a device.

        Args:
            topic_prefix: Device topic prefix

        Returns:
            True if command sent successfully
        """
        device = self.get_device(topic_prefix)
        if not device:
            logger.error(f"Device not found: {topic_prefix}")
            return False

        return self.mqtt_client.reset_device(topic_prefix)

    @property
    def device_count(self) -> int:
        """Get total number of devices."""
        return len(self.devices)

    @property
    def online_count(self) -> int:
        """Get number of online devices."""
        return sum(1 for device in list(self.devices.values()) if device.available)
