"""Configuration loader for Fairy Lights Web Controller."""
import os
import yaml
from typing import Dict, List, Any, Optional


class Config:
    """Configuration manager for the application."""

    def __init__(self, config_path: str = "config.yaml"):
        """
        Initialize configuration from YAML file.

        Args:
            config_path: Path to the YAML configuration file
        """
        self.config_path = config_path
        self._config = self._load_config()
        self._override_from_env()
        self._validate_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Config file not found: {self.config_path}")

        with open(self.config_path, 'r') as f:
            config = yaml.safe_load(f)

        if not config:
            raise ValueError(f"Empty or invalid config file: {self.config_path}")

        return config

    def _override_from_env(self):
        """Override config values from environment variables."""
        # MQTT overrides
        if os.getenv('MQTT_BROKER'):
            self._config['mqtt']['broker'] = os.getenv('MQTT_BROKER')
        if os.getenv('MQTT_PORT'):
            self._config['mqtt']['port'] = int(os.getenv('MQTT_PORT'))
        if os.getenv('MQTT_USERNAME'):
            self._config['mqtt']['username'] = os.getenv('MQTT_USERNAME')
        if os.getenv('MQTT_PASSWORD'):
            self._config['mqtt']['password'] = os.getenv('MQTT_PASSWORD')
        if os.getenv('MQTT_CLIENT_ID'):
            self._config['mqtt']['client_id'] = os.getenv('MQTT_CLIENT_ID')

        # Discovery override
        if os.getenv('DISCOVERY_PREFIX') is not None:
            self._config.setdefault('discovery', {})['prefix'] = os.getenv('DISCOVERY_PREFIX')

        # API overrides
        if os.getenv('API_ENDPOINT'):
            self._config['api']['endpoint'] = os.getenv('API_ENDPOINT')

        # Server overrides
        if os.getenv('FLASK_SECRET_KEY'):
            self._config['server']['secret_key'] = os.getenv('FLASK_SECRET_KEY')
        if os.getenv('FLASK_HOST'):
            self._config['server']['host'] = os.getenv('FLASK_HOST')
        if os.getenv('FLASK_PORT'):
            self._config['server']['port'] = int(os.getenv('FLASK_PORT'))
        if os.getenv('FLASK_DEBUG'):
            self._config['server']['debug'] = os.getenv('FLASK_DEBUG').lower() == 'true'

    def _validate_config(self):
        """Validate configuration values."""
        for device in self.devices:
            if 'topic_prefix' not in device:
                raise ValueError(f"Device '{device.get('name', 'unknown')}' is missing 'topic_prefix' field.")

        # Without discovery, every enabled device needs a mac_address to fetch
        # patterns. With discovery, the MAC is found from MQTT status or the hub.
        if self.discovery_prefix:
            return
        for device in self.enabled_devices:
            if 'mac_address' not in device:
                raise ValueError(
                    f"Device '{device.get('name', 'unknown')}' is missing 'mac_address' field. "
                    f"Each device must have its own MAC address to fetch patterns."
                )

    @property
    def mqtt_broker(self) -> str:
        """Get MQTT broker address."""
        return self._config['mqtt']['broker']

    @property
    def mqtt_port(self) -> int:
        """Get MQTT broker port."""
        return self._config['mqtt']['port']

    @property
    def mqtt_username(self) -> Optional[str]:
        """Get MQTT username."""
        return self._config['mqtt'].get('username')

    @property
    def mqtt_password(self) -> Optional[str]:
        """Get MQTT password."""
        return self._config['mqtt'].get('password')

    @property
    def mqtt_client_id(self) -> str:
        """Get MQTT client ID."""
        return self._config['mqtt']['client_id']

    @property
    def mqtt_keepalive(self) -> int:
        """Get MQTT keepalive interval."""
        return self._config['mqtt'].get('keepalive', 60)

    @property
    def api_endpoint(self) -> str:
        """Get API endpoint URL."""
        return self._config['api']['endpoint']

    @property
    def api_refresh_interval(self) -> int:
        """Get API refresh interval in seconds."""
        return self._config['api'].get('refresh_interval', 300)

    @property
    def devices(self) -> List[Dict[str, Any]]:
        """Get list of configured devices."""
        return self._config.get('devices', [])

    @property
    def enabled_devices(self) -> List[Dict[str, Any]]:
        """Get list of enabled devices."""
        return [d for d in self.devices if d.get('enabled', True)]

    @property
    def disabled_prefixes(self) -> List[str]:
        """Topic prefixes of devices explicitly disabled in config (never discovered)."""
        return [d['topic_prefix'] for d in self.devices if not d.get('enabled', True)]

    @property
    def discovery_prefix(self) -> Optional[str]:
        """
        MQTT topic prefix to discover devices under, e.g. "fairy/".
        Devices publishing "<prefix><name>/status" are added automatically.
        None/empty disables discovery.
        """
        prefix = (self._config.get('discovery') or {}).get('prefix')
        if not prefix:
            return None
        return prefix if prefix.endswith('/') else prefix + '/'

    @property
    def server_host(self) -> str:
        """Get Flask server host."""
        return self._config['server']['host']

    @property
    def server_port(self) -> int:
        """Get Flask server port."""
        return self._config['server']['port']

    @property
    def server_debug(self) -> bool:
        """Get Flask debug mode."""
        return self._config['server'].get('debug', False)

    @property
    def server_secret_key(self) -> str:
        """Get Flask secret key."""
        return self._config['server']['secret_key']

    def get_device_by_prefix(self, topic_prefix: str) -> Optional[Dict[str, Any]]:
        """
        Get device configuration by topic prefix.

        Args:
            topic_prefix: The MQTT topic prefix

        Returns:
            Device configuration dict or None if not found
        """
        for device in self.devices:
            if device['topic_prefix'] == topic_prefix:
                return device
        return None
