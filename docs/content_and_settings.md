# Content & Settings Guide

This guide covers two related tasks: creating or changing story content, and configuring accessibility settings for your exhibit. Both are done through content packs and the dashboard. You will likely work with both when setting up a new exhibition or swapping to a different story pack.

## Part One: Story Content

### What is a Content Pack?

A content pack groups audio fragments, multilingual transcripts, and node role metadata so you can swap narrative sets without code changes. Each pack represents one complete story for your exhibit.

Content packs live in the `content-packs/` folder on the hub Raspberry Pi. The dashboard reads them directly from that folder. There is no need to copy files inside a Docker container.

### Directory Layout

```
content-packs/
  sample-pack/
    pack.yaml
    audio/
      object1_en.mp3
      object1_fr.mp3
      ...
    transcripts/
      object1_en.html
      object1_fr.html
      ...
```

Create one folder per pack. Place `pack.yaml` at the root alongside `audio/` and `transcripts/` directories that mirror the filenames declared in the YAML.

### Before You Start

Make these decisions first:

1. Which five physical objects are in the exhibit.
2. Which four are whisper objects.
3. Which one is the mystery object.
4. Which language should be the default for each object.
5. Whether each object has all the audio and transcript files it needs.

If you have not made those decisions yet, stop here and do that first. It is much easier to create the pack once the exhibit plan is settled.

### Recommended Workflow for Creating a New Pack

Use this order:

1. Copy `content-packs/sample-pack/` to a new folder name.
2. Rename the pack in `pack.yaml`.
3. Replace the object labels so they match the real exhibit.
4. Replace audio files one object at a time.
5. Replace transcript files one object at a time.
6. Activate the pack in **Change Story** and let the dashboard validate it.
7. Print new visitor cards only after the dashboard says the pack is ready.

This workflow reduces the chance of losing track of which files still need to be replaced.

### pack.yaml Schema

YAML files support comments using the `#` character. You can add notes to your configuration files by placing text after a `#` on any line. These comments are ignored by the system but help you remember what settings mean when you return to edit them later.

```yaml
name: sample-pack
nodes:
  object1:
    label: Entry Artifact
    role: whisper   # whisper | mystery
    default_language: en
  mystery:
    label: Mystery Object
    role: mystery
    default_language: en
media:
  object1:
    en:
      audio: audio/object1_en.mp3
      transcript: transcripts/object1_en.html
    fr:
      audio: audio/object1_fr.mp3
      transcript: transcripts/object1_fr.html
  mystery:
    en:
      audio: audio/mystery_en.mp3
      transcript: transcripts/mystery_en.html
```

#### Nodes

- `object1`, `object2`, `object3`, `object4`, and `mystery` should match the `node_id` values used in your node configuration files. These are set during hardware setup on each Raspberry Pi.
- `label` is the staff-facing and visitor-facing name used throughout the dashboard. Use names that match the exhibit floor.
- `role` defines node behavior: `whisper` triggers fragments on approach, and `mystery` unlocks after enough fragments are triggered.
- `default_language` is used when a requested fragment is unavailable.

#### Media Map

- Each node lists available languages.
- `audio` points to a WAV or MP3 file relative to the pack directory.
- `transcript` points to a static HTML transcript published at `/transcripts/<pack>/<filename>.html`.

Include English (`en`) plus any additional languages you support (default project includes `fr` and `es`).

### What a Complete Pack Must Contain

Before the dashboard can safely activate a pack, it should have:

1. One `pack.yaml` file.
2. Five node entries in `nodes:` — four whisper objects and one mystery object.
3. At least one audio file and one transcript file for every node.
4. Matching relative paths in the `media:` section.
5. A valid default language for every node.

If any of these are missing, the dashboard will flag the pack as not ready.

### Naming Rules That Prevent Confusion

Use stable, simple names.

- Pack folder name: short and lowercase, such as `harbor-secrets`
- Node IDs: keep the existing hardware IDs unless you are rebuilding the entire installation
- Labels: use the public-facing object name, such as `Harbor Lantern`
- Audio files: include node ID and language, such as `object1_en.mp3`
- Transcript files: match the audio naming pattern, such as `object1_en.html`

This keeps the files easy to trace during troubleshooting.

### Audio & Transcript Authoring Tips

- Keep audio files under 2 minutes to suit gallery dwell times. Longer files tend to lose visitor attention, and the mystery reveal is designed around hearing multiple short fragments rather than one long recording. If a story needs more content, add it as additional whisper objects rather than extending individual files.
- Normalise audio levels consistently across nodes; the node safety limiter will scale down if required.
- Write transcripts as short-form HTML documents with descriptive headings and access notes. Avoid inline scripts or external references.

### Safe Way to Replace the Sample Pack

If you are new to EchoTrace, do not edit the sample pack first.

Instead:

1. Copy `sample-pack` to a new folder.
2. Leave the sample pack untouched as a fallback.
3. Replace one object's media at a time in the new folder.
4. Validate the new pack in the dashboard.
5. Only activate the new pack after the dashboard marks it ready.

This gives you one known-good pack to return to if your new pack is incomplete.

### Deploying a Pack

1. Copy the pack directory into `content-packs/` on the hub (the host filesystem, not inside a container).
2. Open **Change Story** in the dashboard.
3. Select the pack and activate it.
4. Read the readiness summary carefully.
5. If the dashboard reports missing files:
   - do not continue to visitor setup
   - correct the missing files in the pack
   - activate again
6. Once the pack is marked ready:
   - open **Set Up Exhibit** if object labels changed
   - open **Print Visitor Cards** if transcript links or names changed
   - open **Open Exhibit** and test the objects in the gallery

At the end of deployment, the dashboard should show the new story as active and the objects should receive their assigned media automatically.

