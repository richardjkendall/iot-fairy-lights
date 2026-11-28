"""Fairy Lights Web Controller - Flask Application."""
import logging
import time
from flask import Flask, render_template, jsonify, request, abort
from datetime import datetime

from src.config import Config
from src.mqtt_client import MQTTClient
from src.api_client import APIClient
from src.device_manager import DeviceManager
from src.sequence_manager import SequenceManager, Sequence, SequenceStep

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)

# Load configuration
config = Config('config.yaml')
app.config['SECRET_KEY'] = config.server_secret_key

# Initialize components
api_client = APIClient(config.api_endpoint)
mqtt_client = MQTTClient(
    broker=config.mqtt_broker,
    port=config.mqtt_port,
    client_id=config.mqtt_client_id,
    username=config.mqtt_username,
    password=config.mqtt_password,
    keepalive=config.mqtt_keepalive
)
sequence_manager = SequenceManager('sequences.yaml')
device_manager = DeviceManager(
    mqtt_client, api_client, config.enabled_devices, sequence_manager,
    discovery_prefix=config.discovery_prefix,
    disabled_prefixes=config.disabled_prefixes
)

# Track application start time
start_time = datetime.now()


def sequence_pattern_ids(sequence) -> set:
    """Pattern IDs used by a sequence (Sequence object or dict)."""
    steps = sequence['steps'] if isinstance(sequence, dict) else [s.to_dict() for s in sequence.steps]
    return {step['pattern'] for step in steps}


def missing_patterns(sequence, available_patterns) -> list:
    """
    Patterns a sequence uses that aren't in available_patterns. Returns []
    when available_patterns is empty (not loaded yet): we can't tell then.
    """
    available = {p.get('id') for p in available_patterns}
    if not available:
        return []
    return sorted(sequence_pattern_ids(sequence) - available)


# ============================================================================
# Web UI Routes
# ============================================================================

@app.route('/')
def index():
    """Main dashboard."""
    devices = device_manager.get_all_devices()
    sequences = sequence_manager.get_all_sequences()
    for device in devices:
        device['missing_by_sequence'] = {
            seq['id']: missing_patterns(seq, device['patterns']) for seq in sequences
        }
    return render_template('dashboard.html', devices=devices, sequences=sequences)


@app.route('/device/<path:topic_prefix>')
def device_detail(topic_prefix):
    """Detailed view for a single device."""
    device = device_manager.get_device(topic_prefix)
    if not device:
        abort(404)

    return render_template('device.html', device=device.to_dict())


@app.route('/patterns')
def patterns_view():
    """Pattern browser/gallery view - shows merged, deduplicated patterns."""
    patterns = api_client.get_all_patterns(deduplicate=True)

    # Group patterns by type
    patterns_by_type = {}
    for pattern in patterns:
        ptype = pattern.get('type', 'unknown')
        if ptype not in patterns_by_type:
            patterns_by_type[ptype] = []
        patterns_by_type[ptype].append(pattern)

    return render_template('patterns.html', patterns_by_type=patterns_by_type)


@app.route('/sequences')
def sequences_view():
    """Sequence gallery view - shows all sequences."""
    sequences = sequence_manager.get_all_sequences()
    patterns = api_client.get_all_patterns(deduplicate=True)
    for seq in sequences:
        seq['missing_patterns'] = missing_patterns(seq, patterns)
    return render_template('sequences.html', sequences=sequences, patterns=patterns)


# ============================================================================
# API Routes - Device Control
# ============================================================================

@app.route('/api/devices', methods=['GET'])
def get_devices():
    """Get all devices with current state."""
    devices = device_manager.get_all_devices()
    return jsonify(devices)


@app.route('/api/devices/<path:topic_prefix>', methods=['GET'])
def get_device(topic_prefix):
    """Get state for specific device."""
    device = device_manager.get_device(topic_prefix)
    if not device:
        return jsonify({'error': 'Device not found'}), 404

    return jsonify(device.to_dict())


@app.route('/api/devices/<path:topic_prefix>/power', methods=['POST'])
def set_power(topic_prefix):
    """Set power state for a device."""
    data = request.get_json()
    if not data or 'state' not in data:
        return jsonify({'error': 'Missing state parameter'}), 400

    state = data['state']
    if state not in ['on', 'off']:
        return jsonify({'error': 'Invalid state, must be "on" or "off"'}), 400

    success = device_manager.set_power(topic_prefix, state)
    if success:
        return jsonify({'success': True, 'state': state})
    else:
        return jsonify({'error': 'Failed to set power state'}), 500


@app.route('/api/devices/<path:topic_prefix>/brightness', methods=['POST'])
def set_brightness(topic_prefix):
    """Set brightness for a device."""
    data = request.get_json()
    if not data or 'brightness' not in data:
        return jsonify({'error': 'Missing brightness parameter'}), 400

    try:
        brightness = int(data['brightness'])
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid brightness value'}), 400

    if not 0 <= brightness <= 255:
        return jsonify({'error': 'Brightness must be between 0 and 255'}), 400

    success = device_manager.set_brightness(topic_prefix, brightness)
    if success:
        return jsonify({'success': True, 'brightness': brightness})
    else:
        return jsonify({'error': 'Failed to set brightness'}), 500


