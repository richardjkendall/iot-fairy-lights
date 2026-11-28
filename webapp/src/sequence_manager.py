"""Sequence manager for pattern cycling."""
import yaml
import threading
import time
import logging
from typing import Dict, List, Optional, Callable, Any
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class SequenceStep:
    """Single step in a sequence."""

    def __init__(self, pattern: str, duration: int, brightness: Optional[int] = None):
        """
        Initialize a sequence step.

        Args:
            pattern: Pattern ID to display
            duration: Duration in seconds
            brightness: Optional brightness override (0-255)
        """
        self.pattern = pattern
        self.duration = duration
        self.brightness = brightness

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        result = {
            'pattern': self.pattern,
            'duration': self.duration
        }
        if self.brightness is not None:
            result['brightness'] = self.brightness
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SequenceStep':
        """Create from dictionary."""
        return cls(
            pattern=data['pattern'],
            duration=data['duration'],
            brightness=data.get('brightness')
        )


class Sequence:
    """Pattern sequence definition."""

    def __init__(self, id: str, name: str, steps: List[SequenceStep],
                 loop: bool = False, description: str = "",
                 default_brightness: Optional[int] = None,
                 auto_off: bool = False):
        """
        Initialize a sequence.

        Args:
            id: Unique sequence identifier
            name: Display name
            steps: List of sequence steps
            loop: Whether to loop the sequence
            description: Optional description
            default_brightness: Optional default brightness for all steps
            auto_off: Turn off device after sequence completes (only for non-looping)
        """
        self.id = id
        self.name = name
        self.description = description
        self.steps = steps
        self.loop = loop
        self.default_brightness = default_brightness
        self.auto_off = auto_off and not loop  # auto_off only makes sense for non-looping

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        result = {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'steps': [step.to_dict() for step in self.steps],
            'loop': self.loop,
            'auto_off': self.auto_off
        }
        if self.default_brightness is not None:
            result['default_brightness'] = self.default_brightness
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Sequence':
        """Create from dictionary."""
        steps = [SequenceStep.from_dict(step_data) for step_data in data['steps']]
        return cls(
            id=data['id'],
            name=data['name'],
            steps=steps,
            loop=data.get('loop', False),
            description=data.get('description', ''),
            default_brightness=data.get('default_brightness'),
            auto_off=data.get('auto_off', False)
        )


