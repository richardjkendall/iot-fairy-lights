#!/usr/bin/env python3
"""Simple mock API server for testing the webapp."""
from flask import Flask, request, jsonify
import json

app = Flask(__name__)

# Load example config
with open('../example-config.json', 'r') as f:
    EXAMPLE_CONFIG = json.load(f)

@app.route('/')
def get_config():
    """Return config for any MAC address."""
    mac = request.headers.get('x-client-mac', 'unknown')
    print(f"Config request from MAC: {mac}")

    # Return the example config for any MAC
    return jsonify(EXAMPLE_CONFIG)

if __name__ == '__main__':
    print("=" * 60)
    print("Mock API Server for Fairy Lights")
    print("This server returns example-config.json for any MAC address")
    print("Running on http://localhost:8080")
    print("=" * 60)
    app.run(host='0.0.0.0', port=8080, debug=True)
