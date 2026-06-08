# EchoTrace Documentation Index

Use this guide to find the right documentation for your needs. Each document is written for a specific audience and describes what you will do, step by step. If you are not sure where to start, look at the Quick Links section below or check which role matches your work with the exhibit.

## For Museum Staff (Daily Operations)

These documents cover the tasks you will do each day while running the exhibit for visitors. They assume you know how to use a web browser and follow instructions but do not require any technical background.

- **[Operator Cheat Sheet](operator_cheat_sheet.md)**: Quick reference card for opening the exhibit each morning, handling common issues during gallery hours, and performing routine tasks like renaming objects or changing story content. Keep this handy while working in the gallery.

- **[Admin Playbook](admin_playbook.md)**: Complete guide to daily start-up routines, troubleshooting common problems, managing accessibility settings, maintenance schedules, backup procedures, and security notes for running an exhibition day-to-day. Use this when you need detailed instructions or are dealing with a problem that is not covered by the cheat sheet.

## For Tech Leads (Setup & Maintenance)

These documents cover hardware assembly, software configuration, and content creation tasks. They assume you can follow technical steps but explain every term and command so staff without coding experience can complete them.

- **[Hardware Setup Guide](hardware_setup.md)**: Wiring diagrams, component list (bill of materials), physical installation steps, and software configuration for both hub and node Raspberry Pis. Start here when assembling hardware from scratch or replacing a failed node. The guide walks you through each connection and configuration file change with clear explanations.

- **[Content Pack Authoring Guide](content_pack_guide.md)**: Step-by-step instructions for building a new story pack from scratch: directory layout, YAML metadata structure, audio and transcript authoring tips, naming conventions, and safe deployment workflow. Written for non-programmers who need to create or edit exhibition content without touching any code.

## For Evaluators (Research & Metrics)

These documents explain what data the system collects and why it is designed that way. They are useful for project partners, researchers, and staff preparing evaluation reports between exhibitions.

- **[Evaluation Metrics](evaluation_metrics.md)**: Explains what data the system collects (heartbeat events, fragment triggers, narrative unlocks), how the dashboard summarizes engagement, privacy safeguards, and recommended practices for formative assessment of visitor behavior. No personally identifiable information is collected at any point.

- **[Interpretive Design](interpretive_design.md)**: The learning theory behind EchoTrace: constructivism, embodied cognition, collaborative discovery, and the visitor journey from approach to reflection. Useful for understanding why the system is designed the way it is and how to explain its value to stakeholders.

## For Developers (Architecture & Accessibility)

These documents are for contributors who will modify the codebase or need a technical reference for system behavior. They include diagrams, configuration details, and implementation notes.

- **[System Architecture](architecture.mmd)**: Mermaid diagram showing how hub services, the MQTT broker, and node devices communicate with each other. The companion SVG file (`architecture.svg`) provides a rendered version you can view in any browser or image viewer.

- **[Accessibility Guide](accessibility_guide.md)**: Explains global settings (captions, high contrast, sensory-friendly mode, quiet hours), presets for different visitor needs, per-node overrides, and how transcripts and QR codes work with the accessibility system. Written for both staff who configure accessibility during gallery hours and developers who extend these features.

## Quick Links

Common tasks you may need to complete quickly. Each link goes directly to the relevant guide.

- **Getting Started**: [Admin Playbook](admin_playbook.md): Daily start-up checklist, status monitoring, and troubleshooting for opening the exhibit each morning.

- **Installing Hardware**: [Hardware Setup Guide](hardware_setup.md): Wiring diagrams, component list, physical installation steps, and software configuration for hub and node Raspberry Pis.

- **Adding New Stories**: [Content Pack Authoring Guide](content_pack_guide.md): Creating a new content pack from scratch: directory layout, metadata structure, audio and transcript authoring, and safe deployment workflow.

- **Configuring Accessibility**: [Accessibility Guide](accessibility_guide.md): Presets for different visitor needs, per-node overrides, quiet hours, and sensory-friendly modes.

- **Understanding the System**: [System Architecture](architecture.mmd): Diagram of how all system components communicate with each other.

- **Evaluation & Research**: [Evaluation Metrics](evaluation_metrics.md): What data is collected, privacy safeguards, and recommended evaluation practices for formative assessment.
