<img src="echotrace_logo.svg" alt="echotrace logo" width="400">

# echotrace: Whispering Objects

**Jump to:** [Features](#features) · [Visitor Experience](#visitor-experience) · [Learning Goals](#learning-goals) · [Hardware](#hardware-requirements) · [Software](#software-requirements) · [Install Guide](#install-guide) · [Screenshots](#screenshots) · [Stories and Languages](#stories-and-languages) · [Accessibility](#accessibility) · [Reports and Privacy](#reports-and-privacy) · [Installation Problems](#common-installation-problems) · [Contributing](#contributing) · [License](#license)

echotrace is an interactive storytelling audio layer for museums, galleries, and cultural heritage sites. It turns museum objects into whispering narrators. Each object holds one piece of a larger story and whispers it to visitors who come close. Visitors move from object to object to gather the pieces. When they have heard enough, a final object, the Mystery Object, gives them the conclusion.

Visitors who want to take part carry a small token. Whispering objects notice the token as a visitor approaches. A faint murmur becomes words as the visitor leans in, and the whisper plays clearly once they are close. At the end, the visitor places the token inside the Mystery Object and listens privately. If they have heard enough whispers, they hear the conclusion. If not, they hear a prompt that sends them back into the museum space. Visitors without a token walk through an ordinary, quiet gallery.

Staff run echotrace from a dashboard in a web browser on a computer or tablet already on the museum's network. They write the story, open and close the exhibit each day, check tokens in and out at the desk, fix problems, and read reports. Everything runs on a Raspberry Pi that connects to the museum's own network.

## Features

- **A hub, whispering objects, and a Mystery Object**  
  A Raspberry Pi, the hub, runs the platform and coordinates the exhibit. A Raspberry Pi 4 is recommended, a Pi 5 also works, and a Pi 3 is enough for testing. Each whispering object has its own Raspberry Pi (designed for the Raspberry Pi Zero 2 W, though a Pi 3, 4, or 5 you already own also works) with a distance sensor, a speaker, and a light. The Mystery Object has a hidden reader for tokens and private audio. The parts talk to each other over **MQTT**, a common protocol that lets small devices pass short messages over a network. The hub runs Mosquitto, an open-source MQTT program, so this messaging stays on the museum's network.

- **Whispers that grow clear as you approach**  
  Each whispering object has three zones. From about 3 metres it murmurs softly and glows. Closer, words start to surface through the murmur. Within about 70 centimetres the whisper plays clearly from the start. Objects stay silent and dark when no token is near, so visitors who did not choose to take part are not drawn in. A whisper never restarts or talks over someone who is listening, and a visitor who steps back in hears it again from the start.

- **A light that shows what is happening**  
  While a whisper plays, the object's light holds a soft, steady glow. When the visitor has listened long enough for the whisper to count, the light shifts gently in colour and brightness. This tells hearing impaired visitors when a whisper is playing and when they have heard it.

- **Tokens and personal journeys**  
  Each token carries a **Bluetooth Low Energy (BLE) beacon**, a small battery-powered radio that broadcasts an anonymous ID, and an **NFC tag**, a sticker-sized chip that a reader can identify only when it is held very close. The hub remembers which whispers each token has heard, so every visitor follows their own journey, in any order, at their own pace. Tokens are never linked to a person.

- **A Mystery Object that keeps its secret**  
  The visitor places their token inside the Mystery Object, out of sight, and listens privately. People nearby cannot overhear the conclusion or learn it by watching. The museum decides how many whispers are "enough" and writes the prompts that send visitors back to the gallery.

- **Any number of languages**  
  A story can be offered in as many languages as the museum wants. Staff choose a visitor's language when they hand out a token. [New languages](SCREENSHOTS.md#adding-a-language) start as drafts in the echotrace hub dashboard and [stay hidden from visitors](SCREENSHOTS.md#publishing-a-language) until every whisper and transcript is in place.

- **Transcripts on visitors' own phones**  
  Every whisper, the conclusion, and every prompt has a [written transcript](SCREENSHOTS.md#a-transcript-page). Printed [visitor cards](SCREENSHOTS.md#a-visitor-card-side-by-side-layout) beside each object carry a QR code and a short link that open the transcript on the visitor's phone, with no phone app required. Perfect for visitors who are hearing impaired, are sensory hypersensitive, or just prefer to read instead of listen. [The Mystery Object's card](SCREENSHOTS.md#the-mystery-object-page) shows the words the visitor is hearing while their token is inside.

- **Stories written in the dashboard**  
  Staff [build and manage the story](SCREENSHOTS.md#story-1) in the echotrace hub dashboard in a browser, no separate app needed. Staff can test any object from the dashboard and [preview its transcript page](SCREENSHOTS.md#see-it-as-visitors-do) as visitors will see it.

- **Daily routines and plain-language issues**  
  [Open Exhibit](SCREENSHOTS.md#open-exhibit-all-ready) checks that everything is ready in the morning. [Close Exhibit](SCREENSHOTS.md#close-exhibit) ends the day and clears every token for tomorrow. [Issues](SCREENSHOTS.md#issues) appear in the dashboard, sorted by how urgent they are. **Fix now** for problems visitors notice today, **Check today** for problems that will grow if left, and reminders for housekeeping.

- **Reports without personal data**  
  [Reports](SCREENSHOTS.md#reports-1) show how many journeys started and finished, how long people listened, which objects are busiest, when the exhibit is busiest, and how reliable the hardware has been. Staff can [export a PDF report and the underlying data as a CSV file](SCREENSHOTS.md#exporting), a plain spreadsheet file.

- **High contrast dashboard**  
  Each staff member can switch the dashboard to a [high contrast theme](SCREENSHOTS.md#the-dashboard-in-high-contrast) from the menu under their name. The setting follows them to any device.

- **Updates and backups**  
  Administrators [update the hub and every object](SCREENSHOTS.md#updating-the-software) from the dashboard, either from GitHub or from a downloaded file. A [backup file](SCREENSHOTS.md#restoring-a-backup-on-a-new-hub) holds the whole exhibit and can rebuild it on a replacement hub.

## Visitor Experience

1. **Choosing to take part**  
   A visitor who wants the objects to whisper to them can choose to [check out a token](SCREENSHOTS.md#checking-out-a-token) at the desk. Nobody is drawn in without choosing.

2. **Being drawn in**  
   As the visitor approaches a whispering object, it begins to murmur and glow. The murmur becomes words as they lean in.

3. **Listening and exploring**  
   Close to the object, the visitor hears its whisper clearly. They look for the other whispering objects in any order and return as often as they like. Depending on the story, whispers may hold clues that point onward or be parts of a story to gather.

4. **The Mystery Object**  
   The visitor places their token inside [the Mystery Object](SCREENSHOTS.md#the-mystery-object-page) and leans in. If they have heard enough of the other objects, the conclusion to the story is whispered to them alone. If not, they hear a prompt that sends them back to the objects they missed.

5. **Leaving**  
   When the visitor is done they hand the token back in on the way out. Staff [check it in](SCREENSHOTS.md#checking-in-a-token), which clears its journey for the next visitor.

## Learning Goals

- **Constructivist learning through storytelling**  
  Visitors build understanding by gathering and connecting story fragments. Each interaction becomes an act of investigation, mirroring how learning in museums often happens through exploration and curiosity.

- **Embodied cognition and spatial learning**  
  Movement is part of how visitors make sense of information. The zones and the light and sound feedback connect motion, perception, and interpretation, showing how physical engagement supports learning.

- **Collaborative and social learning**  
  Each visitor's token records their own journey, so groups and families can compare what they heard, point each other to objects they missed, and talk through what the story means, reflecting how people learn through social interaction.

- **Inclusive and multimodal participation**  
  Sound, light, and text work together so visitors with different sensory or linguistic backgrounds can take part. Transcripts on the visitor's own phone, a light that shows playback, and stories in many languages follow Universal Design for Learning principles in a museum setting.

- **Reflection and metacognition**  
  The Mystery Object encourages visitors to think about how they formed meaning. Revisiting earlier fragments promotes awareness of their own interpretive process.

## Hardware Requirements

echotrace is designed around a hub and node model. A Raspberry Pi acts as the hub, where the echotrace platform is installed. A Raspberry Pi 4 is recommended, a Pi 5 also works, and a Pi 3 is enough for testing. Raspberry Pi Zero 2 W computers act as the nodes, one paired with each object. The parts below are the ones echotrace is designed around. They are recommendations, not the only choice. Each entry says what the part has to do, so you can use something else that does the same job.

**echotrace needs no soldering.** Every connection between a Raspberry Pi and a peripheral in the standard build is a plug, a socket, a screw terminal, or a hole in a solderless breadboard. Buy the parts with their pins already fitted, as described below, and you are good to go. People who are comfortable with soldering can build permanent wiring if they prefer, but nothing in the project requires it.

### The parts

- **Hub computer** - Runs the staff dashboard, keeps every token's journey, stores the story's audio and reports, and passes messages between the objects. It needs built-in Wi-Fi and Bluetooth, and at least 1 GB of memory. **Recommended:** a Raspberry Pi 4 Model B with 1 GB, bought as a kit with its case, power supply, and heatsinks. **Also works:** a Raspberry Pi 4 with more memory, or a Raspberry Pi 5. Neither is needed for a normal exhibit. A Raspberry Pi 3 Model B or B+ is enough for testing.

- **Whispering object computer, one per object** - Listens for nearby tokens over Bluetooth, reads the distance sensor, plays the whisper, and controls the light. It needs built-in Wi-Fi and Bluetooth, a 40-pin GPIO header with the pins already fitted, and more than one processor core so sound, sensing, and light do not interrupt each other. **Recommended:** a Raspberry Pi Zero 2 W "with headers" (sometimes sold as a Zero 2 WH). **Also works:** a Raspberry Pi 3, 4, or 5 you already own, as long as it has Wi-Fi, Bluetooth, and the header. Avoid the original Raspberry Pi Zero W, which has a single core and struggles with this work.

- **Distance sensor, one per whispering object** - Measures how close the nearest person is, which drives the two closer zones (words surfacing, then the clear whisper). Bluetooth handles the farthest zone. echotrace uses a **time-of-flight sensor**, which measures distance by timing how long a pulse of invisible light takes to bounce back. It needs to read at least 1.2 metres reliably and connect over **I2C**, a standard two-wire protocol that small sensors use to talk to a computer (the cable carries four wires, the two signal wires plus power and ground). **Recommended:** a VL53L1X breakout board with a STEMMA QT or Qwiic socket, connected with a plug-in cable that ends in four jumper sockets (for example SparkFun's flexible Qwiic cable with female jumpers), so no pins need soldering. **Also works:** another VL53L1X board with its pins already fitted, or the wider VL53L5CX if testing in your gallery shows the baseline sensor misses visitors.

- **Amplifier and speaker, one of each per whispering object** - The amplifier turns the computer's digital sound into a signal strong enough to drive a speaker. echotrace uses **I2S**, a standard protocol for sending digital audio from the computer's pins straight to an amplifier. **Recommended:** a MAX98357A I2S amplifier board, bought with its pins already fitted and a screw terminal for the speaker wires (some listings ship the pins loose, which would need soldering, so check the photos), and an enclosed 3 watt, 4 ohm speaker, whose small box does most of the work of making it sound good. **Also works:** a USB audio adapter with a separate amplifier, if you already own suitable audio equipment.

- **Light, one per whispering object** - Glows while the whisper plays and shifts colour and brightness when the whisper counts as heard. It needs separate red, green, and blue channels. **Recommended:** a diffused **common-cathode RGB LED**, a single light with red, green, and blue inside that share one ground wire, and three 220 ohm resistors, which limit the current so the LED is not damaged. The LED and resistors press into a solderless breadboard. **Also works:** another common-cathode RGB LED of similar size.

- **Solderless breadboard, one per whispering object** - A plastic board full of spring-loaded holes that holds the LED, its resistors, and the shared power connections without soldering. **Recommended:** a half-size solderless breadboard. A full-size one also works.

- **Jumper wires** - Short wires with a plug or socket on each end that connect the computer's pins to the breadboard and the amplifier. **Recommended:** female-to-male jumper wires for the breadboard and female-to-female for direct pin-to-pin links. Buy enough packs for every object.

- **Power supplies** - Every computer needs its own steady power. The supply must match the computer's power socket and give enough current. **Recommended:** the official Raspberry Pi 12.5 W micro-USB supply for each Zero 2 W, and the official USB-C supply for the Pi 4 (usually included in the kit). **Also works:** another good-quality supply with the same plug and at least the same rating. Cheap phone chargers often cause random restarts.

- **microSD cards, one per computer** - Hold each computer's operating system, the echotrace software, and its audio. **Recommended:** a 32 GB card from a known brand (SanDisk or similar), Class 10 or faster. Blank cards are fine, because you will write the echotrace image onto them.

- **Cases** - Protect each computer from dust, touch, and knocks. **Recommended:** the case in the Pi 4 kit for the hub, and a vented case such as the Waveshare PI-ZERO-CASE-B for each Zero 2 W. **Also works:** any case, or a housing built into the exhibit furniture, that leaves room for the cables and air to flow. Metal cases can weaken Wi-Fi and Bluetooth, so check reception with the case fitted. Housings for the sensor, speaker, and light are part of your exhibit design.

- **NFC reader for the Mystery Object** - Recognises a token the moment it is placed inside the Mystery Object, and is also used when registering new tokens. It needs to read NTAG213 tags and connect to the GPIO header. **Recommended:** the Waveshare PN532 NFC HAT, a board that presses straight onto the 40-pin header with no wiring. Set its two small switches to I2C. **Also works:** another PN532 reader that connects over I2C.

- **Private listening for the Mystery Object** - Lets the visitor hear the conclusion without anyone nearby overhearing. The final form (a handset, a listening horn, a cupped opening) is up to your exhibit design. **For now:** a pair of wired earbuds, which are used while the project is being built and tested. Never connect earbuds or headphones to a speaker amplifier's terminals.

- **USB audio adapter and OTG cable** - A Zero 2 W has no headphone socket, so the Mystery Object needs a small USB audio adapter for its earbuds and a **micro-USB OTG cable**, a short adapter that lets the Zero 2 W's small USB socket accept a full-size USB plug.

- **Visitor tokens** - Each token is a BLE beacon and an NFC tag joined together in whatever shape suits your story, such as a stone, a key, a coin, or a card. The beacon lets whispering objects notice the visitor. The tag lets the Mystery Object recognise the token exactly when it is placed inside. **Recommended:** a Blue Charm BC011 beacon (it comes with its battery, case, and mounting tape) plus an NTAG213 NFC button tag. **Also works:** any beacon that broadcasts one of the common formats (iBeacon, Eddystone, or AltBeacon), from any maker, mixed freely, and any NTAG213 tag that fits your token. Beacons that also report their battery level (called Eddystone-TLM) let staff see low batteries before a token goes out. This is helpful but not required. Plan on losing a few tokens.

- **Museum Wi-Fi** - The hub, every object, and the staff devices join the same network. Visitors' phones must join that same network to open [transcripts](SCREENSHOTS.md#a-transcript-page). See **Visitor Wi-Fi** in [Before you start](#before-you-start). Because the objects use Bluetooth and Wi-Fi together, check the signal where each object will stand. No dedicated router is needed.

- **Staff computer or tablet** - Any computer or tablet with a current web browser that can join the museum's network. Staff do not install any software on it.

- **A computer to prepare the microSD cards** - Any Windows, macOS, or Linux computer you can install a program on. You use it once per card.

- **Two USB sticks** - One carries the hub's security certificate to each staff computer and tablet (install step 9). The other holds the hub's recovery file, which lets a replacement hub take over if the hub ever fails (install step 12). Any small, empty sticks formatted as FAT32 or exFAT work, which is how most sticks are sold. Label them and store the recovery stick somewhere locked.

- **microSD card readers** - One lets the preparation computer write to the cards. Many laptops have a slot. If yours does not, a USB card reader costs a few dollars. You also need a second USB card reader at the hub during step 13 so the hub can prepare each object card.

- **USB keyboard, screen and screen cable for the hub** - Needed only during step 13 to prepare object cards at the hub. Use a cable that matches your hub's HDMI socket, for example micro-HDMI on a Raspberry Pi 4 or 5 and standard HDMI on a Raspberry Pi 3. If you don't have them, borrow them for an hour. Any USB keyboard and any TV or monitor with an HDMI socket will do.

- **Small screwdriver** - A small flat-blade screwdriver for the amplifier's speaker terminals.

## Software Requirements

- **On the Raspberry Pis:** nothing to install by hand. Each card gets a ready-made echotrace image, a single file that contains Raspberry Pi OS Lite (the Raspberry Pi's own operating system, without a desktop) and the echotrace software, already set up. There is one image for the hub and one for the objects, published with each release.
- **On the computer that prepares the cards:** [Raspberry Pi Imager](https://www.raspberrypi.com/software/), the free program from Raspberry Pi for writing images onto microSD cards.
- **On staff computers and tablets:** a current web browser such as Chrome, Edge, Firefox, or Safari. Each device trusts the hub's security certificate once (see the install guide).
- **On visitors' phones:** nothing. Transcripts open in the phone's own browser from the [QR code on the visitor card](SCREENSHOTS.md#a-visitor-card-side-by-side-layout).
- **Internet:** not needed while the exhibit runs. The hub uses it only to check for and download updates, and updates can be loaded from a file instead.

For IT staff, the hub runs the dashboard, the coordination service, a SQLite database, and the Mosquitto MQTT broker as system services. Messages between the hub and the objects are encrypted, and each object has its own credentials. Staff pages are served over HTTPS at `https://echotrace.local` using a certificate authority created for each installation. [Visitor transcript pages](SCREENSHOTS.md#a-transcript-page) are served over plain HTTP at `http://echotrace.local`, so visitors' phones need no certificate. Those pages hold only public story content.

## Install Guide

This guide takes you from parts on a table to a running exhibit with every object connected. It covers installation only. For the everyday routine once it is installed, see [Running the Exhibit](#running-the-exhibit). The [screenshots](SCREENSHOTS.md) show [writing a story](SCREENSHOTS.md#story-1), [registering tokens](SCREENSHOTS.md#registering-tokens) and [printing visitor cards](SCREENSHOTS.md#visitor-cards).

Work through the steps in order. Each one says why it matters, what to do, and how to tell it worked.

Already downloaded the setup ZIP? Unzip it, open `START HERE.txt`, and follow the included `INSTALL.md`. It is the copy of this guide that ships with your images. If your download has no `INSTALL.md`, it is an older package. Get a setup ZIP that includes it before starting. The original `0.1.0-alpha.1` package also predates the card preparation and recovery fixes described here.

### Before you start

**Network check**

The hub, every object, and every staff device must be on the same museum network. They must be able to reach each other.

If you have an IT staff member, you can ask them to check these points. If you don't have IT help on premises, here is what you do:

- Connect staff devices to the same Wi-Fi network as the hub. If the hub is on your staff network, staff devices go on the staff network, not a guest network or a devices-only network.
- Make sure Wi-Fi reaches the places where the hub and objects will stand. Objects use Wi-Fi; the hub can use Wi-Fi or a network cable.
- Check that only one device on the network is called `echotrace`.
- If `echotrace.local` does not open, ask your network provider or router support to allow local name discovery. This is often called mDNS or Bonjour.

**Visitor Wi-Fi**

Visitors read transcripts on their own phones, and a phone can open them only when it is on the same Wi-Fi network as the hub. Visitor cards print the name of that network, and you set it in the dashboard in step 18.

Visitor cards do not print the Wi-Fi password. If the network has a password, visitors need it too. Put it on a sign at the desk or near the objects, or ask staff to give it out with the tokens. If you would rather not share your staff Wi-Fi password, see the next paragraph.

If your museum gives visitors a separate guest Wi-Fi network, transcripts will not open on it, because guest networks keep phones away from other devices. If you want visitors to stay on the guest network, ask whoever runs your network to put the hub on the guest network too. Staff devices then join the guest network as well, because they must always be on the same network as the hub. Everything else in echotrace works without transcripts.

**USB sticks**

You need two empty USB sticks formatted as FAT32 or exFAT. Most new sticks already use one of these formats. A stick you have plugged into a Mac or Windows computer is still empty as long as you have not saved files on it. If the hub says a stick is not suitable, use a brand-new stick or ask your IT helper to format it. Do not use a stick that holds anything you need.

**Staff devices**

| Device | Steps in this guide | Notes |
|---|---|---|
| Windows computer | Windows steps | Edge and Chrome |
| Mac computer | Mac steps | Safari and Chrome |
| iPad | iPad steps | Safari |
| Android tablet | Android steps | Chrome or another current browser |
| Firefox on any computer | Firefox steps | Firefox keeps its own certificate list |

iPhone and Linux computers are not covered by these steps. Ask your IT helper if you need to use one.

**If you get stuck**

Some steps need technical help, especially step 13. You do not need to understand every technical word. The word list below, **Words you will see**, explains the ones you will meet. If you have an IT staff member, you can ask them for help. If you don't have IT help on premises, the steps below include what to do yourself.

**Words you will see**

- **Hostname:** the name a computer uses on the local network. The hub's name is `echotrace`. Each object gets its own name.
- **Node:** the Raspberry Pi inside an object. The dashboard shows each node by the hostname on its card label.
- **Image or `.img.xz`:** a compressed copy of an operating system and the echotrace software. Raspberry Pi Imager writes it onto a microSD card.
- **FAT32 and exFAT:** common ways to format a USB stick. A USB stick with one of these formats works with the hub.
- **Certificate:** a small file that proves your browser is talking to your hub. The hub makes its own certificate, so each staff device is told once to trust it.
- **Fingerprint:** a short code made from a certificate. It lets you check that the certificate came from your hub.
- **I2C:** the two-wire connection used by the distance sensor and the Mystery Object reader.
- **I2S:** the digital audio connection used by the recommended amplifier.
- **GPIO header:** the two rows of pins on a Raspberry Pi. The pin numbers in this guide count the physical pins.
- **Terminal or local console:** a keyboard and screen connected directly to the hub, where you type commands. Step 13 uses it.
- **mDNS or Bonjour:** the feature that lets devices find each other by name on a local network.

### 1. Gather the parts and tools

**Why:** having everything on the table before you start avoids stopping halfway through a build.

1. Check that you have every part in [Hardware Requirements](#hardware-requirements) for the number of whispering objects you are building, plus the hub, the Mystery Object, your tokens, and two empty USB sticks.
2. Find a clear, well-lit table, the computer you will use to prepare the cards, your card reader, a small flat-blade screwdriver, and a pen and some small labels or masking tape.
3. If you are doing step 13 yourself, also find a USB keyboard, a screen, a screen cable that matches the hub, and a second USB card reader for the hub.

**It worked if:** every part is in front of you.

### 2. Install Raspberry Pi Imager

**Why:** Imager writes the echotrace software onto each microSD card and stores your network details on the card, so each Raspberry Pi can join the network the first time it starts.

1. On your preparation computer, go to [raspberrypi.com/software](https://www.raspberrypi.com/software/).
2. Download Raspberry Pi Imager for your computer's operating system.
3. Install it as you would any other program, and open it once to check it starts.

**It worked if:** Imager opens and shows its first screen.

### 3. Download the echotrace images

**Why:** each card needs the echotrace image for its role. The hub image runs the dashboard and coordinates the exhibit. The object image runs every whispering object, including the Mystery Object.

Already unzipped the setup package and reading this as `INSTALL.md`? Skip to step 4.

1. Open [echotrace Releases on GitHub](https://github.com/wunderkammer-labs/echotrace-whispering-objects/releases).
2. Open **Assets** for the release you want to install.
3. Download `echotrace-<version>-setup.zip` and unzip it on your preparation computer.
4. The unzipped folder contains:
   - `START HERE.txt`, a short note that tells you which file to open.
   - `INSTALL.md`, this full guide, so you can install without internet.
   - `Hub setup`, with the hub image.
   - `Object setup`, with the object image.
   - `Existing hub update`, with `echotrace-<version>.zip` for updating a hub you already have.

Leave the `.img.xz` images compressed. Raspberry Pi Imager opens them directly. You do not need the update ZIP to install a new hub.

**It worked if:** the unzipped folder contains `START HERE.txt`, `INSTALL.md`, `Hub setup` and `Object setup`, and each setup folder contains an `.img.xz` file. Continue with step 4 in the included guide.

### 4. Write and label the hub's card

**Why:** the hub's card holds the dashboard and everything the exhibit stores. The name you give the hub here is how every object and staff device finds it.

1. Put a microSD card into your card reader and connect the reader to the preparation computer.
2. Open Raspberry Pi Imager.
3. Choose **Raspberry Pi 4**, or the model you are using for the hub, as the device.
4. Choose the operating system. Scroll to the bottom of the list, choose **Use custom**, and select the hub image in the **Hub setup** folder.
5. Choose the storage. Select your microSD card. Check the name and size carefully. Imager erases whatever you choose.
6. Imager then offers to customise the operating system. Depending on its version, it shows these settings as a series of screens or behind an **Edit settings** button. Select **Edit settings** if you need to open them. Enter these settings.
   - **Hostname:** `echotrace`. This is what makes the hub answer at `echotrace.local`. Type it exactly, in lower case.
   - **Username and password:** a username and a strong password for the computer itself. Staff never use these, but write them down and keep them with the museum's other system passwords. You will need the username and password in step 13 if you prepare object cards at the hub.
   - **Wireless LAN:** the museum's Wi-Fi network name and password, and your country. Skip this if the hub will be plugged into the network with a cable.
   - **Locale:** your time zone and keyboard layout. The hub uses this time zone for every date and time it shows.
   - **SSH:** leave it off. echotrace does not need it.
7. Start writing. Imager writes the card and then checks it, which takes several minutes.
8. When Imager says it is finished, remove the card and label it "Hub".

**What this does:** Imager puts the echotrace hub image and your network details on the card. The hub uses the hostname `echotrace` to answer at `echotrace.local`.

**It worked if:** Imager reports that the write succeeded and the card is labelled.

### 5. Write and label each object's card

**Why:** every whispering object, including the Mystery Object, runs from the object image. Each card gets its own name, which is how you recognise the object when it asks to join the hub in step 15.

1. Repeat step 4 for each object, with these changes.
   - Choose **Raspberry Pi Zero 2 W** as the device (or the model you are using).
   - Choose the object image in the **Object setup** folder instead of the hub image.
   - Give each card its own hostname, for example `echotrace-object-1`, `echotrace-object-2` and so on, and `echotrace-mystery` for the Mystery Object. Use only lower-case letters, numbers, and hyphens. Write the hostname on the card label exactly as you typed it.
   - Enter the museum's Wi-Fi network name, password and country. Objects need Wi-Fi even if the hub uses a network cable. The Wi-Fi network must let the objects reach the hub.
2. Label each card with the hostname you gave it. Do not start the objects yet; each card still needs to be prepared at the hub in step 13. You will also tell the hub whether each card is a whispering object or the Mystery Object in step 13.

**It worked if:** you have one card for every object, each labelled with its own hostname.

### 6. Build each whispering object

**Why:** this connects the sensor, amplifier, speaker, and light to the object's computer. Work with the power unplugged the whole time.

The pin numbers below count the pins on the GPIO header. With the header at the top edge of the board, pin 1 is at the end nearest the microSD card slot, on the row closer to the middle of the board (it is usually marked with a small square or the label "1"). Odd numbers run along that row, and even numbers along the outer row. The object image already turns on the sensor connection (I2C) and the recommended amplifier connection (I2S), so there is nothing to set in software for the standard parts.

The labels on the sensor board mean **VIN** (power in), **GND** (ground), **SDA** (data) and **SCL** (clock). The labels on the amplifier board mean **VIN** (power in), **GND** (ground), **BCLK** (bit clock), **LRC** (word clock) and **DIN** (digital audio data). Match the labels on your parts, because wire colours vary between makers.

1. Put the Zero 2 W in its case, following the case's instructions, and leave the header uncovered.
2. **Connect the distance sensor.** Plug the cable into the sensor's STEMMA QT or Qwiic socket. Push the four sockets on the other end onto the header as shown in the table below.

   | Sensor wire | Header pin |
   |---|---|
   | Power (VIN, usually red) | Pin 1 (3.3 volts). Never use a 5 volt pin, which can damage the sensor. |
   | Ground (GND, usually black) | Pin 6 |
   | Data (SDA, usually blue) | Pin 3 |
   | Clock (SCL, usually yellow) | Pin 5 |

3. **Connect the amplifier.** Use five jumper wires from the header to the amplifier's labelled pins as shown in the table below.

   | Amplifier pin | Header pin |
   |---|---|
   | VIN | Pin 2 or pin 4 (5 volts) |
   | GND | Pin 9 or any other ground pin |
   | BCLK | Pin 12 |
   | LRC | Pin 35 |
   | DIN | Pin 40 |

   Leave the amplifier's GAIN and SD pins unconnected. Pins 12, 35, and 40 are fixed by the Raspberry Pi's sound hardware and cannot be moved.

4. **Connect the speaker.** Loosen the two screws on the amplifier's speaker terminal, put the speaker's red wire into the + side and the black wire into the − side, and tighten the screws. Tug each wire gently to check it is held.

5. **Build the light on the breadboard.** Press the RGB LED into the breadboard so each of its four legs sits in a different row. The longest leg is the shared ground (the common cathode). Press one 220 ohm resistor into the row of each of the three colour legs, bridging to an empty row. Then connect the jumper wires as shown in the table below.

   | From | To |
   |---|---|
   | The resistor on the red leg | Pin 32 |
   | The resistor on the green leg | Pin 33 |
   | The resistor on the blue leg | Pin 37 |
   | The longest leg (ground) | Pin 39 |

   Check which leg is which colour on your LED's product page; the order of the red, green, and blue legs differs between makers.

6. **Mount the sensor.** Fix the sensor at about chest height, angled slightly down, facing where visitors will stand. Keep its view clear for at least 3 or 4 metres, because it measures the nearest surface in front of it, so a wall, door, or chair in its path reads as a person standing there. If two objects are near each other, angle their sensors away from each other. Check that children and wheelchair users are inside its view.

7. Place the computer, breadboard, amplifier, and speaker in or near the object so the wires are not pulled tight, and leave space around the computer for air.

**It worked if:** every wire matches the tables above and nothing is loose. You test the object from the dashboard in step 17.

### 7. Build the Mystery Object

**Why:** the Mystery Object needs a reader to recognise placed tokens and private audio for the conclusion. It has no distance sensor, light, or speaker.

The object image already turns on the reader connection (I2C). The Mystery Object uses a USB audio adapter for private listening, so it does not use the amplifier connection (I2S).

1. **Set the NFC reader to I2C.** The Waveshare PN532 NFC HAT can talk to the computer three ways, and echotrace uses I2C. Make these changes on the HAT. The letters and numbers on the HAT are its printed labels; the HAT's instructions show their positions.
   - Move the jumper caps so **I0** is set to **H** and **I1** to **L**.
   - Set the row of eight small switches so only the 5th and 6th (marked **SCL** and **SDA**) are **ON**. All the others are off.
   - Fit a jumper cap from **RSTPDN** to **D20**, and another from **INT0** to **D16**. These let the computer reset the reader and know when it has read a tag.
2. **Fit the reader and the earbuds.** Do this with the power unplugged.
   - Press the HAT onto the Mystery Object's Zero 2 W. Plug the OTG cable into the Zero 2 W's socket marked USB (not the one marked PWR IN), plug the USB audio adapter into the OTG cable, and plug the earbuds into the adapter.
3. **Place the reader.** The reader picks up a tag only over its coil, the printed loop on the board. Fix the board directly under the floor of the recess, slot, or drawer where the token will rest, with the coil centred under the token. Keep the gap between the coil and the token to about a centimetre or less, and keep metal out of the gap.

**It worked if:** the switches and jumpers match the list above, the reader sits firmly on the header under the token's resting place, and the earbuds are plugged in. You test it in step 17.

### 8. Assemble each token

**Why:** the beacon and the NFC tag must stay together, because the hub pairs them as one token when you register it.

1. Switch on the beacon if it has a switch, following its instructions.
2. Stick the NFC tag to the beacon, or fix both inside your token's shell. The BC011's own mounting tape works for this. Put the tag on the side of the token that will face the reader when the token is placed in the Mystery Object.
3. Write a short number on each token, such as 01, 02, 03. Staff use this number at the desk.

**It worked if:** each token is one piece, numbered, with its beacon switched on. [Registering tokens](SCREENSHOTS.md#registering-tokens) in the dashboard comes after installation.

### 9. Start the hub with the USB stick plugged in

**Why:** on its first start, the hub creates the security certificate that protects the dashboard, and writes a copy to the USB stick. You carry that copy to each staff computer and tablet in step 10. Carrying it by hand, rather than downloading it over the network, is what makes it trustworthy.

1. Put the card labelled "Hub" into the hub's microSD slot.
2. Plug one of the empty USB sticks into one of the hub's USB sockets.
3. If the hub uses a network cable, plug it in now.
4. Plug in the hub's power supply. There is no power switch.
5. Wait about five minutes. The first start takes longer than later ones while the hub sets itself up.
6. Unplug the USB stick. It now holds a folder named `echotrace` with two files, `echotrace-certificate.crt`, the certificate, and `echotrace-fingerprint.txt`, its fingerprint (a long code that identifies this exact certificate).

Keep the stick somewhere safe and label it "echotrace certificate". You need it again whenever a new staff computer or tablet starts using the dashboard.

**It worked if:** the stick holds the `echotrace` folder with both files. If the hub is powered, its power light should stay on. If the folder is missing after five minutes, see [Common Installation Problems](#common-installation-problems).

### 10. Trust the certificate on each staff computer and tablet

**Why:** the hub encrypts everything staff type, including passwords, using a **certificate**, a digital file that proves to a browser that it is really talking to your hub. Because the hub made its own certificate, each staff device has to be told once to trust it. Before you install it, you compare its fingerprint with the one on the stick, which confirms the file is the one your hub made.

Open `echotrace-fingerprint.txt` on any computer first. It lists two fingerprints, **SHA-256**, the long one most devices show, and **SHA-1**, the shorter one Windows shows. They are the same certificate written two ways.

Devices write fingerprints in different ways, with colons, with spaces or with neither, in capital or small letters. Ignore the spaces, colons and letter case. The letters and numbers must match, in the same order.

Each staff device must be on the same network as the hub.

If you have an IT staff member, you can ask them to install the certificate on your staff devices. They still need to compare the fingerprint with the file on the stick. If you don't have IT help on premises, use the steps for your device below. If your device is not listed, ask your IT staff member to install the certificate for you.

**Windows (Edge and Chrome)**

1. Plug in the USB stick and open the `echotrace` folder.
2. Double-click `echotrace-certificate.crt`, then select **Open**.
3. Select **Install Certificate**, choose **Current User**, and select **Next**.
4. Choose **Place all certificates in the following store**, select **Browse**, choose **Trusted Root Certification Authorities**, and select **OK**, then **Next**, then **Finish**.
5. Windows shows a security warning with a **Thumbprint**. Check that it matches the SHA-1 fingerprint in the text file, ignoring spaces and colons. If it matches, select **Yes**. If it does not, select **No** and stop.

**Mac (Safari and Chrome)**

1. Plug in the USB stick and open the `echotrace` folder.
2. Double-click `echotrace-certificate.crt`. Keychain Access opens. If it asks which keychain, choose **login** and select **Add**.
3. In Keychain Access, select **login** on the left and **Certificates** at the top, then double-click the certificate whose name starts with **echotrace**.
4. Scroll to **Fingerprints** and check that **SHA-256** matches the SHA-256 fingerprint in the text file. If it does not, delete the certificate and stop.
5. Open **Trust**, set **When using this certificate** to **Always Trust**, close the window, and enter your Mac password to confirm.

**iPad**

1. Plug the USB stick into the iPad. iPads with a Lightning port need Apple's Lightning to USB camera adapter.
2. Open the **Files** app, find the stick under **Locations**, open the `echotrace` folder, and tap `echotrace-certificate.crt`. The iPad says the profile was downloaded.
3. Open **Settings**, tap **Profile Downloaded** near the top, and tap the certificate to see its details. Under **More Details**, check that the **SHA-256** fingerprint matches the text file. If it does not, tap **Remove** and stop.
4. Tap **Install**, enter the iPad's passcode, and tap **Install** again.
5. Go to **Settings › General › About › Certificate Trust Settings** and turn on full trust for the **echotrace** certificate.

**Android tablet**

Android settings vary by maker. If your tablet does not match these steps, ask your IT helper.

1. Plug the USB stick into the tablet. Most tablets with a USB-C port accept a USB-C stick, or a standard stick through a USB-C adapter.
2. Open **Settings** and search for **certificate**. Choose **CA certificate** (on some tablets it is under **Security › Encryption & credentials › Install a certificate**).
3. Select **Install anyway**, then choose `echotrace-certificate.crt` from the stick. Android may ask you to set or confirm a screen lock before it will trust a certificate.
4. Search Settings for **Trusted credentials**, open the **User** tab and tap the **echotrace** certificate. Check that its SHA-256 fingerprint matches the text file. If it does not, remove it and stop.

**Firefox, on any computer**

Firefox can keep its own list of trusted certificates. If Firefox still shows a warning after the steps above, open Firefox **Settings › Privacy & Security**, scroll to **Certificates**, select **View Certificates**, open **Authorities**, select **Import**, choose `echotrace-certificate.crt`, and tick **Trust this CA to identify websites**.

**It worked if:** going to `https://echotrace.local` in the browser opens the hub with no security warning.

### 11. Create the administrator account

**Why:** the first account is the administrator, who can add other staff accounts and change settings.

<img src="docs/images/readme/first-time-setup.png" alt="The Set up this hub page, with fields for full name, email, username, and password" width="640">

1. On a staff device that trusts the certificate, go to `https://echotrace.local`. The hub shows **Set up this hub**.
2. Enter your full name and email. The username is made from your name as you type.
3. Choose a password of at least 10 characters and store it somewhere safe.
4. Select **[Create administrator account](SCREENSHOTS.md#first-time-setup)**.

If you are replacing a hub and have a recovery stick and a backup file from the old one, read [Replacing a hub](#replacing-a-hub) before choosing an option on this page.

**It worked if:** the hub moves on to **Make a recovery stick**.

### 12. Make the recovery stick

**Why:** the hub's identity (the keys behind its certificate and every object's credentials) lives only on the hub. If the hub fails, a replacement hub loaded from this stick keeps that identity, so staff devices and objects carry on working without being set up again. The stick holds the keys to the whole installation, so it is locked with a passphrase and kept apart from the certificate stick.

1. Straight after you create the administrator account, the hub shows **Make a recovery stick**.
2. Choose a passphrase. A long phrase of several words works well. Type it twice.
3. Write the passphrase down and store it somewhere other than the stick, for example in the museum's password manager or safe. Without it the stick cannot be used, and nobody can recover it for you.
4. Plug the second, empty USB stick into the hub. Do not use the certificate stick.
5. Select **Make recovery stick**. The hub writes a folder named `echotrace-recovery` to the stick. Besides the recovery file, it holds a recovery key, locked with the same passphrase, and two small tools that fix the hub's clock if the dashboard ever won't open (see [If the dashboard won't open](#if-the-dashboard-wont-open)).
6. Unplug the stick, label it "echotrace recovery", and lock it away.

Each time you make or update the recovery stick, the hub makes a new recovery key, and older recovery sticks stop working. Keep only the newest one.

If you do not have a second stick to hand, select **Do this later**. Until the stick is made, Issues shows a **Check today** issue, and you can make it from **System › Hub settings**.

**It worked if:** you land on the Dashboard, and the recovery stick holds the `echotrace-recovery` folder.

### 13. Prepare each object's card at the hub

**Why:** an object card must contain this hub's public certificate and a unique join code before the object can ask to join. The object image cannot know these until the hub has been set up.

**What you need:** a USB keyboard, a screen, a screen cable, and a USB microSD card reader connected to the hub. This step uses a terminal command on the hub. You cannot do this step from the web dashboard.

**If you have an IT staff member:** ask them to prepare each object card at the hub. Give them the hostname on each card label and tell them which card is the Mystery Object.

**If you don't have IT help on premises:** here is what you do:

1. Keep the hub switched on and on the museum network.
2. On the hub's local screen, log in with the username and password you set in step 4. If the screen is blank, press Enter. You are now at the hub's local console.
3. Put one object's microSD card into the card reader and plug the reader into the hub. Wait a few seconds for the hub to see it.
4. Type this command, replacing `echotrace-object-1` with the hostname written on that card's label, and press Enter:
   ```sh
   sudo /usr/lib/echotrace/launch prepare-card echotrace-object-1 whisper
   ```
   For the Mystery Object, type `mystery` instead of `whisper`. If the hub asks for a password, type the password you set in step 4 and press Enter. Nothing appears on the screen while you type it.
5. The hub finds the card, prepares it, lists the files it wrote and tells you when to remove it. Remove the card and repeat steps 3 to 5 for every object card.
6. Disconnect the card reader and start the objects in the next step.

**What this does:** the command writes `hub.crt`, `join-code`, and `role` into an `echotrace-object` folder on the card. The hub keeps only the matching join record.

**It worked if:** the command prints "Card prepared" and lists `hub.crt`, `join-code`, and `role`.

**If it does not work:** the command says in plain words what went wrong. If it cannot find the card, check that only one card reader is plugged into the hub and that the card is pushed fully in, then try again. If it says the card is already prepared, that card is done: remove it and go on to the next one. If it still does not work, ask your IT helper to use the card steps in the [IT helper checklist](#it-helper-checklist).

### 14. Start the objects

**Why:** with the hub running and set up, each object can find it and ask to join.

1. Put each prepared object card into its computer.
2. Plug in each object's power supply.
3. Wait up to five minutes for the first start.

**It worked if:** the object appears under **System › Hub settings › Waiting objects** in the next step. Its small green light may flicker while it starts, but the Waiting objects list is the reliable check. If it does not appear after five minutes, see [Common Installation Problems](#common-installation-problems).

### 15. Approve each object

**Why:** an object only gets its own credentials once an administrator approves it. This keeps another device on the network from pretending to be one of your objects.

Before approving an object, open [**System**](SCREENSHOTS.md#system-as-an-administrator-sees-it) and go to **Hub settings**. Check the date, time and time zone shown under **Date and time**. If the time is wrong, select **Change** and choose your time zone. If **Confirm date and time** is shown, select it and confirm the date and time. The hub will not accept an approval until its clock is confirmed.

1. In **System › Hub settings**, objects waiting to join are listed under **Waiting objects** by the hostname you gave them in step 5. The list does not update by itself. Refresh the page if an object hasn't appeared yet.
2. Check each name against the labels on your cards. Approve only names you recognise.
3. Select **Approve** for each one and confirm. The hub sends that object its own credentials, and the object connects.

You link each approved object to its place in the story when you add objects on the Story page in step 16.

After you approve objects, the recovery stick needs a fresh copy of the hub's trust settings. Within a few seconds, **Issues** shows **Update the recovery stick**. Approve every object first, then wait a minute so every approved object can connect. Then plug the recovery stick into the hub. Open **System › Hub settings** and select **Update recovery stick**. Enter the stick's passphrase in both **Passphrase** and **Repeat passphrase**, then select **Update recovery stick** in the dialog. Unplug the stick when System says **Recovery stick is up to date**.

**It worked if:** every object you built has disappeared from **Waiting objects**, and the reminder to update the recovery stick has cleared. You check that each object actually answers in step 17.

### 16. Add the objects and write the first story

**Why:** the dashboard can only test an object after it belongs to a story with audio. This short first story is enough to prove the installation. You can add the rest of your story later.

1. Open [**Story**](SCREENSHOTS.md#story-1). If the story has no name yet, type one and select **Create story**.
2. In **Languages**, select **Add language**. Open **Choose a language**, search for the language you will use first, and select it. Select **Add as draft**.
3. Select **Add object → Whispering object**. Enter its **Object name** and **Location**. Under **Node**, select the name on the card you approved in step 15. Select **Add object** at the bottom of the page. If you link a node later, select **Save changes** after choosing it. Repeat for each whispering object.
4. On each object's page, open **Whisper**. In your language's row, use **Upload** to choose the audio file. Then use **Add** in the **Transcript** column. Type or paste the words or select **Upload a .txt file**, then select **Save transcript**.
5. If you built a Mystery Object, return to **Story** and select **Add object → Mystery Object**. Enter its name and location, choose its own node, and check **Completion** to decide how many whispers visitors need to hear. Select **Add object**. On its page, add audio and a separate transcript for both **Conclusion** and **General prompt**. Use **Upload** for each recording and **Add** followed by **Save transcript** for each transcript, just as you did for the whisper.
6. Return to **Story › Languages** and select **Publish** for the language. If **Publish** is unavailable, check **What's missing**. Every required recording needs both audio and a transcript, including the Mystery Object's conclusion and general prompt. The first published language becomes the main language.

Short temporary recordings are fine for this test. A voice memo recorded on your phone works, as long as it is saved as M4A or MP3, which most phones do. The hub accepts WAV, MP3, FLAC and M4A files, as long as an M4A file isn't copy-protected. Each audio file can be up to 100 MB and 30 minutes long. Each transcript can be up to 1 MB. If you upload a transcript, save it as a plain-text `.txt` file using UTF-8, the normal text setting most programs use, which keeps accents and other characters.

**What this does:** the Story page links each gallery object to its physical Raspberry Pi and gives the object its first playable recording. This makes **Test an object** available.

**It worked if:** every object appears on **Story** with its matching node, and the language shows **Published** with no missing audio or transcript errors. See [Story screenshots](SCREENSHOTS.md#story-1) for examples.

### 17. Check every object

**Why:** this confirms each object can speak and the Mystery Object can read tokens before the exhibit opens.

1. On the Dashboard, select [**Test an object**](SCREENSHOTS.md#testing-an-object) and test each whispering object in turn. The object plays its whisper so you can hear it in the gallery.
2. Test the Mystery Object the same way. It plays the conclusion through the earbuds.
3. Open [**Open Exhibit**](SCREENSHOTS.md#open-exhibit-not-ready). Its check covers every object, including the Mystery Object's reader.

**It worked if:** every object plays and Open Exhibit shows no problems with the objects.

### 18. Set the Wi-Fi name for visitor cards

**Why:** every visitor card tells visitors which Wi-Fi network to join to read transcripts.

1. Open **System › Museum settings**.
2. Select **Change** beside **Wi-Fi network name**.
3. Type the name of the Wi-Fi network the hub is on, and select **Save**.

**It worked if:** **Wi-Fi network name** shows the name you typed. See **Visitor Wi-Fi** in [Before you start](#before-you-start) for the password.

Installation is complete. Next, finish [your story](SCREENSHOTS.md#story-1), [register your tokens](SCREENSHOTS.md#registering-tokens), and [print visitor cards](SCREENSHOTS.md#visitor-cards).

### Updating an existing hub from the setup ZIP

If the hub already runs the version shown at the top of `START HERE.txt`, you can skip this.

A hub on `0.1.0-alpha.2` can't take a newer version this way, and its objects can't either. Move it to the new version instead:

1. On the old hub, close the exhibit, open **System › Hub settings** and select **Download backup**. Keep the file somewhere safe.
2. Write the new hub image and every object's image as in [steps 4 and 5](#4-write-and-label-the-hubs-card), giving each object card the same name it had before. Then follow steps 9 and 10.
3. At step 11, select **Restore from a backup** instead of creating an account, choose the backup file and select **Restore**. Log in with an account from the backup.
4. Make a new recovery stick from **System › Hub settings › Recovery stick**, then follow steps 13 to 15 for the objects.

**It worked if:** **Story** shows your story and each object with its node, and **Software version** shows the new version.

Every other hub updates with these steps:

1. Close the exhibit. The hub refuses an update while it is open.
2. Open **System › Hub settings**, find **Software version**, and select **Upload an update file**.
3. Choose the ZIP from **Existing hub update** and leave it zipped. The dialog names the version it found.
4. Select **Download a backup first** and keep the file somewhere safe. If anything goes wrong, this file puts the exhibit back.
5. Select **Update**. The hub and every object restart, and the dashboard is unavailable until they are back. It takes about 10 minutes. Leave the hub and the objects switched on.
6. When the dashboard opens again, log in. An update logs everyone out.

**It worked if:** **Software version** shows the new version, and **Issues** shows no objects with older software after a few minutes. Objects update themselves from the hub. An object that was switched off catches up the next time it starts.

### Replacing a hub

Use this section only when a hub has failed and you are moving the exhibit to a replacement hub. You need:

- The recovery stick from the old hub and its passphrase.
- A recent **Download backup** file from the old hub.
- A new hub card written with the hub image as in step 4.
- A USB keyboard, a screen and a screen cable for the replacement hub, as in step 13.

The recovery stick carries the old hub's identity, object trust and recovery authorisations. The backup file carries the story, settings, staff accounts and visitor figures. One does not replace the other.

Loading the recovery stick is a technical task done at the hub's local console. If you have an IT staff member, ask them to do steps 1 to 6. If you don't have IT help on premises, here is what you do. Type each command exactly as shown and press Enter after it.

1. Put the new hub card into the replacement hub, connect the keyboard, the screen and the network cable if you use one, and plug in the power. Do not plug in a USB stick yet. Wait about five minutes.
2. On the hub's screen, log in with the username and password you set in step 4. If the screen is blank, press Enter. You are now at the hub's local console.
3. Stop the hub's services so nothing changes while the recovery stick is loaded. If the hub asks for a password, type the step 4 password and press Enter; nothing appears on the screen while you type it.
   ```sh
   sudo systemctl stop echotrace-core echotrace-web echotrace-broker echotrace-media echotrace-host-recovery echotrace-ssh-recovery nginx
   ```
4. Plug the recovery stick into the hub, wait a few seconds, then list the drives:
   ```sh
   lsblk -o NAME,LABEL,FSTYPE,SIZE
   ```
   This prints one line per drive. The recovery stick is the line whose size matches the stick, usually `sda1`. The hub's own card starts with `mmcblk` and is never the stick.
5. Open the stick so the hub can read it. Replace `sda1` with the name you found:
   ```sh
   sudo mkdir -p /mnt/recovery
   sudo mount /dev/sda1 /mnt/recovery
   ```
6. Load the recovery stick:
   ```sh
   sudo /usr/lib/echotrace/launch first-boot --recovery /mnt/recovery/echotrace-recovery/installation.age
   ```
   Type the recovery passphrase when asked and press Enter. The letters don't show as you type. If the passphrase is wrong, the hub says so and asks again, up to three times, and changes nothing. When it works, the hub says "The recovery stick is loaded". Then restart the hub:
   ```sh
   sudo reboot
   ```
   Unplug the recovery stick and keep it. This step must be done before an administrator account exists on the replacement hub. Do not use a backup file or the certificate stick for it. The replacement hub keeps the old hub's certificate, so staff devices already trust it and it doesn't ask for a new certificate stick.
7. Wait about five minutes. Open `https://echotrace.local` on a staff device that trusts the hub certificate. On **Set up this hub**, select **Restore from a backup**.
8. Choose the backup ZIP from the old hub. The dialog names the story, backup date and software version. Check them and confirm the restore.
9. Wait for the hub to restart. Log in with a staff account from the backup.
10. Open **Issues**. If it says "Check the hub's date and time.", open **System › Hub settings**, check that the date and time are right, select **Confirm date and time**, then **Confirm**. If it says "Make a recovery stick." or "Update the recovery stick.", plug in the recovery stick or an empty one and select **Update recovery stick** in **System › Hub settings**. Keep the new stick, with the same passphrase, and throw away any older one.
11. The exhibit starts Closed. Open **Tokens** to check any tokens shown as Out before opening the exhibit.

**It worked if:** the old story, objects, staff accounts and figures are back, and objects reconnect without being prepared again. If the recovery stick or its passphrase is lost, the old hub identity cannot be restored; contact your support provider.

### If the dashboard won't open

Use this when `https://echotrace.local` stops opening on every staff device, or every browser suddenly shows a security warning about the hub. This usually means the hub's clock has gone wrong, for example after a long power cut with no internet, so its security certificates look out of date. The recovery stick holds two small tools that fix the hub's clock and renew its certificates from a staff computer, without the dashboard.

You need:

- The recovery stick and its passphrase.
- A Mac, or a Windows 10 or 11 computer, on the same network as the hub, with its own date and time correct.

1. First rule out the usual causes in [Common Installation Problems](#common-installation-problems): the hub is switched on, and the computer is on the museum network, not a guest network.
2. Plug the recovery stick into the staff computer and open its `echotrace-recovery` folder.
3. On a Mac, double-click **Fix the hub clock (Mac).command**. A Terminal window opens. If the Mac asks whether Terminal may use files on a removable volume, choose **Allow**. On Windows, double-click **Fix the hub clock (Windows).cmd**. A black window opens.
4. Type the recovery passphrase and press Return (Enter on Windows). On a Mac the letters don't show as you type.
5. Press Return again to reach the hub at `echotrace.local`. If the tool can't find the hub that way, ask your IT helper for the hub's numeric address, open the tool again and type the address at this step.
6. Type **1** and press Return to check the hub's clock. The tool shows the hub's time beside the computer's time.
7. If the hub's time is wrong, open the tool again and type **2**. It sets the hub's clock to the computer's time and renews its certificates. If the time was right but the warning stays, open the tool again and type **3** to renew the certificates only.
8. Wait a minute, then open `https://echotrace.local` again.

**It worked if:** the dashboard opens without a security warning. **Activity** records the clock change.

If the tool says the hub didn't accept the stick, or that the stick belongs to a different hub, use the newest recovery stick made on this hub. If the tool says the hub couldn't make the change, close the exhibit if it is open, then try again. On Windows, if the tool says the computer doesn't have the OpenSSH Client, open **Settings › System › Optional features**, add **OpenSSH Client**, then try again.

### IT helper checklist

If you have an IT staff member, you can ask them to use this checklist. If you don't have IT help on premises, the detailed steps above and in step 13 tell you what to do.

- **Card preparation:** run `sudo /usr/lib/echotrace/launch prepare-card <hostname> <role>` with one card reader attached. Use `whisper` for a whispering object and `mystery` for the Mystery Object. If it cannot find the card, prepare it by hand. Find the card's FAT32 partition labelled `bootfs` with `lsblk -o NAME,LABEL,FSTYPE,SIZE`, taking care not to pick the hub's own card, then:
  ```sh
  sudo mkdir -p /mnt/object-card
  sudo mount /dev/sdX1 /mnt/object-card
  sudo /usr/lib/echotrace/launch prepare-object /mnt/object-card <hostname> <role>
  ls /mnt/object-card/echotrace-object
  sync
  sudo umount /mnt/object-card
  ```
  The folder must list `hub.crt`, `join-code` and `role`.
- **Replacement hub:** mount the recovery stick, stop the services listed in [Replacing a hub](#replacing-a-hub), run `first-boot --recovery`, and reboot. The hub refuses this if an administrator account already exists.
- **Offline recovery:** the hub runs a restricted SSH listener on port 22223 that can only read or set the clock and renew certificates. It accepts only the recovery key on the newest recovery stick (locked with the recovery passphrase) and pins the hub's host key from `hub-key.pub` on the same stick. The tools in the stick's `echotrace-recovery` folder use the computer's built-in `ssh`; see [If the dashboard won't open](#if-the-dashboard-wont-open). Port 22223 must be reachable from staff computers.
- **Network check:** confirm the hub and objects have addresses on the museum network, client isolation is off, and the network allows local name discovery.
- **Certificate help:** use step 10 for the staff device. If its screens differ, install the certificate through the device's trusted certificate store and verify the SHA-256 fingerprint before trusting it.

## Running the Exhibit

This is the everyday routine once installation is complete. Every step happens in the dashboard at `https://echotrace.local`.

### Before visitors arrive

1. Open **Issues** and fix anything marked **Fix now**. Each issue says what is wrong and what to do.
2. Select **Open Exhibit** in the sidebar. The page checks every object: that it answers, that its settings are current, and that every published language has all its files. It takes up to ten seconds.
3. If an object needs attention, open its row to see what is wrong. **Try reconnect** asks a silent object to answer again; **Open Story** takes you to a missing file. **Check objects** runs the check again.
4. Select **Open Exhibit**. If an object still doesn't answer, the button reads **Open anyway** and names it: the rest of the exhibit opens, and that object stays on **Issues** until it is fixed. A missing file in a published language stops the exhibit opening until you add the file or unpublish that language.

### At the desk

- **Checking out a token:** on **Tokens** or the Dashboard, type the number printed on the token, choose the visitor's language and select **Check out**. Hand the token to the visitor.
- **Checking in a token:** type its number and select **Check in**. Checking in ends that visitor's journey and readies the token for the next visitor.
- **A token that didn't come back:** mark it lost from its row on **Tokens**. If it turns up later, check it in as normal.
- **New tokens:** register them on **Tokens** with **Register a token** before their first use.

While the exhibit is open, keep an eye on **Issues**. A **Fix now** issue means part of the exhibit isn't working for visitors.

### At the end of the day

1. Select **Close Exhibit** in the sidebar. The page counts the tokens checked out and returned today, and lists any token still being seen in the gallery and where.
2. Read today's snapshot: journeys, conclusions reached, whispers heard, and the issues raised and fixed.
3. Select **Close Exhibit**, then confirm. Every token that came back or is still being seen is checked in. Any other token is marked lost. Visitors still out end as **Did not finish**.

While the exhibit is closed, objects stay silent and nothing is counted, so cleaners and forgotten tokens never set them off.

### Which prompt plays

When a visitor places their token in the Mystery Object before they have heard enough, the Mystery Object looks at which whispers they have not heard yet, in the order the objects are listed on the **Story** page. If the first of those objects has its own prompt, that prompt plays. If it does not, the general prompt plays. The visitor hears the same prompt each time they place the token, until they hear that whisper; after that, the next missing one decides. Once they have heard enough, the conclusion plays.

### Reports and exports

**Reports** shows how visitors used the exhibit for the dates and languages you choose. **Export** downloads two files:

- **PDF report:** a printable summary for the chosen dates. It covers the headline figures, journeys over time, the busiest hours, the Mystery Object, every object's figures, reliability and the journeys. It prints on the paper size set in **System › Museum settings**.
- **CSV data:** a ZIP of spreadsheet files for the same dates and languages: `summary.csv` (one row of totals), `daily.csv` (each day), `objects.csv` (each object), `journeys.csv` (each visit, with the whispers heard in order and the prompts received) and `issues.csv` (every issue raised and when it was fixed), plus a `README.txt` that explains each column. Everything is anonymous: no file holds a token number or anything about a visitor.

## Screenshots

These screenshots come from the approved design. The sample story is "The Keeper's Last Light" at the Harbour Light Museum. The dashboard is shown in its standard light theme, with a few high contrast examples at the end. Click or tap any screenshot to see it at full page width, or browse them all on the [screenshots page](SCREENSHOTS.md).

### Getting in and first-time setup

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#log-in"><img src="docs/images/readme/log-in.png" alt="Log in page" width="260"></a><br>Log in. Staff log in with their username and password.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#choose-your-password"><img src="docs/images/readme/choose-your-password.png" alt="Choose your password page" width="260"></a><br>Choose your password. Shown the first time someone logs in with a temporary password from an administrator, so they can set their own.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#first-time-setup"><img src="docs/images/readme/first-time-setup.png" alt="Set up this hub page" width="260"></a><br>First-time setup. The first page a new hub shows. You create the administrator account here, or restore a backup if you are replacing a hub.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#restoring-a-backup-on-a-new-hub"><img src="docs/images/readme/setup-restore-backup.png" alt="Restore this backup dialog over the setup page" width="260"></a><br>Restoring a backup on a new hub. Before restoring, the hub shows which story, date, and software version the backup holds, and asks you to confirm.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-dashboard-on-day-one"><img src="docs/images/readme/first-dashboard.png" alt="Dashboard with no story yet" width="260"></a><br>The Dashboard on day one. There is no story yet, so the exhibit stays closed and the Dashboard points you to Story.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-hub-restarting"><img src="docs/images/readme/hub-restarting.png" alt="The hub is restarting page" width="260"></a><br>The hub restarting. Shown while the hub installs an update on itself and the objects. The page opens Log in again when the hub is back.</td>
</tr>
</table>

### Dashboard and Issues

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#dashboard-on-a-normal-day"><img src="docs/images/readme/dashboard-normal-day.png" alt="Dashboard on a normal open day" width="260"></a><br>Dashboard on a normal day. The home page. It shows how many tokens are out, whispers heard, and conclusions reached today, when the last whisper played, quick actions for common tasks, and any issues.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#dashboard-when-something-is-wrong"><img src="docs/images/readme/dashboard-something-wrong.png" alt="Dashboard with a Fix now issue" width="260"></a><br>Dashboard when something is wrong. A problem visitors would notice today appears at the top in red, with the action that fixes it.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#dashboard-while-closed"><img src="docs/images/readme/dashboard-closed.png" alt="Dashboard while the exhibit is closed" width="260"></a><br>Dashboard while closed. Objects are silent and nothing is recorded. The Dashboard keeps the last day's figures and offers Open Exhibit.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#checking-out-a-token"><img src="docs/images/readme/dashboard-check-out.png" alt="Check out a token dialog" width="260"></a><br>Checking out a token. Enter the token's number and the visitor's language as you hand it over.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#checking-in-a-token"><img src="docs/images/readme/dashboard-check-in.png" alt="Check in a token dialog" width="260"></a><br>Checking in a token. Enter the number when the visitor hands it back. This ends the visitor's journey and clears the token for the next visitor.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#testing-an-object"><img src="docs/images/readme/dashboard-test-an-object.png" alt="Test an object dialog" width="260"></a><br>Testing an object. Find an object by name or location and have it play its whisper, to check it when a visitor reports a problem.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-account-menu"><img src="docs/images/readme/dashboard-account-menu.png" alt="Account menu open in the top bar" width="260"></a><br>The account menu. Opens from your name in the top bar, with User settings, the high contrast switch, and Log out.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-dashboard-on-a-tablet"><img src="docs/images/readme/dashboard-tablet.png" alt="Dashboard on a tablet" width="260"></a><br>The Dashboard on a tablet. Every page works on a tablet, for staff who work at the desk or walk the gallery.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#issues"><img src="docs/images/readme/issues.png" alt="Issues page" width="260"></a><br>Issues. Everything that needs attention, most serious first. Fix now, Check today, then reminders. Each issue says what is wrong in plain words and links to the fix.</td>
</tr>
</table>

### Opening and closing

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#open-exhibit-not-ready"><img src="docs/images/readme/open-exhibit-not-ready.png" alt="Open Exhibit with problems to fix" width="260"></a><br>Open Exhibit, not ready. The morning check lists what is stopping the exhibit from opening, such as an object that has gone silent, with a way to fix each one.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#open-exhibit-all-ready"><img src="docs/images/readme/open-exhibit-all-ready.png" alt="Open Exhibit with everything ready" width="260"></a><br>Open Exhibit, all ready. Every object is working and the story is published. Select Open Exhibit and the objects start listening for tokens.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#close-exhibit"><img src="docs/images/readme/close-exhibit.png" alt="Close Exhibit page" width="260"></a><br>Close Exhibit. The end-of-day routine. It shows how the day went, which tokens are still out, and what will happen when you close.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#closing-for-the-day"><img src="docs/images/readme/close-exhibit-confirm.png" alt="Close for the day dialog" width="260"></a><br>Closing for the day. A last confirmation. Closing checks in every token that came back and marks lost any that did not, so tomorrow starts clean.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#closed-for-the-day"><img src="docs/images/readme/closed-for-the-day.png" alt="Dashboard right after closing" width="260"></a><br>Closed for the day. The Dashboard confirms the exhibit is closed. Objects stay silent until someone opens the exhibit again.</td>
</tr>
</table>

### Story

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#story-1"><img src="docs/images/readme/story-overview.png" alt="Story page" width="260"></a><br>Story. The whole story on one page, with its objects, the Mystery Object, and its languages. Missing audio or transcripts show at a glance.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#adding-a-whispering-object"><img src="docs/images/readme/add-whispering-object.png" alt="Add whispering object page" width="260"></a><br>Adding a whispering object. Give the object a name and location, then add its whisper and transcript in each language.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#an-objects-page"><img src="docs/images/readme/object-detail.png" alt="Object detail page" width="260"></a><br>An object's page. Everything about one object, including its details and picture, its whisper and transcript in each language, an optional prompt, and its listening distances, volume, and light.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#adding-a-picture"><img src="docs/images/readme/upload-picture.png" alt="Upload picture dialog" width="260"></a><br>Adding a picture. The object's picture appears on its transcript page, with a description for visitors who use a screen reader.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#see-it-as-visitors-do"><img src="docs/images/readme/see-it-as-visitors-do.png" alt="Preview of an object's transcript page on a phone" width="260"></a><br>See it as visitors do. A preview of the object's transcript page as it appears on a visitor's phone.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#adding-the-mystery-object"><img src="docs/images/readme/add-mystery-object.png" alt="Add Mystery Object page" width="260"></a><br>Adding the Mystery Object. Choose what visitors must hear to receive the conclusion, then add audio and a transcript for both the conclusion and the general prompt in each language.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-mystery-objects-page"><img src="docs/images/readme/mystery-object-detail.png" alt="Mystery Object page" width="260"></a><br>The Mystery Object's page. The conclusion, the general prompt, what counts as enough, and the volume.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#adding-a-language"><img src="docs/images/readme/add-language.png" alt="Add language dialog" width="260"></a><br>Adding a language. Choose from every recorded language, or type a name if yours is not listed. A new language starts as a draft that visitors cannot see.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#publishing-a-language"><img src="docs/images/readme/publish-language.png" alt="Publishing a language" width="260"></a><br>Publishing a language. Once every whisper, transcript, and prompt is in place, Publish offers the language to visitors.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#removing-a-draft-language"><img src="docs/images/readme/remove-language.png" alt="Remove language dialog" width="260"></a><br>Removing a draft language. Deletes the draft and its files after you confirm.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#renaming-the-story"><img src="docs/images/readme/rename-story.png" alt="Rename story dialog" width="260"></a><br>Renaming the story. The new name shows across the dashboard, in Reports and on visitor cards printed afterwards.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#story-order"><img src="docs/images/readme/story-order.png" alt="Story order dialog" width="260"></a><br>Story order. Set the order of the objects. When a visitor has missed several whispers, the Mystery Object's prompt points them to the first one in this order.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#starting-a-new-story"><img src="docs/images/readme/start-a-new-story.png" alt="Start a new story page" width="260"></a><br>Starting a new story. Retires the current story and starts a fresh one. The old story's final PDF report and CSV data are kept for download.</td>
</tr>
</table>

### Tokens

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#tokens-1"><img src="docs/images/readme/tokens.png" alt="Tokens page" width="260"></a><br>Tokens. Every registered token with its number, whether it is out, at the desk, or lost, its battery level, and when it was last seen. Check tokens in and out here too.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#registering-tokens"><img src="docs/images/readme/register-tokens.png" alt="Register tokens page" width="260"></a><br>Registering tokens. Lists the new beacons the hub can hear, strongest signal first, so you can find the one in your hand.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#registering-one-token"><img src="docs/images/readme/register-token-dialog.png" alt="Register token dialog" width="260"></a><br>Registering one token. Give it a number, then place it in the Mystery Object so the hub can pair its beacon with its NFC tag.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#marking-a-token-lost"><img src="docs/images/readme/mark-lost.png" alt="Mark lost dialog" width="260"></a><br>Marking a token lost. For a token that never came back. Its journey ends, and if it turns up later, checking it in returns it to the desk.</td>
</tr>
</table>

### Visitor cards and printing

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#visitor-cards"><img src="docs/images/readme/visitor-cards.png" alt="Visitor Cards page" width="260"></a><br>Visitor Cards. Every card the exhibit needs, which ones need printing after a change, and a choice of three layouts.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#printing-cards"><img src="docs/images/readme/visitor-cards-print-menu.png" alt="Print menu on Visitor Cards" width="260"></a><br>Printing cards. Print this card, all cards, or only the new and changed cards.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#a-visitor-card-side-by-side-layout"><img src="docs/images/readme/print-card-side-by-side.png" alt="Visitor card, side by side layout" width="260"></a><br>A visitor card, side by side layout. Object name, museum logo, QR code, short link to the transcript, and the Wi-Fi network name.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#a-visitor-card-logo-on-top-layout"><img src="docs/images/readme/print-card-logo-on-top.png" alt="Visitor card, logo on top layout" width="260"></a><br>A visitor card, logo on top layout.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#a-visitor-card-upright-layout"><img src="docs/images/readme/print-card-upright.png" alt="Visitor card, upright layout" width="180"></a><br>A visitor card, upright layout.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#a-printed-sheet-of-side-by-side-cards-ready-to-cut-out"><img src="docs/images/readme/print-sheet-side-by-side.png" alt="Printed sheet of side by side cards" width="260"></a><br>A printed sheet of side by side cards, ready to cut out.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#printed-sheets-of-the-logo-on-top-and-upright-cards"><img src="docs/images/readme/print-sheet-logo-on-top-and-upright.png" alt="Printed sheets of logo on top and upright cards" width="260"></a><br>Printed sheets of the logo on top and upright cards.</td>
</tr>
</table>

### Reports

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#reports-1"><img src="docs/images/readme/reports-overview.png" alt="Reports page" width="260"></a><br>Reports. How the exhibit is doing over any period. It shows journeys started and finished, typical listening time, journeys over time, busiest times, how each object performs, reliability, and every journey. Every figure is anonymous.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#reports-over-a-long-period"><img src="docs/images/readme/reports-by-month.png" alt="Reports grouped by month" width="260"></a><br>Reports over a long period. Over longer ranges, the charts group journeys by week or by month.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#choosing-dates"><img src="docs/images/readme/reports-choosing-dates.png" alt="Time range menu on Reports" width="260"></a><br>Choosing dates. Quick choices from Today to the whole exhibit, or any start and end date.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#choosing-languages"><img src="docs/images/readme/reports-choosing-languages.png" alt="Languages menu on Reports" width="260"></a><br>Choosing languages. Show the whole page for one language, several, or all of them.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#exporting"><img src="docs/images/readme/reports-export-menu.png" alt="Export menu on Reports" width="260"></a><br>Exporting. Download a PDF report of the page as it stands, or the CSV data, a spreadsheet file with one row per journey for the same dates and languages, for your own analysis.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#issue-history"><img src="docs/images/readme/reports-issue-history.png" alt="Issue history page" width="260"></a><br>Issue history. Every issue raised in the chosen period, with when it was raised, how serious it was, what happened, and when it was resolved.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#one-journey"><img src="docs/images/readme/reports-journey.png" alt="A single journey" width="260"></a><br>One journey. Each step of one token's visit in order. It shows when it was checked out, each whisper heard, each time it was placed in the Mystery Object, and the result. No personal details are kept.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-pdf-report"><img src="docs/images/readme/print-exhibit-report.png" alt="Printed exhibit report" width="260"></a><br>The PDF report. A printable copy of Reports with the museum's logo, for sharing with colleagues or funders.</td>
</tr>
</table>

### What visitors see on their phones

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#a-transcript-page"><img src="docs/images/readme/visitor-transcript.png" alt="Transcript page on a phone" width="180"></a><br>A transcript page. Opened from the visitor card at an object. It shows the object's picture and the words of its whisper, in each of the story's languages.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-mystery-object-page"><img src="docs/images/readme/visitor-mystery-object.png" alt="Mystery Object page on a phone" width="180"></a><br>The Mystery Object page. Opened from the card at the Mystery Object. While a token is inside, it shows the words that token is hearing, the conclusion or a prompt.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#nothing-to-read-here"><img src="docs/images/readme/visitor-unavailable-link.png" alt="Link not available page on a phone" width="180"></a><br>Nothing to read here. Shown when a card's link leads nowhere, for example a card from an exhibition that has ended or a link typed wrong.</td>
</tr>
</table>

### System and accounts

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#system-as-an-administrator-sees-it"><img src="docs/images/readme/system-administrator.png" alt="System page for an administrator" width="260"></a><br>System, as an administrator sees it. Staff accounts, museum settings (logo, Wi-Fi network name, and paper size), hub settings (date and time, software version, address, storage, object defaults, backup), and logs.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#system-as-staff-see-it"><img src="docs/images/readme/system-staff-view.png" alt="System page for a staff account" width="260"></a><br>System, as Staff see it. The same settings, without the administrator-only actions.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#adding-a-staff-account"><img src="docs/images/readme/add-staff-account.png" alt="Add staff account page" width="260"></a><br>Adding a staff account. Name, email, role (Administrator or Staff), and a temporary password that the person changes when they first log in.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#editing-a-staff-account"><img src="docs/images/readme/edit-staff-account.png" alt="Edit staff account page" width="260"></a><br>Editing a staff account. Change someone's details or role, reset their password or deactivate the account.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#resetting-a-password"><img src="docs/images/readme/reset-password.png" alt="Reset password dialog" width="260"></a><br>Resetting a password. Gives the person a temporary password to log in with.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#uploading-the-museums-logo"><img src="docs/images/readme/upload-logo.png" alt="Upload logo dialog" width="260"></a><br>Uploading the museum's logo. The logo appears on visitor cards, the PDF report, and transcript pages.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#changing-listening-distances"><img src="docs/images/readme/change-listening-distances.png" alt="Changing listening distances" width="260"></a><br>Changing listening distances. Set how close a visitor must be for each zone, for every object at once. Any single object can be changed on its own page.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#changing-the-date-and-time"><img src="docs/images/readme/change-date-and-time.png" alt="Changing the date and time" width="260"></a><br>Changing the date and time. Sets the hub's clock and time zone, which every report relies on.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#updating-the-software"><img src="docs/images/readme/update-confirmation.png" alt="Update dialog" width="260"></a><br>Updating the software. Explains that the hub and objects restart, how long it takes, and offers a backup first.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#restoring-a-backup"><img src="docs/images/readme/restore-confirmation.png" alt="Restore this backup dialog" width="260"></a><br>Restoring a backup. Shows what the backup holds and asks you to confirm, because it replaces everything on the hub.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#activity"><img src="docs/images/readme/activity-log.png" alt="Activity log" width="260"></a><br>Activity. A record of what staff changed and when, for administrators.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#your-account"><img src="docs/images/readme/your-account.png" alt="Your account page" width="260"></a><br>Your account. Change your own name, email, password, and high contrast setting, which follows you to any device.</td>
</tr>
</table>

### High contrast examples

Every dashboard page also has a high contrast version. Four examples.

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#log-in-in-high-contrast"><img src="docs/images/readme/high-contrast-log-in.png" alt="Log in in high contrast" width="260"></a><br>Log in in high contrast.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#the-dashboard-in-high-contrast"><img src="docs/images/readme/high-contrast-dashboard.png" alt="Dashboard in high contrast" width="260"></a><br>The Dashboard in high contrast.</td>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#story-in-high-contrast"><img src="docs/images/readme/high-contrast-story.png" alt="Story in high contrast" width="260"></a><br>Story in high contrast.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="SCREENSHOTS.md#reports-in-high-contrast"><img src="docs/images/readme/high-contrast-reports.png" alt="Reports in high contrast" width="260"></a><br>Reports in high contrast.</td>
</tr>
</table>

## Stories and Languages

An installation runs one story at a time. A story is the whispering objects and their whispers, the Mystery Object with its conclusion and prompts, and the languages they are offered in. The shape of the story is the museum's choice. It can be a hunt, where each whisper holds clues that lead to other objects; a story told in parts, one part per object, concluded at the Mystery Object; or anything in between.

Staff build the story in the dashboard by uploading audio files and typing or pasting transcripts. There are no folders to copy onto the hub. The faint murmur visitors hear as they approach is made automatically from each whisper. When a story ends, starting a new one keeps the old story's final PDF report and CSV data for download.

Languages are added to the story, not to individual objects, so every object always has the same languages. A language stays a hidden draft until every whisper, transcript, and prompt exists in it, and then staff publish it. Text in any script works, including right-to-left languages such as Arabic and Hebrew.

## Accessibility

- **[Transcripts](SCREENSHOTS.md#a-transcript-page)** for every whisper, the conclusion, and every prompt, on the visitor's own phone, through the visitor cards. Pictures on transcript pages carry descriptions for screen readers.
- **A light that shows playback**, so Deaf and hard-of-hearing visitors can tell when a whisper is playing and when it has counted. The change uses brightness as well as colour, so it reads for colour-blind visitors.
- **Listening distances, volume, and light** set for every object at once, with changes for any single object, so each object suits its space.
- **Sensor placement** that includes children and wheelchair users in every zone (see step 6 of the install guide).
- **A high contrast dashboard** that each staff member can switch on for their own account. The dashboard is designed to meet contrast standards in both themes.

## Reports and Privacy

- echotrace records anonymous journeys. It records which whispers a token heard, in what order, whether it reached the conclusion, and its language. Nothing identifies the person who carried it.
- Tokens store nothing except their fixed ID. A visitor's journey lives on the hub, and checking the token in ends it.
- Reports, the PDF report, and the CSV data contain only these anonymous figures. Everyone with an account can see and export them.
- All data stays on the hub, on the museum's network, unless someone downloads a report or a backup.

## Common Installation Problems

- **Imager does not list the microSD card.** Remove the card reader and connect it again. If the card still does not appear, try another USB port or another card reader.
- **`echotrace.local` does not open.** Wait five minutes after plugging in the hub, then try again. Check that your device is on the same network as the hub, not a guest network, because guest networks often keep devices from seeing each other. Museum IT staff may need to allow devices on the network to find each other by name. This is often called mDNS or Bonjour. Make sure the hub hostname is `echotrace`.
- **The browser shows a security warning.** The staff device does not trust the hub's certificate yet. See step 10. If your device is not listed in step 10, ask your IT helper. In Firefox, also do the Firefox step there.
- **The USB stick has no `echotrace` folder.** The hub writes it to an empty stick formatted as FAT32 or exFAT, which is how most sticks come. Leave the hub switched on. Use a brand-new or freshly formatted stick and plug it into the hub. The hub keeps trying, so the folder appears within a minute. You do not need to rewrite the hub's card.
- **A visitor page will not open on a phone.** The visitor pages use plain HTTP at `http://echotrace.local`. Some phones block plain HTTP pages when a browser setting says HTTPS only. Turn off HTTPS-only mode for the museum network, or try another current browser. The phone must be on the same Wi-Fi network as the hub, not a separate guest network. See **Visitor Wi-Fi** in [Before you start](#before-you-start).
- **The hub asks for a date and time confirmation.** This can happen when the hub cannot reach the internet to set its clock. Open **System › Hub settings**, select **Confirm date and time**, and confirm the date and time shown before approving objects.
- **The dashboard shows the wrong time.** Open **System › Hub settings**, select **Change** beside **Date and time**, choose your time zone and select **Save**. Close the exhibit first if it is open.
- **An approved object never connects.** Check the hub clock confirmation, check that the object card was prepared in step 13, and check that the object and hub are on the same Wi-Fi network.
- **An object is not waiting for approval.** Check that the card holds the object image, that it was prepared at the hub in step 13, that the object is on the museum network, and that its power supply is plugged in firmly. Check that the hostname entered in step 5 matches the name used in step 13. If preparing the card says the card is already prepared or the name is already in use, check whether the card was already prepared for this hub. For a new object whose first preparation used the wrong name, write the object image again with a new, unused hostname, label the card, and repeat step 13.
- **An object does not react when someone with a token comes close.** Unplug the object and check the four sensor wires against the table in step 6, especially that power goes to pin 1 (3.3 volts).
- **There is no sound.** The dashboard names the object that can't play sound. For a whispering object, unplug it and check the five amplifier wires and both speaker wires against step 6. For the Mystery Object, check that the USB audio adapter and earbuds are plugged in (step 7). If the wiring is right and there is still no sound, ask your IT helper to check that the object image's boot settings turned on the audio output.
- **The light shows the wrong colour.** Swap the jumper wires on the red, green, and blue resistors to match your LED's legs.

## Contributing

Bug reports, questions and ideas are welcome. Open an issue on the project's repository and describe what you saw, what you expected, and the steps that led to it. Screenshots help.

If you would like to contribute code or documentation, please open an issue first and describe the change before you start work. echotrace is built to a written design and plan, so some changes may not fit, and there is no guarantee that a contribution will be used. Asking first avoids spending time on work that cannot be merged.

---

## License

Released under the MIT License. See `LICENSE` for details.
