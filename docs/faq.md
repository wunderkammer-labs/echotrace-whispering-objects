# Frequently Asked Questions

## General Questions

### What is EchoTrace?

EchoTrace is a physical interactive exhibit system designed for museums, galleries, archives, and heritage spaces. It uses five small devices (Raspberry Pis) placed near objects in your exhibition. Each device detects when a visitor approaches using a distance sensor, then plays an audio story fragment through a speaker and lights up an LED. The system builds a narrative: visitors hear fragments from four "whisper" objects, and after hearing enough of them, a fifth "mystery" object unlocks its final story segment.

### What hardware does EchoTrace require?

You need six Raspberry Pi devices total: one hub (the main computer that runs the dashboard) and five nodes (one near each exhibit object). The recommended model is the Raspberry Pi Zero 2 W for all devices, but any Raspberry Pi with GPIO pins will work. Each node also needs a VL53L1X distance sensor, an LED with a resistor, an audio amplifier, and a speaker. See [Hardware Setup](docs/hardware_setup.md) for the complete parts list and wiring diagrams.

### Can I run EchoTrace without Docker?

The hub is designed to run inside Docker containers (mosquitto broker + Flask dashboard). This keeps dependencies isolated and makes updates simpler. Running it outside Docker would require manual installation of all Python packages, Mosquitto, and their configuration — which defeats the purpose of using Docker in the first place. We do not support or test non-Docker deployments.

### Can I run EchoTrace without an internet connection?

Yes. After initial setup (when Docker downloads container images from the internet), everything runs on your local network. The hub, nodes, and dashboard communicate through MQTT over port 1883 on your LAN. No cloud services, no external APIs, no phone home behavior. Internet access is only needed once during initial provisioning.

### How many objects can I have?

The default configuration supports five objects: four whisper objects and one mystery object. You can add more nodes by creating additional content pack entries and running extra Raspberry Pi devices on the same network. Each node needs its own unique `node_id` in both the node configuration file (`pi_nodes/node_config.yaml`) and the content pack's `pack.yaml`.

### Can I use different sensors or speakers?

The system is built around the VL53L1X time-of-flight distance sensor, which provides accurate readings up to 2 meters. Other sensor types would require changes to the node software in `pi_nodes/proximity_sensor.py`. For audio, the system uses pygame for playback and works with any speaker that connects through a standard amplifier. If you need different hardware support, see [Developer Guide](docs/developer_guide.md) for how to extend the node code.

### Which Raspberry Pi models are supported?

Any model with GPIO pins will work: Zero 2 W (recommended), Zero W, 3B+, 4, or 5. The hub can run on any of these as well. We recommend using the same model across all devices for consistency, but it is not required.

## Network Questions

### What network setup do I need?

All six Raspberry Pi devices must be on the same local network. They communicate through MQTT on port 1883. No internet connection is needed during normal operation. You can use Wi-Fi or wired Ethernet — wired is more reliable for gallery environments where interference might affect wireless signals.

### Can I put nodes on a different VLAN?

Some museums place IoT devices on separate network segments with firewall rules. If you do this, you must ensure that traffic between the node VLAN and the hub device is allowed on port 1883 (MQTT). EchoTrace does not require internet access during normal operation, but all five nodes must be able to reach the hub's MQTT broker.

### What happens if the network goes down?

If the network connection between a node and the hub drops, that node will stop appearing in the dashboard and staff changes through the dashboard will not reach it. The node itself continues running — its sensor still detects visitors and its audio still plays locally. Once the network is restored, the node reconnects automatically within about 30 seconds.

### Can I use a museum's existing Wi-Fi?

Yes, but be aware that museum Wi-Fi networks can sometimes be unreliable or have bandwidth constraints. If you experience connectivity issues with nodes dropping offline frequently, consider using wired Ethernet for at least the hub and the most critical nodes.

## Operation Questions

### What happens if I need to close the exhibit for a holiday?

You do not need to do anything special. The hub Docker containers can stay running overnight or over weeks without issue — they consume minimal power and resources. If you prefer to turn everything off, just follow the closing procedures in [Operations](docs/operations.md). When reopening after an extended closure, power on the hub first, wait two minutes for Docker to start, then power on all nodes.

### How do I add a sixth node?

1. Set up the new Raspberry Pi using `scripts/provision-node.sh` with a unique `--node-id`.
2. Add the new node entry to your content pack's `pack.yaml` file under the `nodes:` section.
3. Place audio and transcript files for the new node in the appropriate directories within the content pack.
4. Activate the updated content pack through **Change Story** in the dashboard.

