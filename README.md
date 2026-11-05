<img src="echotrace_logo.svg" alt="echotrace logo" width="400">

# echotrace: Whispering Objects

EchoTrace is an interactive storytelling installation designed for museums, galleries, and cultural heritage sites. It transforms objects into whispering narrators that share fragments of a larger story when visitors come near. Each “whisper node” (a small computer that detects visitors and plays audio) uses a Raspberry Pi, a distance sensor, an LED, and a speaker to respond to movement and create a multisensory experience of curiosity and discovery.

As visitors explore, they hear pieces of a hidden story scattered among several artifacts. When enough fragments have been heard, a “mystery object” plays a final chapter that connects the pieces into a shared conclusion. Every step and pause becomes part of the interpretive process. Visitors learn through movement, listening, and reflection.

For museum staff, EchoTrace is designed to be easy to manage and adaptable to different exhibitions. It includes a browser-based dashboard for guided setup, daily opening checks, accessibility settings, content pack changes, transcript label printing, and engagement review. The system runs entirely on a local network without requiring internet access during normal operation. Internet access is only needed once, during initial Docker installation and container image downloads. EchoTrace demonstrates how physical computing and inclusive design can deepen engagement and learning in informal museum settings.

## Features

- **Distributed architecture (hub and nodes)**  
  The system includes a central “hub” Raspberry Pi and five “node” devices: four whispering objects and one mystery object. The hub manages coordination, content, and analytics, while each node handles sensing and playback. Communication uses **MQTT (Message Queuing Telemetry Transport)**, a lightweight messaging protocol common in Internet of Things systems. The hub runs an open-source program called Mosquitto to handle this messaging locally. Mosquitto acts as the communication backbone between the dashboard and all Raspberry Pi node devices: the hub publishes commands through it, and nodes send their status, sensor readings, and trigger events back to the hub. MQTT allows reliable communication across the local network even without internet access.

- **Proximity-responsive storytelling**  
  Each node uses a **VL53L1X time-of-flight sensor** to detect distance. At a distance, the object emits a faint whisper. As a visitor approaches, the story becomes clear and audible. This shifting soundscape connects movement and interpretation, making space and curiosity part of the learning experience.

- **Narrative unlock system**  
  The hub tracks which story fragments have played. When a configurable number of unique fragments have been heard, the hub signals the mystery object to play the final chapter. This encourages collaboration, since no single visitor can hear the entire story alone.

- **Accessibility and inclusion**  
  EchoTrace can be adapted to visitor needs. Features include captions and transcripts via QR codes, multilingual content in English, French, and Spanish, adjustable sound and light levels, high-contrast visual options, and sensory-friendly settings. Presets make it easy for staff to enable profiles such as “hard of hearing,” “low vision,” “sensory-friendly,” or “mobility-aware.”

- **Modular content packs**  
  Story content is stored in modular packs that contain YAML metadata, MP3 or WAV audio files, and multilingual HTML transcripts. Staff can replace or edit packs without programming. This makes the system reusable across exhibitions and adaptable to different stories and collections.

- **Staff-friendly operations**  
  The dashboard includes a Set Up Exhibit workflow, an Open Exhibit page, one-click node tests, a plain-language Fix an Issue view, operational presets, and Print Visitor Cards. Staff can work in a simplified day-to-day view, while technician tools remain available when needed. These tools are designed for museum teams who are comfortable with exhibit operations but do not work in code.

- **Offline analytics**  
  All visitor interactions are logged locally as CSV files on the hub. The dashboard summarizes engagement data such as number of triggers and completion rate. No personal information is collected, keeping data management simple and ethical.

## Visitor Interactions

1. **Attraction: the call of the whisper**  
   Faint sounds and soft light draw visitors closer. Each object seems alive and quietly invites approach.

2. **Embodied listening: movement as participation**  
   As a visitor approaches, the whisper becomes clear. The LED brightens, and optional haptic feedback adds a tactile rhythm. The visitor’s motion becomes part of the story experience.

3. **Interpretation through exploration**  
   Each object tells only a fragment. Visitors compare what they have heard, revisit objects, and scan QR codes for transcripts. The story becomes a puzzle to piece together.

4. **Shared discovery and the mystery reveal**  
   After enough fragments have been triggered, whether by one visitor or several, the mystery object plays the final chapter. The group experiences the conclusion together.

5. **Reflection and return**  
   Visitors often return to earlier objects to re-listen. This reflection deepens understanding and highlights how movement and curiosity shape interpretation.

