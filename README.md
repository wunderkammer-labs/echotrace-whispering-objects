<img src="echotrace_logo.svg" alt="echotrace logo" width="400">

# echotrace: Whispering Objects

> **Status, December 13, 2026.** echotrace version 2 is being built. This README describes version 2 as designed. The screenshots come from the approved designs, not the running software. The install guide describes installation as it works in the first release.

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

## Admin Dashboard Highlights

The admin dashboard provides clear, real-time control over the installation. It is designed for museum staff and requires no programming knowledge. Each section offers visual feedback, simple controls, and instant updates through MQTT communication.

1. **Overview**  
   Acts as a command center that recommends the next safe task, summarizes the active story, highlights current issues, and links directly into the main staff workflows. It also shows live narrative state and allows staff to reset the exhibit state for a fresh visitor run.

2. **Set Up Exhibit**  
   Guides staff through first-run tasks such as selecting a story pack, naming objects for staff use, choosing a starting visitor mode, checking hardware, and confirming that the exhibit is ready to move into daily operation. This is the recommended starting point after installation or exhibition changes.

3. **Open Exhibit**  
   Provides a simple opening routine for front-line staff. It surfaces the current system status, highlights any blockers that need attention, confirms the day’s operating mode, and offers one-click sound, light, sensor, and reconnect tests.

4. **Object Status**  
     Lists all active objects with their staff-facing names, roles, and current status. Each entry includes a System Health panel showing CPU temperature, disk usage, memory usage, and uptime at a glance. Color-coded indicators (green, yellow, red) help you spot overheating or storage issues before they cause problems. Quick tools to test light, audio, and sensor behavior are available along with reconnect controls. Select an object from the dropdown to view and edit its full configuration through a form with real-time validation. No SSH access required.

5. **Support Visitors**  
    Helps staff work from broad support changes to narrow ones. Presets can be applied first, whole-gallery settings can be adjusted when needed, and per-object support settings can be used only when one object needs special handling. All updates take effect immediately.

6. **Change Story**  
    Allows staff to activate new content packs, review language availability, and confirm that required audio and transcript files exist before going live. Story packs are summarized in operational language so staff can tell whether a pack is ready for visitors or needs technician attention.

7. **Fix an Issue and Print Visitor Cards**  
    The Fix an Issue view lists problems in plain language and offers direct next steps such as reconnecting an object or returning to the relevant workflow. The Print Visitor Cards view prepares object names, default languages, and transcript links in a print-friendly layout for visitor cards and local QR label workflows.

8. **Analytics**
    Displays engagement statistics such as number of interactions, completion rates, and average time between triggers. CSV data can be exported for reporting. The dashboard provides insights into how visitors are engaging without tracking individuals.

## Admin Dashboard Screenshots

![Overview](hub/templates/screenshots/overview.png)  
*Overview — The main command center recommends the next safe staff action, displays today's exhibit snapshot (active story, mystery reveal state, and fragments heard), surfaces active issues, and links to common daily tasks and session controls.*

---

![Hardware Status](hub/templates/screenshots/hardware_status.png)  
*Hardware Status — Confirms the hub can see story packs and Raspberry Pi nodes after initial power-on. A step-by-step device checklist walks through commissioning in order, with next-step links for any items that need attention.*

---

![Open Exhibit](hub/templates/screenshots/daily-start.png)  
*Open Exhibit — The morning opening checklist for front-line staff. Reviews overall system readiness, lets staff apply a daily operating preset (School Group, Quiet Morning, Busy Gallery, or Sensory-Friendly Hour), and provides one-click sound tests for every exhibit object.*

---

![Set Up Exhibit](hub/templates/screenshots/setup.png)  
*Set Up Exhibit — Guides staff through initial exhibition configuration: choosing a story pack, naming objects to match gallery floor labels, selecting a starting visitor mode, running hardware checks, and confirming the exhibit is ready for daily opening.*

---

![Object Status](hub/templates/screenshots/nodes.png)  
*Object Status — Lists every exhibit object with its staff-facing name, current health status, and quick-action buttons for sound, light, and sensor tests. Select an object to open the Node Configuration form where you can edit GPIO pins, proximity thresholds, audio volume, and accessibility settings with real-time validation.*

---

![Support Visitors](hub/templates/screenshots/accessibility.png)  
*Support Visitors — Lets staff apply broad accessibility presets, adjust whole-gallery settings such as captions, quiet hours, and sensory-friendly playback, and fine-tune individual objects only when a single object needs special handling.*