class SequenceExecution:
    """Running instance of a sequence on a device."""

    def __init__(self, sequence: Sequence, device_topic: str,
                 set_pattern_callback: Callable[[str], None],
                 set_brightness_callback: Callable[[int], None],
                 set_power_callback: Callable[[str], None]):
        """
        Initialize sequence execution.

        Args:
            sequence: The sequence to execute
            device_topic: Topic prefix of the device
            set_pattern_callback: Function to set pattern (takes pattern_id)
            set_brightness_callback: Function to set brightness (takes brightness 0-255)
            set_power_callback: Function to set power (takes "on" or "off")
        """
        self.sequence = sequence
        self.device_topic = device_topic
        self.set_pattern = set_pattern_callback
        self.set_brightness = set_brightness_callback
        self.set_power = set_power_callback

        self.current_step = 0
        self.is_running = False
        self.thread: Optional[threading.Thread] = None
        self.started_at: Optional[datetime] = None
        self.step_started_at: Optional[datetime] = None
        self._stop_event = threading.Event()

    def start(self):
        """Start executing the sequence."""
        if self.is_running:
            logger.warning(f"Sequence already running on {self.device_topic}")
            return

        self.is_running = True
        self.started_at = datetime.now()
        self._stop_event.clear()

        self.thread = threading.Thread(target=self._run_sequence, daemon=True)
        self.thread.start()
        logger.info(f"Started sequence '{self.sequence.name}' on {self.device_topic}")

    def stop(self):
        """Stop executing the sequence."""
        if not self.is_running:
            return

        logger.info(f"Stopping sequence '{self.sequence.name}' on {self.device_topic}")
        self._stop_event.set()
        self.is_running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2.0)

    def _run_sequence(self):
        """Main sequence execution loop (runs in separate thread)."""
        try:
            while self.is_running and not self._stop_event.is_set():
                # Execute current step
                step = self.sequence.steps[self.current_step]
                self.step_started_at = datetime.now()

                logger.info(f"Sequence '{self.sequence.name}' on {self.device_topic}: "
                           f"Step {self.current_step + 1}/{len(self.sequence.steps)} - "
                           f"Pattern '{step.pattern}' for {step.duration}s")

                # Set brightness if specified in step or sequence
                brightness = step.brightness or self.sequence.default_brightness
                if brightness is not None:
                    self.set_brightness(brightness)

                # Set the pattern
                self.set_pattern(step.pattern)

                # Wait for step duration (with interrupt checking)
                elapsed = 0
                while elapsed < step.duration and not self._stop_event.is_set():
                    sleep_time = min(1.0, step.duration - elapsed)  # Check every second
                    time.sleep(sleep_time)
                    elapsed += sleep_time

                if self._stop_event.is_set():
                    break

                # Move to next step
                self.current_step += 1

                # Check if sequence is complete
                if self.current_step >= len(self.sequence.steps):
                    if self.sequence.loop:
                        self.current_step = 0  # Loop back to start
                        logger.info(f"Sequence '{self.sequence.name}' looping on {self.device_topic}")
                    else:
                        # Sequence complete
                        logger.info(f"Sequence '{self.sequence.name}' completed on {self.device_topic}")
                        if self.sequence.auto_off:
                            logger.info(f"Auto-off enabled, turning off {self.device_topic}")
                            self.set_power("off")
                        break

        except Exception as e:
            logger.error(f"Error in sequence execution on {self.device_topic}: {e}", exc_info=True)

        finally:
            self.is_running = False
            logger.info(f"Sequence execution ended on {self.device_topic}")

    def get_status(self) -> Dict[str, Any]:
        """Get current execution status."""
        if not self.is_running:
            return {'running': False}

        step = self.sequence.steps[self.current_step]
        step_elapsed = 0
        if self.step_started_at:
            step_elapsed = int((datetime.now() - self.step_started_at).total_seconds())

        return {
            'running': True,
            'sequence_id': self.sequence.id,
            'sequence_name': self.sequence.name,
            'current_step': self.current_step,
            'total_steps': len(self.sequence.steps),
            'current_pattern': step.pattern,
            'step_elapsed': step_elapsed,
            'step_duration': step.duration,
            'loop': self.sequence.loop
        }


