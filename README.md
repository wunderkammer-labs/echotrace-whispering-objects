<img src="echotrace_logo.svg" alt="echotrace logo" width="400">

# echotrace: Whispering Objects

**Jump to:** [Features](#features) · [Visitor Experience](#visitor-experience) · [Learning Goals](#learning-goals) · [Hardware](#hardware-requirements) · [Rough cost](#rough-cost) · [Software](#software-requirements) · [Install Guide](#install-guide) · [Screenshots](#screenshots) · [Stories and Languages](#stories-and-languages) · [Accessibility](#accessibility) · [Reports and Privacy](#reports-and-privacy) · [Documentation](#documentation) · [Installation Problems](#common-installation-problems) · [Contributing](#contributing) · [License](#license)

echotrace is an interactive storytelling installation for museums, galleries and cultural heritage sites. It turns gallery objects into whispering narrators. Each object holds one piece of a larger story and whispers it to visitors who come close. Visitors move from object to object to gather the pieces. When they have heard enough, a final object, the Mystery Object, gives them the conclusion.

Visitors who want to take part carry a small token. Whispering objects notice the token as a visitor approaches: a faint murmur becomes words as the visitor leans in, and the whisper plays clearly once they are close. At the end, the visitor places the token inside the Mystery Object and listens privately. If they have heard enough whispers, they hear the conclusion. If not, they hear a prompt that sends them back into the gallery. Visitors without a token walk through an ordinary, quiet gallery.

Staff run echotrace from a dashboard in a web browser on a computer or tablet already on the museum's network. They write the story, open and close the exhibit each day, check tokens in and out at the desk, fix problems and read reports. Everything runs on the museum's own network. The internet is used only to check for software updates, and updates can also be loaded from a file.

## Features

- **A hub, whispering objects and a Mystery Object**  
  One small computer, the hub, runs the dashboard and coordinates the exhibit. Each whispering object has its own small computer with a distance sensor, a speaker and a light. The Mystery Object has a hidden reader for tokens and private audio. The parts talk to each other over **MQTT**, a common protocol that lets small devices pass short messages over a network. The hub runs Mosquitto, an open-source MQTT program, so this messaging stays on the museum's network.

- **Whispers that grow clear as you approach**  
  Each whispering object has three zones. From about 3 metres it murmurs softly and glows. Closer, words start to surface through the murmur. Within about 70 centimetres the whisper plays clearly from the start. Objects stay silent and dark when no token is near, so visitors who did not choose to take part are not drawn in. A whisper never restarts or talks over someone who is listening, and a visitor who steps back in hears it again from the start.

- **A light that shows what is happening**  
  While a whisper plays, the object's light holds a soft, steady glow. When the visitor has listened long enough for the whisper to count, the light shifts gently in colour and brightness. This tells Deaf and hard-of-hearing visitors when a whisper is playing and when they have heard it.

- **Tokens and personal journeys**  
  Each token carries a **Bluetooth Low Energy (BLE) beacon**, a small battery-powered radio that broadcasts an anonymous ID, and an **NFC tag**, a sticker-sized chip that a reader can identify only when it is held very close. The hub remembers which whispers each token has heard, so every visitor follows their own journey, in any order, at their own pace. Tokens are never linked to a person.

- **A Mystery Object that keeps its secret**  
  The visitor places their token inside the Mystery Object, out of sight, and listens privately. People nearby cannot overhear the conclusion or learn it by watching. The museum decides how many whispers are "enough" and writes the prompts that send visitors back to the gallery.

- **Any number of languages**  
  A story can be offered in as many languages as the museum records. Staff choose a visitor's language when they hand out a token. New languages start as drafts and stay hidden from visitors until every whisper and transcript is in place.

- **Transcripts on visitors' own phones**  
  Every whisper, the conclusion and every prompt has a written transcript. Printed visitor cards beside each object carry a QR code and a short link that open the transcript on the visitor's phone. The Mystery Object's card shows the words the visitor is hearing while their token is inside.

- **Stories written in the dashboard**  
  Staff build the story in the browser: its name, the objects, their whispers and pictures, the Mystery Object, and the languages. They can test any object from the dashboard and preview its transcript page as visitors will see it.

- **Daily routines and plain-language issues**  
  Open Exhibit checks that everything is ready in the morning. Close Exhibit ends the day and clears every token for tomorrow. Problems appear in plain words, sorted by how urgent they are: **Fix now** for problems visitors notice today, **Check today** for problems that will grow if left, and reminders for housekeeping.

- **Reports without personal data**  
  Reports show how many journeys started and finished, how long people listened, which objects are busiest, when the exhibit is busiest, and how reliable the hardware has been. Staff can export a PDF report and the underlying data as a CSV file, a plain spreadsheet file. Every figure is anonymous.

- **High contrast dashboard**  
  Each staff member can switch the dashboard to a high contrast theme from the menu under their name. The setting follows them to any device.

- **Updates and backups**  
  Administrators update the hub and every object from the dashboard, from GitHub or from a downloaded file. A backup file holds the whole exhibit and can rebuild it on a replacement hub.

## Visitor Experience

1. **Choosing to take part**  
   A visitor who wants the objects to whisper to them receives a token at the desk. Nobody is drawn in without choosing.

2. **Being drawn in**  
   As the visitor approaches a whispering object, it begins to murmur and glow. The murmur becomes words as they lean in.

3. **Listening and exploring**  
   Close to the object, the visitor hears its whisper clearly. They look for the other whispering objects in any order and return as often as they like. Depending on the story, whispers may hold clues that point onward or be parts of a story to gather.

4. **The Mystery Object**  
   The visitor places their token inside the Mystery Object and leans in. If they have heard enough, the conclusion is whispered to them alone. If not, they hear a prompt that sends them back to the objects they missed.

5. **Leaving**  
   The visitor hands the token back on the way out. Staff check it in, which clears its journey for the next visitor.

## Learning Goals

- **Constructivist learning through storytelling**  
  Visitors build understanding by gathering and connecting story fragments. Each interaction becomes an act of investigation, mirroring how learning in museums often happens through exploration and curiosity.

- **Embodied cognition and spatial learning**  
  Movement is part of how visitors make sense of information. The zones and the light and sound feedback connect motion, perception and interpretation, showing how physical engagement supports learning.

- **Collaborative and social learning**  
  Each visitor's token records their own journey, so groups and families can compare what they heard, point each other to objects they missed and talk through what the story means, reflecting how people learn through social interaction.

- **Inclusive and multimodal participation**  
  Sound, light and text work together so visitors with different sensory or linguistic backgrounds can take part. Transcripts on the visitor's own phone, a light that shows playback, and stories in many languages follow Universal Design for Learning principles in a museum setting.

- **Reflection and metacognition**  
  The Mystery Object encourages visitors to think about how they formed meaning. Revisiting earlier fragments promotes awareness of their own interpretive process.

## Hardware Requirements

**echotrace needs no soldering.** Every connection in the standard build is a plug, a socket, a screw terminal or a hole in a solderless breadboard. Buy the parts with their pins already fitted, as described below. People who are comfortable with soldering can build permanent wiring if they prefer, but nothing in the project requires it.

The parts below are the ones echotrace is designed and priced around. They are recommendations, not the only choice: each entry says what the part has to do, so you can use something else that does the same job. Some terms used below:

- A **Raspberry Pi** is a small, inexpensive computer about the size of a deck of cards, widely used in museums, schools and workshops.
- The **GPIO header** is the row of 40 metal pins along the edge of a Raspberry Pi. Sensors, amplifiers and lights connect to it.
- A **microSD card** is the small memory card that holds a Raspberry Pi's operating system and files.

### The parts

- **Hub computer** - Runs the staff dashboard, keeps every token's journey, stores the story's audio and reports, and passes messages between the objects. In the combined setup (see [Two ways to set up the Mystery Object](#two-ways-to-set-up-the-mystery-object)) it is also the Mystery Object. It needs built-in Wi-Fi and Bluetooth, at least 1 GB of memory, and a 40-pin GPIO header. **Recommended:** a Raspberry Pi 4 Model B with 1 GB, bought as a kit with its case, power supply and heatsinks. **Also works:** a Raspberry Pi 4 with more memory, or a Raspberry Pi 5. Neither is needed for a normal exhibit. A Raspberry Pi 3 Model B or B+ is enough for a test bench.

- **Whispering object computer, one per object** - Listens for nearby tokens over Bluetooth, reads the distance sensor, plays the whisper and controls the light. It needs built-in Wi-Fi and Bluetooth, a 40-pin GPIO header with the pins already fitted, and more than one processor core so sound, sensing and light do not interrupt each other. **Recommended:** a Raspberry Pi Zero 2 W "with headers" (sometimes sold as a Zero 2 WH). **Also works:** a Raspberry Pi 3, 4 or 5 you already own, as long as it has Wi-Fi, Bluetooth and the header. Avoid the original Raspberry Pi Zero W: it has a single core and struggles with this work.

- **Distance sensor, one per whispering object** - Measures how close the nearest person is, which drives the two closer zones (words surfacing, then the clear whisper). Bluetooth handles the farthest zone. echotrace uses a **time-of-flight sensor**, which measures distance by timing how long a pulse of invisible light takes to bounce back. It needs to read at least 1.2 metres reliably and connect over **I2C**, a standard two-wire protocol that small sensors use to talk to a computer (the cable carries four wires: the two signal wires plus power and ground). **Recommended:** a VL53L1X breakout board with a STEMMA QT or Qwiic socket, connected with a plug-in cable that ends in four jumper sockets (for example SparkFun's flexible Qwiic cable with female jumpers), so no pins need soldering. **Also works:** another VL53L1X board with its pins already fitted, or the wider VL53L5CX if testing in your gallery shows the baseline sensor misses visitors.

- **Amplifier and speaker, one of each per whispering object** - The amplifier turns the computer's digital sound into a signal strong enough to drive a speaker. echotrace uses **I2S**, a standard protocol for sending digital audio from the computer's pins straight to an amplifier. **Recommended:** a MAX98357A I2S amplifier board, bought with its pins already fitted and a screw terminal for the speaker wires (some listings ship the pins loose, which would need soldering, so check the photos), and an enclosed 3 watt, 4 ohm speaker, whose small box does most of the work of making it sound good. **Also works:** a USB audio adapter with a separate amplifier, if you already own suitable audio equipment.

- **Light, one per whispering object** - Glows while the whisper plays and shifts colour and brightness when the whisper counts as heard. It needs separate red, green and blue channels. **Recommended:** a diffused **common-cathode RGB LED**, a single light with red, green and blue inside that share one ground wire, and three 220 ohm resistors, which limit the current so the LED is not damaged. The LED and resistors press into a solderless breadboard. **Also works:** another common-cathode RGB LED of similar size.

- **Solderless breadboard, one per whispering object** - A plastic board full of spring-loaded holes that holds the LED, its resistors and the shared power connections without soldering. **Recommended:** a half-size solderless breadboard. A full-size one also works.

- **Jumper wires** - Short wires with a plug or socket on each end that connect the computer's pins to the breadboard and the amplifier. **Recommended:** female-to-male jumper wires for the breadboard and female-to-female for direct pin-to-pin links. Buy enough packs for every object.

- **Power supplies** - Every computer needs its own steady power. The supply must match the computer's power socket and give enough current. **Recommended:** the official Raspberry Pi 12.5 W micro-USB supply for each Zero 2 W, and the official USB-C supply for the Pi 4 (usually included in the kit). **Also works:** another good-quality supply with the same plug and at least the same rating. Cheap phone chargers often cause random restarts.

- **microSD cards, one per computer** - Hold each computer's operating system, the echotrace software and its audio. **Recommended:** a 32 GB card from a known brand (SanDisk or similar), Class 10 or faster. Blank cards are fine, because you will write the echotrace image onto them.

- **Cases** - Protect each computer from dust, touch and knocks. **Recommended:** the case in the Pi 4 kit for the hub, and a vented case such as the Waveshare PI-ZERO-CASE-B for each Zero 2 W. **Also works:** any case, or a housing built into the exhibit furniture, that leaves room for the cables and air to flow. Metal cases can weaken Wi-Fi and Bluetooth, so check reception with the case fitted. Housings for the sensor, speaker and light are part of your exhibit design.

- **NFC reader for the Mystery Object** - Recognises a token the moment it is placed inside the Mystery Object, and is also used when registering new tokens. It needs to read NTAG213 tags and connect to the GPIO header. **Recommended:** the Waveshare PN532 NFC HAT, a board that presses straight onto the 40-pin header with no wiring. Set its two small switches to I2C. **Also works:** another PN532 reader that connects over I2C.

- **Private listening for the Mystery Object** - Lets the visitor hear the conclusion without anyone nearby overhearing. The final form (a handset, a listening horn, a cupped opening) is up to your exhibit design. **For now:** a pair of wired earbuds, which are used while the project is being built and tested. Never connect earbuds or headphones to a speaker amplifier's terminals.

- **USB audio adapter and OTG cable (separate Mystery Object only)** - A Zero 2 W has no headphone socket, so a separate Mystery Object needs a small USB audio adapter for its earbuds and a **micro-USB OTG cable**, a short adapter that lets the Zero 2 W's small USB socket accept a full-size USB plug. The combined setup does not need these, because the Pi 4 has a headphone socket.

- **Visitor tokens** - Each token is a BLE beacon and an NFC tag joined together in whatever shape suits your story: a stone, a key, a coin, a card. The beacon lets whispering objects notice the visitor. The tag lets the Mystery Object recognise the token exactly when it is placed inside. **Recommended:** a Blue Charm BC011 beacon (it comes with its battery, case and mounting tape) plus an NTAG213 NFC button tag. **Also works:** any beacon that broadcasts one of the common formats (iBeacon, Eddystone or AltBeacon), from any maker, mixed freely, and any NTAG213 tag that fits your token. Beacons that also report their battery level (called Eddystone-TLM) let staff see low batteries before a token goes out. This is helpful but not required. Plan on losing a few tokens.

- **Museum Wi-Fi** - The hub, every object and the staff devices join the same network. Visitors' phones also use it to open transcripts. Because the objects use Bluetooth and Wi-Fi together, check the signal where each object will stand. No dedicated router is needed.

- **Staff computer or tablet** - Any computer or tablet with a current web browser that can join the museum's network. Staff do not install any software on it.

- **A computer to prepare the microSD cards** - Any Windows, macOS or Linux computer you can install a program on. You use it once per card.

- **Two USB sticks** - One carries the hub's security certificate to each staff computer and tablet (install step 9). The other holds the hub's recovery file, which lets a replacement hub take over if the hub ever fails (install step 12). Any small, empty sticks formatted as FAT32 or exFAT work, which is how most sticks are sold. Label them and store the recovery stick somewhere locked.

- **microSD card reader** - Lets that computer write to the cards. Many laptops have a slot. If yours does not, a USB card reader costs a few dollars.

- **Small screwdriver** - A small flat-blade screwdriver for the amplifier's speaker terminals.

### Two ways to set up the Mystery Object

- **Combined:** the hub's Raspberry Pi 4 also runs the Mystery Object. Its NFC reader sits on the hub, and the earbuds plug into the hub's headphone socket. Choose this to have one less computer, power supply, card and case to buy and look after. The hub then has to live inside or right beside the Mystery Object, and if that computer fails, both roles stop. This setup still needs testing before it becomes the default.
- **Separate:** the hub runs on its own Raspberry Pi 4, and the Mystery Object has its own Raspberry Pi Zero 2 W with the NFC reader, a USB audio adapter and the earbuds. Choose this when the hub needs to sit somewhere else, for example near a network socket or in a locked cupboard, or when you want to replace either one without touching the other.

### Rough cost

These are supplier prices recorded on November 3, 2026, in US dollars. Prices and stock change, so check them before you order.

- **Once per installation:** about $100 for the combined hub and Mystery Object, or about $165 if they are separate.
- **Each token:** about $21, a little less in quantity.
- **Shared supplies:** a few dollars for packs of jumper wires and resistors. One pack of 25 resistors covers eight objects.

These figures exclude shipping, taxes, tools, exhibit housings and mounts, token shells, the finished private listening hardware, cabling, printed cards, spares and replacement batteries. The full list, with links to each product, is in the [experience spec, section 11](docs/experience_design.md#11-hardware).

## Software Requirements

- **On the Raspberry Pis:** nothing to install by hand. Each card gets a ready-made echotrace image, a single file that contains Raspberry Pi OS Lite (the Raspberry Pi's own operating system, without a desktop) and the echotrace software, already set up. There is one image for the hub and one for the objects, published with each release.
- **On the computer that prepares the cards:** [Raspberry Pi Imager](https://www.raspberrypi.com/software/), the free program from Raspberry Pi for writing images onto microSD cards.
- **On staff computers and tablets:** a current web browser such as Chrome, Edge, Firefox or Safari. Each device trusts the hub's security certificate once (see the install guide).
- **On visitors' phones:** nothing. Transcripts open in the phone's own browser from the QR code on the visitor card.
- **Internet:** not needed while the exhibit runs. The hub uses it only to check for and download updates, and updates can be loaded from a file instead.

For IT staff: the hub runs the dashboard, the coordination service, a SQLite database and the Mosquitto MQTT broker as system services. Messages between the hub and the objects are encrypted, and each object has its own credentials. Staff pages are served over HTTPS at `https://echotrace.local` using a certificate authority created for each installation. Visitor transcript pages are served over plain HTTP at `http://echotrace.local`, so visitors' phones need no certificate. Those pages hold only public story content. More detail is in [docs/architecture.md](docs/architecture.md) and [docs/deployment.md](docs/deployment.md).

## Install Guide

This guide takes you from parts on a table to a running exhibit with every object connected. It covers installation only. Guides for writing a story, registering tokens, printing visitor cards and running the exhibit each day will follow in the documentation.

Work through the steps in order. Each one says why it matters, what to do and how to tell it worked.

### 1. Gather the parts and tools

**Why:** having everything on the table before you start avoids stopping halfway through a build.

1. Check that you have every part in [Hardware Requirements](#hardware-requirements) for the number of whispering objects you are building, plus the hub, the Mystery Object, your tokens and two empty USB sticks.
2. Decide which Mystery Object setup you are using, combined or separate. It changes the parts for step 7.
3. Find a clear, well-lit table, the computer you will use to prepare the cards, your card reader, a small flat-blade screwdriver, and a pen and some small labels or masking tape.

**It worked if:** every part is in front of you and you know which setup you are building.

### 2. Install Raspberry Pi Imager

**Why:** Imager writes the echotrace software onto each microSD card and stores your network details on the card, so each Raspberry Pi can join the network the first time it starts.

1. On your preparation computer, go to [raspberrypi.com/software](https://www.raspberrypi.com/software/).
2. Download Raspberry Pi Imager for your computer's operating system.
3. Install it as you would any other program, and open it once to check it starts.

**It worked if:** Imager opens and shows its first screen.

### 3. Download the echotrace images

**Why:** each card needs the echotrace image for its role. The hub image runs the dashboard and coordinates the exhibit. The object image runs every whispering object, and the Mystery Object when it is separate.

1. At the top of this repository on GitHub, open **Releases** (on the right of the page on a computer).
2. Under the newest release, open **Assets**.
3. Download the hub image and the object image. Their names include `hub` and `object` and the version number. Leave them as they are: Imager opens them without unzipping.

The release also contains `echotrace-<version>.zip`. You do not need it to install. It is the update file the hub uses later.

**It worked if:** the hub image and the object image are in your Downloads folder.

### 4. Write and label the hub's card

**Why:** the hub's card holds the dashboard and everything the exhibit stores. The name you give the hub here is how every object and staff device finds it.

1. Put a microSD card into your card reader and connect the reader to the preparation computer.
2. Open Raspberry Pi Imager.
3. Choose the device: **Raspberry Pi 4**.
4. Choose the operating system: scroll to the bottom of the list, choose **Use custom**, and select the hub image you downloaded.
5. Choose the storage: select your microSD card. Check the name and size carefully. Imager erases whatever you choose.
6. Imager then offers to customise the operating system. Depending on its version, it shows these settings as a series of screens or behind an **Edit settings** button. Enter:
   - **Hostname:** `echotrace`. This is what makes the hub answer at `echotrace.local`. Type it exactly, in lower case.
   - **Username and password:** a username and a strong password for the computer itself. Staff never use these, but write them down and keep them with the museum's other system passwords.
   - **Wireless LAN:** the museum's Wi-Fi network name and password, and your country. Skip this if the hub will be plugged into the network with a cable.
   - **Locale:** your time zone and keyboard layout.
   - **SSH:** leave it off. echotrace does not need it.
7. Start writing. Imager writes the card and then checks it, which takes several minutes.
8. When Imager says it is finished, remove the card and label it "Hub".

**It worked if:** Imager reports that the write succeeded and the card is labelled.

### 5. Write and label each object's card

**Why:** every whispering object, and the Mystery Object if it is separate, runs from the object image. Each card gets its own name, which is how you recognise the object when it asks to join the hub in step 14.

1. Repeat step 4 for each object, with these changes:
   - Choose **Raspberry Pi Zero 2 W** as the device (or the model you are using).
   - Choose the object image instead of the hub image.
   - Give each card its own hostname, for example `echotrace-object-1`, `echotrace-object-2` and so on, and `echotrace-mystery` for a separate Mystery Object. Use only lower-case letters, numbers and hyphens.
   - Enter the same Wi-Fi details as the hub. Objects connect over Wi-Fi only, so Wireless LAN is required here.
2. Label each card with the hostname you gave it.

**It worked if:** you have one card for every object, each labelled with its own hostname.

### 6. Build each whispering object

**Why:** this connects the sensor, amplifier, speaker and light to the object's computer. Work with the power unplugged the whole time.

The pin numbers below count the pins on the GPIO header. With the header at the top edge of the board, pin 1 is at the end nearest the microSD card slot, on the row closer to the middle of the board (it is usually marked with a small square or the label "1"). Odd numbers run along that row, and even numbers along the outer row.

1. Put the Zero 2 W in its case, following the case's instructions, and leave the header uncovered.
2. **Connect the distance sensor.** Plug the cable into the sensor's STEMMA QT or Qwiic socket. Push the four sockets on the other end onto the header:

   | Sensor wire | Header pin |
   |---|---|
   | Power (VIN, usually red) | Pin 1 (3.3 volts). Never use a 5 volt pin, which can damage the sensor. |
   | Ground (GND, usually black) | Pin 6 |
   | Data (SDA, usually blue) | Pin 3 |
   | Clock (SCL, usually yellow) | Pin 5 |

3. **Connect the amplifier.** Use five jumper wires from the header to the amplifier's labelled pins:

   | Amplifier pin | Header pin |
   |---|---|
   | VIN | Pin 2 or pin 4 (5 volts) |
   | GND | Pin 9 or any other ground pin |
   | BCLK | Pin 12 |
   | LRC | Pin 35 |
   | DIN | Pin 40 |

   Leave the amplifier's GAIN and SD pins unconnected. Pins 12, 35 and 40 are fixed by the Raspberry Pi's sound hardware and cannot be moved.

4. **Connect the speaker.** Loosen the two screws on the amplifier's speaker terminal, put the speaker's red wire into the + side and the black wire into the − side, and tighten the screws. Tug each wire gently to check it is held.

5. **Build the light on the breadboard.** Press the RGB LED into the breadboard so each of its four legs sits in a different row. The longest leg is the shared ground (the common cathode). Press one 220 ohm resistor into the row of each of the three colour legs, bridging to an empty row. Then connect jumper wires:

   | From | To |
   |---|---|
   | The resistor on the red leg | Pin 32 |
   | The resistor on the green leg | Pin 33 |
   | The resistor on the blue leg | Pin 37 |
   | The longest leg (ground) | Pin 39 |

   Check which leg is which colour on your LED's product page; the order of the red, green and blue legs differs between makers.

6. **Mount the sensor.** Fix the sensor at about chest height, angled slightly down, facing where visitors will stand. Keep its view clear for at least 3 or 4 metres: it measures the nearest surface in front of it, so a wall, door or chair in its path reads as a person standing there. If two objects are near each other, angle their sensors away from each other. Check that children and wheelchair users are inside its view.

7. Place the computer, breadboard, amplifier and speaker in or near the object so the wires are not pulled tight, and leave space around the computer for air.

The full wiring table, with the computer's internal pin names for IT staff, is in [docs/hardware_setup.md](docs/hardware_setup.md).

**It worked if:** every wire matches the tables above and nothing is loose. You test the object from the dashboard in step 15.

### 7. Build the Mystery Object

**Why:** the Mystery Object needs a reader to recognise placed tokens and private audio for the conclusion. It has no distance sensor, light or speaker.

1. **Set the NFC reader to I2C.** The Waveshare PN532 NFC HAT can talk to the computer three ways, and echotrace uses I2C. On the HAT:
   - Move the jumper caps so **I0** is set to **H** and **I1** to **L**.
   - Set the row of eight small switches so only the 5th and 6th (marked **SCL** and **SDA**) are **ON**. All the others are off.
   - Fit a jumper cap from **RSTPDN** to **D20**, and another from **INT0** to **D16**. These let the computer reset the reader and know when it has read a tag.
2. **Fit the reader and the earbuds.** Do this with the power unplugged.
   - **Combined setup:** press the HAT firmly onto the hub's 40-pin header. Plug the earbuds into the hub's headphone socket.
   - **Separate setup:** press the HAT onto the Mystery Object's Zero 2 W. Plug the OTG cable into the Zero 2 W's socket marked USB (not the one marked PWR IN), plug the USB audio adapter into the OTG cable, and plug the earbuds into the adapter.
3. **Place the reader.** The reader picks up a tag only over its coil, the printed loop on the board. Fix the board directly under the floor of the recess, slot or drawer where the token will rest, with the coil centred under the token. Keep the gap between the coil and the token to about a centimetre or less, and keep metal out of the gap.

**It worked if:** the switches and jumpers match the list above, the reader sits firmly on the header under the token's resting place, and the earbuds are plugged in. You test it in step 15.

### 8. Assemble each token

**Why:** the beacon and the NFC tag must stay together, because the hub pairs them as one token when you register it.

1. Switch on the beacon if it has a switch, following its instructions.
2. Stick the NFC tag to the beacon, or fix both inside your token's shell. The BC011's own mounting tape works for this. Put the tag on the side of the token that will face the reader when the token is placed in the Mystery Object.
3. Write a short number on each token, such as 01, 02, 03. Staff use this number at the desk.

**It worked if:** each token is one piece, numbered, with its beacon switched on. Registering tokens in the dashboard comes after installation.

### 9. Start the hub with the USB stick plugged in

**Why:** on its first start, the hub creates the security certificate that protects the dashboard, and writes a copy to the USB stick. You carry that copy to each staff computer and tablet in step 10. Carrying it by hand, rather than downloading it over the network, is what makes it trustworthy.

1. Put the card labelled "Hub" into the hub's microSD slot.
2. Plug one of the empty USB sticks into one of the hub's USB sockets.
3. If the hub uses a network cable, plug it in now.
4. Plug in the hub's power supply. There is no power switch.
5. Wait about five minutes. The first start takes longer than later ones while the hub sets itself up.
6. Unplug the USB stick. It now holds a folder named `echotrace` with two files: `echotrace-certificate.crt`, the certificate, and `echotrace-fingerprint.txt`, its fingerprint (a long code that identifies this exact certificate).

Keep the stick somewhere safe and label it "echotrace certificate". You need it again whenever a new staff computer or tablet starts using the dashboard.

**It worked if:** the hub's red light stays on, and the stick holds the `echotrace` folder with both files.

### 10. Trust the certificate on each staff computer and tablet

**Why:** the hub encrypts everything staff type, including passwords, using a **certificate**, a digital file that proves to a browser that it is really talking to your hub. Because the hub made its own certificate, each staff device has to be told once to trust it. Before you install it, you compare its fingerprint with the one on the stick, which confirms the file is the one your hub made.

Open `echotrace-fingerprint.txt` on any computer first. It lists two fingerprints: **SHA-256**, the long one most devices show, and **SHA-1**, the shorter one Windows shows. They are the same certificate written two ways.

Each staff device must be on the same network as the hub.

**Windows (Edge and Chrome)**

1. Plug in the USB stick and open the `echotrace` folder.
2. Double-click `echotrace-certificate.crt`, then select **Open**.
3. Select **Install Certificate**, choose **Current User**, and select **Next**.
4. Choose **Place all certificates in the following store**, select **Browse**, choose **Trusted Root Certification Authorities**, and select **OK**, then **Next**, then **Finish**.
5. Windows shows a security warning with a **Thumbprint**. Check that it matches the SHA-1 fingerprint in the text file, character for character. If it matches, select **Yes**. If it does not, select **No** and stop.

**Mac (Safari and Chrome)**

1. Plug in the USB stick and open the `echotrace` folder.
2. Double-click `echotrace-certificate.crt`. Keychain Access opens. If it asks which keychain, choose **login** and select **Add**.
3. In Keychain Access, select **login** on the left and **Certificates** at the top, then double-click the certificate whose name starts with **echotrace**.
4. Scroll to **Fingerprints** and check that **SHA-256** matches the SHA-256 fingerprint in the text file. If it does not, delete the certificate and stop.
5. Open **Trust**, set **When using this certificate** to **Always Trust**, close the window, and enter your Mac password to confirm.

**iPad**

1. Plug the USB stick into the iPad. iPads with a Lightning port need Apple's Lightning to USB camera adapter.
2. Open the **Files** app, find the stick under **Locations**, open the `echotrace` folder and tap `echotrace-certificate.crt`. The iPad says the profile was downloaded.
3. Open **Settings**, tap **Profile Downloaded** near the top, and tap the certificate to see its details. Under **More Details**, check that the **SHA-256** fingerprint matches the text file. If it does not, tap **Remove** and stop.
4. Tap **Install**, enter the iPad's passcode, and tap **Install** again.
5. Go to **Settings › General › About › Certificate Trust Settings** and turn on full trust for the **echotrace** certificate.

**Android tablet**

1. Plug the USB stick into the tablet. Most tablets with a USB-C port accept a USB-C stick, or a standard stick through a USB-C adapter.
2. Open **Settings** and search for **certificate**. Choose **CA certificate** (on some tablets it is under **Security › Encryption & credentials › Install a certificate**).
3. Select **Install anyway**, then choose `echotrace-certificate.crt` from the stick.
4. Search Settings for **Trusted credentials**, open the **User** tab and tap the **echotrace** certificate. Check that its SHA-256 fingerprint matches the text file. If it does not, remove it and stop.

**Firefox, on any computer**

Firefox can keep its own list of trusted certificates. If Firefox still shows a warning after the steps above, open Firefox **Settings › Privacy & Security**, scroll to **Certificates**, select **View Certificates**, open **Authorities**, select **Import**, choose `echotrace-certificate.crt`, and tick **Trust this CA to identify websites**.

**It worked if:** going to `https://echotrace.local` in the browser opens the hub with no security warning.

### 11. Create the administrator account

**Why:** the first account is the administrator, who can add other staff accounts and change settings.

<img src="docs/images/readme/first-time-setup.png" alt="The Set up this hub page, with fields for full name, email, username and password" width="640">

1. On a staff device that trusts the certificate, go to `https://echotrace.local`. The hub shows **Set up this hub**.
2. Enter your full name and email. The username is made from your name as you type.
3. Choose a password of at least 10 characters and store it somewhere safe.
4. Select **Create administrator account**.

If you are replacing a hub and have a backup file from the old one, select **Restore from a backup** instead. This puts the old exhibit back exactly as it was, including its accounts.

**It worked if:** the hub moves on to **Make a recovery stick**.

### 12. Make the recovery stick

**Why:** the hub's identity (the keys behind its certificate and every object's credentials) lives only on the hub. If the hub fails, a replacement hub loaded from this stick keeps that identity, so staff devices and objects carry on working without being set up again. The stick holds the keys to the whole installation, so it is locked with a passphrase and kept apart from the certificate stick.

1. Straight after you create the administrator account, the hub shows **Make a recovery stick**.
2. Choose a passphrase: a long phrase of several words works well. Type it twice.
3. Write the passphrase down and store it somewhere other than the stick, for example in the museum's password manager or safe. Without it the stick cannot be used, and nobody can recover it for you.
4. Plug the second, empty USB stick into the hub. Do not use the certificate stick.
5. Select **Write recovery stick**. The hub writes a folder named `echotrace-recovery` to the stick.
6. Unplug the stick, label it "echotrace recovery", and lock it away.

If you do not have a second stick to hand, select **Do this later**. Until the stick is made, Issues shows a **Check today** issue, and you can make it from **System › Backup and restore**.

**It worked if:** you land on the Dashboard with a welcome message, and the recovery stick holds the `echotrace-recovery` folder.

### 13. Start the objects

**Why:** with the hub running and set up, each object can find it and ask to join.

1. Put each object's labelled card into its computer.
2. Plug in each object's power supply.
3. Wait about five minutes for the first start.

**It worked if:** each object's small green light flickers and then settles.

### 14. Approve each object

**Why:** an object only gets its own credentials once an administrator approves it. This keeps another device on the network from pretending to be one of your objects.

1. In the dashboard, open **System**. Objects waiting to join are listed under **Hub settings** by the hostname you gave them in step 5.
2. Check each name against the labels on your cards. Approve only names you recognise.
3. Select **Approve** for each one. The hub sends that object its own credentials, and the object connects.

In the combined setup the hub runs the Mystery Object itself, so there is no separate Mystery Object to approve. You link each approved object to its place in the story when you add objects on the Story page.

After you approve objects, the hub's identity has changed, so the recovery stick is out of date. Issues shows a reminder. Plug the recovery stick into the hub, open **System › Backup and restore**, select **Update recovery stick**, type the passphrase, and unplug the stick when the hub says it is done. Approve every object first, then update the stick once.

**It worked if:** every object you built is approved and shows as connected, and the reminder to update the recovery stick has cleared.

### 15. Check every object

**Why:** this confirms each object can speak and the Mystery Object can read tokens before the exhibit opens.

1. On the Dashboard, select **Test an object** and test each whispering object in turn. The object plays its whisper so you can hear it in the gallery. Testing needs a story with audio and the object linked to it, so if you have not written the story yet, come back to this step once you have.
2. Test the Mystery Object the same way. It plays the conclusion through the earbuds.
3. Open **Open Exhibit**. Its check covers every object, including the Mystery Object's reader.

**It worked if:** every object plays and Open Exhibit shows no problems with the objects.

Installation is complete. Next, write your story, register your tokens and print visitor cards. Guides for these will follow in the documentation.

## Screenshots

These screenshots come from the approved design. The sample story is "The Keeper's Last Light" at the Harbour Light Museum. The dashboard is shown in its standard light theme, with a few high contrast examples at the end. Click or tap any screenshot to open it full size.

### Getting in and first-time setup

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/log-in.png"><img src="docs/images/readme/log-in.png" alt="Log in page" width="260"></a><br>Log in. Staff sign in with their username and password.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/choose-your-password.png"><img src="docs/images/readme/choose-your-password.png" alt="Choose your password page" width="260"></a><br>Choose your password. Shown the first time someone logs in with a temporary password from an administrator, so they can set their own.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/first-time-setup.png"><img src="docs/images/readme/first-time-setup.png" alt="Set up this hub page" width="260"></a><br>First-time setup. The first page a new hub shows. You create the administrator account here, or restore a backup if you are replacing a hub.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/setup-restore-backup.png"><img src="docs/images/readme/setup-restore-backup.png" alt="Restore this backup dialog over the setup page" width="260"></a><br>Restoring a backup on a new hub. Before restoring, the hub shows which story, date and software version the backup holds, and asks you to confirm.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/first-dashboard.png"><img src="docs/images/readme/first-dashboard.png" alt="Dashboard with no story yet" width="260"></a><br>The Dashboard on day one. There is no story yet, so the exhibit stays closed and the Dashboard points you to Story.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/hub-restarting.png"><img src="docs/images/readme/hub-restarting.png" alt="The hub is restarting page" width="260"></a><br>The hub restarting. Shown while the hub installs an update on itself and the objects. The page opens Log in again when the hub is back.</td>
</tr>
</table>

### Dashboard and Issues

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-normal-day.png"><img src="docs/images/readme/dashboard-normal-day.png" alt="Dashboard on a normal open day" width="260"></a><br>Dashboard on a normal day. The home page. It shows how many tokens are out, whispers heard and conclusions reached today, when the last whisper played, quick actions for common tasks, and any issues.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-something-wrong.png"><img src="docs/images/readme/dashboard-something-wrong.png" alt="Dashboard with a Fix now issue" width="260"></a><br>Dashboard when something is wrong. A problem visitors would notice today appears at the top in red, with the action that fixes it.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-closed.png"><img src="docs/images/readme/dashboard-closed.png" alt="Dashboard while the exhibit is closed" width="260"></a><br>Dashboard while closed. Objects are silent and nothing is recorded. The Dashboard keeps the last day's figures and offers Open Exhibit.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-check-out.png"><img src="docs/images/readme/dashboard-check-out.png" alt="Check out a token dialog" width="260"></a><br>Checking out a token. Enter the token's number and the visitor's language as you hand it over.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-check-in.png"><img src="docs/images/readme/dashboard-check-in.png" alt="Check in a token dialog" width="260"></a><br>Checking in a token. Enter the number when the visitor hands it back. This ends the visitor's journey and clears the token for the next visitor.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-test-an-object.png"><img src="docs/images/readme/dashboard-test-an-object.png" alt="Test an object dialog" width="260"></a><br>Testing an object. Find an object by name or location and have it play its whisper, to check it when a visitor reports a problem.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-account-menu.png"><img src="docs/images/readme/dashboard-account-menu.png" alt="Account menu open in the top bar" width="260"></a><br>The account menu. Opens from your name in the top bar, with User settings, the high contrast switch and Log out.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/dashboard-tablet.png"><img src="docs/images/readme/dashboard-tablet.png" alt="Dashboard on a tablet" width="260"></a><br>The Dashboard on a tablet. Every page works on a tablet, for staff who work at the desk or walk the gallery.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/issues.png"><img src="docs/images/readme/issues.png" alt="Issues page" width="260"></a><br>Issues. Everything that needs attention, most serious first: Fix now, Check today, then reminders. Each issue says what is wrong in plain words and links to the fix.</td>
</tr>
</table>

### Opening and closing

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/open-exhibit-not-ready.png"><img src="docs/images/readme/open-exhibit-not-ready.png" alt="Open Exhibit with problems to fix" width="260"></a><br>Open Exhibit, not ready. The morning check lists what is stopping the exhibit from opening, such as an object that has gone silent, with a way to fix each one.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/open-exhibit-all-ready.png"><img src="docs/images/readme/open-exhibit-all-ready.png" alt="Open Exhibit with everything ready" width="260"></a><br>Open Exhibit, all ready. Every object is working and the story is published. Select Open Exhibit and the objects start listening for tokens.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/close-exhibit.png"><img src="docs/images/readme/close-exhibit.png" alt="Close Exhibit page" width="260"></a><br>Close Exhibit. The end-of-day routine. It shows how the day went, which tokens are still out, and what will happen when you close.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/close-exhibit-confirm.png"><img src="docs/images/readme/close-exhibit-confirm.png" alt="Close for the day dialog" width="260"></a><br>Closing for the day. A last confirmation. Closing checks in every token that came back and marks lost any that did not, so tomorrow starts clean.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/closed-for-the-day.png"><img src="docs/images/readme/closed-for-the-day.png" alt="Dashboard right after closing" width="260"></a><br>Closed for the day. The Dashboard confirms the exhibit is closed. Objects stay silent until someone opens the exhibit again.</td>
</tr>
</table>

### Story

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/story-overview.png"><img src="docs/images/readme/story-overview.png" alt="Story page" width="260"></a><br>Story. The whole story on one page: its objects, the Mystery Object and its languages. Missing audio or transcripts show at a glance.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/add-whispering-object.png"><img src="docs/images/readme/add-whispering-object.png" alt="Add whispering object page" width="260"></a><br>Adding a whispering object. Give the object a name and location, then add its whisper and transcript in each language.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/object-detail.png"><img src="docs/images/readme/object-detail.png" alt="Object detail page" width="260"></a><br>An object's page. Everything about one object: its details and picture, its whisper and transcript in each language, an optional prompt, and its listening distances, volume and light.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/upload-picture.png"><img src="docs/images/readme/upload-picture.png" alt="Upload picture dialog" width="260"></a><br>Adding a picture. The object's picture appears on its transcript page, with a description for visitors who use a screen reader.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/see-it-as-visitors-do.png"><img src="docs/images/readme/see-it-as-visitors-do.png" alt="Preview of an object's transcript page on a phone" width="260"></a><br>See it as visitors do. A preview of the object's transcript page as it appears on a visitor's phone.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/add-mystery-object.png"><img src="docs/images/readme/add-mystery-object.png" alt="Add Mystery Object page" width="260"></a><br>Adding the Mystery Object. Set how many whispers a visitor must hear to receive the conclusion, then add the conclusion and the general prompt in each language.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/mystery-object-detail.png"><img src="docs/images/readme/mystery-object-detail.png" alt="Mystery Object page" width="260"></a><br>The Mystery Object's page. The conclusion, the general prompt, what counts as enough, and the volume.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/add-language.png"><img src="docs/images/readme/add-language.png" alt="Add language dialog" width="260"></a><br>Adding a language. Choose from every recorded language, or type a name if yours is not listed. A new language starts as a draft that visitors cannot see.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/publish-language.png"><img src="docs/images/readme/publish-language.png" alt="Publishing a language" width="260"></a><br>Publishing a language. Once every whisper, transcript and prompt is in place, Publish offers the language to visitors.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/remove-language.png"><img src="docs/images/readme/remove-language.png" alt="Remove language dialog" width="260"></a><br>Removing a draft language. Deletes the draft and its files after you confirm.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/rename-story.png"><img src="docs/images/readme/rename-story.png" alt="Rename story dialog" width="260"></a><br>Renaming the story. The new name shows across the dashboard, in Reports and on visitor cards printed afterwards.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/story-order.png"><img src="docs/images/readme/story-order.png" alt="Story order dialog" width="260"></a><br>Story order. Set the order of the objects. When a visitor has missed several whispers, the Mystery Object's prompt points them to the first one in this order.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/start-a-new-story.png"><img src="docs/images/readme/start-a-new-story.png" alt="Start a new story page" width="260"></a><br>Starting a new story. Retires the current story and starts a fresh one. The old story's final PDF report and CSV data are kept for download.</td>
</tr>
</table>

### Tokens

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/tokens.png"><img src="docs/images/readme/tokens.png" alt="Tokens page" width="260"></a><br>Tokens. Every registered token with its number, whether it is out, at the desk or lost, its battery level and when it was last seen. Check tokens in and out here too.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/register-tokens.png"><img src="docs/images/readme/register-tokens.png" alt="Register tokens page" width="260"></a><br>Registering tokens. Lists the new beacons the hub can hear, strongest signal first, so you can find the one in your hand.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/register-token-dialog.png"><img src="docs/images/readme/register-token-dialog.png" alt="Register token dialog" width="260"></a><br>Registering one token. Give it a number, then place it in the Mystery Object so the hub can pair its beacon with its NFC tag.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/mark-lost.png"><img src="docs/images/readme/mark-lost.png" alt="Mark lost dialog" width="260"></a><br>Marking a token lost. For a token that never came back. Its journey ends, and if it turns up later, checking it in returns it to the desk.</td>
</tr>
</table>

### Visitor cards and printing

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/visitor-cards.png"><img src="docs/images/readme/visitor-cards.png" alt="Visitor Cards page" width="260"></a><br>Visitor Cards. Every card the exhibit needs, which ones need printing after a change, and a choice of three layouts.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/visitor-cards-print-menu.png"><img src="docs/images/readme/visitor-cards-print-menu.png" alt="Print menu on Visitor Cards" width="260"></a><br>Printing cards. Print this card, all cards, or only the new and changed cards.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-card-side-by-side.png"><img src="docs/images/readme/print-card-side-by-side.png" alt="Visitor card, side by side layout" width="260"></a><br>A visitor card, side by side layout. Object name, museum logo, QR code and short link to the transcript, and the Wi-Fi network name.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-card-logo-on-top.png"><img src="docs/images/readme/print-card-logo-on-top.png" alt="Visitor card, logo on top layout" width="260"></a><br>A visitor card, logo on top layout.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-card-upright.png"><img src="docs/images/readme/print-card-upright.png" alt="Visitor card, upright layout" width="180"></a><br>A visitor card, upright layout.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-sheet-side-by-side.png"><img src="docs/images/readme/print-sheet-side-by-side.png" alt="Printed sheet of side by side cards" width="260"></a><br>A printed sheet of side by side cards, ready to cut out.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-sheet-logo-on-top-and-upright.png"><img src="docs/images/readme/print-sheet-logo-on-top-and-upright.png" alt="Printed sheets of logo on top and upright cards" width="260"></a><br>Printed sheets of the logo on top and upright cards.</td>
</tr>
</table>

### Reports

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-overview.png"><img src="docs/images/readme/reports-overview.png" alt="Reports page" width="260"></a><br>Reports. How the exhibit is doing over any period: journeys started and finished, typical listening time, journeys over time, busiest times, how each object performs, reliability, and every journey. Every figure is anonymous.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-by-month.png"><img src="docs/images/readme/reports-by-month.png" alt="Reports grouped by month" width="260"></a><br>Reports over a long period. Over longer ranges, the charts group journeys by week or by month.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-choosing-dates.png"><img src="docs/images/readme/reports-choosing-dates.png" alt="Time range menu on Reports" width="260"></a><br>Choosing dates. Quick choices from Today to the whole exhibit, or any start and end date.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-choosing-languages.png"><img src="docs/images/readme/reports-choosing-languages.png" alt="Languages menu on Reports" width="260"></a><br>Choosing languages. Show the whole page for one language, several or all of them.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-export-menu.png"><img src="docs/images/readme/reports-export-menu.png" alt="Export menu on Reports" width="260"></a><br>Exporting. Download a PDF report of the page as it stands, or the CSV data: a spreadsheet file with one row per journey for the same dates and languages, for your own analysis.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-issue-history.png"><img src="docs/images/readme/reports-issue-history.png" alt="Issue history page" width="260"></a><br>Issue history. Every issue raised in the chosen period, with when it was raised, how serious it was, what happened and when it was resolved.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reports-journey.png"><img src="docs/images/readme/reports-journey.png" alt="A single journey" width="260"></a><br>One journey. Each step of one token's visit in order: when it was checked out, each whisper heard, each time it was placed in the Mystery Object, and the result. No personal details are kept.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/print-exhibit-report.png"><img src="docs/images/readme/print-exhibit-report.png" alt="Printed exhibit report" width="260"></a><br>The PDF report. A printable copy of Reports with the museum's logo, for sharing with colleagues or funders.</td>
</tr>
</table>

### What visitors see on their phones

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/visitor-transcript.png"><img src="docs/images/readme/visitor-transcript.png" alt="Transcript page on a phone" width="180"></a><br>A transcript page. Opened from the visitor card at an object. It shows the object's picture and the words of its whisper, in each of the story's languages.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/visitor-mystery-object.png"><img src="docs/images/readme/visitor-mystery-object.png" alt="Mystery Object page on a phone" width="180"></a><br>The Mystery Object page. Opened from the card at the Mystery Object. While a token is inside, it shows the words that token is hearing: the conclusion or a prompt.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/visitor-unavailable-link.png"><img src="docs/images/readme/visitor-unavailable-link.png" alt="Link not available page on a phone" width="180"></a><br>Nothing to read here. Shown when a card's link leads nowhere, for example a card from an exhibition that has ended or a link typed wrong.</td>
</tr>
</table>

### System and accounts

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/system-administrator.png"><img src="docs/images/readme/system-administrator.png" alt="System page for an administrator" width="260"></a><br>System, as an administrator sees it. Staff accounts, museum settings (logo, Wi-Fi network name, paper size), hub settings (date and time, software version, address, storage, object defaults, backup) and logs.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/system-staff-view.png"><img src="docs/images/readme/system-staff-view.png" alt="System page for a staff account" width="260"></a><br>System, as Staff see it. The same settings, without the administrator-only actions.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/add-staff-account.png"><img src="docs/images/readme/add-staff-account.png" alt="Add staff account page" width="260"></a><br>Adding a staff account. Name, email, role (Administrator or Staff) and a temporary password that the person changes when they first log in.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/edit-staff-account.png"><img src="docs/images/readme/edit-staff-account.png" alt="Edit staff account page" width="260"></a><br>Editing a staff account. Change someone's details or role, reset their password or deactivate the account.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/reset-password.png"><img src="docs/images/readme/reset-password.png" alt="Reset password dialog" width="260"></a><br>Resetting a password. Gives the person a temporary password to log in with.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/upload-logo.png"><img src="docs/images/readme/upload-logo.png" alt="Upload logo dialog" width="260"></a><br>Uploading the museum's logo. The logo appears on visitor cards, the PDF report and transcript pages.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/change-listening-distances.png"><img src="docs/images/readme/change-listening-distances.png" alt="Changing listening distances" width="260"></a><br>Changing listening distances. Set how close a visitor must be for each zone, for every object at once. Any single object can be changed on its own page.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/change-date-and-time.png"><img src="docs/images/readme/change-date-and-time.png" alt="Changing the date and time" width="260"></a><br>Changing the date and time. Sets the hub's clock and time zone, which every report relies on.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/update-confirmation.png"><img src="docs/images/readme/update-confirmation.png" alt="Update dialog" width="260"></a><br>Updating the software. Explains that the hub and objects restart, how long it takes, and offers a backup first.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/restore-confirmation.png"><img src="docs/images/readme/restore-confirmation.png" alt="Restore this backup dialog" width="260"></a><br>Restoring a backup. Shows what the backup holds and asks you to confirm, because it replaces everything on the hub.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/activity-log.png"><img src="docs/images/readme/activity-log.png" alt="Activity log" width="260"></a><br>Activity. A record of what staff changed and when, for administrators.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/your-account.png"><img src="docs/images/readme/your-account.png" alt="Your account page" width="260"></a><br>Your account. Change your own name, email and password, and your high contrast setting, which follows you to any device.</td>
</tr>
</table>

### High contrast examples

Every dashboard page also has a high contrast version. Four examples:

<table>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/high-contrast-log-in.png"><img src="docs/images/readme/high-contrast-log-in.png" alt="Log in in high contrast" width="260"></a><br>Log in in high contrast.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/high-contrast-dashboard.png"><img src="docs/images/readme/high-contrast-dashboard.png" alt="Dashboard in high contrast" width="260"></a><br>The Dashboard in high contrast.</td>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/high-contrast-story.png"><img src="docs/images/readme/high-contrast-story.png" alt="Story in high contrast" width="260"></a><br>Story in high contrast.</td>
</tr>
<tr>
<td width="33%" valign="top" align="center"><a href="docs/images/readme/high-contrast-reports.png"><img src="docs/images/readme/high-contrast-reports.png" alt="Reports in high contrast" width="260"></a><br>Reports in high contrast.</td>
</tr>
</table>

## Stories and Languages

An installation runs one story at a time. A story is the whispering objects and their whispers, the Mystery Object with its conclusion and prompts, and the languages they are offered in. The shape of the story is the museum's choice: a hunt, where each whisper holds clues that lead to other objects; a story told in parts, one part per object, concluded at the Mystery Object; or anything in between.

Staff build the story in the dashboard by uploading audio files and typing or pasting transcripts. There are no folders to copy onto the hub. The faint murmur visitors hear as they approach is made automatically from each whisper. When a story ends, starting a new one keeps the old story's final PDF report and CSV data for download.

Languages are added to the story, not to individual objects, so every object always has the same languages. A language stays a hidden draft until every whisper, transcript and prompt exists in it, and then staff publish it. Text in any script works, including right-to-left languages such as Arabic and Hebrew.

## Accessibility

- **Transcripts** for every whisper, the conclusion and every prompt, on the visitor's own phone, through the visitor cards. Pictures on transcript pages carry descriptions for screen readers.
- **A light that shows playback**, so Deaf and hard-of-hearing visitors can tell when a whisper is playing and when it has counted. The change uses brightness as well as colour, so it reads for colour-blind visitors.
- **Listening distances, volume and light** set for every object at once, with changes for any single object, so each object suits its space.
- **Sensor placement** that includes children and wheelchair users in every zone (see step 6 of the install guide).
- **A high contrast dashboard** that each staff member can switch on for their own account. The dashboard is designed to meet contrast standards in both themes.

Version 1's visitor support presets (such as "low vision" or "sensory-friendly") are not part of version 2.

## Reports and Privacy

- echotrace records anonymous journeys: which whispers a token heard, in what order, whether it reached the conclusion, and its language. Nothing identifies the person who carried it.
- Tokens store nothing except their fixed ID. A visitor's journey lives on the hub, and checking the token in ends it.
- Reports, the PDF report and the CSV data contain only these anonymous figures. Everyone with an account can see and export them.
- All data stays on the hub, on the museum's network, unless someone downloads a report or a backup.

## Documentation

The current version 2 documents are:

- **[Experience design spec](docs/experience_design.md)**: what echotrace does for visitors and staff, and why. Includes the full hardware list with prices.
- **[Hardware setup](docs/hardware_setup.md)**: wiring for a whispering object and its configuration file.
- **[Architecture](docs/architecture.md)**: how the hub, objects and dashboard fit together, for IT staff and developers.
- **[Deployment](docs/deployment.md)**: how the software is laid out on the hub, for IT staff.
- **[Developer guide](docs/developer_guide.md)**: setting up a development copy and running the simulator.
- **[Contributing](CONTRIBUTING.md)**: how to report a problem or offer a change.

Guides for writing a story, registering tokens, printing visitor cards and running the exhibit each day are **coming**.

## Common Installation Problems

- **Imager does not list the microSD card.** Remove the card reader and connect it again. If the card still does not appear, try another USB port or another card reader.
- **`echotrace.local` does not open.** Wait five minutes after plugging in the hub, then try again. Check that your device is on the same network as the hub, not a guest network: guest networks often keep devices from seeing each other. Museum IT staff may need to allow devices on the network to find each other by name, which uses a protocol called mDNS (multicast DNS).
- **The browser shows a security warning.** The staff device does not trust the hub's certificate yet. See step 10. In Firefox, also do the Firefox step there.
- **The USB stick has no `echotrace` folder.** The hub writes it only on its first start, to a stick formatted as FAT32 or exFAT, which is how most sticks come. Unplug the hub, put the stick back in, rewrite the hub's card (step 4) and start again from step 9.
- **An object is not waiting for approval.** Check that its card holds the object image, that you entered the same Wi-Fi details as the hub, and that its power supply is plugged in firmly. If its name is spelled differently from its label, check the hostname you typed in step 5.
- **An object does not react when someone with a token comes close.** Unplug the object and check the four sensor wires against the table in step 6, especially that power goes to pin 1 (3.3 volts).
- **There is no sound.** Unplug the object and check the five amplifier wires and both speaker wires against step 6.
- **The light shows the wrong colour.** Swap the jumper wires on the red, green and blue resistors to match your LED's legs.

## Contributing

Bug reports, questions and ideas are welcome. Open an issue on the project's repository and describe what you saw, what you expected, and the steps that led to it. Screenshots help.

If you would like to contribute code or documentation, please open an issue first and describe the change before you start work. echotrace is built to a written design and plan, so some changes may not fit, and there is no guarantee that a contribution will be used. Asking first avoids spending time on work that cannot be merged.

The development setup, checks and rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## License

Released under the MIT License. See `LICENSE` for details.
