#!/usr/bin/env python3
"""Test script to verify API connection and response."""
import requests
import json
import sys

# Test configuration
API_ENDPOINT = "http://192.168.1.10:80"
MAC_ADDRESS = "AA:BB:CC:DD:EE:FF"

# Allow MAC address to be passed as argument
if len(sys.argv) > 1:
    MAC_ADDRESS = sys.argv[1]

print(f"Testing API endpoint: {API_ENDPOINT}")
print(f"Using MAC address: {MAC_ADDRESS}")
print("-" * 60)

try:
    # Make request with MAC header
    headers = {'x-client-mac': MAC_ADDRESS}
    print(f"Sending GET request with headers: {headers}")

    response = requests.get(API_ENDPOINT, headers=headers, timeout=10)

    print(f"Response status code: {response.status_code}")
    print(f"Response headers: {dict(response.headers)}")
    print("-" * 60)

    if response.status_code == 200:
        try:
            config = response.json()
            print("Response JSON:")
            print(json.dumps(config, indent=2))
            print("-" * 60)

            # Check for patterns
            if 'patterns' in config:
                patterns = config['patterns']
                print(f"\nFound {len(patterns)} patterns:")
                for i, pattern in enumerate(patterns, 1):
                    print(f"  {i}. {pattern.get('id', 'unknown')} ({pattern.get('type', 'unknown')})")
            else:
                print("\nWARNING: No 'patterns' key in response!")
                print("Available keys:", list(config.keys()))
        except ValueError as e:
            print(f"ERROR: Invalid JSON response: {e}")
            print("Response text:")
            print(response.text)
    else:
        print(f"ERROR: HTTP {response.status_code}")
        print("Response text:")
        print(response.text)

except requests.exceptions.ConnectionError as e:
    print(f"ERROR: Connection failed - {e}")
    print("\nTroubleshooting:")
    print("1. Verify the API server is running")
    print("2. Check the IP address and port")
    print("3. Ensure the server is accessible from this machine")

except requests.exceptions.Timeout:
    print("ERROR: Request timed out")
    print("The API server may be slow or unreachable")

except Exception as e:
    print(f"ERROR: Unexpected error - {e}")

print("\n" + "=" * 60)
print("IMPORTANT:")
print("The API server requires a valid ESP8266 MAC address.")
print("Current MAC in config.yaml is a placeholder: AA:BB:CC:DD:EE:FF")
print("\nTo fix this:")
print("1. Find your ESP8266's MAC address (check serial monitor on boot)")
print("2. Update config.yaml with the real MAC address")
print("3. Ensure the API server has a config for that MAC address")
print("\nTo test with a different MAC address:")
print(f"  python test_api.py <MAC_ADDRESS>")
print("=" * 60)
