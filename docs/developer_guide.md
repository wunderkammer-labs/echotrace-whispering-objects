# Developer Guide

This guide covers local development, MQTT topic details, code structure, and how to extend EchoTrace. If you are just setting up the system for use in your institution (not contributing code), start with [Getting Started](docs/getting_started.md) instead.

## Local Development Setup

You need Python 3.10+ and Node.js installed on your workstation.

### Step 1: Clone the repository

```
git clone https://github.com/wunderkammer-labs/echotrace-whispering-objects.git
cd echotrace-whispering-objects
```

### Step 2: Create a virtual environment and install dependencies

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### Step 3: Install JavaScript linting (frontend development only)

```
npm install
```

This installs ESLint for checking `hub/static/js/app.js`. It is not required on the Raspberry Pi — the dashboard runs without Node.js in production.

## Running Services Locally with Mocks

The project includes mock modes that let you run and test services without real hardware attached or a live MQTT broker.

### Run the hub in development mode

```
make run-hub
```

This starts the Flask dashboard and MQTT listener locally using mock hardware interfaces. The dashboard will be available at `http://localhost:8080/`. Note that without a real Mosquitto broker running, nodes will not appear as connected. Use this for testing dashboard UI changes or content pack loading logic.

### Run a node in mock mode

```
make run-node
```

This starts a mocked node service loop that simulates sensor readings, audio playback, and LED control without real hardware attached. The mock node publishes heartbeat messages to the MQTT broker if one is available on localhost:1883.

### Running with a local Mosquitto broker

For more realistic testing, run Mosquitto alongside your hub:

```
docker compose up -d mosquitto
make run-hub
```

This gives you a live broker to test MQTT communication between the hub and mock nodes.

## MQTT Topic Reference

All communication uses topics under the `ECHOTRACE` prefix. The full topic structure is defined in `shared/mqtt_topics.py`. Both the hub and node code import from that module — do not define new topics outside of it.

### Topic Structure

| Direction | Topic Pattern | Example | Purpose |
|-----------|--------------|---------|---------|
| Node to Hub | `ECHOTRACE/health/{node_id}` | `ECHOTRACE/health/object1` | Heartbeat with system telemetry (CPU temp, disk, memory) |
| Node to Hub | `ECHOTRACE/trigger/{node_id}` | `ECHOTRACE/trigger/object2` | Visitor triggered an object's audio fragment |
| Hub to Node | `ECHOTRACE/config/{node_id}` | `ECHOTRACE/config/object3` | Configuration update from dashboard (volume, accessibility settings) |
| Node to Hub | `ECHOTRACE/ack/{node_id}` | `ECHOTRACE/ack/object1` | Acknowledgement that a config update was applied successfully |

### Wildcard Subscriptions

The hub subscribes to these wildcard topics to receive messages from all nodes:

- `ECHOTRACE/health/+` — health data from every node
- `ECHOTRICE/trigger/+` — trigger events from every node
- `ECHOTRACE/ack/+` — acknowledgements from every node

The `+` wildcard matches exactly one level in the topic hierarchy.

### Message Formats

**Health messages** (node to hub, published every 30 seconds):
```json
{
  "ts": 1718000000.0,
  "health": {
    "cpu_temperature_c": 52.3,
    "disk": {"percent_used": 45.2},
    "memory": {"used_percent": 62.1}
  },
  "config_version": 3
}
```

**Trigger messages** (node to hub):
```json
{
  "role": "whisper",
  "distance_mm": 450,
  "timestamp": 1718000000.0
}
```

**Config messages** (hub to node):
```json
{
  "config_version": 4,
  "_request_id": "a1b2c3d4e5f6",
  "volume": 0.8,
  "accessibility": {
    "captions": true,
    "safety_limiter": true
  }
}
```

**Acknowledgement messages** (node to hub):
```json
{
  "request_id": "a1b2c3d4e5f6",
  "status": "ok",
  "config_version": 4
}
```

## Code Structure Deep Dive

### Hub (`hub/`)

The hub is a Flask web application that runs inside Docker. It has two main components: the dashboard (web UI) and the MQTT listener (background service).

**`dashboard_app.py`** — Main Flask application with all routes. Handles user authentication, content pack management, accessibility settings, analytics display, and configuration pushes to nodes. Routes are organized by function: setup workflows, daily operations, object status, accessibility controls, content changes, troubleshooting views, and reports.

**`hub_listener.py`** — MQTT message listener that runs as a background thread. Receives health heartbeats, trigger events, and acknowledgements from nodes. Tracks narrative state (which fragments have been triggered) and manages config push/reconciliation logic. The `HubListener` class is the central coordination point for all hub-to-node communication.

**`content_manager.py`** — Loads content packs from the `content-packs/` directory, validates their structure (pack.yaml schema, required audio/transcript files), and resolves media file paths. Used by both the dashboard routes and the MQTT listener when activating new packs.

**`narrative_state.py`** — Tracks which fragments have been triggered across all objects. Manages the mystery object unlock logic: when enough unique fragments are heard (configurable, default is four), it marks the narrative as unlocked and publishes that state to MQTT. State can be persisted to disk so visitor progress survives hub restarts.

