# Accessibility Guide

This guide covers the accessibility controls available in EchoTrace. All settings can be adjusted during open hours through the dashboard's **Support Visitors** page.

## Principles

- **Multiple ways to experience each story**: Every fragment can be accessed through audio, optional haptic feedback (vibration), LED light cues, and QR-linked transcripts. If a visitor cannot hear the audio, they can read the transcript or feel the vibration.
- **Adjustable at any time**: Staff can change global settings for the whole gallery or adjust individual objects during open hours based on visitor needs.
- **No tracking of individuals**: Settings only affect what the exhibit outputs. The system does not create user accounts, record who approached which object, or store any personal information.

## Global Settings

Access these controls through the dashboard's **Support Visitors** page:

- **Captions**: Flags transcript availability in the UI so staff know which objects have text support available. QR codes remain active regardless of this setting.
- **High contrast**: Applies a high-contrast visual theme to the dashboard interface itself, making it easier for staff with low vision to navigate the controls.
- **Sensory-friendly mode**: Lowers default audio volume across all nodes, slows playback pacing, and reduces LED brightness. Use this preset when you expect visitors who may be sensitive to loud sounds or bright lights.
- **Safety limiter**: Caps the maximum volume any node can output. This prevents accidental volume spikes even if a content pack includes unusually loud audio files.
- **Mobility buffer**: Adds extra time (in milliseconds) before an object triggers after a visitor approaches. Increase this for visitors who move more slowly or need additional time to respond. The default is 800 ms; presets may adjust this higher.
- **Quiet hours**: Sets a time range (for example, 18:00 to 09:00) during which LEDs dim and audio volume decreases. Use this for after-hours tours, meditation sessions, or rest periods in the gallery.

## Presets

Presets combine several settings into one click so staff can quickly adapt the exhibit for different visitor groups:

- **Hard of Hearing**: Enables captions with an emphasized safety limiter to ensure audio is clear without being overwhelming.
- **Low Vision**: Turns on high contrast mode and enables captions, providing both visual and text-based support.
- **Sensory Friendly**: Applies stricter volume limits, reduces LED intensity, and slows playback pacing for visitors who are sensitive to sensory input.
- **Mobility Aware**: Increases the mobility buffer to 1000 ms across all nodes, giving visitors more time before objects trigger.

Presets can be combined with manual adjustments. Applying a preset updates the settings file on the hub and pushes the new configuration to each node immediately. Changes take effect within seconds.

## Per-Node Overrides

When one object needs different handling than the rest of the gallery (for example, an object in a noisy corner that needs higher volume), staff can adjust individual settings through **Object Status** > Node Configuration form:

- **Visual pulse**: Makes the LED blink during playback instead of glowing steadily. Can be useful for drawing attention to objects that visitors tend to overlook.
- **Proximity glow**: Toggles ambient LED glow when no visitor is present. Turn this off in areas where constant light would be distracting.
- **Mobility buffer (ms)**: Extra delay before playback triggers, from 0 to 60,000 milliseconds. Increase for visitors who need more time between approaching and the object responding.
- **Repeat**: Number of automatic replays after the initial playthrough, from 0 (play once) to 2 (play three times total). Useful for objects where visitors may miss the first playback.
- **Pace**: Playback speed from 0.85 (slower, clearer speech) to 1.15 (faster). This applies directly to WAV audio files; other formats use their default speed.
- **Safety limiter**: Enable or relax the volume cap for this specific node. Useful if one object is consistently quieter or louder than others in the gallery.
- **Volume**: Per-node volume cap from 0.0 (silent) to 1.0 (full volume). Use when a single object needs adjustment without changing the rest of the gallery.

Overrides are saved automatically and persist across reboots. They deploy instantly through the local network, so changes take effect within seconds on the target node.

## Transcripts & QR Codes

Each transcript is an HTML page that includes:
- A short contextual paragraph introducing the story fragment
- The full text of what the audio says
- A reflective prompt encouraging visitors to think about what they heard
- An accessibility note explaining how the content can be experienced in different ways

Print QR codes near each object at a reachable height (approximately 48 inches from the floor, or adjusted for wheelchair access). For tactile labels, consider adding braille or large-print text indicating that audio and transcripts are available nearby.

## Haptics & Sensory Management

- Haptic feedback (vibration) is enabled by default but can be disabled on individual nodes through the Node Configuration form
- Sensory-friendly mode automatically reduces LED intensity and audio volume across all nodes, benefiting visitors with sensory processing differences
- Quiet hours bring the entire installation into a calm state suitable for meditation sessions, after-hours tours, or rest periods

## Quick Reference: When to Use Which Setting

| Situation | Recommended Action |
|-----------|-------------------|
| A school group is visiting today | Apply **School Group** preset (hard of hearing + mobility buffer) |
| One object is too loud for the room | Adjust that object's volume through Node Configuration, not global settings |
| Visitors seem overwhelmed by light and sound | Apply **Sensory Friendly** preset |
| An object in a noisy corner is hard to hear | Increase only that object's volume through Node Configuration |
| Gallery is quiet and you want a calm atmosphere | Set quiet hours or apply Sensory Friendly preset temporarily |

Use these controls as needed during operating hours. Changes apply immediately and persist until changed again.