### Common Mistakes to Avoid

- Changing node IDs in the pack without changing the physical nodes
- Forgetting to include the mystery object
- Adding a transcript file but forgetting the matching audio file
- Using a file path in `pack.yaml` that does not exactly match the real filename
- Activating a new pack before printing updated visitor cards
- Replacing the sample pack instead of copying it first

### Testing With Mocks

During development, you can load a pack on a workstation. The Flask dashboard serves transcripts locally, and unit tests validate asset resolution. See the Developer Guide for details on running mocks.

---

## Part Two: Accessibility Settings

This section covers the accessibility controls available in EchoTrace. All settings can be adjusted during open hours through the dashboard's **Support Visitors** page.

### Principles

- **Multiple ways to experience each story**: Every fragment can be accessed through audio, optional haptic feedback (vibration), LED light cues, and QR-linked transcripts. If a visitor cannot hear the audio, they can read the transcript or feel the vibration.
- **Adjustable at any time**: Staff can change global settings for the whole gallery or adjust individual objects during open hours based on visitor needs.
- **No tracking of individuals**: Settings only affect what the exhibit outputs. The system does not create user accounts, record who approached which object, or store any personal information.

### Global Settings

Access these controls through the dashboard's **Support Visitors** page:

- **Captions**: Flags transcript availability in the UI so staff know which objects have text support available. QR codes remain active regardless of this setting.
- **High contrast**: Applies a high-contrast visual theme to the dashboard interface itself, making it easier for staff with low vision to navigate the controls.
- **Sensory-friendly mode**: Lowers default audio volume across all nodes, slows playback pacing, and reduces LED brightness. Use this preset when you expect visitors who may be sensitive to loud sounds or bright lights.
- **Safety limiter**: Caps the maximum volume any node can output. This prevents accidental volume spikes even if a content pack includes unusually loud audio files.
- **Mobility buffer**: Adds extra time (in milliseconds) before an object triggers after a visitor approaches. Increase this for visitors who move more slowly or need additional time to respond. The default is 800 ms; presets may adjust this higher.
- **Quiet hours**: Sets a time range (for example, 18:00 to 09:00) during which LEDs dim and audio volume decreases. Use this for after-hours tours, meditation sessions, or rest periods in the gallery.

### Presets

Presets combine several settings into one click so staff can quickly adapt the exhibit for different visitor groups:

- **Hard of Hearing**: Enables captions with an emphasized safety limiter to ensure audio is clear without being overwhelming.
- **Low Vision**: Turns on high contrast mode and enables captions, providing both visual and text-based support.
- **Sensory Friendly**: Applies stricter volume limits, reduces LED intensity, and slows playback pacing for visitors who are sensitive to sensory input.
- **Mobility Aware**: Increases the mobility buffer to 1000 ms across all nodes, giving visitors more time before objects trigger.

Presets can be combined with manual adjustments. Applying a preset updates the settings file on the hub and pushes the new configuration to each node immediately. Changes take effect within seconds.

### Per-Node Overrides

When one object needs different handling than the rest of the gallery (for example, an object in a noisy corner that needs higher volume), staff can adjust individual settings through **Object Status** > Node Configuration form:

- **Visual pulse**: Makes the LED blink during playback instead of glowing steadily. Can be useful for drawing attention to objects that visitors tend to overlook.
- **Proximity glow**: Toggles ambient LED glow when no visitor is present. Turn this off in areas where constant light would be distracting.
- **Mobility buffer (ms)**: Extra delay before playback triggers, from 0 to 60,000 milliseconds. Increase for visitors who need more time between approaching and the object responding.
- **Repeat**: Number of automatic replays after the initial playthrough, from 0 (play once) to 2 (play three times total). Useful for objects where visitors may miss the first playback.
- **Pace**: Playback speed from 0.85 (slower, clearer speech) to 1.15 (faster). This applies directly to WAV audio files; other formats use their default speed.
- **Safety limiter**: Enable or relax the volume cap for this specific node. Useful if one object is consistently quieter or louder than others in the gallery.
- **Volume**: Per-node volume cap from 0.0 (silent) to 1.0 (full volume). Use when a single object needs adjustment without changing the rest of the gallery.

Overrides are saved automatically and persist across reboots. They deploy instantly through the local network, so changes take effect within seconds on the target node.

### Transcripts & QR Codes

Each transcript is an HTML page that includes:
- A short contextual paragraph introducing the story fragment
- The full text of what the audio says
- A reflective prompt encouraging visitors to think about what they heard
- An accessibility note explaining how the content can be experienced in different ways

Print QR codes near each object at a reachable height (approximately 48 inches from the floor, or adjusted for wheelchair access). For tactile labels, consider adding braille or large-print text indicating that audio and transcripts are available nearby.

### Haptics & Sensory Management

- Haptic feedback (vibration) is enabled by default but can be disabled on individual nodes through the Node Configuration form
- Sensory-friendly mode automatically reduces LED intensity and audio volume across all nodes, benefiting visitors with sensory processing differences
- Quiet hours bring the entire installation into a calm state suitable for meditation sessions, after-hours tours, or rest periods

### Quick Reference: When to Use Which Setting

| Situation | Recommended Action |
|-----------|-------------------|
| A school group is visiting today | Apply **School Group** preset (hard of hearing + mobility buffer) |
| One object is too loud for the room | Adjust that object's volume through Node Configuration, not global settings |
| Visitors seem overwhelmed by light and sound | Apply **Sensory Friendly** preset |
| An object in a noisy corner is hard to hear | Increase only that object's volume through Node Configuration |
| Gallery is quiet and you want a calm atmosphere | Set quiet hours or apply Sensory Friendly preset temporarily |

Use these controls as needed during operating hours. Changes apply immediately and persist until changed again.
