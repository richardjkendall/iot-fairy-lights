"""API client for fetching fairy lights configuration."""
import requests
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class APIClient:
    """Client for fetching configuration from the API server."""

    def __init__(self, endpoint: str):
        """
        Initialize API client.

        Args:
            endpoint: API endpoint URL (e.g., "http://192.168.1.10:80")
        """
        self.endpoint = endpoint
        # Cache patterns per MAC address
        self._patterns_cache: Dict[str, List[Dict[str, Any]]] = {}
        self._last_fetch: Dict[str, datetime] = {}

    def find_mac_by_topic_prefix(self, topic_prefix: str) -> Optional[str]:
        """
        Look up a device's MAC address on the hub by its configured topic prefix.

        Used for discovered devices whose firmware doesn't include its MAC in
        the MQTT status message.

        Args:
            topic_prefix: Device topic prefix, e.g. "fairy/balcony"

        Returns:
            MAC address (hub format, e.g. "AA-BB-CC-DD-EE-FF") or None
        """
        try:
            response = requests.get(f"{self.endpoint.rstrip('/')}/all", timeout=10)
            response.raise_for_status()
            for mac, device in response.json().items():
                if isinstance(device, dict) and device.get('topicprefix') == topic_prefix:
                    return mac
        except (requests.exceptions.RequestException, ValueError) as e:
            logger.error(f"Failed to look up MAC for {topic_prefix} on {self.endpoint}: {e}")
        return None

    def fetch_config(self, mac_address: str) -> Optional[Dict[str, Any]]:
        """
        Fetch configuration from API server for a specific device.

        Args:
            mac_address: Device MAC address

        Returns:
            Configuration dictionary or None on error
        """
        try:
            headers = {'x-client-mac': mac_address}
            response = requests.get(self.endpoint, headers=headers, timeout=10)
            response.raise_for_status()

            config = response.json()
            logger.info(f"Successfully fetched config from {self.endpoint} for MAC {mac_address}")
            return config

        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch config from {self.endpoint} for MAC {mac_address}: {e}")
            return None
        except ValueError as e:
            logger.error(f"Invalid JSON response from {self.endpoint} for MAC {mac_address}: {e}")
            return None

    def fetch_patterns(self, mac_address: str, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        Fetch available patterns from API server for a specific device.

        Args:
            mac_address: Device MAC address
            force_refresh: If True, ignore cache and fetch fresh data

        Returns:
            List of pattern definitions
        """
        # Return cached patterns if available and not forcing refresh
        if not force_refresh and mac_address in self._patterns_cache:
            logger.debug(f"Returning cached patterns for MAC {mac_address}")
            return self._patterns_cache[mac_address]

        config = self.fetch_config(mac_address)
        if config is None:
            # Return cached patterns as fallback
            if mac_address in self._patterns_cache:
                logger.warning(f"Using cached patterns as fallback for MAC {mac_address}")
                return self._patterns_cache[mac_address]
            return []

        patterns = config.get('patterns', [])

        # Cache the patterns for this MAC
        self._patterns_cache[mac_address] = patterns
        self._last_fetch[mac_address] = datetime.now()

        logger.info(f"Fetched {len(patterns)} patterns from API for MAC {mac_address}")
        return patterns

    def get_patterns(self, mac_address: str) -> List[Dict[str, Any]]:
        """
        Get cached patterns for a device or fetch if not available.

        Args:
            mac_address: Device MAC address

        Returns:
            List of pattern definitions
        """
        return self.fetch_patterns(mac_address, force_refresh=False)

    def get_all_patterns(self, deduplicate: bool = True) -> List[Dict[str, Any]]:
        """
        Get all patterns from all cached devices, optionally deduplicated.

        Args:
            deduplicate: If True, deduplicate patterns by ID

        Returns:
            List of pattern definitions (merged from all devices)
        """
        all_patterns = []
        seen_ids = set()

        for mac_address, patterns in self._patterns_cache.items():
            for pattern in patterns:
                pattern_id = pattern.get('id')
                if deduplicate:
                    if pattern_id not in seen_ids:
                        all_patterns.append(pattern)
                        seen_ids.add(pattern_id)
                else:
                    all_patterns.append(pattern)

        return all_patterns

    def get_pattern_by_id(self, mac_address: str, pattern_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific pattern by ID for a device.

        Args:
            mac_address: Device MAC address
            pattern_id: The pattern ID to find

        Returns:
            Pattern definition or None if not found
        """
        patterns = self.get_patterns(mac_address)
        for pattern in patterns:
            if pattern.get('id') == pattern_id:
                return pattern
        return None

    def get_patterns_by_type(self, mac_address: str, pattern_type: str) -> List[Dict[str, Any]]:
        """
        Get all patterns of a specific type for a device.

        Args:
            mac_address: Device MAC address
            pattern_type: Pattern type (static, fade, chase, twinkle, sparkle, rainbow, alternate)

        Returns:
            List of matching pattern definitions
        """
        patterns = self.get_patterns(mac_address)
        return [p for p in patterns if p.get('type') == pattern_type]

    def last_fetch_time(self, mac_address: str) -> Optional[datetime]:
        """
        Get the timestamp of the last successful fetch for a device.

        Args:
            mac_address: Device MAC address

        Returns:
            Datetime of last fetch or None
        """
        return self._last_fetch.get(mac_address)

    @property
    def patterns_count(self) -> int:
        """Get the total number of cached patterns across all devices."""
        return sum(len(patterns) for patterns in self._patterns_cache.values())

    @property
    def unique_patterns_count(self) -> int:
        """Get the number of unique patterns (deduplicated by ID)."""
        return len(self.get_all_patterns(deduplicate=True))