---

![Change Story](hub/templates/screenshots/content.png)  
*Change Story — Activates a new content pack and confirms it is visitor-ready. Shows a pack readiness summary, a per-object language availability table, and an operator checklist to verify names, default languages, and visitor card status before going live.*

---

![Fix an Issue](hub/templates/screenshots/problems.png)  
*Fix an Issue — Lists active problems in severity order using plain-language warning cards. Each card describes the issue and provides a direct link to the recommended next action, such as opening Hardware Status or running exhibit setup.*

---

![Print Visitor Cards](hub/templates/screenshots/labels.png)  
*Print Visitor Cards — Prepares formatted visitor card previews for each exhibit object, showing the object name, default language, transcript link for QR codes, and suggested label placement, with a single-click print action.*

---

![Analytics](hub/templates/screenshots/analytics.png)  
*Analytics — Displays engagement statistics including mystery unlock status, triggered fragment count, and recent activity metrics. Administrators can export raw event data as CSV for reporting.*

## Documentation

Find guides organized by your role and what you need to do. The full index with descriptions is at [docs/README.md](docs/README.md).

### Getting started with EchoTrace

- **[Getting Started](docs/getting_started.md)**: Quick checklist for first-time setup — power on the hub, connect nodes, open the dashboard, and run your first exhibit. Takes about 15 minutes if hardware is already assembled.

### Running the exhibit daily

- **[Operator Cheat Sheet](docs/operator_cheat_sheet.md)**: One-page reference for opening the exhibit each morning, handling common issues during gallery hours, and performing routine tasks like renaming objects or changing story content.
- **[Operations Guide](docs/operations.md)**: Detailed guide to daily start-up routines, accessibility management, visitor support presets, transcript printing, and troubleshooting during gallery hours.

### Setting up hardware and content

- **[Hardware Setup Guide](docs/hardware_setup.md)**: Wiring diagrams, component list (bill of materials), physical installation steps, and software configuration for hub and node Raspberry Pis.
- **[Content & Settings Guide](docs/content_and_settings.md)**: How to create story packs, manage audio files, write transcripts, configure accessibility presets, and set up visitor cards with QR codes.
- **[Maintenance Guide](docs/maintenance.md)**: Log management, backups, system updates, hardware checks, security notes, and procedures for extended closures.

### Troubleshooting

- **[Troubleshooting Guide](docs/troubleshooting.md)**: Common problems organized by category — Docker, network, hardware, content, dashboard — with step-by-step fixes.
- **[FAQ](docs/faq.md)**: Answers to frequently asked questions about setup, operation, and maintenance.

### For developers contributing code

- **[Developer Guide](docs/developer_guide.md)**: Local development setup, MQTT topic reference, code structure deep dive, testing guidelines, and how to extend features.
- **[System Architecture](docs/architecture.md)**: Diagram of hub services, MQTT broker, node device communication, content packs, and analytics storage.

## Hardware Checklist

| Role | Core Hardware |
|------|----------------|
| Hub | Raspberry Pi 4 or 5, 32 GB microSD, Docker + Docker Compose installed, Flask dashboard (runs in container) |
| Whisper Nodes (×4) | Raspberry Pi Zero 2 W, VL53L1X sensor, LED + resistor, small amplifier + speaker, optional haptic motor |
| Mystery Node (×1) | Same as whisper node with finale audio content |
| Fabrication | 3D-printed bezels or LED holders (STL), laser-cut panels (DXF), mounting hardware |

The hub runs the dashboard and Mosquitto MQTT broker inside Docker containers. Nodes run directly on Raspberry Pi OS because they need GPIO/I2C access. See `docs/hardware_setup.md` for detailed wiring, installation, and maintenance instructions.

## Content Packs

- Stored under `content-packs/<pack-name>/` with YAML metadata, audio files, and HTML transcripts.  
- Each pack defines node roles, languages, and file mappings.  
- Transcripts are served locally at `/transcripts/<pack>/<filename>.html` and can be linked with QR codes.  
- When running via Docker Compose, the `content-packs/` folder on the Pi is made available inside the container without copying files. Place packs on the Pi directly with no need to copy them inside a container.
- See `docs/content_and_settings.md` for authoring and localization details.

## Accessibility Suite

