# Changelog

All notable changes to EchoTrace are documented here. Changes are grouped by how they affect different users.

## Unreleased

### New Features

- **Node Configuration form in the dashboard**: Staff can now edit object settings directly from the browser instead of needing SSH access. The Object Status page includes a form where you can adjust GPIO pins, proximity thresholds, audio volume, and accessibility settings for each node. All fields are validated before changes are sent to the device.

### Improvements

- **More reliable system health reporting**: Fixed a bug where the dashboard sometimes showed objects as healthy when they were actually offline or restarting. The system now correctly tracks which nodes are truly connected.
- **Better error messages for staff**: Technical errors that previously showed raw code messages now display plain-language explanations. For example, timeout errors say "The object is not responding. Move closer or check if it is powered on." instead of showing technical details.
- **Safer configuration saves**: When the dashboard tries to save a node's settings, a failed write no longer corrupts the previous working configuration. The last known-good settings are preserved automatically.
- **Improved content pack validation**: The dashboard now returns clear error messages when staff try to activate an unknown or malformed content pack, instead of failing silently.

### For Developers

- Code has been reorganized to reduce duplication and make future changes easier to maintain.
- Additional tests have been added for system health tracking, configuration persistence, and content pack validation.

---

## How to Read This Changelog

This changelog is organized so that different readers can find what matters to them:

- **New Features**: Major additions that change how the system works or introduce new capabilities
- **Improvements**: Fixes and refinements to existing features that make the system more reliable or easier to use
- **For Developers**: Technical changes that affect code contributors but not daily operators

If you are a museum staff member, focus on New Features and Improvements. If you are a developer contributing code, see the For Developers section for technical changes that affect how you build or test the system.