@app.route('/api/devices/<path:topic_prefix>/pattern', methods=['POST'])
def set_pattern(topic_prefix):
    """Set pattern for a device."""
    data = request.get_json()
    if not data or 'pattern' not in data:
        return jsonify({'error': 'Missing pattern parameter'}), 400

    pattern_id = data['pattern']

    # Get device to validate pattern exists for this specific device
    device = device_manager.get_device(topic_prefix)
    if not device:
        return jsonify({'error': 'Device not found'}), 404

    # Validate pattern exists for this device
    pattern = api_client.get_pattern_by_id(device.mac_address, pattern_id)
    if not pattern:
        return jsonify({'error': f'Pattern not found for this device: {pattern_id}'}), 404

    success = device_manager.set_pattern(topic_prefix, pattern_id)
    if success:
        return jsonify({'success': True, 'pattern': pattern_id})
    else:
        return jsonify({'error': 'Failed to set pattern'}), 500


@app.route('/api/devices/<path:topic_prefix>/reset', methods=['POST'])
def reset_device(topic_prefix):
    """Reset/restart a device."""
    success = device_manager.reset_device(topic_prefix)
    if success:
        return jsonify({'success': True, 'message': 'Reset command sent'})
    else:
        return jsonify({'error': 'Failed to send reset command'}), 500


# ============================================================================
# API Routes - Pattern Management
# ============================================================================

@app.route('/api/patterns', methods=['GET'])
def get_patterns():
    """Get all available patterns (merged and deduplicated)."""
    patterns = api_client.get_all_patterns(deduplicate=True)
    return jsonify(patterns)


@app.route('/api/patterns/refresh', methods=['POST'])
def refresh_patterns():
    """Force refresh patterns from API server for all devices."""
    total_patterns = 0

    # Refresh patterns for each device
    for device in list(device_manager.devices.values()):
        if not device.mac_address:
            continue  # discovered device whose MAC couldn't be resolved
        patterns = api_client.fetch_patterns(device.mac_address, force_refresh=True)
        device.patterns = patterns
        total_patterns += len(patterns)
        logger.info(f"Refreshed {len(patterns)} patterns for device: {device.name}")

    unique_patterns = api_client.get_all_patterns(deduplicate=True)

    return jsonify({
        'success': True,
        'total_patterns': total_patterns,
        'unique_patterns': len(unique_patterns),
        'patterns': unique_patterns
    })


# ============================================================================
# API Routes - Sequence Management
# ============================================================================

@app.route('/api/sequences', methods=['GET'])
def get_sequences():
    """Get all sequences."""
    sequences = sequence_manager.get_all_sequences()
    return jsonify(sequences)


@app.route('/api/sequences/<sequence_id>', methods=['GET'])
def get_sequence(sequence_id):
    """Get specific sequence."""
    sequence = sequence_manager.get_sequence(sequence_id)
    if not sequence:
        return jsonify({'error': 'Sequence not found'}), 404

    return jsonify(sequence.to_dict())