### How do I change the volume on one object without changing all of them?

Open **Object Status**, select that specific object from the dropdown, then use the Node Configuration form to set a per-node volume value (0.0 to 1.0). This overrides only that object's volume and does not affect the rest of the gallery. Changes deploy instantly through the local network.

### Can visitors trigger objects multiple times?

Yes. Each visitor can approach any object as many times as they want. The system tracks which unique fragments have been heard across all objects for narrative progression (the mystery object unlock), but individual repeat triggers are allowed and logged.

## Content Questions

### How do I create a new story pack from scratch?

1. Copy the `content-packs/sample-pack/` folder to a new name in the same directory.
2. Edit `pack.yaml` with your node IDs, labels, roles, and language settings.
3. Replace audio files (MP3 or WAV) in the `audio/` subfolder for each object and language.
4. Replace HTML transcript files in the `transcripts/` subfolder.
5. Activate the pack through **Change Story** in the dashboard.

### Can I have different languages for different objects?

Yes. Each node entry in your content pack's `pack.yaml` can specify its own default language, and you can provide audio and transcripts in multiple languages per object. The dashboard lets staff choose which language to play when setting up an exhibit.

### How long should my audio files be?

Keep individual audio fragments under 2 minutes to suit gallery dwell times. If your story needs more content, add it as additional whisper objects rather than extending a single file. Longer files tend to lose visitor attention, and the mystery reveal is designed around hearing multiple short fragments rather than one long recording.

### Can I use existing audio recordings?

Yes, as long as they are in MP3 or WAV format. Make sure audio levels are consistent across all objects — the node safety limiter will scale down loud files if needed, but it is better to normalize them during production. Avoid audio with sudden volume spikes or very quiet passages that could be jarring for visitors.

## Troubleshooting Questions

### A node shows as offline in the dashboard. What should I do?

First check that the node is powered on and its LED is lit. Then verify it is connected to the same network as the hub by checking its `broker_host` setting in `/opt/echotrace-node/pi_nodes/node_config.yaml`. This value must match the hub's IP address (find it with `hostname -I` on the hub). If settings are correct, try pressing **Reconnect** in the dashboard.

### The mystery object never unlocks even after visitors approach all four whisper objects.

Open **Reports** and check whether enough different whisper objects were actually triggered during visitor sessions. If not, test each object to confirm it responds when approached. If yes, review the `required_fragments_to_unlock` setting in `hub/config.yaml`. The default is four fragments — if you have added more than four whisper objects, you may need to increase this number.

### I see a red banner about MQTT on every page of the dashboard.

The hub cannot reach Mosquitto, the message broker that connects it to all gallery objects. On the hub, run `docker compose ps` to check if mosquitto is running. If it shows as unhealthy or stopped, restart it with `docker compose restart mosquitto`. If it keeps crashing, check the logs with `docker compose logs mosquitto`.

### The dashboard will not open at all.

Wait up to two minutes after starting Docker containers — they need time to initialize on first boot. Then run `docker compose ps` to confirm both hub and mosquitto containers are running. If they show as healthy but the page still does not load, check that you are visiting the correct IP address (find it with `hostname -I` on the hub) and try a different browser or device on the same network.

### How do I back up my content packs?

Copy the entire `/opt/echotrace/content-packs/` directory from the hub to an external drive or network location. Also back up `hub/staff_settings.yaml`, `hub/accessibility_profiles.yaml`, and each node's configuration file at `/opt/echotrace-node/pi_nodes/node_config.yaml`. See [Maintenance](docs/maintenance.md) for full backup instructions.

### How do I update EchoTrace to the latest version?

On the hub, SSH in and run:
```
cd /opt/echotrace
sudo git pull origin main
docker compose up -d --force-recreate --build
```
Wait two minutes for services to start, then open the dashboard. For node updates, SSH into each node and follow the same pattern in `/opt/echotrace-node`. See [Maintenance](docs/maintenance.md) for complete update steps.

### Can I export visitor data?

Yes. Open **Reports** in the dashboard and click "Export CSV" to download today's log file. For older files, connect to the hub via SSH and navigate to `/opt/echotrace/hub_logs/`. Files are named by date (e.g., `2025-03-15_events.csv`). The system automatically deletes log files older than 90 days unless you export them first.

### What data does EchoTrace collect about visitors?

EchoTrace collects only anonymous interaction data: which objects were triggered and when. No cameras, microphones, or tracking devices are used. No visitor names, photos, audio recordings, or typed information are collected. Log files stay on the Raspberry Pi hub and are never automatically sent anywhere. Exporting data requires a deliberate action by staff through the dashboard.
