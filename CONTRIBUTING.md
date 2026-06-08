# Contributing to EchoTrace

This guide covers how to set up a development environment, run tests, and submit changes to the codebase. If you are just setting up EchoTrace for use in your institution (not contributing code), start with [Getting Started](docs/getting_started.md) instead.

## Project Structure

```
echotrace-whispering-objects/
  hub/                    # Hub services (Flask dashboard, MQTT listener, content management)
    dashboard_app.py      # Main Flask application with all routes
    hub_listener.py       # MQTT message listener for node heartbeats and events
    content_manager.py    # Content pack loading and validation
    narrative_state.py    # Tracks fragment triggers and mystery object unlock logic
    accessibility_store.py# Loads/saves accessibility profiles and presets
    event_logging.py      # CSV-based event logging with daily rotation
    mqtt_health.py        # MQTT broker health checking
    mqtt_topics.py        # Re-exports shared MQTT topic definitions
    config_loader.py      # Hub configuration loading
    errors.py             # Error handling utilities
    run_hub.py            # Entry point for running the hub stack
  pi_nodes/               # Node software (runs on bare Raspberry Pi OS)
    node_service.py       # Main service loop: sensing, audio, LED, MQTT
    proximity_sensor.py   # VL53L1X sensor reading with thresholds and hysteresis
    audio_player.py       # Audio fragment playback (pygame-based)
    led_feedback.py       # PWM LED control for glow and pulse effects
    haptics.py            # Optional vibration motor control
    system_health.py      # CPU temp, disk usage, memory, uptime collection
    config_validator.py   # Node configuration validation
  shared/                 # Shared code used by both hub and nodes
    mqtt_topics.py        # MQTT topic definitions (single source of truth)
  content-packs/          # Story content packs (audio files, transcripts, pack.yaml)
  scripts/                # Provisioning and utility scripts
    provision-node.sh     # Automated node provisioning script
  system/                 # Systemd service unit files
    hub.service           # Hub systemd service template
    node.service          # Node systemd service template
  docs/                   # All documentation (task-based organization)
  .env.example            # Environment variable template for admin credentials
  docker-compose.yml      # Docker Compose definition (mosquitto + hub)
  Makefile                # Build and test targets
```

## Setting Up a Local Development Environment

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

## Running Services Locally

The project includes mock modes that let you run and test services without real hardware.

### Run the hub in development mode

```
make run-hub
```

This starts the Flask dashboard and MQTT listener locally using mock hardware interfaces. The dashboard will be available at `http://localhost:8080/`.

### Run a node in mock mode

```
make run-node
```

This starts a mocked node service loop that simulates sensor readings, audio playback, and LED control without real hardware attached.

## Testing

Tests are written using pytest for Python code. They cover hub services, node behavior, accessibility logic, MQTT communication, narrative state management, and analytics.

### Run the full test suite

```
make verify-all
```

This runs linting (Python and JavaScript), type checking, and all tests in one command.

### Run individual test categories

```
# Python linting
python3 -m ruff check .

# Type checking
python3 -m mypy hub pi_nodes shared

# Unit tests
python3 -m pytest

# JavaScript linting
npm run lint
```

### Running a subset of tests

```
# Run tests in a specific file
python3 -m pytest tests/test_content_manager.py -v

# Run tests matching a pattern
python3 -m pytest -k "accessibility" -v
```

## Code Style

This project uses the following tools to enforce code style:

- **ruff** for Python linting and formatting
- **mypy** for Python type checking
- **ESLint** for JavaScript linting

All code must pass these checks before a pull request will be accepted. Run `make verify-all` locally before submitting any changes.

## Submitting Changes

1. Create a new branch from `main`:
   ```
   git checkout -b feature/your-feature-name
   ```
2. Make your changes and commit them with clear, descriptive messages.
3. Run the full verification suite:
   ```
   make verify-all
   ```
4. Push your branch and open a pull request against `main`.
5. Describe what your change does, why it is needed, and any testing you performed.

## Adding New Features

When adding new features to EchoTrace, consider these guidelines:

- **Hub changes**: If you are modifying dashboard behavior or adding new API routes, add corresponding tests in the `tests/` directory that mirror the existing test structure.
- **Node changes**: Node code runs on bare Raspberry Pi OS and needs GPIO/I2C access. Mock hardware interfaces when writing tests for node changes.
- **MQTT topics**: New communication patterns should use the topic definitions in `shared/mqtt_topics.py`. Do not define new topics outside of that module.
- **Content packs**: If your feature involves new content types or metadata fields, update the sample pack and the Content & Settings Guide documentation accordingly.
