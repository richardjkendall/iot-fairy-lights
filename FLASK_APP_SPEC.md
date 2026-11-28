# Fairy Lights Web Controller - Specification

## Overview

A Python/Flask web application that provides a web-based interface to control IoT fairy lights via MQTT. The application fetches available light patterns from the configuration API server and provides real-time control and monitoring capabilities.

## System Architecture

```
┌─────────────────┐      HTTP       ┌──────────────────┐
│   Flask Web     │◄────────────────►│  Config API      │
│   Application   │                  │  Server          │
└────────┬────────┘                  └──────────────────┘
         │                                    ▲
         │ MQTT (pub/sub)                     │ HTTP
         │                                    │
         ▼                                    │
┌─────────────────┐                  ┌──────────────────┐
│  MQTT Broker    │◄─────────────────┤  ESP8266         │
│  (mosquitto)    │                  │  Fairy Lights    │
└─────────────────┘                  └──────────────────┘
```

### Components

1. **Flask Web Server** - Serves web UI and REST API
2. **MQTT Client** - Publishes commands and subscribes to device status
3. **Config API Client** - Fetches pattern definitions and device configurations
4. **Web UI** - Browser-based control interface

## Technical Stack

- **Framework**: Flask 3.x
- **MQTT Library**: paho-mqtt
- **HTTP Client**: requests
- **Template Engine**: Jinja2
- **Frontend**: HTML5, CSS3, JavaScript (vanilla or lightweight framework)

## Configuration

### Application Configuration (`config.yaml`)

```yaml
mqtt:
  broker: "192.168.1.20"
  port: 1883
  username: null  # optional
  password: null  # optional
  client_id: "flask-fairy-controller"
  keepalive: 60

api:
  endpoint: "http://192.168.1.10:80"
  mac_address: "AA:BB:CC:DD:EE:FF"  # Device MAC for config requests
  refresh_interval: 300  # seconds, how often to refresh patterns

devices:
  - name: "Living Room Fairy Lights"
    topic_prefix: "fairy/living-room"
    enabled: true
  - name: "Bedroom Fairy Lights"
    topic_prefix: "fairy/bedroom"
    enabled: true

server:
  host: "0.0.0.0"
  port: 5000
  debug: false
```

### Environment Variables (Alternative)

```
MQTT_BROKER=192.168.1.20
MQTT_PORT=1883
MQTT_USERNAME=
MQTT_PASSWORD=
API_ENDPOINT=http://192.168.1.10:80
FLASK_SECRET_KEY=your-secret-key
```

## Data Models

### Device State

```python
{
    "name": "Living Room Fairy Lights",
    "topic_prefix": "fairy/living-room",
    "power": "on",           # "on" or "off"
    "brightness": 200,       # 0-255
    "pattern": "rainbow",    # pattern ID
    "status": {              # Full status from device
        "code": "abc123",
        "fh": 12345,
        "uptime": 1234567890,
        "patternCount": 13,
        "ledCount": 150
    },
    "available": true,       # MQTT connection status
    "last_updated": "2025-11-07T12:34:56Z"
}
```

### Pattern Definition

```python
{
    "id": "rainbow-chase",
    "name": "Rainbow Chase",
    "type": "chase",         # static, fade, chase, twinkle, sparkle, rainbow
    "colors": ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#4B0082", "#9400D3"],
    "speed": 50,             # milliseconds
    "width": 10,             # LEDs (chase only)
    "direction": "forward",  # "forward" or "reverse" (chase only)
    "density": 30,           # percentage (twinkle/sparkle only)
    "brightness": 200        # 0-255
}
```

## API Endpoints

### REST API

#### Device Control

**`GET /api/devices`**
- Returns list of all configured devices with current state
- Response: `[{Device State}, ...]`

**`GET /api/devices/<topic_prefix>`**
- Returns state for specific device
- Response: `{Device State}`

**`POST /api/devices/<topic_prefix>/power`**
- Set power state
- Body: `{"state": "on"}` or `{"state": "off"}`
- Publishes to: `{topic_prefix}/power/set`

**`POST /api/devices/<topic_prefix>/brightness`**
- Set brightness level
- Body: `{"brightness": 200}` (0-255)
- Publishes to: `{topic_prefix}/brightness/set`

**`POST /api/devices/<topic_prefix>/pattern`**
- Set active pattern
- Body: `{"pattern": "rainbow-chase"}`
- Publishes to: `{topic_prefix}/pattern/set`

