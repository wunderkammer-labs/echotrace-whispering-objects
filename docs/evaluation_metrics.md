# Evaluation Metrics

EchoTrace collects lightweight data so museum staff can understand how visitors interact with the exhibit. This guide explains what is collected, why it matters, and how privacy is protected.

## What Data Is Collected

The hub records visitor interactions as CSV log files stored locally on the hub computer. Each file is named by date (`YYYY-MM-DD_events.csv`) and contains one row per event. No personal information about visitors is ever recorded.

### Event Types

- **Heartbeat received**: Each node sends a regular signal to confirm it is still online. These heartbeats also include basic system data like CPU temperature, disk usage, and memory usage. Staff use this information to catch hardware problems before they cause outages.
- **Fragment triggered**: A visitor approached an object close enough to trigger its audio fragment. This tells staff which objects attract the most attention.
- **Narrative unlocked**: The mystery object played its final segment because enough fragments had been heard across all objects. This indicates that visitors engaged with multiple pieces of the story.
- **Config push ok / Config push timeout**: Staff made a change through the dashboard (such as adjusting volume or changing accessibility settings). These events record whether the change was successfully sent to the target node.
- **Admin action**: A staff member performed an administrative task, such as resetting exhibit progress or activating a new content pack.

Each log entry includes the date and time of the event, which object it relates to (if any), and a brief description of what happened.

## What the Dashboard Shows

The dashboard summarizes the latest log data so staff can quickly understand visitor engagement:

- **Trigger counts by object**: How many times each exhibit object was triggered during the logging period
- **Narrative completion rate**: The percentage of sessions that reached the mystery reveal (capped at 100%)
- **Average time between triggers**: A rough indicator of how long visitors spend at each object before moving on
- **Heartbeat summary**: A quick check showing whether all nodes are still responding
- **Recent events list**: The ten most recent log entries for immediate reference

These summaries update when you open the Reports page. They are calculated from the raw CSV files and are not stored separately.

## Privacy Protection

EchoTrace is designed to respect visitor privacy at every level:

- No cameras, microphones, or tracking devices are used
- No visitor names, photos, audio recordings, or typed information are collected
- Log files contain only anonymous interaction data (which objects were triggered and when)
- CSV files stay on the Raspberry Pi hub. They are never automatically sent anywhere
- Exporting data requires a deliberate action by staff through the dashboard
- The system automatically deletes log files older than 90 days to limit how long data is retained

## How to Use the Data for Evaluation

### Step 1: Establish a baseline

Run the installation for at least one full day of normal operation. Export the CSV logs from the dashboard and save them with a label showing the date, exhibition name, and your initials. This gives you a reference point before making any changes.

### Step 2: Track changes

When you change something about the exhibit (new content pack, different accessibility preset, repositioned objects), note what changed in an admin action log entry. Compare the data from before and after to see if visitor behavior shifted.

### Step 3: Combine numbers with observation

The metrics tell you how many times objects were triggered, but they do not explain why. Pair the dashboard summaries with floor observations to understand patterns. For example, if one object has very few triggers, visitors might be passing it without noticing, or the sensor threshold might need adjustment.

### Step 4: Manage your data responsibly

The system automatically removes log files older than 90 days. If you need the data for a longer evaluation period, export and archive CSV files before they are deleted. Store archived files securely with labels showing the date, exhibition name, and evaluator. Delete local copies after transferring them if you no longer need them on the hub.

## Questions to Consider When Reviewing Metrics

- Which objects attract the most triggers? Are there any that visitors consistently skip?
- Does the narrative completion rate change when you adjust accessibility settings or reposition objects?
- Are there time periods (morning vs. afternoon, weekday vs. weekend) with noticeably different engagement patterns?
- Do certain operational presets (School Group, Quiet Morning, etc.) correlate with higher or lower completion rates?

Use these metrics as a starting point for conversation with your team, not as definitive answers on their own. The numbers tell you what is happening; floor observations and visitor feedback help explain why.
