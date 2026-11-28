# Fairy Lights Web Controller

A Python/Flask web application for controlling IoT fairy lights via MQTT. This application provides a user-friendly web interface to control multiple fairy light devices, set patterns, adjust brightness, and monitor device status.

## Features

- **Multi-Device Support** - Control multiple fairy light devices from a single interface
- **Pattern Control** - Select from various light patterns (static, fade, chase, twinkle, sparkle, rainbow, alternate)
- **Brightness Control** - Adjust brightness with slider or preset levels (0-255)
- **Real-time Monitoring** - View device status, uptime, and connection state
- **RESTful API** - Full API for programmatic control
- **Responsive UI** - Works on desktop, tablet, and mobile devices

## Architecture

```
Flask Web App ←→ Config API Server (patterns)
      ↓
   MQTT Broker ←→ ESP8266 Fairy Lights
```

## Requirements

- Python 3.8 or higher
- MQTT Broker (e.g., Mosquitto)
- Configuration API server (serves pattern definitions)
- Network access to MQTT broker and API server

## Installation

### 1. Clone the Repository

```bash
cd webapp
```

### 2. Create Virtual Environment

```bash
python3 -m venv venv
```

### 3. Activate Virtual Environment

**On Linux/macOS:**
```bash
source venv/bin/activate
```

**On Windows:**
```bash
venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure the Application

Edit `config.yaml` to match your setup:

```yaml
mqtt:
  broker: "192.168.1.20"      # Your MQTT broker address
  port: 1883                     # MQTT broker port
  username: null                 # Optional MQTT username
  password: null                 # Optional MQTT password
  client_id: "flask-fairy-controller"
  keepalive: 60

api:
  endpoint: "http://192.168.1.10:80"  # Your API server address
  mac_address: "AA:BB:CC:DD:EE:FF"      # Device MAC for config requests
  refresh_interval: 300                  # Pattern refresh interval (seconds)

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
  secret_key: "change-this-secret-key-in-production"
```

### 6. Run the Application

```bash
python app.py
```

The application will be available at `http://localhost:5000`

## Configuration

### Using Environment Variables

You can override config values with environment variables:

```bash
export MQTT_BROKER="192.168.1.20"
export MQTT_PORT=1883
export API_ENDPOINT="http://192.168.1.10:80"
export FLASK_SECRET_KEY="your-secret-key"

python app.py
```

### Device Configuration

Each device requires:
- `name`: Display name for the device
- `topic_prefix`: MQTT topic prefix (e.g., "fairy/living-room")
- `enabled`: Whether the device should be controlled (true/false)

### MQTT Topics

The application subscribes to and publishes on these topics for each device:

**Status Topics (subscribed):**
- `{topic_prefix}/power` - Power state ("on" or "off")
- `{topic_prefix}/brightness` - Brightness level (0-255)
- `{topic_prefix}/pattern` - Current pattern ID
- `{topic_prefix}/status` - Full device status (JSON)

**Control Topics (published):**
- `{topic_prefix}/power/set` - Set power state
- `{topic_prefix}/brightness/set` - Set brightness
- `{topic_prefix}/pattern/set` - Set pattern
- `{topic_prefix}/reset` - Reset device

## Usage

### Web Interface

1. **Dashboard** (`/`)
   - View all configured devices
   - Control power, brightness, and patterns
   - See device status at a glance

2. **Device Detail** (`/device/<topic_prefix>`)
   - Detailed view for a single device
   - Advanced controls and status information
   - Reset device option

3. **Patterns** (`/patterns`)
   - Browse all available patterns
   - View pattern details (type, colors, speed, etc.)
   - Refresh patterns from API server

### API Endpoints

#### Device Control

**Get All Devices**
```bash
GET /api/devices
```

**Get Single Device**
```bash
GET /api/devices/fairy/living-room
```

**Set Power**
```bash
POST /api/devices/fairy/living-room/power
Content-Type: application/json

{"state": "on"}
```

**Set Brightness**
```bash
POST /api/devices/fairy/living-room/brightness
Content-Type: application/json

{"brightness": 200}
```

**Set Pattern**
```bash
POST /api/devices/fairy/living-room/pattern
Content-Type: application/json

{"pattern": "rainbow-chase"}
```

**Reset Device**
```bash
POST /api/devices/fairy/living-room/reset
```

#### Pattern Management

**Get All Patterns**
```bash
GET /api/patterns
```

**Refresh Patterns from API**
```bash
POST /api/patterns/refresh
```

#### System Status

**Get Application Status**
```bash
GET /api/status
```

Response:
```json
{
  "mqtt_connected": true,
  "devices_online": 2,
  "devices_total": 2,
  "patterns_loaded": 13,
  "uptime": 3600,
  "last_api_fetch": "2025-11-07T12:34:56Z"
}
```

## Deployment

### Running as a Service (systemd)

Create `/etc/systemd/system/fairy-controller.service`:

```ini
[Unit]
Description=Fairy Lights Web Controller
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/iot-fairy-lights/webapp
Environment="PATH=/home/pi/iot-fairy-lights/webapp/venv/bin"
ExecStart=/home/pi/iot-fairy-lights/webapp/venv/bin/python app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable fairy-controller
sudo systemctl start fairy-controller
sudo systemctl status fairy-controller
```

### Using Docker (Optional)

Create `Dockerfile`:
```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 5000
CMD ["python", "app.py"]
```

Build and run:
```bash
docker build -t fairy-controller .
docker run -p 5000:5000 -v $(pwd)/config.yaml:/app/config.yaml fairy-controller
```

## Troubleshooting

### MQTT Connection Issues

- Verify MQTT broker is running and accessible
- Check firewall rules for port 1883
- Verify MQTT credentials if using authentication
- Check logs for connection errors

### Device Not Responding

- Ensure device is powered on and connected to WiFi
- Verify topic prefix matches device configuration
- Check MQTT broker logs for messages from device
- Device may need to be reset

### Patterns Not Loading

- Verify API endpoint is accessible
- Check API server is running and responding
- Ensure MAC address in config matches a known device
- Check logs for API fetch errors

### Web Interface Issues

- Clear browser cache
- Check browser console for JavaScript errors
- Verify Flask server is running
- Check Flask logs for errors

## Development

### Project Structure

```
webapp/
├── app.py                 # Main Flask application
├── config.yaml            # Configuration file
├── requirements.txt       # Python dependencies
├── src/
│   ├── __init__.py
│   ├── config.py          # Configuration loader
│   ├── mqtt_client.py     # MQTT client
│   ├── api_client.py      # API client
│   └── device_manager.py  # Device state management
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── device.html
│   └── patterns.html
└── static/
    ├── css/
    │   └── style.css
    └── js/
        ├── main.js
        └── controls.js
```

### Running in Debug Mode

Set `debug: true` in `config.yaml` or:

```bash
export FLASK_DEBUG=true
python app.py
```

### Adding New Devices

1. Add device configuration to `config.yaml`:
```yaml
devices:
  - name: "New Device"
    topic_prefix: "fairy/new-device"
    enabled: true
```

2. Restart the application
3. Device will appear in the dashboard

## License

[Specify your license]

## Credits

Created for controlling ESP8266-based fairy lights with WS2811/WS2812B LEDs.

## Support

For issues and questions, please check the main project documentation.