**`POST /api/devices/<topic_prefix>/reset`**
- Restart the device
- Publishes to: `{topic_prefix}/reset`

#### Pattern Management

**`GET /api/patterns`**
- Returns all available patterns from config API
- Response: `[{Pattern Definition}, ...]`

**`POST /api/patterns/refresh`**
- Force refresh patterns from config API
- Response: `{"success": true, "count": 13}`

#### System Status

**`GET /api/status`**
- Returns application status
- Response:
```json
{
    "mqtt_connected": true,
    "devices_online": 2,
    "patterns_loaded": 13,
    "uptime": 3600,
    "last_api_fetch": "2025-11-07T12:34:56Z"
}
```

### Web UI Routes

**`GET /`**
- Main dashboard showing all devices

**`GET /device/<topic_prefix>`**
- Detailed view for single device with all controls

**`GET /patterns`**
- Pattern browser/gallery view

## MQTT Integration

### Subscriptions (on startup)

For each configured device with topic_prefix `{prefix}`:
- `{prefix}/power` - Monitor power state changes
- `{prefix}/brightness` - Monitor brightness changes
- `{prefix}/pattern` - Monitor pattern changes
- `{prefix}/status` - Monitor full device status (JSON)

### Publications (on user action)

- `{prefix}/power/set` - Payload: `"on"` or `"off"`
- `{prefix}/brightness/set` - Payload: `"0"` to `"255"`
- `{prefix}/pattern/set` - Payload: pattern ID (e.g., `"rainbow-chase"`)
- `{prefix}/reset` - Payload: (empty or any)

### MQTT QoS and Retained Messages

- **QoS 1** for all control commands (at least once delivery)
- **Subscribe** to retained messages to get last known state on connect
- All status topics are retained by the device

## Features

### Core Features

1. **Multi-Device Support**
   - Control multiple fairy light devices from single interface
   - Per-device status monitoring
   - Bulk operations (all lights on/off)

2. **Pattern Control**
   - Visual pattern selector with previews
   - Favorite patterns per device
   - Pattern categories/filtering

3. **Brightness Control**
   - Slider control (0-255)
   - Preset brightness levels (25%, 50%, 75%, 100%)
   - Smooth transitions

4. **Status Monitoring**
   - Current device state display
   - Connection status indicators
   - Device uptime and memory usage
   - MQTT connection health

5. **Power Management**
   - Quick on/off toggle
   - Scheduled power on/off (future)
   - Sleep timer (future)

### User Interface

#### Dashboard Layout

```
┌─────────────────────────────────────────────────┐
│  Fairy Lights Controller            [Refresh]  │
├─────────────────────────────────────────────────┤
│                                                 │
│  ┌──────────────────────────────────────────┐  │
│  │ Living Room Fairy Lights        [●] ON  │  │
│  ├──────────────────────────────────────────┤  │
│  │ Pattern: Rainbow Chase                   │  │
│  │ Brightness: ████████░░ 200               │  │
│  │                                          │  │
│  │ [Pattern ▼] [Brightness -/+] [OFF]      │  │
│  └──────────────────────────────────────────┘  │
│                                                 │
│  ┌──────────────────────────────────────────┐  │
│  │ Bedroom Fairy Lights            [○] OFF │  │
│  ├──────────────────────────────────────────┤  │
│  │ Last pattern: Warm White                 │  │
│  │ [ON]                                     │  │
│  └──────────────────────────────────────────┘  │
│                                                 │
└─────────────────────────────────────────────────┘
```

#### Pattern Selector

- Grid view with color preview for each pattern
- Group by type (Static, Animated, Holiday, etc.)
- Search/filter functionality
- Quick favorites row

#### Mobile Responsive
- Touch-friendly controls
- Simplified mobile layout
- PWA support (future)

## Error Handling

### MQTT Disconnection
- Auto-reconnect with exponential backoff
- Queue commands during disconnection
- Show user notification of connection status
- Replay retained state on reconnect

### API Unavailability
- Cache last successful pattern fetch
- Retry with configurable interval
- Display warning banner
- Graceful degradation (control still works with cached patterns)

### Device Offline
- Detect via MQTT LWT (Last Will and Testament) or timeout
- Gray out controls
- Show "offline" badge
- Queue commands for when device returns (optional)

## Logging