## Learning Goals

- **Constructivist learning through storytelling**  
  Visitors build understanding by gathering and connecting story fragments. Each interaction becomes an act of investigation, mirroring how learning in museums often happens through exploration and curiosity.

- **Embodied cognition and spatial learning**  
  Movement is part of how visitors make sense of information. The sensors and light or sound feedback connect motion, perception, and interpretation, showing how physical engagement supports learning.

- **Collaborative and social learning**  
  No single visitor can hear the whole story alone. The design encourages sharing, discussion, and cooperative discovery, reflecting how people learn through social interaction.

- **Inclusive and multimodal participation**  
  Audio, light, vibration, and text work together so visitors with different sensory or linguistic backgrounds can participate. Accessibility features model Universal Design for Learning principles in a museum setting.

- **Reflection and metacognition**  
  The final mystery object encourages visitors to think about how they formed meaning. Revisiting earlier fragments promotes awareness of their own interpretive process.

## Admin Dashboard Highlights

The admin dashboard provides clear, real-time control over the installation. It is designed for museum staff and requires no programming knowledge. Each section offers visual feedback, simple controls, and instant updates through MQTT communication.

1. **Overview**  
   Acts as a command center that recommends the next safe task, summarizes the active story, highlights current issues, and links directly into the main staff workflows. It also shows live narrative state and allows staff to reset the exhibit state for a fresh visitor run.

2. **Set Up Exhibit**  
   Guides staff through first-run tasks such as selecting a story pack, naming objects for staff use, choosing a starting visitor mode, checking hardware, and confirming that the exhibit is ready to move into daily operation. This is the recommended starting point after installation or exhibition changes.

3. **Open Exhibit**  
   Provides a simple opening routine for front-line staff. It surfaces the current system status, highlights any blockers that need attention, confirms the day’s operating mode, and offers one-click sound, light, sensor, and reconnect tests.

4. **Object Status**  
     Lists all active objects with their staff-facing names, roles, and current status. Each entry includes a System Health panel showing CPU temperature, disk usage, memory usage, and uptime at a glance. Color-coded indicators (green, yellow, red) help you spot overheating or storage issues before they cause problems. Quick tools to test light, audio, and sensor behavior are available along with reconnect controls. Select an object from the dropdown to view and edit its full configuration through a form with real-time validation. No SSH access required.

5. **Support Visitors**  
    Helps staff work from broad support changes to narrow ones. Presets can be applied first, whole-gallery settings can be adjusted when needed, and per-object support settings can be used only when one object needs special handling. All updates take effect immediately.

6. **Change Story**  
    Allows staff to activate new content packs, review language availability, and confirm that required audio and transcript files exist before going live. Story packs are summarized in operational language so staff can tell whether a pack is ready for visitors or needs technician attention.

7. **Fix an Issue and Print Visitor Cards**  
    The Fix an Issue view lists problems in plain language and offers direct next steps such as reconnecting an object or returning to the relevant workflow. The Print Visitor Cards view prepares object names, default languages, and transcript links in a print-friendly layout for visitor cards and local QR label workflows.

8. **Analytics**
    Displays engagement statistics such as number of interactions, completion rates, and average time between triggers. CSV data can be exported for reporting. The dashboard provides insights into how visitors are engaging without tracking individuals.

## Admin Dashboard Screenshots

![Overview](hub/templates/screenshots/overview.png)  
*Overview — The main command center recommends the next safe staff action, displays today's exhibit snapshot (active story, mystery reveal state, and fragments heard), surfaces active issues, and links to common daily tasks and session controls.*

---

![Hardware Status](hub/templates/screenshots/hardware_status.png)  
*Hardware Status — Confirms the hub can see story packs and Raspberry Pi nodes after initial power-on. A step-by-step device checklist walks through commissioning in order, with next-step links for any items that need attention.*

---

![Open Exhibit](hub/templates/screenshots/daily-start.png)  
*Open Exhibit — The morning opening checklist for front-line staff. Reviews overall system readiness, lets staff apply a daily operating preset (School Group, Quiet Morning, Busy Gallery, or Sensory-Friendly Hour), and provides one-click sound tests for every exhibit object.*

---

![Set Up Exhibit](hub/templates/screenshots/setup.png)  
*Set Up Exhibit — Guides staff through initial exhibition configuration: choosing a story pack, naming objects to match gallery floor labels, selecting a starting visitor mode, running hardware checks, and confirming the exhibit is ready for daily opening.*

---

