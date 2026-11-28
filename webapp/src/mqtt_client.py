"""MQTT client for controlling fairy lights."""
import paho.mqtt.client as mqtt
import logging
import json
from typing import Callable, Optional, Dict, Any
import threading

logger = logging.getLogger(__name__)


class MQTTClient:
    """MQTT client for publishing commands and subscribing to device status."""

    def __init__(self, broker: str, port: int, client_id: str,
                 username: Optional[str] = None, password: Optional[str] = None,
                 keepalive: int = 60):
        """
        Initialize MQTT client.

        Args:
            broker: MQTT broker address
            port: MQTT broker port
            client_id: Client identifier
            username: Optional username for authentication
            password: Optional password for authentication
            keepalive: Keepalive interval in seconds
        """
        self.broker = broker
        self.port = port
        self.client_id = client_id
        self.keepalive = keepalive

        self.client = mqtt.Client(client_id=client_id)

        if username and password:
            self.client.username_pw_set(username, password)

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        self._message_callbacks: Dict[str, tuple] = {}
        self._subscribed_topics = []
        self._connected = False
        self._connect_lock = threading.Lock()

    def _on_connect(self, client, userdata, flags, rc):
        """Callback when connected to MQTT broker."""
        if rc == 0:
            self._connected = True
            logger.info(f"Connected to MQTT broker at {self.broker}:{self.port}")

            # Re-subscribe to all topics on reconnect
            for topic in self._subscribed_topics:
                client.subscribe(topic, qos=1)
                logger.debug(f"Resubscribed to {topic}")
        else:
            self._connected = False
            logger.error(f"Failed to connect to MQTT broker, return code: {rc}")

    def _on_disconnect(self, client, userdata, rc):
        """Callback when disconnected from MQTT broker."""
        self._connected = False
        if rc != 0:
            logger.warning(f"Unexpected disconnect from MQTT broker, return code: {rc}")
        else:
            logger.info("Disconnected from MQTT broker")

    def _on_message(self, client, userdata, msg):
        """Callback when a message is received."""
        topic = msg.topic
        payload = msg.payload.decode('utf-8')

        logger.debug(f"Received message on {topic}: {payload}")

        # Call registered callbacks for this topic. Iterate over a snapshot:
        # callbacks may subscribe to new topics (e.g. device discovery).
        for pattern, (callback, with_retain) in list(self._message_callbacks.items()):
            if self._topic_matches(pattern, topic):
                try:
                    if with_retain:
                        callback(topic, payload, bool(msg.retain))
                    else:
                        callback(topic, payload)
                except Exception as e:
                    logger.error(f"Error in message callback for {topic}: {e}")

    def _topic_matches(self, pattern: str, topic: str) -> bool:
        """Check if a topic matches a pattern (supports + and # wildcards)."""
        pattern_parts = pattern.split('/')
        topic_parts = topic.split('/')

        i = 0
        j = 0

        while i < len(pattern_parts) and j < len(topic_parts):
            if pattern_parts[i] == '#':
                return True
            elif pattern_parts[i] == '+':
                i += 1
                j += 1
            elif pattern_parts[i] == topic_parts[j]:
                i += 1
                j += 1
            else:
                return False

        return i == len(pattern_parts) and j == len(topic_parts)

    def connect(self) -> bool:
        """
        Connect to MQTT broker.

        Returns:
            True if connection initiated successfully
        """
        with self._connect_lock:
            try:
                self.client.connect(self.broker, self.port, self.keepalive)
                self.client.loop_start()
                logger.info(f"Connecting to MQTT broker at {self.broker}:{self.port}")
                return True
            except Exception as e:
                logger.error(f"Failed to connect to MQTT broker: {e}")
                return False

    def disconnect(self):
        """Disconnect from MQTT broker."""
        self.client.loop_stop()
        self.client.disconnect()
        logger.info("Disconnected from MQTT broker")

    def subscribe(self, topic: str, callback: Callable[..., None], with_retain: bool = False):
        """
        Subscribe to a topic and register a callback.

        Args:
            topic: MQTT topic to subscribe to (supports + and # wildcards)
            callback: Function to call when message received (topic, payload),
                or (topic, payload, retained) if with_retain is True
            with_retain: Also pass whether the message was a retained replay
        """
        if topic not in self._subscribed_topics:
            self._subscribed_topics.append(topic)
            self.client.subscribe(topic, qos=1)
            logger.info(f"Subscribed to {topic}")

        self._message_callbacks[topic] = (callback, with_retain)

    def publish(self, topic: str, payload: str, qos: int = 1, retain: bool = False) -> bool:
        """
        Publish a message to a topic.

        Args:
            topic: MQTT topic to publish to
            payload: Message payload
            qos: Quality of Service level (0, 1, or 2)
            retain: Whether to retain the message

        Returns:
            True if publish succeeded
        """
        try:
            result = self.client.publish(topic, payload, qos=qos, retain=retain)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"Published to {topic}: {payload}")
                return True
            else:
                logger.error(f"Failed to publish to {topic}, return code: {result.rc}")
                return False
        except Exception as e:
            logger.error(f"Exception while publishing to {topic}: {e}")
            return False

    def set_power(self, topic_prefix: str, state: str) -> bool:
        """
        Set power state for a device.

        Args:
            topic_prefix: Device topic prefix
            state: "on" or "off"

        Returns:
            True if publish succeeded
        """
        topic = f"{topic_prefix}/power/set"
        return self.publish(topic, state)

    def set_brightness(self, topic_prefix: str, brightness: int) -> bool:
        """
        Set brightness for a device.

        Args:
            topic_prefix: Device topic prefix
            brightness: Brightness level (0-255)

        Returns:
            True if publish succeeded
        """
        topic = f"{topic_prefix}/brightness/set"
        return self.publish(topic, str(brightness))

    def set_pattern(self, topic_prefix: str, pattern_id: str) -> bool:
        """
        Set pattern for a device.

        Args:
            topic_prefix: Device topic prefix
            pattern_id: Pattern identifier

        Returns:
            True if publish succeeded
        """
        topic = f"{topic_prefix}/pattern/set"
        return self.publish(topic, pattern_id)

    def reset_device(self, topic_prefix: str) -> bool:
        """
        Reset/restart a device.

        Args:
            topic_prefix: Device topic prefix

        Returns:
            True if publish succeeded
        """
        topic = f"{topic_prefix}/reset"
        return self.publish(topic, "")

    @property
    def is_connected(self) -> bool:
        """Check if client is connected to broker."""
        return self._connected
