# Getting Started with EchoTrace

This guide walks you through setting up EchoTrace for the first time. If your Raspberry Pis are still in their boxes, follow every step below in order. If some hardware is already assembled, skip to the section that matches where you are.

The full installation takes about 30–60 minutes depending on how much wiring and configuration you need to do. You will need a keyboard, mouse, monitor for initial setup (or another computer on the same network), and an internet connection for the first run only.

## What You Need Before Starting

1. One hub Raspberry Pi and five node Raspberry Pis
2. One microSD card for each Raspberry Pi
3. A local network that all devices can join (Wi-Fi or wired Ethernet)
4. Power supplies, speakers, sensors, and LEDs connected according to [Hardware Setup](hardware_setup.md)
5. A keyboard, mouse, and monitor for initial setup, or another computer on the same local network
6. Administrator username and password you want to use for the dashboard

If any of these items are missing, stop here and gather them before continuing.

## Step 1: Flash Raspberry Pi OS onto Each Device

You need to install an operating system on every microSD card before any of the Pis will boot.

1. On a separate computer (not one of the Pis), download the [Raspberry Pi Imager tool](https://www.raspberrypi.com/software/) and install it.
2. Insert a microSD card into your computer using an SD card reader or adapter.
3. Open Raspberry Pi Imager and select **Choose OS** → **Raspberry Pi OS (other)** → **Raspberry Pi OS Lite (64-bit)**. This is the lightweight version without a graphical desktop: it is all you need for EchoTrace.
4. Click **Choose Storage** and select your microSD card. Be careful to pick the right drive: this will erase everything on the card.
5. Before clicking Write, click the gear icon (Settings) in the bottom-left corner of Raspberry Pi Imager and enable these options:
   - **Enable SSH**: Check "Use password authentication" and set a password you will remember. This lets you connect to the Pi from another computer later.
   - **Configure wireless LAN** (optional): If your museum uses Wi-Fi, enter your network SSID and password here so the Pi connects automatically when powered on.
6. Click **Write** and wait for the process to complete. Remove the card when done.
7. Repeat for all six microSD cards (one hub + five nodes).

## Step 2: Boot Each Raspberry Pi

1. Insert a flashed microSD card into a Raspberry Pi.
2. Connect power, network cable (or Wi-Fi if configured), and: for initial setup only: a keyboard and monitor to the Pi.
3. Power on the Pi and wait about one minute for it to boot.
4. Note its IP address by running:
   ```
   hostname -I
   ```
   Write this down somewhere safe. You will need it later to access the dashboard or SSH into the device.
5. Repeat for all six devices (hub first, then nodes one at a time).

## Step 3: Set Up the Hub with Docker Compose

The hub runs inside Docker containers. This is the central computer that manages everything: the dashboard, message broker, and communication with all five node devices.

1. SSH into the hub Pi from another computer on the same network:
   ```
   ssh <username>@<hub-ip-address>
   ```
   Replace `<username>` with your Pi's username (usually `pi`) and `<hub-ip-address>` with the IP you noted in Step 2.

2. Install Docker and Docker Compose:
   ```
   sudo apt update
   sudo apt install -y docker.io docker-compose-plugin
   sudo usermod -aG docker $USER
   ```
   After running those commands, disconnect and reconnect to your SSH session (or reboot the Pi) for the Docker group change to take effect. Verify it worked by running `docker compose version`: it should print a version number without errors.

3. Clone this repository onto the hub:
   ```
   cd /opt
   sudo git clone https://github.com/wunderkammer-labs/echotrace-whispering-objects.git echotrace
   sudo chown -R "$USER":"$USER" /opt/echotrace
   cd /opt/echotrace
   ```

4. Create the environment file and set your admin credentials:
   ```
   cp .env.example .env
   nano .env
   ```
   Replace `ECHOTRACE_ADMIN_USER` and `ECHOTRACE_ADMIN_PASS` with your own username and password. Save and exit (in nano, press Ctrl+O to save, Enter to confirm, then Ctrl+X to exit).

5. Start the hub containers:
   ```
   docker compose up -d
   ```
   On the first run, Docker will download container images from the internet. This may take several minutes depending on your connection speed. Subsequent runs are much faster because the images are already cached locally.

6. Verify everything is running:
   ```
   docker compose ps
   curl http://localhost:8080/health
   ```
   `docker compose ps` should list both the hub and mosquitto containers with a status of "healthy" or "up". The health check command should return a response without errors. If it hangs or returns an error, wait another 30 seconds and try again: Docker containers can take a moment to fully start up.

7. Open the dashboard at `http://<hub-ip>:8080/` in a browser on any device on the same network and sign in with the admin credentials you set in `.env`.

## Step 4: Provision Each Node

Each node runs directly on Raspberry Pi OS (not inside Docker) because it needs direct access to GPIO pins and I2C bus for hardware control. Use the automated provisioning script to set up each node in one step.

1. SSH into a node Pi from another computer on the same network:
   ```
   ssh <username>@<node-ip-address>
   ```

2. Clone this repository onto the node (or copy it from a USB drive if your museum has no internet access):
   ```
   sudo git clone https://github.com/wunderkammer-labs/echotrace-whispering-objects.git /opt/echotrace-provision
   ```

3. Run the provisioning script interactively:
   ```
   sudo bash /opt/echotrace-provision/scripts/provision-node.sh
   ```
   The script will prompt you for:
   - **Node ID**: A unique identifier for this object (e.g., `object1`, `mystery-chapter`)
   - **MQTT Broker address**: The hub's LAN IP: find it with `hostname -I` on the hub Pi
   - **LED GPIO pin**: Must be a PWM-capable pin (default is 18)
   - **Haptic motor GPIO pin**: Set to `none` if no haptic motor is installed

4. After provisioning completes, verify the service is running:
   ```
   sudo systemctl status echotrace-node
   ```

5. Repeat for each of the five nodes. Prepare one node at a time: do not try to configure all five simultaneously.

## Step 5: Load Exhibit Content

Content packs are placed on the hub host filesystem under `content-packs/`. The Docker container reads these files directly from that folder without copying them inside the image.

1. Add content packs under `content-packs/` on the hub (the host filesystem). You can copy a pack from another computer using SCP or by placing files on a USB drive connected to the Pi.
2. Confirm each pack contains:
   - `pack.yaml`: metadata file that defines nodes, roles, and languages
   - Audio files for each assigned node (MP3 or WAV format)
   - Transcript HTML files for each assigned node and language
3. Open **Change Story** in the dashboard and activate the pack.
4. Review the validation checklist shown by the dashboard. If files are missing, correct the pack before opening the exhibit.

## Step 6: Complete Staff-Facing Setup

1. Open **Set Up Exhibit** and assign friendly names that match gallery labels.
2. Open **Open Exhibit** and run sound and light tests for every object.
3. Open **Support Visitors** and save the default preset for the exhibition.
4. Open **Print Visitor Cards** and print updated visitor cards or transcript links.
5. Open **Fix an Issue** and make sure no red issues remain.

At this point, the system should be ready for daily operation by museum staff. If anything looks wrong, open **Fix an Issue** first: it surfaces the most relevant next steps based on what the system detects.

## What Comes Next

- **[Operator Cheat Sheet](operator_cheat_sheet.md)**: Condensed version of the daily routine for quick reference while working in the gallery.
- **[Operations Guide](operations.md)**: Full daily routines, troubleshooting during gallery hours, closing procedures, and accessibility management. The operator cheat sheet is a condensed subset of this guide.
- **[Maintenance Guide](maintenance.md)**: Weekly, monthly, and quarterly maintenance tasks (logs, backups, updates).
- If you are setting up hardware or creating content packs, see [Hardware Setup](hardware_setup.md) and [Content & Settings](content_and_settings.md).

## Common Problems During Setup

**Docker fails with a permission error.** You may need to log out and back in after installing Docker, or run `sudo usermod -aG docker $USER` and then reconnect to your SSH session.

**The dashboard does not load at `http://<hub-ip>:8080/`.** Wait up to two minutes after running `docker compose up`. The first time Docker needs to download images, which takes longer. If it still does not load, run `docker compose ps` to check that both the hub and mosquitto containers show as healthy or up.

**Nodes do not appear in the dashboard.** Confirm that all Raspberry Pis are on the same local network. Check that the `broker_host` value in each node's configuration file matches the hub's IP address (find it with `hostname -I` on the hub).

**No story pack appears when I open Change Story.** Make sure you placed a content pack folder inside `content-packs/` on the hub's host filesystem (not inside a container). The folder must contain a valid `pack.yaml` file.