![Object Status](hub/templates/screenshots/nodes.png)  
*Object Status — Lists every exhibit object with its staff-facing name, current health status, and quick-action buttons for sound, light, and sensor tests. Select an object to open the Node Configuration form where you can edit GPIO pins, proximity thresholds, audio volume, and accessibility settings with real-time validation.*

---

![Support Visitors](hub/templates/screenshots/accessibility.png)  
*Support Visitors — Lets staff apply broad accessibility presets, adjust whole-gallery settings such as captions, quiet hours, and sensory-friendly playback, and fine-tune individual objects only when a single object needs special handling.*

---

![Change Story](hub/templates/screenshots/content.png)  
*Change Story — Activates a new content pack and confirms it is visitor-ready. Shows a pack readiness summary, a per-object language availability table, and an operator checklist to verify names, default languages, and visitor card status before going live.*

---

![Fix an Issue](hub/templates/screenshots/problems.png)  
*Fix an Issue — Lists active problems in severity order using plain-language warning cards. Each card describes the issue and provides a direct link to the recommended next action, such as opening Hardware Status or running exhibit setup.*

---

![Print Visitor Cards](hub/templates/screenshots/labels.png)  
*Print Visitor Cards — Prepares formatted visitor card previews for each exhibit object, showing the object name, default language, transcript link for QR codes, and suggested label placement, with a single-click print action.*

---

![Analytics](hub/templates/screenshots/analytics.png)  
*Analytics — Displays engagement statistics including mystery unlock status, triggered fragment count, and recent activity metrics. Administrators can export raw event data as CSV for reporting.*

## Documentation

Find guides organized by your role and what you need to do. The full index with descriptions is at [docs/README.md](docs/README.md).

### Getting started with EchoTrace

- **[Getting Started](docs/getting_started.md)**: Quick checklist for first-time setup — power on the hub, connect nodes, open the dashboard, and run your first exhibit. Takes about 15 minutes if hardware is already assembled.

### Running the exhibit daily

- **[Operator Cheat Sheet](docs/operator_cheat_sheet.md)**: One-page reference for opening the exhibit each morning, handling common issues during gallery hours, and performing routine tasks like renaming objects or changing story content.
- **[Operations Guide](docs/operations.md)**: Detailed guide to daily start-up routines, accessibility management, visitor support presets, transcript printing, and troubleshooting during gallery hours.

### Setting up hardware and content

- **[Hardware Setup Guide](docs/hardware_setup.md)**: Wiring diagrams, component list (bill of materials), physical installation steps, and software configuration for hub and node Raspberry Pis.
- **[Content & Settings Guide](docs/content_and_settings.md)**: How to create story packs, manage audio files, write transcripts, configure accessibility presets, and set up visitor cards with QR codes.
- **[Maintenance Guide](docs/maintenance.md)**: Log management, backups, system updates, hardware checks, security notes, and procedures for extended closures.

### Troubleshooting

- **[Troubleshooting Guide](docs/troubleshooting.md)**: Common problems organized by category — Docker, network, hardware, content, dashboard — with step-by-step fixes.
- **[FAQ](docs/faq.md)**: Answers to frequently asked questions about setup, operation, and maintenance.

### For developers contributing code

- **[Developer Guide](docs/developer_guide.md)**: Local development setup, MQTT topic reference, code structure deep dive, testing guidelines, and how to extend features.
- **[System Architecture](docs/architecture.md)**: Diagram of hub services, MQTT broker, node device communication, content packs, and analytics storage.

## Hardware Checklist

| Role | Core Hardware |
|------|----------------|
| Hub | Raspberry Pi 4 or 5, 32 GB microSD, Docker + Docker Compose installed, Flask dashboard (runs in container) |
| Whisper Nodes (×4) | Raspberry Pi Zero 2 W, VL53L1X sensor, LED + resistor, small amplifier + speaker, optional haptic motor |
| Mystery Node (×1) | Same as whisper node with finale audio content |
| Fabrication | 3D-printed bezels or LED holders (STL), laser-cut panels (DXF), mounting hardware |

The hub runs the dashboard and Mosquitto MQTT broker inside Docker containers. Nodes run directly on Raspberry Pi OS because they need GPIO/I2C access. See `docs/hardware_setup.md` for detailed wiring, installation, and maintenance instructions.

## Content Packs