- Global toggles for captions, high-contrast mode, sensory-friendly playback, volume limits, mobility buffers, and quiet hours.  
- Presets for hearing, vision, sensory, and mobility support.  
- Per-node overrides for brightness, playback speed, repetition, and volume.  
- Accessibility profiles are saved in YAML and applied instantly through MQTT.

## Analytics and Privacy

- Logged events include `heartbeat_received`, `fragment_triggered`, `narrative_unlocked`, `config_push_ok`, `config_push_timeout`, and `admin_action`.  
- Dashboard summaries display counts, rates, and timing averages without collecting identifying data.  
- CSV log files are stored in the `hub_logs` Docker volume, accessible at `/app/hub/logs` on the host filesystem through a Docker volume mount.
- The system automatically deletes log files older than 90 days and keeps total storage under 500 MB. Staff can view current usage and trigger manual cleanup from the Reports page in the dashboard.
- Data remain local to the hub unless exported by an administrator for reporting.

## Quick Start

This section is written for museum staff, exhibit developers, and project partners who may be comfortable following technical steps but do not work as software engineers. If you are setting up EchoTrace for the first time, use the checklist below in order.

### If your Raspberry Pis are still in their boxes

Start with **Deployment Steps (Production)** below, beginning at **1. Deploy the hub with Docker Compose**.

That section covers the full zero-to-working path. Note that the hub and nodes follow different installation paths:

1. Flash Raspberry Pi OS Lite onto each microSD card using the [Raspberry Pi Imager tool](https://www.raspberrypi.com/software/) on a separate computer. Insert the card into the Pi and boot it.
2. Install Docker on the hub Pi and deploy the hub + Mosquitto containers.
3. Prepare one node Raspberry Pi at a time (nodes run bare OS for GPIO/I2C access, not Docker).
4. Enable the node services so they start automatically after reboot.
5. Return to this Quick Start section only after the hub dashboard opens in a browser and at least one node appears in the dashboard.

### Before you begin

Make sure you have:

1. One hub Raspberry Pi and five node Raspberry Pis.
2. One microSD card for each Raspberry Pi.
3. A local network that all devices can join.
4. Power supplies, speakers, sensors, and LEDs connected according to `docs/hardware_setup.md`.
5. A keyboard, mouse, and monitor for initial setup, or another computer on the same local network.
6. Administrator username and password for the dashboard.
7. Docker and Docker Compose installed on the hub Raspberry Pi.
    Docker packages software into isolated environments called containers. The EchoTrace dashboard runs inside a container, which keeps it separate from the rest of the operating system and makes updates simpler. If you are new to Docker, see **Common Problems & Fixes** below for help with the most common setup issues.
8. A story pack placed in `content-packs/` on the hub (the host filesystem, not inside a container).

If you do not yet have Raspberry Pi OS installed, Docker configured on the hub, the repository copied onto the devices, and the node services enabled, stop here and use **Deployment Steps (Production)** first.

### Quick Start for museum staff

1. Power on the hub Raspberry Pi first.
    Wait about one minute for Docker (a tool that packages software into isolated environments called containers) to start the dashboard and Mosquitto containers. If this is the first time you have run `docker compose up`, it may take longer because Docker needs to download the container images from the internet.

2. Power on each node Raspberry Pi.
    The nodes should begin checking in automatically after boot.

3. Confirm that the hub and nodes are on the same local network.
    If the nodes do not appear later in the dashboard, this is the first thing to check.

4. Open the dashboard from a browser on the same network.
    Go to `http://<hub-ip>:8080/`.
    If you do not know the hub IP address, connect a monitor to the hub once and run:
    ```
    hostname -I
    ```

    This prints the Pi's IP address on your local network (for example, `192.168.1.42`). Use that number in place of `<hub-ip>` above.

**What does success look like?** You see the EchoTrace dashboard login page in your browser. If you don't, double-check that you're using the correct IP address and that no firewall on your computer is blocking port 8080.

5. Sign in with the administrator username and password configured for the exhibit (set these in `.env` on the hub before running `docker compose up`; see Deployment Steps below for details on creating and editing this file).

6. Open **Set Up Exhibit** if this is a new installation or a newly changed exhibition.
    Use it to:
    - choose the active story pack
    - assign friendly names to objects
    - choose the starting visitor mode
    - confirm that each object responds and the system is marked ready

    If you do not see a story pack to choose from, stop here and go to **Deployment Steps (Production)**, section **4. Load exhibit content**.

7. Open **Open Exhibit** before opening to visitors.
    Use it to:
    - confirm the top status banner says the system is ready
    - run **Test Sound** and **Test Light** for each object
    - apply the correct operational preset for the day
    - open **Fix an Issue** if any blockers appear

**What does success look like?** The status banner at the top of Open Exhibit says "System ready" in green, and every object passes its sound and light test when you click them. If any object fails, open Fix an Issue before continuing. It will tell you exactly what to check first.

8. Open **Change Story** and confirm the correct pack is active.
    The dashboard now checks for missing audio or transcript files before activation. If something is missing, it will show a checklist instead of silently activating an incomplete pack.

9. Open **Support Visitors** and choose the correct preset.
    For example, use a quieter preset for sensory-friendly hours or a higher-caption workflow for groups who need more text support.

10. Open **Print Visitor Cards** and print updated cards if the pack, language, or object names changed.

11. Walk the gallery once before visitors arrive.
     Approach each object to confirm that sound, light, and sensor behavior feel appropriate in the actual space.

12. If anything looks wrong, open **Fix an Issue** first.
      Read the red issue cards before changing settings elsewhere in the dashboard.

**What does success look like?** The dashboard shows no red issue cards, all five objects are responding when approached in the gallery, and visitor cards with QR codes are printed and placed near each object. At this point, the exhibit is ready for visitors.

### Quick Start for local development and testing

If you are preparing or testing EchoTrace on a workstation:

1. Create a virtual environment and install dependencies:
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt -r requirements-dev.txt
   ```

2. Set up JavaScript linting (for frontend development only):
   ```
   npm install
   ```
   This installs ESLint for checking `hub/static/js/app.js`. It is not required on the Raspberry Pi — the dashboard runs without Node.js in production.

3. Run the existing verification suite:
    ```
    python3 -m ruff check .
    python3 -m mypy hub pi_nodes shared
    python3 -m pytest -q
    npm run lint
    ```
     Or use `make verify-all` to run Python and JavaScript checks together.

4. Run the hub and node services in mock mode:
    - `make run-hub` starts the dashboard and listener in development mode.
    - `make run-node` starts a mocked node service loop using test hardware mocks.

4. Open the dashboard and test the staff workflow:
   - Set Up Exhibit
   - Open Exhibit
   - Change Story
   - Support Visitors
   - Print Visitor Cards

## Deployment Steps (Production)

This section assumes EchoTrace is being installed in a museum, gallery, or classroom exhibition where daily operators may not be technical staff. The goal is a stable, repeatable deployment that can be opened and closed by front-line staff with minimal intervention.

### 1. Deploy the hub with Docker Compose

The hub runs inside a container alongside an Eclipse Mosquitto MQTT broker. Nodes remain on bare Raspberry Pi OS due to GPIO/I2C hardware requirements.

**Prerequisites:** Docker and Docker Compose installed on the hub Raspberry Pi. These steps require an active internet connection on the Pi, but this is only needed for initial setup. To install them, run these commands on the hub before continuing:

```
sudo apt update
sudo apt install -y docker.io docker-compose-plugin
sudo usermod -aG docker $USER
```

After running those commands, disconnect and reconnect to your SSH session (or reboot the Pi) for the Docker group change to take effect. You can verify the installation worked by running `docker compose version`. It should print a version number without errors.

1. Clone this repository onto the hub:
    ```
    cd /opt
    sudo git clone http://192.168.86.243:8088/watrall/echotrace.git echotrace
    sudo chown -R "$USER":"$USER" /opt/echotrace
    cd /opt/echotrace
    ```

2. Create the environment file from the template and set your admin credentials:
    ```
    cp .env.example .env
    ```

    Open `.env` in a text editor (for example, `nano .env`) and replace the placeholder values with your own username and password. The file should look something like this after editing:

    ```
    ECHOTRACE_ADMIN_USER=galleryadmin
    ECHOTRACE_ADMIN_PASS=S3cur3P@ssw0rd
    ```

    Save the file when done. These credentials protect the dashboard via HTTP Basic Auth.

3. Start all services in detached mode (running in the background so you can keep using the terminal):
    ```
    docker compose up -d
    ```

    On the first run, Docker will download the hub image and Mosquitto broker image from the internet. This may take several minutes depending on your connection speed. Subsequent runs are much faster because the images are already cached locally.

4. Verify everything is running:
    ```
    docker compose ps
    curl http://localhost:8080/health
    ```

    `docker compose ps` should list both the hub and mosquitto containers with a status of "healthy" or "up". The health check command should return a response without errors. If it hangs or returns an error, wait another 30 seconds and try again. Docker containers can take a moment to fully start up.

5. Open the dashboard at `http://<hub-ip>:8080/` in a browser and sign in with the admin credentials from `.env`.

**What does success look like?** Both containers appear in `docker compose ps` as healthy or up, and `curl http://localhost:8080/health` returns a response without errors. The dashboard is accessible from any device on the same network at `http://<hub-ip>:8080/`. If either container shows as unhealthy, check the logs with `docker compose logs hub` or `docker compose logs mosquitto` to see what went wrong.

To stop all services and remove stored data (including Mosquitto broker state and analytics):
```
docker compose down -v
```

To restart after changes:
```
docker compose up -d --force-recreate
```

### 2. Provision each node

Use the automated provisioning script to set up each Raspberry Pi node in one step. The script handles system packages, user creation, application installation, configuration, and systemd service setup — running it twice will not break anything or duplicate work.

**Prerequisites for each node:**

1. Flash **Raspberry Pi OS Lite** onto the microSD card using the [Raspberry Pi Imager tool](https://www.raspberrypi.com/software/).
2. Before writing the image, click the gear icon (Settings) in Raspberry Pi Imager and enable SSH. Choose "Use password authentication" and set a password you will remember. If you are not using Imager, create an empty file named `ssh` (no extension) on the boot partition of the flashed card.
3. Insert the card into the Raspberry Pi and connect it to power and the same local network as the hub.
4. Boot the Pi and note its IP address (run `hostname -I` on the device, or check your router's DHCP table).

**Getting the provisioning script onto the node:**

Choose one of these methods before running the script:

**Option A — Clone from GitLab (requires access to the local GitLab server):**
```bash
sudo git clone http://192.168.86.243:8088/watrall/echotrace.git /opt/echotrace-provision
```

**Option B — Copy from a USB drive (for air-gapped networks):**
Insert the USB drive containing the repository. Raspberry Pi OS usually mounts it under `/media/$USER/<volume_name>/`. Find the mount point with `ls /media/$USER/`, then copy the script:
```bash
sudo cp /media/$USER/<usb-volume>/echotrace/scripts/provision-node.sh /tmp/
sudo chmod +x /tmp/provision-node.sh
```

If the drive does not auto-mount, plug it in and run `lsblk` to find the device name (e.g., `/dev/sda1`), then mount it manually:
```bash
sudo mkdir -p /mnt/usb
sudo mount /dev/sda1 /mnt/usb
```

**Provisioning modes:**

The script supports two modes of operation: interactive (prompts for each setting) and non-interactive (all values provided via flags). Choose whichever fits your workflow.

#### Interactive provisioning (recommended for first-time setup)

SSH into the node, change to the directory where you placed the script, then run:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh
```

The script will prompt you for:

| Prompt | Default | Notes |
|--------|---------|-------|
| Node ID | _(required)_ | Unique identifier for this object (e.g., `object1`, `mystery-chapter`) |
| MQTT Broker address | _(empty)_ | Hub's LAN IP — find it with `hostname -I` on the hub Pi |
| LED GPIO pin | `18` | Must be a PWM-capable pin (a pin that supports variable brightness control, such as GPIO 12 or 18) |
| Haptic motor GPIO pin | `23` or `none` | Set to `none` if no haptic motor is installed |

After provisioning completes, you'll see a summary of the configuration and service status.

#### Non-interactive provisioning (recommended for bulk setup)

When setting up multiple nodes or automating deployment, provide all values via flags:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh \
  --node-id object1 \
  --broker-host 192.168.1.42 \
  --led-pin 18 \
  --haptic-pin 23
```

Available flags:

| Flag | Description |
|------|-------------|
| `--node-id ID` | Set the node's unique identifier |
| `--broker-host HOST` | MQTT broker address (hub IP on LAN) |
| `--led-pin PIN` | GPIO pin number for the LED |
| `--haptic-pin PIN` | GPIO pin number for the haptic motor, or `none` |
| `--local PATH` | Use a local copy of the repository instead of cloning from git (for air-gapped deployment) |
| `--dry-run` | Show what would be done without making any changes |

#### Air-gapped deployment

If your museum has no internet access on the node network, prepare a local copy of the repository on a USB drive or shared folder, then provision with:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh \
  --node-id object2 \
  --broker-host 192.168.1.42 \
  --led-pin 18 \
  --haptic-pin none \
  --local /mnt/usb/echotrace
```

#### Dry-run mode

Before running provisioning on a real node, test the script with `--dry-run` to verify it would work correctly:

```bash
sudo bash /opt/echotrace-provision/scripts/provision-node.sh --dry-run
```

This runs all checks and prints every command that would be executed, without modifying the system. Useful for validating the script works on your OS version before committing to a full provisioning run.

#### What the script does

The provisioning script performs these steps in order:

1. **Preflight checks**: Detects Raspberry Pi hardware, confirms Debian-based OS, verifies Python 3.10+, checks disk space (>2 GB free), and confirms root privileges.
2. **System packages**: Installs git, build-essential, mosquitto client libraries, i2c-tools, GPIO utilities, and other dependencies via apt.
3. **I2C/UART enablement**: Edits `/boot/firmware/config.txt` (Bookworm) to enable I2C for the VL53L1X sensor and UART serial communication.
4. **User creation**: Creates a limited `echotrace-node` system user with access to i2c, gpio, and dialout groups.
5. **Application install**: Clones (or copies) the repository to `/opt/echotrace-node`, creates a Python virtual environment at `.venv`, and installs node-specific dependencies from `scripts/node-requirements.txt`.
6. **Configuration generation**: Creates `pi_nodes/node_config.yaml` with your settings and sensible defaults for proximity thresholds, audio volume, and accessibility options.
7. **Systemd service**: Installs the service unit file to `/etc/systemd/system/echotrace-node.service`, enables it on boot, and starts the service immediately.

Every step is safe to repeat: running the script a second time will detect existing resources (user, venv, service) and skip them rather than failing or duplicating work.

#### Verifying provisioning

After provisioning completes on each node:

```bash
# Check that the service is running
sudo systemctl status echotrace-node

# Follow live logs (press Ctrl+C to return to your prompt)
sudo journalctl -u echotrace-node --follow
```

Then confirm the node appears in the hub dashboard at `http://<hub-ip>:8080/`. If a node does not appear after a few minutes, check:

- The node and hub are on the same network
- The broker host in `node_config.yaml` matches the hub's IP address
- Firewall rules allow MQTT traffic on port 1883 between nodes and hub

#### Repeat for each node

Prepare one node at a time. Do not try to configure all five simultaneously. After provisioning is complete for all nodes, proceed to **Load exhibit content** below.

**What does success look like?** All five nodes appear in the dashboard at `http://<hub-ip>:8080/`, each showing a green status indicator. Running `sudo systemctl status echotrace-node` on every node returns "active (running)." If any node is missing, check that its network connection is stable and that the `broker_host` value matches the hub's current IP address. If the hub's IP changed since setup, update it on every node.

### 3. Load exhibit content

Content packs are placed on the hub host filesystem under `content-packs/`. The Docker Compose setup creates a bind mount, which means the container reads files directly from that folder on the Pi rather than copying them inside the image. Any pack you add to that folder is immediately visible inside the container. There is no need to copy anything into a container.

1. Add content packs under `content-packs/` on the hub (the host filesystem).
2. Confirm each pack contains:
    - `pack.yaml`
    - audio files for each assigned node
    - transcript HTML files for each assigned node and language
3. Open **Change Story** in the dashboard and activate the pack.
4. Review the validation checklist shown by the dashboard.
    If files are missing, correct the pack before opening the exhibit.

At the end of this section, you should be able to sign into the dashboard and see at least one valid story pack.

**What does success look like?** The dashboard shows at least one story pack as "ready" on the Change Story page. If you see a warning about missing files, go back and check that every path in `pack.yaml` exactly matches the actual filenames. Even a single wrong character will cause validation to fail.

### 4. Complete the staff-facing setup

1. Open **Set Up Exhibit** and assign friendly names that match gallery labels.
2. Open **Open Exhibit** and run sound and light tests for every object.
3. Open **Support Visitors** and save the default preset for the exhibition.
4. Open **Print Visitor Cards** and print updated visitor cards or transcript links.
5. Open **Fix an Issue** and make sure no red issues remain.

At this point, the system should be ready for daily operation by museum staff.

**What does success look like?** The dashboard shows no red issue cards, all five objects pass their sound and light tests, visitor cards are printed with correct object names and transcript links, and the default accessibility preset is saved. At this point, the system should be ready for daily operation by museum staff.

### 5. Daily operating model for museum staff

Use the following routine each day:

1. Open the dashboard.
2. Go to **Open Exhibit**.
3. Confirm the status banner is green or otherwise states that the system is ready.
4. Run one-click sound and light tests.
5. Apply the day’s operational preset if needed.
6. Open the exhibit.

If something goes wrong during the day:

1. Open **Fix an Issue**.
2. Read the red issue cards first.
3. Follow the suggested action text.
4. Use **Reconnect** for stale nodes.
5. Use **Object Status** only if a more detailed view is needed.

### 6. Maintenance and support

For regular operations:

1. Export analytics CSV files periodically for reporting (stored in the `hub_logs` Docker volume at `/app/hub/logs`).
2. Back up content packs and staff settings after major exhibition changes. Content packs live on the host filesystem under `content-packs/`; Mosquitto broker data is stored in a Docker volume (run `docker compose run --rm mosquitto tar czf /tmp/mosquitto-backup.tar.gz -C /mosquitto/data .` to create a backup archive at `/tmp/mosquitto-backup.tar.gz` on the Pi, which you can copy elsewhere for safekeeping).
3. Reprint visitor cards whenever a pack or language assignment changes.
4. See [docs/README.md](docs/README.md) for the full list of guides organized by audience, including daily routines and troubleshooting guidance.

To troubleshoot container issues:

- View hub logs: `docker compose logs hub`
- View Mosquitto broker logs: `docker compose logs mosquitto`
- Restart just the hub (preserves Mosquitto state): `docker compose restart hub`
- Rebuild after code changes: `docker compose up -d --force-recreate --build`

## Common Problems & Fixes

This section covers the issues that come up most often during setup and daily operation. If your problem is not listed here, check **Fix an Issue** in the dashboard or reach out to your technical contact.

### Docker and container problems

- **Docker fails with a permission error.** You may need to log out and back in after installing Docker, or run `sudo usermod -aG docker $USER` and then reconnect to your SSH session.
- **The dashboard does not load at `http://<hub-ip>:8080/`.** Wait up to two minutes after running `docker compose up`. The first time Docker needs to download images, which takes longer. If it still does not load, run `docker compose ps` to check that both the hub and mosquitto containers show as healthy or up.
- **Docker containers stop responding.** Run `docker compose restart hub` to restart just the dashboard container without losing any stored data.

### Network and connection problems

- **Nodes do not appear in the dashboard.** Confirm that all Raspberry Pis are on the same local network. Check that the `broker_host` value in each node's configuration file matches the hub's IP address (find it with `hostname -I` on the hub).
- **A node appears offline but is powered on.** Open **Fix an Issue** and press **Reconnect**. If that does not help, reboot the node and check its power supply and network cable.
- **You do not know your Pi's IP address.** Connect a monitor to the Pi once and run `hostname -I` in the terminal. This prints the local network address you need to reach the dashboard.

### Content and story problems

- **No story pack appears when I open Change Story.** Make sure you placed a content pack folder inside `content-packs/` on the hub's host filesystem (not inside a container). The folder must contain a valid `pack.yaml` file.
- **The mystery object never unlocks.** Open **Reports** and check whether enough different whisper objects were triggered during visitor sessions. If not, test each object to confirm it responds when approached.

### Hardware problems

- **An object triggers when nobody is nearby.** Reposition the distance sensor to reduce reflections from walls or glass cases. You can also adjust the trigger thresholds through **Object Status** in the dashboard.
- **Audio is distorted or silent.** Check that the speaker is wired correctly and the amplifier has power. Then open **Change Story** to confirm the active story pack includes audio files for that object.
- **A node shows a red temperature warning.** The Raspberry Pi is running hotter than normal. Check ventilation around the device, remove any obstructions covering the vents, and consider adding a small cooling fan if this happens regularly.

### Dashboard problems

- **The dashboard will not open at all.** On the hub, run `docker compose logs hub` to check for errors in the container output. If you see an error about MQTT or Mosquitto, wait another 30 seconds and try again, as the broker needs time to start before the dashboard can connect.
- **I made a mistake in the dashboard settings.** Use the top-right **Undo Last Change** button to revert your most recent change. For larger mistakes, open **Set Up Exhibit** and walk through the configuration steps again.

---

## License

Released under the MIT License. See `LICENSE` for details.