```python
# Log levels and categories
- mqtt.connect - MQTT connection events
- mqtt.message - All received MQTT messages
- mqtt.publish - All published commands
- api.fetch - Config API requests
- web.request - HTTP requests to Flask
- device.state - Device state changes
```

### Log Format
```
2025-11-07 12:34:56 [INFO] mqtt.connect: Connected to broker at 192.168.1.20:1883
2025-11-07 12:35:01 [INFO] mqtt.message: fairy/living-room/status: {"power":"on","brightness":200,...}
2025-11-07 12:35:12 [INFO] mqtt.publish: fairy/living-room/pattern/set -> "rainbow-chase"
```

## Security Considerations

1. **Authentication** (Future)
   - Basic HTTP auth for web interface
   - Token-based API authentication
   - MQTT username/password support

2. **CORS**
   - Configure allowed origins for API
   - Restrict cross-origin requests in production

3. **Input Validation**
   - Validate brightness range (0-255)
   - Validate pattern IDs against known patterns
   - Sanitize topic prefixes
   - Rate limiting on API endpoints

4. **Network Security**
   - Run on internal network only
   - Optional TLS for MQTT (mqtts)
   - HTTPS for Flask (reverse proxy)

## Deployment

### Docker Support

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 5000
CMD ["python", "app.py"]
```

### Docker Compose

```yaml
version: '3.8'
services:
  fairy-controller:
    build: .
    ports:
      - "5000:5000"
    environment:
      - MQTT_BROKER=192.168.1.20
      - API_ENDPOINT=http://192.168.1.10:80
    volumes:
      - ./config.yaml:/app/config.yaml
    restart: unless-stopped
```

### Systemd Service

```ini
[Unit]
Description=Fairy Lights Web Controller
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/fairy-controller
ExecStart=/usr/bin/python3 app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## Project Structure

```
fairy-controller/
├── app.py                 # Main Flask application
├── config.yaml            # Configuration file
├── requirements.txt       # Python dependencies
├── README.md
├── Dockerfile
├── docker-compose.yml
│
├── src/
│   ├── __init__.py
│   ├── mqtt_client.py     # MQTT connection and pub/sub
│   ├── api_client.py      # Config API client
│   ├── device_manager.py  # Device state management
│   └── config.py          # Configuration loader
│
├── templates/
│   ├── base.html
│   ├── dashboard.html     # Main dashboard
│   ├── device.html        # Single device view
│   └── patterns.html      # Pattern gallery
│
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   ├── main.js        # Core UI logic
│   │   └── controls.js    # Device controls
│   └── img/
│
└── tests/
    ├── test_mqtt_client.py
    ├── test_api_client.py
    └── test_routes.py
```

## Dependencies

```txt
Flask==3.0.0
paho-mqtt==1.6.1
requests==2.31.0
PyYAML==6.0.1
python-dotenv==1.0.0
```

## Future Enhancements

### Phase 2
- [ ] Schedule patterns (time-based automation)
- [ ] Scenes (preset combinations across multiple devices)
- [ ] Pattern preview animations in UI
- [ ] Mobile app (React Native / Flutter)

### Phase 3
- [ ] Custom pattern creator/editor
- [ ] Integration with Home Assistant
- [ ] Voice control (Alexa/Google Home)
- [ ] Music sync mode
- [ ] Cloud sync for multi-location control

### Phase 4
- [ ] Machine learning pattern recommendations
- [ ] Energy usage tracking
- [ ] Ambient light sensor integration
- [ ] Multi-user support with permissions

## Testing Strategy

### Unit Tests
- MQTT client connection/reconnection
- API client pattern parsing
- Device state management
- Configuration validation

### Integration Tests
- Full MQTT pub/sub flow
- API endpoint responses
- Multi-device scenarios

### Manual Testing
- Browser compatibility (Chrome, Firefox, Safari, Mobile)
- Network failure recovery
- Concurrent user access
- Long-running stability

## Success Metrics

1. **Reliability**: 99.9% uptime for web service
2. **Responsiveness**: <500ms command-to-device latency
3. **Usability**: Control any device in <3 clicks
4. **Performance**: Support 10+ concurrent devices

## License

[Specify your license choice]

## References

- ESP8266 Firmware: `/iot-fairy-lights.ino`
- Example Config: `/example-config.json`
- MQTT Topics: See firmware lines 763-778
- Pattern Types: See firmware lines 48-58