- Stored under `content-packs/<pack-name>/` with YAML metadata, audio files, and HTML transcripts.  
- Each pack defines node roles, languages, and file mappings.  
- Transcripts are served locally at `/transcripts/<pack>/<filename>.html` and can be linked with QR codes.  
- When running via Docker Compose, the `content-packs/` folder on the Pi is made available inside the container without copying files. Place packs on the Pi directly with no need to copy them inside a container.
- See `docs/content_and_settings.md` for authoring and localization details.

## Accessibility Suite

- Global toggles for captions, high-contrast mode, sensory-friendly playback, volume limits, mobility buffers, and quiet hours.  
- Presets for hearing, vision, sensory, and mobility support.  
- Per-node overrides for brightness, playback speed, repetition, and volume.  
- Accessibility profiles are saved in YAML and applied instantly through MQTT.

## Analytics and Privacy

- Logged events include `heartbeat_received`, `fragment_triggered`, `narrative_unlocked`, `config_push_ok`, `config_push_timeout`, and `admin_action`.  
- Dashboard summaries display counts, rates, and timing averages without collecting identifying data.  
- CSV log files are stored in the `hub_logs` Docker volume, accessible at `/app/hub/logs` on the host filesystem through a Docker volume mount.
- The system automatically deletes log files older than 90 days and keeps total storage under 500 MB. Staff can view current usage and trigger manual cleanup from the Reports page in the dashboard.
- Data remain local to the hub unless exported by an administrator for reporting.

## Quick Start

This section is written for museum staff, exhibit developers, and project partners who may be comfortable following technical steps but do not work as software engineers. If you are setting up EchoTrace for the first time, use the checklist below in order.

### If your Raspberry Pis are still in their boxes

Start with **Deployment Steps (Production)** below, beginning at **1. Deploy the hub with Docker Compose**.

That section covers the full zero-to-working path. Note that the hub and nodes follow different installation paths:

1. Flash Raspberry Pi OS Lite onto each microSD card using the [Raspberry Pi Imager tool](https://www.raspberrypi.com/software/) on a separate computer. Insert the card into the Pi and boot it.
2. Install Docker on the hub Pi and deploy the hub + Mosquitto containers.
3. Prepare one node Raspberry Pi at a time (nodes run bare OS for GPIO/I2C access, not Docker).
4. Enable the node services so they start automatically after reboot.
5. Return to this Quick Start section only after the hub dashboard opens in a browser and at least one node appears in the dashboard.

### Before you begin

Make sure you have:

1. One hub Raspberry Pi and five node Raspberry Pis.
2. One microSD card for each Raspberry Pi.
3. A local network that all devices can join.
4. Power supplies, speakers, sensors, and LEDs connected according to `docs/hardware_setup.md`.
5. A keyboard, mouse, and monitor for initial setup, or another computer on the same local network.
6. Administrator username and password for the dashboard.
7. Docker and Docker Compose installed on the hub Raspberry Pi.
    Docker packages software into isolated environments called containers. The EchoTrace dashboard runs inside a container, which keeps it separate from the rest of the operating system and makes updates simpler. If you are new to Docker, see **Common Problems & Fixes** below for help with the most common setup issues.
8. A story pack placed in `content-packs/` on the hub (the host filesystem, not inside a container).

If you do not yet have Raspberry Pi OS installed, Docker configured on the hub, the repository copied onto the devices, and the node services enabled, stop here and use **Deployment Steps (Production)** first.

### Quick Start for museum staff

1. Power on the hub Raspberry Pi first.
    Wait about one minute for Docker (a tool that packages software into isolated environments called containers) to start the dashboard and Mosquitto containers. If this is the first time you have run `docker compose up`, it may take longer because Docker needs to download the container images from the internet.

2. Power on each node Raspberry Pi.
    The nodes should begin checking in automatically after boot.

3. Confirm that the hub and nodes are on the same local network.
    If the nodes do not appear later in the dashboard, this is the first thing to check.

4. Open the dashboard from a browser on the same network.
    Go to `http://<hub-ip>:8080/`.
    If you do not know the hub IP address, connect a monitor to the hub once and run:
    ```
    hostname -I
    ```

    This prints the Pi's IP address on your local network (for example, `192.168.1.42`). Use that number in place of `<hub-ip>` above.

**What does success look like?** You see the EchoTrace dashboard login page in your browser. If you don't, double-check that you're using the correct IP address and that no firewall on your computer is blocking port 8080.

5. Sign in with the administrator username and password configured for the exhibit (set these in `.env` on the hub before running `docker compose up`; see Deployment Steps below for details on creating and editing this file).

6. Open **Set Up Exhibit** if this is a new installation or a newly changed exhibition.
    Use it to:
    - choose the active story pack
    - assign friendly names to objects
    - choose the starting visitor mode
    - confirm that each object responds and the system is marked ready

    If you do not see a story pack to choose from, stop here and go to **Deployment Steps (Production)**, section **4. Load exhibit content**.

7. Open **Open Exhibit** before opening to visitors.
    Use it to:
    - confirm the top status banner says the system is ready
    - run **Test Sound** and **Test Light** for each object
    - apply the correct operational preset for the day
    - open **Fix an Issue** if any blockers appear

**What does success look like?** The status banner at the top of Open Exhibit says "System ready" in green, and every object passes its sound and light test when you click them. If any object fails, open Fix an Issue before continuing. It will tell you exactly what to check first.

8. Open **Change Story** and confirm the correct pack is active.
    The dashboard now checks for missing audio or transcript files before activation. If something is missing, it will show a checklist instead of silently activating an incomplete pack.

9. Open **Support Visitors** and choose the correct preset.
    For example, use a quieter preset for sensory-friendly hours or a higher-caption workflow for groups who need more text support.

10. Open **Print Visitor Cards** and print updated cards if the pack, language, or object names changed.

11. Walk the gallery once before visitors arrive.
     Approach each object to confirm that sound, light, and sensor behavior feel appropriate in the actual space.

12. If anything looks wrong, open **Fix an Issue** first.
      Read the red issue cards before changing settings elsewhere in the dashboard.

**What does success look like?** The dashboard shows no red issue cards, all five objects are responding when approached in the gallery, and visitor cards with QR codes are printed and placed near each object. At this point, the exhibit is ready for visitors.

### Quick Start for local development and testing

If you are preparing or testing EchoTrace on a workstation:

1. Create a virtual environment and install dependencies:
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt -r requirements-dev.txt
   ```

2. Set up JavaScript linting (for frontend development only):
   ```
   npm install
   ```
   This installs ESLint for checking `hub/static/js/app.js`. It is not required on the Raspberry Pi — the dashboard runs without Node.js in production.

3. Run the existing verification suite:
    ```
    python3 -m ruff check .
    python3 -m mypy hub pi_nodes shared
    python3 -m pytest -q
    npm run lint
    ```
     Or use `make verify-all` to run Python and JavaScript checks together.

4. Run the hub and node services in mock mode:
    - `make run-hub` starts the dashboard and listener in development mode.
    - `make run-node` starts a mocked node service loop using test hardware mocks.

4. Open the dashboard and test the staff workflow:
   - Set Up Exhibit
   - Open Exhibit
   - Change Story
   - Support Visitors
   - Print Visitor Cards

## Deployment Steps (Production)

This section assumes EchoTrace is being installed in a museum, gallery, or classroom exhibition where daily operators may not be technical staff. The goal is a stable, repeatable deployment that can be opened and closed by front-line staff with minimal intervention.

### 1. Deploy the hub with Docker Compose

The hub runs inside a container alongside an Eclipse Mosquitto MQTT broker. Nodes remain on bare Raspberry Pi OS due to GPIO/I2C hardware requirements.

**Prerequisites:** Docker and Docker Compose installed on the hub Raspberry Pi. These steps require an active internet connection on the Pi, but this is only needed for initial setup. To install them, run these commands on the hub before continuing:

```
sudo apt update
sudo apt install -y docker.io docker-compose-plugin
sudo usermod -aG docker $USER
```

After running those commands, disconnect and reconnect to your SSH session (or reboot the Pi) for the Docker group change to take effect. You can verify the installation worked by running `docker compose version`. It should print a version number without errors.

1. Clone this repository onto the hub:
    ```
    cd /opt
    sudo git clone http://192.168.86.243:8088/watrall/echotrace.git echotrace
    sudo chown -R "$USER":"$USER" /opt/echotrace
    cd /opt/echotrace
    ```

2. Create the environment file from the template and set your admin credentials:
    ```
    cp .env.example .env
    ```

    Open `.env` in a text editor (for example, `nano .env`) and replace the placeholder values with your own username and password. The file should look something like this after editing:

    ```
    ECHOTRACE_ADMIN_USER=galleryadmin
    ECHOTRACE_ADMIN_PASS=S3cur3P@ssw0rd
    ```

    Save the file when done. These credentials protect the dashboard via HTTP Basic Auth.

3. Start all services in detached mode (running in the background so you can keep using the terminal):
    ```
    docker compose up -d
    ```

    On the first run, Docker will download the hub image and Mosquitto broker image from the internet. This may take several minutes depending on your connection speed. Subsequent runs are much faster because the images are already cached locally.

4. Verify everything is running:
    ```
    docker compose ps
    curl http://localhost:8080/health
    ```

    `docker compose ps` should list both the hub and mosquitto containers with a status of "healthy" or "up". The health check command should return a response without errors. If it hangs or returns an error, wait another 30 seconds and try again. Docker containers can take a moment to fully start up.

5. Open the dashboard at `http://<hub-ip>:8080/` in a browser and sign in with the admin credentials from `.env`.

**What does success look like?** Both containers appear in `docker compose ps` as healthy or up, and `curl http://localhost:8080/health` returns a response without errors. The dashboard is accessible from any device on the same network at `http://<hub-ip>:8080/`. If either container shows as unhealthy, check the logs with `docker compose logs hub` or `docker compose logs mosquitto` to see what went wrong.

To stop all services and remove stored data (including Mosquitto broker state and analytics):
```
docker compose down -v
```

To restart after changes:
```
docker compose up -d --force-recreate
```

### 2. Provision each node

Use the automated provisioning script to set up each Raspberry Pi node in one step. The script handles system packages, user creation, application installation, configuration, and systemd service setup — running it twice will not break anything or duplicate work.

**Prerequisites for each node:**

1. Flash **Raspberry Pi OS Lite** onto the microSD card using the [Raspberry Pi Imager tool](https://www.raspberrypi.com/software/).
2. Before writing the image, click the gear icon (Settings) in Raspberry Pi Imager and enable SSH. Choose "Use password authentication" and set a password you will remember. If you are not using Imager, create an empty file named `ssh` (no extension) on the boot partition of the flashed card.
3. Insert the card into the Raspberry Pi and connect it to power and the same local network as the hub.
4. Boot the Pi and note its IP address (run `hostname -I` on the device, or check your router's DHCP table).

**Getting the provisioning script onto the node:**

Choose one of these methods before running the script:

**Option A — Clone from GitLab (requires access to the local GitLab server):**
```bash
sudo git clone http://192.168.86.243:8088/watrall/echotrace.git /opt/echotrace-provision
```

**Option B — Copy from a USB drive (for air-gapped networks):**
Insert the USB drive containing the repository. Raspberry Pi OS usually mounts it under `/media/$USER/<volume_name>/`. Find the mount point with `ls /media/$USER/`, then copy the script:
```bash
sudo cp /media/$USER/<usb-volume>/echotrace/scripts/provision-node.sh /tmp/
sudo chmod +x /tmp/provision-node.sh
```

If the drive does not auto-mount, plug it in and run `lsblk` to find the device name (e.g., `/dev/sda1`), then mount it manually:
```bash
sudo mkdir -p /mnt/usb
sudo mount /dev/sda1 /mnt/usb
```

**Provisioning modes:**

The script supports two modes of operation: interactive (prompts for each setting) and non-interactive (all values provided via flags). Choose whichever fits your workflow.

#### Interactive provisioning (recommended for first-time setup)

SSH into the node, change to the directory where you placed the script, then run:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh
```

The script will prompt you for:

| Prompt | Default | Notes |
|--------|---------|-------|
| Node ID | _(required)_ | Unique identifier for this object (e.g., `object1`, `mystery-chapter`) |
| MQTT Broker address | _(empty)_ | Hub's LAN IP — find it with `hostname -I` on the hub Pi |
| LED GPIO pin | `18` | Must be a PWM-capable pin (a pin that supports variable brightness control, such as GPIO 12 or 18) |
| Haptic motor GPIO pin | `23` or `none` | Set to `none` if no haptic motor is installed |

After provisioning completes, you'll see a summary of the configuration and service status.

#### Non-interactive provisioning (recommended for bulk setup)

When setting up multiple nodes or automating deployment, provide all values via flags:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh \
  --node-id object1 \
  --broker-host 192.168.1.42 \
  --led-pin 18 \
  --haptic-pin 23
```

Available flags:

| Flag | Description |
|------|-------------|
| `--node-id ID` | Set the node's unique identifier |
| `--broker-host HOST` | MQTT broker address (hub IP on LAN) |
| `--led-pin PIN` | GPIO pin number for the LED |
| `--haptic-pin PIN` | GPIO pin number for the haptic motor, or `none` |
| `--local PATH` | Use a local copy of the repository instead of cloning from git (for air-gapped deployment) |
| `--dry-run` | Show what would be done without making any changes |

#### Air-gapped deployment

If your museum has no internet access on the node network, prepare a local copy of the repository on a USB drive or shared folder, then provision with:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh \
  --node-id object2 \
  --broker-host 192.168.1.42 \
  --led-pin 18 \
  --haptic-pin none \
  --local /mnt/usb/echotrace
```

#### Dry-run mode

Before running provisioning on a real node, test the script with `--dry-run` to verify it would work correctly:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh --dry-run
```

This runs all checks and prints every command that would be executed, without modifying the system. Useful for validating the script works on your OS version before committing to a full provisioning run.

#### What the script does

The provisioning script performs these steps in order:

1. **Preflight checks**: Detects Raspberry Pi hardware, confirms Debian-based OS, verifies Python 3.10+, checks disk space (>2 GB free), and confirms root privileges.
2. **System packages**: Installs git, build-essential, mosquitto client libraries, i2c-tools, GPIO utilities, and other dependencies via apt.
3. **I2C/UART enablement**: Edits `/boot/firmware/config.txt` (Bookworm) to enable I2C for the VL53L1X sensor and UART serial communication.
4. **User creation**: Creates a limited `echotrace-node` system user with access to i2c, gpio, and dialout groups.
5. **Application install**: Clones (or copies) the repository to `/opt/echotrace-node`, creates a Python virtual environment at `.venv`, and installs node-specific dependencies from `scripts/node-requirements.txt`.
6. **Configuration generation**: Creates `pi_nodes/node_config.yaml` with your settings and sensible defaults for proximity thresholds, audio volume, and accessibility options.
7. **Systemd service**: Installs the service unit file to `/etc/systemd/system/echotrace-node.service`, enables it on boot, and starts the service immediately.

Every step is safe to repeat: running the script a second time will detect existing resources (user, venv, service) and skip them rather than failing or duplicating work.

#### Verifying provisioning

After provisioning completes on each node:

```bash
# Check that the service is running
sudo systemctl status echotrace-node

# Follow live logs (press Ctrl+C to return to your prompt)
sudo journalctl -u echotrace-node --follow
```

Then confirm the node appears in the hub dashboard at `http://<hub-ip>:8080/`. If a node does not appear after a few minutes, check:

- The node and hub are on the same network
- The broker host in `node_config.yaml` matches the hub's IP address
- Firewall rules allow MQTT traffic on port 1883 between nodes and hub

#### Repeat for each node

Prepare one node at a time. Do not try to configure all five simultaneously. After provisioning is complete for all nodes, proceed to **Load exhibit content** below.

**What does success look like?** All five nodes appear in the dashboard at `http://<hub-ip>:8080/`, each showing a green status indicator. Running `sudo systemctl status echotrace-node` on every node returns "active (running)." If any node is missing, check that its network connection is stable and that the `broker_host` value matches the hub's current IP address. If the hub's IP changed since setup, update it on every node.

### 3. Load exhibit content

Content packs are placed on the hub host filesystem under `content-packs/`. The Docker Compose setup creates a bind mount, which means the container reads files directly from that folder on the Pi rather than copying them inside the image. Any pack you add to that folder is immediately visible inside the container. There is no need to copy anything into a container.

1. Add content packs under `content-packs/` on the hub (the host filesystem).
2. Confirm each pack contains:
    - `pack.yaml`
    - audio files for each assigned node
    - transcript HTML files for each assigned node and language
3. Open **Change Story** in the dashboard and activate the pack.
4. Review the validation checklist shown by the dashboard.
    If files are missing, correct the pack before opening the exhibit.

At the end of this section, you should be able to sign into the dashboard and see at least one valid story pack.

**What does success look like?** The dashboard shows at least one story pack as "ready" on the Change Story page. If you see a warning about missing files, go back and check that every path in `pack.yaml` exactly matches the actual filenames. Even a single wrong character will cause validation to fail.

### 4. Complete the staff-facing setup

1. Open **Set Up Exhibit** and assign friendly names that match gallery labels.
2. Open **Open Exhibit** and run sound and light tests for every object.
3. Open **Support Visitors** and save the default preset for the exhibition.
4. Open **Print Visitor Cards** and print updated visitor cards or transcript links.
5. Open **Fix an Issue** and make sure no red issues remain.

At this point, the system should be ready for daily operation by museum staff.

**What does success look like?** The dashboard shows no red issue cards, all five objects pass their sound and light tests, visitor cards are printed with correct object names and transcript links, and the default accessibility preset is saved. At this point, the system should be ready for daily operation by museum staff.

### 5. Daily operating model for museum staff

Use the following routine each day:

1. Open the dashboard.
2. Go to **Open Exhibit**.
3. Confirm the status banner is green or otherwise states that the system is ready.
4. Run one-click sound and light tests.
5. Apply the day’s operational preset if needed.
6. Open the exhibit.

If something goes wrong during the day:

1. Open **Fix an Issue**.
2. Read the red issue cards first.
3. Follow the suggested action text.
4. Use **Reconnect** for stale nodes.
5. Use **Object Status** only if a more detailed view is needed.

### 6. Maintenance and support

For regular operations:

1. Export analytics CSV files periodically for reporting (stored in the `hub_logs` Docker volume at `/app/hub/logs`).
2. Back up content packs and staff settings after major exhibition changes. Content packs live on the host filesystem under `content-packs/`; Mosquitto broker data is stored in a Docker volume (run `docker compose run --rm mosquitto tar czf /tmp/mosquitto-backup.tar.gz -C /mosquitto/data .` to create a backup archive at `/tmp/mosquitto-backup.tar.gz` on the Pi, which you can copy elsewhere for safekeeping).
3. Reprint visitor cards whenever a pack or language assignment changes.
4. See [docs/README.md](docs/README.md) for the full list of guides organized by audience, including daily routines and troubleshooting guidance.

To troubleshoot container issues:

- View hub logs: `docker compose logs hub`
- View Mosquitto broker logs: `docker compose logs mosquitto`
- Restart just the hub (preserves Mosquitto state): `docker compose restart hub`
- Rebuild after code changes: `docker compose up -d --force-recreate --build`

## Common Problems & Fixes

This section covers the issues that come up most often during setup and daily operation. If your problem is not listed here, check **Fix an Issue** in the dashboard or reach out to your technical contact.

### Docker and container problems

- **Docker fails with a permission error.** You may need to log out and back in after installing Docker, or run `sudo usermod -aG docker $USER` and then reconnect to your SSH session.
- **The dashboard does not load at `http://<hub-ip>:8080/`.** Wait up to two minutes after running `docker compose up`. The first time Docker needs to download images, which takes longer. If it still does not load, run `docker compose ps` to check that both the hub and mosquitto containers show as healthy or up.
- **Docker containers stop responding.** Run `docker compose restart hub` to restart just the dashboard container without losing any stored data.

### Network and connection problems

- **Nodes do not appear in the dashboard.** Confirm that all Raspberry Pis are on the same local network. Check that the `broker_host` value in each node's configuration file matches the hub's IP address (find it with `hostname -I` on the hub).
- **A node appears offline but is powered on.** Open **Fix an Issue** and press **Reconnect**. If that does not help, reboot the node and check its power supply and network cable.
- **You do not know your Pi's IP address.** Connect a monitor to the Pi once and run `hostname -I` in the terminal. This prints the local network address you need to reach the dashboard.

### Content and story problems

- **No story pack appears when I open Change Story.** Make sure you placed a content pack folder inside `content-packs/` on the hub's host filesystem (not inside a container). The folder must contain a valid `pack.yaml` file.
- **The mystery object never unlocks.** Open **Reports** and check whether enough different whisper objects were triggered during visitor sessions. If not, test each object to confirm it responds when approached.

### Hardware problems

- **An object triggers when nobody is nearby.** Reposition the distance sensor to reduce reflections from walls or glass cases. You can also adjust the trigger thresholds through **Object Status** in the dashboard.
- **Audio is distorted or silent.** Check that the speaker is wired correctly and the amplifier has power. Then open **Change Story** to confirm the active story pack includes audio files for that object.
- **A node shows a red temperature warning.** The Raspberry Pi is running hotter than normal. Check ventilation around the device, remove any obstructions covering the vents, and consider adding a small cooling fan if this happens regularly.

### Dashboard problems

- **The dashboard will not open at all.** On the hub, run `docker compose logs hub` to check for errors in the container output. If you see an error about MQTT or Mosquitto, wait another 30 seconds and try again, as the broker needs time to start before the dashboard can connect.
- **I made a mistake in the dashboard settings.** Use the top-right **Undo Last Change** button to revert your most recent change. For larger mistakes, open **Set Up Exhibit** and walk through the configuration steps again.

---

## License

Released under the MIT License. See `LICENSE` for details.