class SequenceManager:
    """Manages pattern sequences and their execution."""

    def __init__(self, sequences_file: str = "sequences.yaml"):
        """
        Initialize the sequence manager.

        Args:
            sequences_file: Path to sequences YAML file
        """
        self.sequences_file = sequences_file
        self.sequences: Dict[str, Sequence] = {}
        self.running_sequences: Dict[str, SequenceExecution] = {}
        self.load_sequences()

    def load_sequences(self):
        """Load sequences from YAML file."""
        try:
            path = Path(self.sequences_file)
            if not path.exists():
                logger.warning(f"Sequences file not found: {self.sequences_file}, creating empty file")
                self.sequences = {}
                self.save_sequences()
                return

            with open(self.sequences_file, 'r') as f:
                data = yaml.safe_load(f)

            if not data or 'sequences' not in data:
                logger.warning(f"No sequences found in {self.sequences_file}")
                self.sequences = {}
                return

            self.sequences = {}
            for seq_data in data['sequences']:
                sequence = Sequence.from_dict(seq_data)
                self.sequences[sequence.id] = sequence

            logger.info(f"Loaded {len(self.sequences)} sequences from {self.sequences_file}")

        except Exception as e:
            logger.error(f"Failed to load sequences from {self.sequences_file}: {e}", exc_info=True)
            self.sequences = {}

    def save_sequences(self):
        """Save sequences to YAML file."""
        try:
            data = {
                'sequences': [seq.to_dict() for seq in self.sequences.values()]
            }

            with open(self.sequences_file, 'w') as f:
                yaml.dump(data, f, default_flow_style=False, sort_keys=False, indent=2)

            logger.info(f"Saved {len(self.sequences)} sequences to {self.sequences_file}")
            return True

        except Exception as e:
            logger.error(f"Failed to save sequences to {self.sequences_file}: {e}", exc_info=True)
            return False

    def get_all_sequences(self) -> List[Dict[str, Any]]:
        """Get all sequences as dictionaries."""
        return [seq.to_dict() for seq in self.sequences.values()]

    def get_sequence(self, sequence_id: str) -> Optional[Sequence]:
        """Get sequence by ID."""
        return self.sequences.get(sequence_id)

    def create_sequence(self, sequence: Sequence) -> bool:
        """
        Create a new sequence and persist it.

        Args:
            sequence: Sequence to create

        Returns:
            True if successful, False otherwise
        """
        if sequence.id in self.sequences:
            logger.error(f"Sequence with ID '{sequence.id}' already exists")
            return False

        self.sequences[sequence.id] = sequence
        return self.save_sequences()

    def update_sequence(self, sequence: Sequence) -> bool:
        """
        Update existing sequence and persist it.

        Args:
            sequence: Updated sequence

        Returns:
            True if successful, False otherwise
        """
        if sequence.id not in self.sequences:
            logger.error(f"Sequence with ID '{sequence.id}' not found")
            return False

        # Stop any running instances of this sequence
        topics_to_stop = [
            topic for topic, exec in self.running_sequences.items()
            if exec.sequence.id == sequence.id
        ]
        for topic in topics_to_stop:
            self.stop_sequence(topic)

        self.sequences[sequence.id] = sequence
        return self.save_sequences()

    def delete_sequence(self, sequence_id: str) -> bool:
        """
        Delete sequence and persist changes.

        Args:
            sequence_id: ID of sequence to delete

        Returns:
            True if successful, False otherwise
        """
        if sequence_id not in self.sequences:
            logger.error(f"Sequence with ID '{sequence_id}' not found")
            return False

        # Stop any running instances of this sequence
        topics_to_stop = [
            topic for topic, exec in self.running_sequences.items()
            if exec.sequence.id == sequence_id
        ]
        for topic in topics_to_stop:
            self.stop_sequence(topic)

        del self.sequences[sequence_id]
        return self.save_sequences()

    def start_sequence(self, device_topic: str, sequence_id: str,
                       set_pattern_callback: Callable[[str], None],
                       set_brightness_callback: Callable[[int], None],
                       set_power_callback: Callable[[str], None]) -> bool:
        """
        Start executing sequence on a device.

        Args:
            device_topic: Topic prefix of the device
            sequence_id: ID of sequence to start
            set_pattern_callback: Function to set pattern
            set_brightness_callback: Function to set brightness
            set_power_callback: Function to set power

        Returns:
            True if started successfully, False otherwise
        """
        # Stop any currently running sequence on this device
        if device_topic in self.running_sequences:
            self.stop_sequence(device_topic)

        # Get the sequence
        sequence = self.get_sequence(sequence_id)
        if not sequence:
            logger.error(f"Sequence '{sequence_id}' not found")
            return False

        if not sequence.steps:
            logger.error(f"Sequence '{sequence_id}' has no steps")
            return False

        # Create and start execution
        execution = SequenceExecution(
            sequence=sequence,
            device_topic=device_topic,
            set_pattern_callback=set_pattern_callback,
            set_brightness_callback=set_brightness_callback,
            set_power_callback=set_power_callback
        )

        self.running_sequences[device_topic] = execution
        execution.start()

        return True

    def stop_sequence(self, device_topic: str) -> bool:
        """
        Stop sequence execution on a device.

        Args:
            device_topic: Topic prefix of the device

        Returns:
            True if stopped successfully, False if no sequence was running
        """
        if device_topic not in self.running_sequences:
            return False

        execution = self.running_sequences[device_topic]
        execution.stop()
        del self.running_sequences[device_topic]

        return True

    def is_sequence_running(self, device_topic: str) -> bool:
        """
        Check if sequence is running on device.

        Args:
            device_topic: Topic prefix of the device

        Returns:
            True if a sequence is running on this device
        """
        return device_topic in self.running_sequences

    def get_sequence_status(self, device_topic: str) -> Optional[Dict[str, Any]]:
        """
        Get current status of running sequence.

        Args:
            device_topic: Topic prefix of the device

        Returns:
            Status dictionary or None if no sequence is running
        """
        if device_topic not in self.running_sequences:
            return {'running': False}

        return self.running_sequences[device_topic].get_status()