**`accessibility_store.py`** — Loads and saves accessibility profiles from `hub/accessibility_profiles.yaml`. Applies presets (hard of hearing, low vision, sensory friendly, mobility aware) and derives per-node configuration payloads for the MQTT listener to push to nodes.

**`event_logging.py`** — CSV-based event logging with daily rotation. Records visitor interactions (heartbeats, triggers, narrative unlocks, config changes, admin actions). Automatically cleans up files older than 90 days or when total storage exceeds 500 MB.

### Nodes (`pi_nodes/`)

Node software runs directly on Raspberry Pi OS (not inside Docker) because it needs direct access to GPIO pins and I2C bus for hardware control.

**`node_service.py`** — Main service loop that coordinates proximity sensing, audio playback, LED/haptic feedback, and MQTT messaging. Reads the node configuration from `pi_nodes/node_config.yaml`, connects to the MQTT broker on the hub, and runs the continuous sensor-reading-and-response cycle.

**`proximity_sensor.py`** — Wraps the VL53L1X time-of-flight sensor. Reads distance measurements in millimeters and applies configurable thresholds (`story_threshold_mm`) with hysteresis to prevent rapid trigger/untrigger cycling when a visitor is standing near the boundary.

**`audio_player.py`** — Loads audio fragments from the content pack and plays them using pygame. Handles volume control, playback speed (pace), and repeat count settings pushed from the dashboard via MQTT configuration updates.

**`led_feedback.py`** — Controls LED brightness using PWM (Pulse Width Modulation). Implements proximity glow (ambient brightness that increases as visitors approach) and story pulse effects (LED pulses during audio playback).

**`haptics.py`** — Optional vibration motor control. Driven by an NPN transistor on a configurable GPIO pin. Can be enabled or disabled per-node through the dashboard's Node Configuration form.

**`system_health.py`** — Collects system telemetry: CPU temperature, disk usage percentage, memory usage percentage, and uptime. Included in every heartbeat message sent to the hub.

### Shared (`shared/`)

**`mqtt_topics.py`** — Single source of truth for all MQTT topic patterns used across EchoTrace. Both `hub/mqtt_topics.py` and `pi_nodes/mqtt_topics.py` re-export from this module for backward compatibility. New code should import directly from `shared.mqtt_topics`.

## How to Extend Features

### Adding a New Accessibility Preset

1. Edit `hub/accessibility_profiles.yaml` to define the preset with its component settings (volume limits, mobility buffer values, caption toggles, etc.).
2. Add a button or option in the dashboard UI (`hub/templates/`) that applies this preset by calling the existing preset application logic.
3. Update the Content & Settings Guide documentation to describe the new preset and when to use it.

### Adding a New MQTT Topic

1. Define the topic pattern in `shared/mqtt_topics.py` using the existing template format (`f"{PREFIX}/category/{node_id}"`).
2. Add corresponding wildcard subscription patterns for any topics that need to match multiple nodes.
3. Update the hub listener's `_on_message` method in `hub/hub_listener.py` to handle incoming messages on the new topic.
4. If nodes need to publish or subscribe, update `pi_nodes/node_service.py` accordingly.
5. Document the new topic format in this Developer Guide under the MQTT Topic Reference section.

### Adding a New Dashboard Route

1. Add your route handler function in `hub/dashboard_app.py`.
2. Create any needed templates in `hub/templates/` following the existing Jinja2 template structure.
3. If the route pushes configuration to nodes, use `self._client.publish(node_config_topic(node_id), message)` through the HubListener rather than publishing directly.
4. Add tests in the corresponding test file under `tests/`.

## Testing Guidelines

Tests are written using pytest for Python code. They cover hub services, node behavior, accessibility logic, MQTT communication, narrative state management, and analytics.

### Run the full test suite

```
make verify-all
```

This runs linting (Python and JavaScript), type checking, and all tests in one command. All checks must pass before a pull request will be accepted.

### Test structure

Tests mirror the source code structure:
- `tests/test_hub/` — Tests for hub modules (dashboard_app, hub_listener, content_manager, etc.)
- `tests/test_nodes/` — Tests for node modules (node_service, proximity_sensor, audio_player, etc.)
- `tests/test_shared/` — Tests for shared modules (mqtt_topics)
- `tests/test_accessibility/` — Tests for accessibility presets and profile management
- `tests/test_analytics/` — Tests for event logging and analytics summaries

### Writing new tests

When adding a new feature, write corresponding tests that mirror the existing test structure. Use mock objects to simulate hardware interfaces (sensors, audio players, LED controllers) rather than requiring real devices. The project already includes mock implementations in `tests/mocks/` that you can reuse.

```python
# Example: testing a hub route with mocked MQTT client
from unittest.mock import MagicMock, patch

@patch('hub.dashboard_app.HubListener')
def test_activate_pack(mock_listener_class):
    mock_client = MagicMock()
    mock_listener_class.return_value._client = mock_client
    # ... set up test content pack and make request
```

### Running a subset of tests

```python
# Run tests in a specific file
python3 -m pytest tests/test_content_manager.py -v

# Run tests matching a pattern
python3 -m pytest -k "accessibility" -v
```
