# System Architecture

This document explains how EchoTrace is built and how its parts communicate with each other. It is useful when you need to troubleshoot connections, extend the system, or understand what happens when a component fails.

For a visual diagram of the architecture, see [architecture.mmd](architecture.mmd). This document provides the plain-text explanation that goes alongside it.

## High-Level Overview

EchoTrace uses a hub-and-node design. A central Raspberry Pi (the hub) runs the dashboard and message broker. Five smaller Raspberry Pis (the nodes) are placed near exhibit objects in the gallery. Each node detects visitors with a distance sensor, plays audio, and controls an LED. The hub coordinates everything and collects data about visitor engagement.

```
Gallery Floor:
  Object 1 (Whisper Node) --> VL53L1X sensor, speaker, LED
  Object 2 (Whisper Node) --> VL53L1X sensor, speaker, LED
  Object 3 (Whisper Node) --> VL53L1X sensor, speaker, LED
  Object 4 (Whisper Node) --> VL53L1X sensor, speaker, LED
  Mystery Object (Mystery Node) --> VL53L1X sensor, speaker, LED

Hub Raspberry Pi:
  Docker Container: Dashboard (Flask web app) + Mosquitto MQTT broker
  Host filesystem: Content packs (audio files, transcripts), analytics logs
```

## How Communication Works

The hub and nodes talk to each other through MQTT, a lightweight messaging protocol designed for devices with limited resources. Here is how it works in practice:

1. Each node sends a heartbeat message every 30 seconds to let the hub know it is still online. The heartbeat includes basic system information like CPU temperature and disk usage.
2. When a visitor approaches a node, the distance sensor triggers an event. The node publishes this event to MQTT with details about which object was triggered and at what distance.
3. The hub receives these events through the dashboard application. It tracks how many unique fragments have been heard across all objects.
4. When enough fragments have been triggered (configurable, default is four), the hub sends a message through MQTT telling the mystery node to play its finale audio.
5. Staff interact with the system through the web dashboard. Their actions (changing settings, activating content packs) are sent through MQTT to the appropriate nodes.

### MQTT Topics

All communication uses topics under the `ECHOTRACE` prefix. The full topic structure is defined in the codebase at `shared/mqtt_topics.py`. Here is how it works:

- **Health**: Each node publishes heartbeats to `ECHOTRACE/health/{node_id}` (for example, `ECHOTRACE/health/object1`). The hub subscribes to `ECHOTRACE/health/+` to receive health data from all nodes.
- **Triggers**: When a visitor triggers an object, the node publishes to `ECHOTRACE/trigger/{node_id}`. The hub receives these events and tracks narrative progress.
- **Configuration**: Staff changes made through the dashboard are sent to `ECHOTRACE/config/{node_id}` for the target node.
- **Acknowledgements**: Nodes confirm they received configuration updates by publishing to `ECHOTRACE/ack/{node_id}`.

## Component Details

### Hub Services

The hub runs inside Docker containers. This keeps the dashboard and its dependencies separate from the operating system, making updates and repairs simpler.

**Dashboard (Flask application)**
- Web interface that museum staff use to manage the exhibit
- Runs on port 8080 inside the container, accessible at `http://<hub-ip>:8080/` from any device on the same network
- Handles user authentication, content pack management, accessibility settings, and analytics display
- Sends configuration changes to nodes through MQTT

The dashboard is built with Flask (Python web framework) and serves a vanilla JavaScript frontend. It uses Waitress as the production WSGI server when available, falling back to Flask's development server for local testing. Key modules include:

- `dashboard_app.py` — Main Flask application with all routes
- `hub_listener.py` — MQTT message listener that receives node heartbeats and events
- `content_manager.py` — Content pack loading, validation, and media asset resolution
- `narrative_state.py` — Tracks which fragments have been triggered; manages mystery object unlock logic
- `accessibility_store.py` — Loads/saves accessibility profiles, applies presets, derives runtime payloads for nodes
- `event_logging.py` — CSV-based event logging with daily rotation

**Mosquitto MQTT Broker**
- Message broker that routes communication between the dashboard and all node devices
- Runs entirely on the local network. No internet connection is needed during normal operation
- Stores its data in a Docker volume so messages are not lost when containers restart
- Uses port 1883 for internal communication

### Node Devices

Each node runs directly on Raspberry Pi OS (not inside Docker) because it needs direct access to GPIO pins and I2C bus for hardware control.

**Node software stack:**
- Python application that reads the distance sensor, controls the LED, and plays audio files
- Runs as a systemd service so it starts automatically after reboot
- Connects to the MQTT broker on the hub to receive commands and send events
- Stores its configuration in `pi_nodes/node_config.yaml`

Key node modules:
- `node_service.py` — Main service loop coordinating proximity sensing, audio playback, LED/haptic feedback, and MQTT messaging
- `proximity_sensor.py` — VL53L1X sensor reading with distance thresholds and hysteresis
- `audio_player.py` — Audio fragment loading and playback (pygame-based)
- `led_feedback.py` — PWM LED control for proximity glow and story pulse effects
- `haptics.py` — Optional vibration motor control
- `system_health.py` — Collects CPU temperature, disk usage, memory usage, uptime
- `config_validator.py` — Validates node configuration YAML

**Hardware per node:**
- Raspberry Pi Zero 2 W (nodes need GPIO/I2C access, which Docker cannot provide easily)
- VL53L1X time-of-flight distance sensor (detects how far a visitor is from the object)
- LED with resistor for visual feedback (brightens as visitors approach)
- Audio amplifier and speaker for playing story fragments
- Optional haptic motor for tactile feedback

### Content Packs

Story content lives in folders under `content-packs/` on the hub's host filesystem. Each pack contains:
- A `pack.yaml` file that defines which nodes exist, their roles, and available languages
- Audio files (MP3 or WAV) for each node and language combination
- HTML transcript files for each node and language

The Docker container reads these files through a bind mount, meaning it accesses them directly from the Pi's filesystem without copying them inside the container. This makes it easy to add or change content packs by simply placing files in the folder on the Pi.

### Analytics Storage

Visitor interaction data is stored as CSV log files on the hub. The system manages these automatically:
- Files are organized by date (`YYYY-MM-DD_events.csv`)
- Old files (older than 90 days) are deleted automatically each night at 3:00 AM
- Total storage is kept under 500 MB through automatic cleanup
- Staff can export data manually from the dashboard for reporting

## Network Requirements

EchoTrace requires only a local network. No internet connection is needed during normal operation. Here is what the network setup looks like:

| Device | Connection | Purpose |
|--------|-----------|---------|
| Hub Raspberry Pi | Wired or wireless LAN | Runs dashboard and MQTT broker |
| Node Raspberry Pis (x5) | Wired or wireless LAN | Each connects to hub via MQTT on port 1883 |
| Staff browser device | Same local network as hub | Accesses dashboard at `http://<hub-ip>:8080/` |

Internet access is only needed once during initial setup, when Docker downloads container images from the internet. After that, everything runs locally.

## Troubleshooting Connections

If nodes are not appearing in the dashboard:
1. Confirm all devices are on the same local network
2. Check that the hub's MQTT broker is running (`docker compose ps` should show mosquitto as healthy)
3. Verify each node's `broker_host` setting matches the hub's IP address (find it with `hostname -I` on the hub)
4. Ensure no firewall rules are blocking port 1883 between nodes and the hub

If the dashboard will not load:
1. Wait up to two minutes after starting Docker containers, as they need time to initialize
2. Run `docker compose ps` to check that both hub and mosquitto containers are running
3. Check container logs with `docker compose logs hub` for error messages
