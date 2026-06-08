# Operations Guide

This guide covers daily operations: opening the exhibit each morning, running it during gallery hours, and closing at end of day. It includes a quick reference section at the top for people who just need to get through their routine without reading everything.

If you are unsure where to start during the day, begin with **Open Exhibit**. If something looks wrong, begin with **Fix an Issue**.

**What is Mosquitto?**

Mosquitto is an open-source message broker that runs inside a Docker container on the hub computer. In this project it acts as the communication backbone between the hub dashboard and all Raspberry Pi node devices. The hub publishes commands through Mosquitto, and nodes publish their status, sensor readings, and trigger events back to the hub through it. If Mosquitto is not running, the dashboard cannot communicate with any objects in the gallery.

## Quick Reference

### Open the exhibit each day

1. Open **Open Exhibit** from the sidebar navigation.
2. Confirm the top status banner says **System ready**.
3. Run **Test Sound** and **Test Light** for each object.
4. Apply the correct operational preset for the day (see presets below).
5. Print transcript cards if they changed (**Print Visitor Cards** in the sidebar).

### If something is wrong

1. Open **Fix an Issue** from the sidebar navigation.
2. Read the red cards first.
3. Follow the action sentence shown on each card.
4. If a node is stale, wait for auto-retry or press **Reconnect**.
5. If you see a red banner about Mosquitto at the top of the page, check that it is running. See the full troubleshooting section below for details.

### Common tasks

- Rename objects: Open **Set Up Exhibit** from the sidebar navigation.
- Edit object settings: Open **Object Status**, select an object from the dropdown, then fill in the Node Configuration form and press **Push to Node**. The dashboard validates every field before sending changes.
- Change story pack: Open **Change Story** from the sidebar navigation.
- Change accessibility mode: Open **Support Visitors** from the sidebar navigation.
- Print transcript cards: Open **Print Visitor Cards** from the sidebar navigation.
- Undo the last dashboard change: top-right **Undo Last Change**.

### Operation presets

Use these to set the right tone for the day. Apply them on the **Open Exhibit** or **Support Visitors** page.

- **Quiet Morning**: Low volume, sensory-friendly mode, quiet hours from 08:00 to 12:00. Use this for low-stimulation openings or when you expect fewer visitors in the morning.
- **School Group**: Hard of hearing preset with mobility buffer set to 650 milliseconds. Use this when pacing needs to be faster and captions are important for groups.
- **Busy Gallery**: Captions enabled with mobility buffer set to 500 milliseconds. Use this during high-traffic periods when visitors need more text support.
- **Sensory-Friendly Hour**: Full sensory-friendly preset with quiet hours from 13:00 to 14:00. Use this for scheduled sensory-friendly sessions.

### Safe defaults

- Use **Quiet Morning** for low-stimulation openings.
- Use **School Group** when pacing needs to be faster.
- A toggle in the top-right of the dashboard switches between **Simple View** (hides technical diagnostics like CPU temperature, disk usage, and memory) and **Technician View** (shows full diagnostic controls). Leave Simple View on for routine daily operation; switch to Technician View only when you need to inspect system health data or adjust advanced settings.

---

## Full Daily Start-Up Checklist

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

## Closing Procedures

At end of day, follow these steps to close the exhibit safely.

1. **Confirm no visitors remain** in the gallery area near the exhibit objects.
2. **Open Overview** and check that all nodes are still reporting healthy status. Note any yellow or red indicators for tomorrow's start-up routine.
3. **Record any issues** that occurred during the day in a log book or shared note. Include:
   - Which object had the problem
   - What you did to fix it (if anything)
   - Whether the issue recurred later in the day
4. **Leave the hub running**. The hub Docker containers should stay on overnight. They manage automatic log cleanup and do not consume significant power or resources.
5. **You may power off node devices** if your institution has a policy of turning all gallery electronics off at night. If you do, make sure to note which nodes were powered down so they can be restarted the next morning before opening. Nodes that are powered on will continue checking in and reporting health data.

### What to Do When the Exhibit Is Closed for Extended Periods

If your museum is closed for holidays, renovations, or other extended periods:

1. **Export any analytics data** you want to keep before closing. CSV log files are stored locally on the hub and are automatically deleted after 90 days unless exported first. See the Maintenance Guide for export instructions.
2. **Back up your content packs and settings**. Copy `content-packs/`, `hub/staff_settings.yaml`, and `hub/accessibility_profiles.yaml` to an external drive or network location. See the Maintenance Guide for full backup steps.
3. **Leave the hub running** if possible. The Docker containers consume minimal power and will keep time-stamped logs that help you verify everything was working when you return. If you cannot leave it running, power down the hub along with the nodes.
4. **When reopening after an extended closure**:
   - Power on the hub first and wait 2 minutes for Docker to start.
   - Power on all node devices.
   - Follow the full daily start-up checklist above.
   - Check that no content packs or settings were corrupted during the closure by reviewing the active pack in **Change Story**.

## Troubleshooting During Gallery Hours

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
