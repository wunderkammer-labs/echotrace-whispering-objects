# Admin Playbook

This playbook covers daily routines, accessibility management, troubleshooting, and maintenance tasks for EchoTrace.

This version assumes a small museum team with limited technical support. If you are unsure where to start during the day, begin with **Open Exhibit**. If something looks wrong, begin with **Fix an Issue**.

**What is Mosquitto?**

Mosquitto is an open-source message broker that runs inside a Docker container on the hub computer. In this project it acts as the communication backbone between the hub dashboard and all Raspberry Pi node devices. The hub publishes commands through Mosquitto, and nodes publish their status, sensor readings, and trigger events back to the hub through it. If Mosquitto is not running, the dashboard cannot communicate with any objects in the gallery.

## Daily Start-Up Checklist

1. **Inspect hardware**: Ensure Raspberry Pi nodes, sensors, speakers, and power supplies are connected and strain-free.
2. **Power on**: Start the hub first, then power on the nodes. LEDs should glow within 60 seconds.
3. **Verify network**: Confirm local Wi-Fi or wired network availability. The hub and nodes must all be on the same local network.
4. **Open the dashboard**: From a device on the same network, open `http://<hub-ip>:8080/` and log in.
5. **Open Overview first**: Confirm the landing page does not show a major unresolved problem.
6. **Open the Open Exhibit page**: This is the daily operating page for staff.
7. **Read the status line at the top of Open Exhibit**:
    - if it says the system is ready, continue
    - if it shows a warning or blocker, open **Fix an Issue**
8. **Run one-click checks**: Use **Test Sound** and **Test Light** for each object.
9. **Walk the gallery once**: Approach each object to confirm that sound, light, and sensor behavior feel right in the actual room.

At the end of daily start-up, the exhibit should be ready for visitors and no red issue cards should remain.

## Setting the Tone for the Day

Use this section after the system is running but before visitors enter.

- **Select a story pack**: Open **Change Story** and confirm the correct story is active.
- **Choose a visitor support preset**: Open **Support Visitors** and apply the preset needed for that session.
- **Confirm visitor cards**: Open **Print Visitor Cards** if object names, language choices, or the story pack changed.
- **Test a whisper in the gallery**: Approach each node and confirm audio, LED, and optional haptic feedback.

## During Public Hours

Start with the least disruptive action first.

- Check **Overview** for a quick summary of whether the installation is still behaving normally.
- Use **Fix an Issue** before using deeper pages. It is the fastest route when something is wrong.
- Use **Object Status** only when one specific object needs closer inspection.
- Use **Support Visitors** if accessibility needs change during the day. Reapply a preset before changing per-object settings.
- Use **Object Status** to edit individual object settings such as GPIO pins, proximity thresholds, or audio volume. The form validates fields before pushing changes so mistakes are caught early.
- Open **Reports** only when you want to review patterns or export data. It is not required for normal front-line operation.

### Monitoring Node Health During Gallery Hours

The Object Status page now shows live system health for each object. You do not need to take action on every yellow indicator, but you should check it during your daily walk-through:

- **Green** means the node is operating normally and no action is needed.
- **Yellow** (CPU temperature 70 to 80 degrees Celsius, disk usage above 85%, or memory above 90%) means you should investigate during your next gallery walkthrough. Check that vents are unobstructed and consider rebooting the node if the reading seems unusual.
- **Red** (CPU temperature above 80 degrees Celsius) means immediate attention is needed. Open Fix an Issue for guidance, or check ventilation and airflow around that object right away. Prolonged operation at this temperature can cause the Raspberry Pi to slow down or shut off to protect itself.

## Troubleshooting

| Symptom | Action |
|---------|--------|
| A node does not appear in the dashboard | Check power first, then confirm the node is on the same network as the hub. If it still does not appear, check that `broker_host` in `pi_nodes/node_config.yaml` points to the hub IP address. |
| A node appears but says it needs reconnect or has not checked in recently | Open **Fix an Issue** and use **Try Reconnect** first. If that does not work, reboot that node and check its power and network again. |
| Audio is distorted or silent | Confirm speaker wiring and amplifier power. Then open **Change Story** and confirm the active story pack is valid. If the pack is valid, lower the volume through **Support Visitors** for that object. |
| The mystery object never unlocks | Open **Reports** and confirm that enough different whisper objects were triggered. If not, test the missing objects. If yes, review the `required_fragments_to_unlock` setting in `hub/config.yaml`. |
| The dashboard will not open at all | On the hub, run `docker compose ps` to check that both the hub and mosquitto containers are running. If they show as healthy or up but the page still does not load, wait another 30 seconds and try again. Confirm you are visiting the correct hub IP address. |
| MQTT banner appears on every page (red warning about broker) | The hub cannot reach Mosquitto, the message broker that connects it to all gallery objects. See "What is Mosquitto?" above for context. On the hub, run `docker compose ps` to check if mosquitto is running. If it shows as unhealthy or stopped, run `docker compose restart mosquitto`. If it keeps crashing, check the logs with `docker compose logs mosquitto`. |
| Hub container fails to start with error about MQTT broker | The hub requires Mosquitto (the message broker described above) before it can start. First confirm mosquitto is running: `docker compose ps`. If it is not healthy, restart it with `docker compose restart mosquitto` and then restart the hub with `docker compose restart hub`. |
| An object triggers even when nobody is nearby | Reposition the sensor to reduce reflections first. If the problem continues, adjust the node's distance thresholds through **Object Status** and the Node Configuration form. |
| An object needs different distance thresholds, volume, or haptic settings | Open **Object Status**, select that object from the dropdown, and use the Node Configuration form. The dashboard validates every field before sending changes to the node. You do not need SSH access for routine adjustments. |
| A node shows a yellow or red temperature warning | The Raspberry Pi is running hotter than normal. Yellow means 70 to 80 degrees Celsius (check ventilation). Red means above 80 degrees Celsius (act quickly, as prolonged heat can damage hardware). Open **Object Status**, expand the System Health section for that object, and check airflow around the Pi. Remove any obstructions, ensure vents are clear, and consider adding a small fan if this happens regularly. |
| Dashboard shows high log storage or disk warning | Open **Reports** and scroll to the "Storage Usage" section near the top of the page. Click "Clean Old Logs" to remove old analytics files immediately. This frees up space on the hub's storage without affecting exhibit operation. The system also runs automatic cleanup every night at 3:00 AM, so this is only needed if you see a warning during the day. |

