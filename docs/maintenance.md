# Maintenance Guide

This guide covers tasks that keep EchoTrace running reliably over time: managing logs and storage, backing up data, updating the system, performing regular hardware checks, and handling extended closures. These are not daily tasks. Most of them happen weekly, monthly, or quarterly.

## How Log Storage Works

The dashboard records visitor interactions as CSV log files on the hub. The system manages these files automatically so you do not need to worry about storage filling up during normal operation.

**Automatic cleanup runs every night at 3:00 AM.** It does two things:
- Deletes any log file older than 90 days
- Checks total log size and removes the oldest files if they exceed 500 MB combined

You can see current storage usage on the Reports page under "Storage Usage." This section shows how many log files exist, their total size, and when the last automatic cleanup ran. If you ever see a red warning that storage is over 80% full, click "Clean Old Logs" to remove old files right away instead of waiting for the nightly cleanup.

### Event Types Logged

The system records these event types in the CSV logs:

- **heartbeat_received**: Each node sends a regular signal every 30 seconds to confirm it is still online. These heartbeats also include basic system data like CPU temperature, disk usage, and memory usage.
- **fragment_triggered**: A visitor approached an object close enough to trigger its audio fragment.
- **narrative_unlocked**: The mystery object played its final segment because enough fragments had been heard across all objects.
- **config_push_ok / config_push_timeout**: Staff made a change through the dashboard (such as adjusting volume or changing accessibility settings). These events record whether the change was successfully sent to the target node.
- **admin_action**: A staff member performed an administrative task, such as resetting exhibit progress or activating a new content pack.

Each log entry includes the date and time of the event, which object it relates to (if any), and a brief description of what happened. No personal information about visitors is recorded.

### Exporting Log Data

CSV files are stored in the `hub_logs` Docker volume at `/app/hub/logs` on the host filesystem. To export them:

1. Open **Reports** in the dashboard and click "Export CSV" to download the current day's log file.
2. For older files, connect to the hub via SSH and navigate to `/opt/echotrace/hub_logs/`. Files are named by date (e.g., `2025-03-15_events.csv`).
3. Copy exported files to an external drive or network location with labels showing the date and exhibition name.

The system automatically deletes log files older than 90 days. If you need data for a longer period, export and archive CSV files before they are deleted.

## Privacy & Data Protection

EchoTrace is designed to respect visitor privacy at every level:

- No cameras, microphones, or tracking devices are used
- No visitor names, photos, audio recordings, or typed information are collected
- Log files contain only anonymous interaction data (which objects were triggered and when)
- CSV files stay on the Raspberry Pi hub. They are never automatically sent anywhere
- Exporting data requires a deliberate action by staff through the dashboard

## Backups

Back up content packs and settings after major exhibition changes, and at regular intervals as part of your maintenance schedule.

### What to Back Up

1. The entire `/opt/echotrace` directory (or at minimum, the `content-packs/` folder)
2. `hub/staff_settings.yaml` — stores staff-facing settings like selected pack, node display names, daily start state, and operation presets
3. `hub/accessibility_profiles.yaml` — stores accessibility preset configurations and per-node overrides
4. Each node's configuration file at `/opt/echotrace-node/pi_nodes/node_config.yaml` on each node device

### How to Back Up

1. Stop services on the hub:
   ```
   docker compose stop
   ```
2. Copy the items listed above from the hub to an external drive or network location.
3. Also back up node configurations by copying each node's `/opt/echotrace-node/pi_nodes/node_config.yaml` file to your backup location.

### How to Restore

1. Stop services on the hub: `docker compose stop`
2. Copy backed-up directories and files back to their original locations.
3. Restart containers with `docker compose start`.
4. After restore, confirm that:
   - the dashboard opens
   - the active story pack appears
   - nodes check in again

### Mosquitto Broker Data

Mosquitto broker data is stored in a Docker volume. To create a backup archive of the broker state on the Pi:

```
docker compose run --rm mosquitto tar czf /tmp/mosquitto-backup.tar.gz -C /mosquitto/data .
```

This creates a backup at `/tmp/mosquitto-backup.tar.gz` on the Pi, which you can copy elsewhere for safekeeping.

## System Updates

### Updating the Hub (Docker Path)

When new code is available:

1. SSH into the hub and navigate to the EchoTrace directory:
   ```
   cd /opt/echotrace
   ```
2. Pull the latest changes:
   ```
   sudo git pull origin main
   ```
3. Rebuild and restart containers:
   ```
   docker compose up -d --force-recreate --build
   ```
4. Wait about two minutes for services to start, then open the dashboard to confirm everything is working.

### Updating Node Software

When new code is available, update each node individually:

1. SSH into the node device.
2. Navigate to the installation directory and pull changes:
   ```
   cd /opt/echotrace-node
   sudo git pull origin main
   ```
3. Activate the virtual environment and upgrade dependencies:
   ```
   source .venv/bin/activate
   pip install -r scripts/node-requirements.txt --upgrade
   ```
4. Restart the service:
   ```
   sudo systemctl restart echotrace-node
   ```
5. Check that the node is running:
   ```
   sudo systemctl status echotrace-node
   ```

### Updating System Packages on Raspberry Pis

Keep system packages updated on both hub and nodes to maintain security and compatibility:

```
sudo apt update && sudo apt upgrade -y
```

Run this monthly on all devices. Reboot if the kernel or core libraries are updated.

## Maintenance Schedule

### Weekly

- Export analytics CSV files, archive them with labels showing date and exhibition name, then inspect cabling and sensor mounts for wear or loose connections.

### Monthly

- Update content packs as needed
- Review system packages on all devices (`sudo apt update && sudo apt upgrade -y`)
- Check disk space and CPU temperature in Object Status > System Health across all nodes
- Verify memory usage is stable across all nodes
- Open **Reports** to confirm log storage is under 500 MB. The system deletes files older than 90 days automatically each night at 3:00 AM, but you should still check the Reports page occasionally to make sure everything is running as expected.

### Quarterly

- Back up content packs and staff settings to an external drive or network location
- Test UPS or power conditioning hardware if your installation uses one
- Review security: change administrator credentials (`ECHOTRACE_ADMIN_USER`, `ECHOTRACE_ADMIN_PASS`) if they have not been changed recently
- Inspect printed brackets, laser-cut panels, and sensor mounts for wear. Replace as needed; the STL/DXF files are in `fabrication/` for quick reprints

## Security Notes

- Change administrator credentials regularly (`ECHOTRACE_ADMIN_USER`, `ECHOTRACE_ADMIN_PASS`).
- Keep the hub on a private museum VLAN with no external internet exposure.
- Do not ingest visitor identifiers; transcripts are static and audio playback is one-way.
