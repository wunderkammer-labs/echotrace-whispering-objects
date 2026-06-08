# EchoTrace Documentation Index

Use this guide to find the right documentation for your needs. Each document is organized by task, not by audience. Audience notes tell you who each guide is written for so you can skip ahead if something is too technical or too basic.

## First-Time Readers

If you're new to EchoTrace, read these three documents in order:

1. **[Getting Started](getting_started.md)**: Set up hardware and get the system running (~30–60 minutes).
2. **[Operations Guide](operations.md)**: Daily routines, troubleshooting during gallery hours, closing procedures, and accessibility management.
3. **[Content & Settings](content_and_settings.md)**: Creating story packs and configuring accessibility settings for your exhibit.

After reading those, use the rest of this index as a reference for specific tasks.

## Getting Started

**[Getting Started](getting_started.md)**: Quick checklist for first-time setup. Power on the hub, connect nodes, open the dashboard, and run your first exhibit. Takes about 15 minutes if hardware is already assembled.
*Audience: All three groups. Museum staff should read this first.*

## Running the Exhibit Daily

**[Operator Cheat Sheet](operator_cheat_sheet.md)**: Condensed version of the Operations Guide for quick reference while working in the gallery. Covers opening the exhibit, handling common issues during gallery hours, and routine tasks like renaming objects or changing story content. Keep this handy while working in the gallery.
*Audience: Museum staff (Group 1). Tech staff may also find it useful as a quick reminder.*

**[Operations Guide](operations.md)**: Full guide to daily start-up routines, accessibility management, closing procedures, and troubleshooting during gallery hours. The operator cheat sheet is a condensed subset of this document.
*Audience: Museum staff (Group 1). Tech staff should read this too for context on how their work affects daily operations.*

**[Maintenance Guide](maintenance.md)**: Log management, backups, system updates, hardware checks, security notes, and procedures for extended closures. These are not daily tasks: most happen weekly, monthly, or quarterly.
*Audience: Tech staff (Group 2). Museum staff should know this exists but do not need to read it in detail.*

## Setting Up Hardware and Content

**[Hardware Setup Guide](hardware_setup.md)**: Wiring diagrams, component list (bill of materials), physical installation steps, and software configuration for hub and node Raspberry Pis. Start here when assembling hardware from scratch or replacing a failed node.
*Audience: Tech staff (Group 2). Museum staff who want to understand the physical setup can read the first few sections.*

**[Content & Settings Guide](content_and_settings.md)**: How to create story packs, manage audio files, write transcripts, configure accessibility presets, and set up visitor cards with QR codes. Covers everything from basic content authoring to advanced settings like mystery object unlock thresholds.
*Audience: All three groups. Museum staff should focus on the "Creating a Story Pack" section. Tech staff should read the full guide.*

## Troubleshooting

**[Troubleshooting Guide](troubleshooting.md)**: Common problems organized by category (Docker, network, hardware, content, dashboard) with step-by-step fixes. Use this when something goes wrong and you need to find a solution quickly.
*Audience: All three groups. Museum staff should start here for common issues; tech staff will use it more extensively.*

**[FAQ](faq.md)**: Answers to frequently asked questions about setup, operation, maintenance, and content. Organized by topic rather than chronologically so you can jump to what you need.
*Audience: All three groups.*

## For Developers Contributing Code

**[Developer Guide](developer_guide.md)**: Local development setup, MQTT topic reference, code structure deep dive, testing guidelines, and how to extend features. Written for people who will modify the codebase or build on top of EchoTrace.
*Audience: Developers (Group 3). Not relevant for museum staff or tech-only roles.*

**[System Architecture](architecture.md)**: Diagram of hub services, MQTT broker, node device communication, content packs, and analytics storage. Explains how all components fit together and what happens when a piece fails.
*Audience: Developers (Group 3). Tech staff may find it useful for understanding system behavior during troubleshooting.*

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
