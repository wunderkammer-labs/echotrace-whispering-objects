# Troubleshooting Guide

This guide covers common problems you might encounter when setting up or running EchoTrace. Each section is organized by category so you can find the right fix quickly. If your problem is not listed here, check **Fix an Issue** in the dashboard first — it surfaces the most relevant next steps based on what the system detects.

## Docker and Container Problems

### Docker fails with a permission error

You may need to log out and back in after installing Docker, or run `sudo usermod -aG docker $USER` and then reconnect to your SSH session.

### The dashboard does not load at `http://<hub-ip>:8080/`

Wait up to two minutes after running `docker compose up`. The first time Docker needs to download images, which takes longer. If it still does not load, run `docker compose ps` to check that both the hub and mosquitto containers show as healthy or up.

### Docker containers stop responding

Run `docker compose restart hub` to restart just the dashboard container without losing any stored data.

### Hub container fails to start with error about MQTT broker

The hub requires Mosquitto (the message broker) before it can start. First confirm mosquitto is running:
```
docker compose ps
```
If it is not healthy, restart it with `docker compose restart mosquitto` and then restart the hub with `docker compose restart hub`.

## Network and Connection Problems

### Nodes do not appear in the dashboard

Confirm that all Raspberry Pis are on the same local network. Check that the `broker_host` value in each node's configuration file matches the hub's IP address (find it with `hostname -I` on the hub). Also verify that no firewall rules are blocking MQTT traffic on port 1883 between nodes and the hub.

### A node appears offline but is powered on

Open **Fix an Issue** and press **Reconnect**. If that does not help, reboot the node and check its power supply and network cable.

### You do not know your Pi's IP address

Connect a monitor to the Pi once and run `hostname -I` in the terminal. This prints the local network address you need to reach the dashboard. Use that number in place of `<hub-ip>` when opening the dashboard URL.

### MQTT banner appears on every page (red warning about broker)

The hub cannot reach Mosquitto, the message broker that connects it to all gallery objects. On the hub, run `docker compose ps` to check if mosquitto is running. If it shows as unhealthy or stopped, run:
```
docker compose restart mosquitto
```
If it keeps crashing, check the logs with:
```
docker compose logs mosquitto
```

### Nodes are on a museum VLAN or restricted network

Some museums place IoT devices on separate VLANs with firewall rules that block inter-device communication. If nodes cannot reach the hub's MQTT broker (port 1883), you will need to work with your IT team to allow traffic between the node VLAN and the hub device. EchoTrace does not require internet access during normal operation, but all five devices must be able to reach each other on the local network.

## Hardware Problems

### An object triggers when nobody is nearby

Reposition the distance sensor to reduce reflections from walls or glass cases. You can also adjust the trigger thresholds through **Object Status** in the dashboard. For reflective environments, add matte shrouds around the VL53L1X sensor to reduce stray infrared reflections.

### Audio is distorted or silent

Check that the speaker is wired correctly and the amplifier has power. Then open **Change Story** to confirm the active story pack includes audio files for that object. If the pack is valid, lower the volume through **Support Visitors** for that object.

### A node shows a red temperature warning

The Raspberry Pi is running hotter than normal. Check ventilation around the device, remove any obstructions covering the vents, and consider adding a small cooling fan if this happens regularly. Prolonged operation above 80 degrees Celsius can cause the Raspberry Pi to slow down or shut off to protect itself.

### An object needs different distance thresholds, volume, or haptic settings

Open **Object Status**, select that object from the dropdown, and use the Node Configuration form. The dashboard validates every field before sending changes to the node. You do not need SSH access for routine adjustments.

## Content and Story Problems

### No story pack appears when I open Change Story

Make sure you placed a content pack folder inside `content-packs/` on the hub's host filesystem (not inside a container). The folder must contain a valid `pack.yaml` file. If you just added it, wait a moment for Docker to pick up the new files through the bind mount.

### The mystery object never unlocks

Open **Reports** and check whether enough different whisper objects were triggered during visitor sessions. If not, test each object to confirm it responds when approached. If yes, review the `required_fragments_to_unlock` setting in `hub/config.yaml`. The default is four fragments.

## Dashboard Problems

### The dashboard will not open at all

On the hub, run `docker compose logs hub` to check for errors in the container output. If you see an error about MQTT or Mosquitto, wait another 30 seconds and try again, as the broker needs time to start before the dashboard can connect.

### I made a mistake in the dashboard settings

Use the top-right **Undo Last Change** button to revert your most recent change. For larger mistakes, open **Set Up Exhibit** and walk through the configuration steps again.

### Dashboard shows high log storage or disk warning

Open **Reports** and scroll to the "Storage Usage" section near the top of the page. Click "Clean Old Logs" to remove old analytics files immediately. This frees up space on the hub's storage without affecting exhibit operation. The system also runs automatic cleanup every night at 3:00 AM, so this is only needed if you see a warning during the day.

### Technical errors show raw code messages instead of plain language

This should not happen in production builds. If you are seeing raw error codes or stack traces in the dashboard, check that you are running the latest version of EchoTrace by following the update steps in the Maintenance Guide.

## General Troubleshooting Approach

When something goes wrong during gallery hours:

1. Open **Fix an Issue** first.
2. Read the red issue cards before changing settings elsewhere.
3. Use **Reconnect** for stale nodes.
4. Change one thing at a time.
5. Test the object in the gallery after every change.
