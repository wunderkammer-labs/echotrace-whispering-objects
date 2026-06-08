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

- **[System Architecture](architecture.mmd)**: Detailed explanation of how EchoTrace is built, including hub services, MQTT messaging, node devices, content packs, and analytics storage. Includes a visual diagram showing how all components communicate with each other.

- **[Accessibility Guide](accessibility_guide.md)**: Explains global settings (captions, high contrast, sensory-friendly mode, quiet hours), presets for different visitor needs, per-node overrides, and how transcripts and QR codes work with the accessibility system. Written for both staff who configure accessibility during gallery hours and developers who extend these features.

## Glossary of Technical Terms

This glossary defines technical terms used throughout the EchoTrace documentation. If you encounter a term here that is not explained, please let us know so we can add it.

- **API (Application Programming Interface)**: A way for different software programs to talk to each other. In EchoTrace, the dashboard uses an API to send commands to node devices and receive data from them.

- **Broker (MQTT Broker / Mosquitto)**: A program that receives messages from one device and delivers them to the correct recipient. Think of it like a postal sorting office for your exhibit's messages. In EchoTrace, Mosquitto is the broker that routes all communication between the dashboard and node devices.

- **Container (Docker Container)**: A lightweight, self-contained package that includes everything a program needs to run. Containers keep software separate from the rest of the computer's operating system, making updates simpler and reducing conflicts. The EchoTrace dashboard runs inside a Docker container.

- **CSV (Comma-Separated Values)**: A simple file format for storing data in rows and columns, similar to a spreadsheet. EchoTrace stores visitor interaction logs as CSV files on the hub.

- **Dashboard**: The web-based control panel that museum staff use to manage the exhibit. It runs in a browser at `http://<hub-ip>:8080/` and provides access to all management features including setup, daily checks, accessibility settings, content changes, and analytics.

- **Docker**: A tool that packages software into containers. Docker makes it easier to install, update, and run applications consistently across different computers. EchoTrace uses Docker for the hub but not for nodes (nodes need direct hardware access).

- **GPIO (General Purpose Input/Output)**: Physical pins on a Raspberry Pi that can read signals from sensors or control devices like LEDs and motors. Each pin has a number (like GPIO18) that identifies it in software configuration files.

- **I2C**: A communication protocol that allows the Raspberry Pi to talk to certain hardware components, such as the VL53L1X distance sensor, using just two wires (SDA for data and SCL for clock). I2C must be enabled in the Pi's settings before sensors can work.

- **IP Address**: A unique number assigned to each device on a network, like `192.168.1.42`. It is how devices find each other on the local network. You will need your hub's IP address to access the dashboard from another computer.

- **Local Network**: The private network that connects all your EchoTrace devices (hub and nodes) within a single building or space. EchoTrace runs entirely on the local network and does not require internet access during normal operation.

- **MQTT (Message Queuing Telemetry Transport)**: A lightweight messaging protocol designed for connecting devices with limited resources. MQTT is commonly used in Internet of Things applications. In EchoTrace, it carries all communication between the dashboard and node devices.

- **Node**: One of the five Raspberry Pi devices placed near exhibit objects in the gallery. Each node detects visitors, plays audio, controls an LED, and communicates with the hub through MQTT. There are four whisper nodes and one mystery node.

- **PWM (Pulse Width Modulation)**: A technique for controlling the brightness of an LED or speed of a motor by rapidly turning power on and off. PWM-capable GPIO pins allow smooth dimming rather than just on/off control. The LED on each node uses PWM to brighten as visitors approach.

- **Raspberry Pi OS Lite**: A lightweight version of the operating system for Raspberry Pi that does not include a graphical desktop environment. It is used on EchoTrace devices because they do not need a mouse or window interface, only command-line access.

- **SSH (Secure Shell)**: A protocol that lets you connect to and control a remote computer over a network. You will use SSH to configure Raspberry Pis from another computer instead of connecting a monitor and keyboard directly to each Pi.

- **Systemd**: A system manager on Linux that controls which programs start when the computer boots up. EchoTrace uses systemd services so that node applications start automatically after a reboot without any manual intervention.

- **Time-of-Flight Sensor (VL53L1X)**: A small sensor that measures distance by timing how long it takes light to bounce off an object and return. In EchoTrace, this sensor detects when a visitor approaches an exhibit object and triggers the appropriate response.

- **Virtual Environment (.venv)**: An isolated Python environment that keeps project dependencies separate from other software on the computer. Each EchoTrace node uses its own virtual environment so that different projects do not interfere with each other.

- **YAML**: A human-readable file format used for configuration files and metadata in EchoTrace. Content pack definitions, node settings, and accessibility profiles are all stored as YAML files because they are easy to read and edit without specialized tools.

## Quick Links

Common tasks you may need to complete quickly. Each link goes directly to the relevant guide.

- **Getting Started**: [Admin Playbook](admin_playbook.md): Daily start-up checklist, status monitoring, and troubleshooting for opening the exhibit each morning.

- **Installing Hardware**: [Hardware Setup Guide](hardware_setup.md): Wiring diagrams, component list, physical installation steps, and software configuration for hub and node Raspberry Pis.

- **Adding New Stories**: [Content Pack Authoring Guide](content_pack_guide.md): Creating a new content pack from scratch: directory layout, metadata structure, audio and transcript authoring, and safe deployment workflow.

- **Configuring Accessibility**: [Accessibility Guide](accessibility_guide.md): Presets for different visitor needs, per-node overrides, quiet hours, and sensory-friendly modes.

- **Understanding the System**: [System Architecture](architecture.mmd): Detailed explanation of how all system components communicate with each other, including a visual diagram.

- **Evaluation & Research**: [Evaluation Metrics](evaluation_metrics.md): What data is collected, privacy safeguards, and recommended evaluation practices for formative assessment.