@app.route('/api/sequences', methods=['POST'])
def create_sequence():
    """Create new sequence."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    # Validate required fields
    required_fields = ['id', 'name', 'steps']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400

    if not data['steps']:
        return jsonify({'error': 'Sequence must have at least one step'}), 400

    # Validate steps
    for i, step_data in enumerate(data['steps']):
        if 'pattern' not in step_data or 'duration' not in step_data:
            return jsonify({'error': f'Step {i + 1} missing pattern or duration'}), 400

        if not isinstance(step_data['duration'], int) or step_data['duration'] < 1:
            return jsonify({'error': f'Step {i + 1} duration must be a positive integer'}), 400

    unknown = missing_patterns(data, api_client.get_all_patterns(deduplicate=True))
    if unknown:
        return jsonify({'error': f"Unknown pattern(s): {', '.join(unknown)}"}), 400

    try:
        sequence = Sequence.from_dict(data)
        success = sequence_manager.create_sequence(sequence)

        if success:
            return jsonify({'success': True, 'sequence': sequence.to_dict()}), 201
        else:
            return jsonify({'error': 'Failed to create sequence (may already exist)'}), 409

    except Exception as e:
        logger.error(f"Error creating sequence: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/sequences/<sequence_id>', methods=['PUT'])
def update_sequence(sequence_id):
    """Update existing sequence."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    # Ensure ID matches
    data['id'] = sequence_id

    # Validate steps
    if 'steps' in data:
        if not data['steps']:
            return jsonify({'error': 'Sequence must have at least one step'}), 400

        for i, step_data in enumerate(data['steps']):
            if 'pattern' not in step_data or 'duration' not in step_data:
                return jsonify({'error': f'Step {i + 1} missing pattern or duration'}), 400

        unknown = missing_patterns(data, api_client.get_all_patterns(deduplicate=True))
        if unknown:
            return jsonify({'error': f"Unknown pattern(s): {', '.join(unknown)}"}), 400

    try:
        sequence = Sequence.from_dict(data)
        success = sequence_manager.update_sequence(sequence)

        if success:
            return jsonify({'success': True, 'sequence': sequence.to_dict()})
        else:
            return jsonify({'error': 'Sequence not found'}), 404

    except Exception as e:
        logger.error(f"Error updating sequence: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/sequences/<sequence_id>', methods=['DELETE'])
def delete_sequence(sequence_id):
    """Delete sequence."""
    success = sequence_manager.delete_sequence(sequence_id)

    if success:
        return jsonify({'success': True, 'message': 'Sequence deleted'})
    else:
        return jsonify({'error': 'Sequence not found'}), 404


# ============================================================================
# API Routes - Sequence Control (Device)
# ============================================================================

@app.route('/api/devices/<path:topic_prefix>/sequence/start', methods=['POST'])
def start_device_sequence(topic_prefix):
    """Start sequence on device."""
    data = request.get_json()
    if not data or 'sequence_id' not in data:
        return jsonify({'error': 'Missing sequence_id parameter'}), 400

    sequence_id = data['sequence_id']

    # Check device exists
    device = device_manager.get_device(topic_prefix)
    if not device:
        return jsonify({'error': 'Device not found'}), 404

    # Check sequence exists
    sequence = sequence_manager.get_sequence(sequence_id)
    if not sequence:
        return jsonify({'error': 'Sequence not found'}), 404

    # Device ignores pattern IDs it doesn't have, so those steps would do nothing
    missing = missing_patterns(sequence, device.patterns)
    if missing:
        return jsonify({
            'error': f"{device.name} doesn't have pattern(s) used by '{sequence.name}': {', '.join(missing)}",
            'missing_patterns': missing
        }), 400

    # Create callbacks for the sequence
    def set_pattern_callback(pattern_id):
        device_manager.set_pattern(topic_prefix, pattern_id, from_sequence=True)

    def set_brightness_callback(brightness):
        device_manager.set_brightness(topic_prefix, brightness)

    def set_power_callback(state):
        device_manager.set_power(topic_prefix, state)

    # Start the sequence
    success = sequence_manager.start_sequence(
        topic_prefix,
        sequence_id,
        set_pattern_callback,
        set_brightness_callback,
        set_power_callback
    )

    if success:
        return jsonify({
            'success': True,
            'sequence_id': sequence_id,
            'sequence_name': sequence.name,
            'message': 'Sequence started'
        })
    else:
        return jsonify({'error': 'Failed to start sequence'}), 500


@app.route('/api/devices/<path:topic_prefix>/sequence/stop', methods=['POST'])
def stop_device_sequence(topic_prefix):
    """Stop running sequence on device."""
    success = sequence_manager.stop_sequence(topic_prefix)

    if success:
        return jsonify({'success': True, 'message': 'Sequence stopped'})
    else:
        return jsonify({'error': 'No sequence running on this device'}), 404


@app.route('/api/devices/<path:topic_prefix>/sequence/status', methods=['GET'])
def get_device_sequence_status(topic_prefix):
    """Get sequence execution status for device."""
    status = sequence_manager.get_sequence_status(topic_prefix)
    return jsonify(status)


# ============================================================================
# API Routes - System Status
# ============================================================================

@app.route('/api/status', methods=['GET'])
def get_status():
    """Get application status."""
    uptime = (datetime.now() - start_time).total_seconds()

    status = {
        'mqtt_connected': mqtt_client.is_connected,
        'devices_online': device_manager.online_count,
        'devices_total': device_manager.device_count,
        'patterns_total': api_client.patterns_count,
        'patterns_unique': api_client.unique_patterns_count,
        'uptime': int(uptime)
    }

    return jsonify(status)


# ============================================================================
# Error Handlers
# ============================================================================

@app.errorhandler(404)
def not_found(e):
    """Handle 404 errors."""
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Not found'}), 404
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(e):
    """Handle 500 errors."""
    logger.error(f"Internal error: {e}")
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Internal server error'}), 500
    return render_template('500.html'), 500


# ============================================================================
# Startup and Shutdown
# ============================================================================

def initialize_app():
    """Initialize application components."""
    logger.info("Initializing Fairy Lights Web Controller")

    # Connect to MQTT broker
    logger.info(f"Connecting to MQTT broker at {config.mqtt_broker}:{config.mqtt_port}")
    if mqtt_client.connect():
        logger.info("MQTT client started")
        # Wait a bit for connection to establish
        time.sleep(2)
    else:
        logger.error("Failed to start MQTT client")

    # Patterns are already loaded per-device in DeviceManager initialization
    logger.info(f"Loaded {api_client.patterns_count} total patterns ({api_client.unique_patterns_count} unique)")

    logger.info("Initialization complete")


def shutdown_app():
    """Cleanup on application shutdown."""
    logger.info("Shutting down Fairy Lights Web Controller")
    mqtt_client.disconnect()


# ============================================================================
# Main
# ============================================================================

if __name__ == '__main__':
    try:
        initialize_app()

        logger.info(f"Starting Flask server on {config.server_host}:{config.server_port}")
        app.run(
            host=config.server_host,
            port=config.server_port,
            debug=config.server_debug
        )
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    finally:
        shutdown_app()
