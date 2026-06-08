# EchoTrace Operator Cheat Sheet

## Open the exhibit each day

1. Open **Open Exhibit** from the sidebar navigation.
2. Confirm the top status banner says **System ready**.
3. Run **Test Sound** and **Test Light** for each object.
4. Apply the correct operational preset for the day (see presets below).
5. Print transcript cards if they changed (**Print Visitor Cards** in the sidebar).

## If something is wrong

1. Open **Fix an Issue** from the sidebar navigation.
2. Read the red cards first.
3. Follow the action sentence shown on each card.
4. If a node is stale, wait for auto-retry or press **Reconnect**.
5. If you see a red banner about Mosquitto at the top of the page, check that it is running. See the Operations Guide for details.

## Common tasks

- Rename objects: Open **Set Up Exhibit** from the sidebar navigation.
- Edit object settings: Open **Object Status**, select an object from the dropdown, then fill in the Node Configuration form and press **Push to Node**. The dashboard validates every field before sending changes.
- Change story pack: Open **Change Story** from the sidebar navigation.
- Change accessibility mode: Open **Support Visitors** from the sidebar navigation.
- Print transcript cards: Open **Print Visitor Cards** from the sidebar navigation.
- Undo the last dashboard change: top-right **Undo Last Change**.

## Operation presets

Use these to set the right tone for the day. Apply them on the **Open Exhibit** or **Support Visitors** page.

- **Quiet Morning**: Low volume, sensory-friendly mode, quiet hours from 08:00 to 12:00. Use this for low-stimulation openings or when you expect fewer visitors in the morning.
- **School Group**: Hard of hearing preset with mobility buffer set to 650 milliseconds. Use this when pacing needs to be faster and captions are important for groups.
- **Busy Gallery**: Captions enabled with mobility buffer set to 500 milliseconds. Use this during high-traffic periods when visitors need more text support.
- **Sensory-Friendly Hour**: Full sensory-friendly preset with quiet hours from 13:00 to 14:00. Use this for scheduled sensory-friendly sessions.

## Safe defaults

- Use **Quiet Morning** for low-stimulation openings.
- Use **School Group** when pacing needs to be faster.
- A toggle in the top-right of the dashboard switches between **Simple View** (hides technical diagnostics like CPU temperature, disk usage, and memory) and **Technician View** (shows full diagnostic controls). Leave Simple View on for routine daily operation; switch to Technician View only when you need to inspect system health data or adjust advanced settings.