When in doubt:

1. Open **Fix an Issue** first.
2. Use **Reconnect** before changing settings.
3. Change one thing at a time.
4. Test the object in the gallery after every change.

## Accessibility Suite

Open **Support Visitors** and work from top to bottom.

- **Accessibility presets**: Use these first when the whole exhibition needs the same support mode.
- **Whole-gallery settings**: Use these only if every object needs the same change.
- **Per-object overrides**: Use these only if one object behaves differently from the rest.

Overrides persist in `hub/accessibility_profiles.yaml`.

## Exhibit Progress and Reset

The mystery narrative unlocks after all four whisper objects are triggered. Visitor progress is saved automatically and survives hub restarts, so visitors do not lose their place if the system reboots overnight. This state persists until an admin resets it through the dashboard.

### How to reset exhibit progress

1. Open the dashboard and log in.
2. Navigate to **Overview** (the main dashboard landing page).
3. Scroll to the narrative state section near the bottom of the page. Use the **Reset State** button there. This clears which fragments have been triggered and resets the mystery object unlock status for a fresh visitor run.

Do not manually delete files from the hub's storage. Always use the dashboard reset button, which handles everything cleanly.

### Daily reset mode (optional)

If your exhibit is designed to reset every morning instead of keeping progress across days, you can disable persistence in `hub/config.yaml`:

```yaml
narrative:
  persist_state: false
```

When persistence is disabled, visitor progress works exactly as it did before and resets whenever the hub restarts. If you are unsure whether to change this setting, leave it at the default value of `true`.

## Maintenance Schedule

### How Log Storage Works

The dashboard records visitor interactions as CSV log files on the hub. The system manages these files automatically so you do not need to worry about storage filling up during normal operation.

**Automatic cleanup runs every night at 3:00 AM.** It does two things:
- Deletes any log file older than 90 days
- Checks total log size and removes the oldest files if they exceed 500 MB combined

You can see current storage usage on the Reports page under "Storage Usage." This section shows how many log files exist, their total size, and when the last automatic cleanup ran. If you ever see a red warning that storage is over 80% full, click "Clean Old Logs" to remove old files right away instead of waiting for the nightly cleanup.

- **Weekly**: Export analytics CSV, archive it, and inspect cabling and sensor mounts.
- **Monthly**: Update content packs as needed, review system packages, check disk space and CPU temperature in Object Status > System Health, verify memory usage is stable across all nodes, and open **Reports** to confirm log storage is under 500 MB. The system deletes files older than 90 days automatically each night at 3:00 AM, but you should still check the Reports page occasionally to make sure everything is running as expected.
- **Quarterly**: Back up content packs and staff settings, then test UPS or power conditioning hardware.

## Backup and Restore

1. Stop services on the hub:
    - Run `docker compose stop` to stop all containers gracefully
2. Copy these items from the hub to an external drive:
    - The entire `/opt/echotrace` directory (or at minimum, the `content-packs/` folder)
    - `hub/staff_settings.yaml`
    - `hub/accessibility_profiles.yaml`
3. Also back up node configurations by copying each node's `/opt/echotrace-node/pi_nodes/node_config.yaml` file to an external drive.
4. Restore by copying the directories and files back to their original locations, then restart containers with `docker compose start`.
5. After restore, confirm that:
    - the dashboard opens
    - the active story pack appears
    - nodes check in again

## Security & Privacy

- Change administrator credentials regularly (`ECHOTRACE_ADMIN_USER`, `ECHOTRACE_ADMIN_PASS`).
- Keep the hub on a private museum VLAN with no external internet exposure.
- Do not ingest visitor identifiers; transcripts are static and audio playback is one-way.

Use this playbook as a baseline and adapt it to each exhibition schedule.
