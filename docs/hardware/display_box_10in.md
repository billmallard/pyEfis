# The 10-inch display box: what each part must do, and parts that may do it

Status: PLAN, 2026-12-25 (a paper study; nothing here is built). Part of the display box
epic, [pyEfis#1009](https://github.com/billmallard/pyEfis/issues/1009); this page is
[pyEfis#1010](https://github.com/billmallard/pyEfis/issues/1010) (BOX2).

This is a parts list a builder buys and assembles, not a product, and it is a paper study:
we have not built this box. Hardware changes quickly, so each part has a **requirement**
that stays put and a list of **candidates** that we re-check. Each candidate is marked:

- **listed**: we have read only its maker's published page;
- **bench**: it runs pyEfis on one of our test benches today;
- **flown**: it has flown with pyEfis. Nothing here is `flown` yet.

Prices change daily and are not listed here. Nothing on this page is certified, approved
or tested to any aviation standard; environmental testing is out of scope for now.

Checked: 2026-12-25.

## Display

**Requirement.** 10.1 in. 1920x1200 or 1280x800 (both are resolutions our computer
measurement passed). 1,000 cd/m2 or more for direct sun. Dims smoothly to night levels,
with a manual control that keeps working if automatic dimming fails (AC 23.1311-1C,
para 16.2). The computer can set the brightness: fix-gateway's `dimmer` plugin writes a
number to a file, so the backlight must appear to Linux or have a dimming input a small
controller can drive. Projected-capacitive USB touch, usable with a thin glove; optically
bonded glass preferred. IPS. Operating -20 to 70 C preferred. A published outline and
mounting.

| Candidate | Resolution | Brightness | Computer can dim it | Notes | Mark |
|---|---|---|---|---|---|
| [Riverdi RVT101HVHNWC00-B](https://riverdi.com/?p=111607) | 1280x800 | 850 | through its external PWM dimming input | optically bonded, glove and water touch, -20 to 70 C, 19 mm deep | listed |
| [Lilliput FA1019/T](https://lilliput.com/fa1019-product) | 1920x1200 | 1,500 | not stated | housed monitor, 12-24 V input, -20 to 60 C, 33 mm deep | listed |
| [Lilliput TK1019/T](https://lilliput.com/tk1019-product) | 1920x1200 | 1,500 | not stated | IP65 front, -20 to 70 C; check the touch suffix | listed |
| [Orient Display AFY1280800A2-10.1INTH-C-HDMI](https://orientdisplay.com/products/10-1-raspberry-pi-tft-with-pcap1280x800-900-nits-hdmi-usb-interface/) | 1280x800 | 900 | not stated | module with HDMI board, -20 to 70 C | listed |
| [Waveshare 10.1DP-CAPLCD](https://www.waveshare.com/wiki/10.1DP-CAPLCD) | 1280x800 | 350 | yes, DDC/CI (`ddcutil`) | shaded panels only; optically bonded; 0 to 60 C | listed |

## Computer

**Requirement.** Meets our measured frame-rate floor on the chosen display
([`docs/perf/dsp3j/README.md`](../perf/dsp3j/README.md)): an Intel N150 passes at one
1920x1200 display; a Raspberry Pi 5 does not. Any other processor is unproven until it is
measured. One video output (two is a plus), two USB ports or more, one wired gigabit
Ethernet port (two is a plus), DC input (a wide 9-36 V input is preferred; a built-in
mains supply is not acceptable), 8 GB of memory or more on two or more channels, one M.2
slot, current Ubuntu or Debian.

The memory line matters as much as the processor. The measured box moves about 26-30 GB/s
in a two-thread copy, and the N150 shares one power budget between its CPU and its
graphics (DSP3j, answers 3 and 5). The same processor with single-channel memory, other
power limits or other cooling is a different machine until it is measured.

| Candidate | Processor | Power in | Notes | Mark |
|---|---|---|---|---|
| Beelink Mini S13, 12 GB LPDDR5 / 500 GB build (our bench box) | N150 | 12 V barrel | passes the floor at 1920x1200; 12 GB LPDDR5-4800 soldered, four channels; one 2.5 GbE port (Intel I226-V); two HDMI; its fan speed is not visible to Linux | **bench** |
| Beelink Mini S13, 16 GB build | N150 | 12 V barrel | single-channel DDR4-3200 SO-DIMM: **not** the measured memory, so unproven against the floor | listed |
| [AAEON UP Intelli TWL01 Edge](https://up-board.org/intelli-twl01-edge/) | N150 | 9-36 V | fanless, two Ethernet ports, 0-50 C with airflow | listed |
| [Axiomtek eBOX100B](https://www.axiomtek.com/products/systems-and-platforms/embedded-computing/fanless-embedded-system/ebox100b) | N150 | 9-36 V with ignition input | fanless, -40 to 70 C | listed |
| [Protectli VP2430](https://protectli.com/) | N150 | 12 V | fanless, four Ethernet ports, fan header | listed |
| GMKtec NucBox G3 Plus | N150 | 12 V | one Ethernet port | listed |
| Raspberry Pi 5, 8 GB | BCM2712 | 5 V | **fails the floor** at 1920x1200 today | bench |

## Power supply

**Requirement.** On a 12 V system: full operation from 9 to 16 V. Survives, with no part
replaced, 20 V for an hour, 24 V for a minute and reverse polarity (-14 V). Rides through
an engine start without a reset: the ISO 16750-2 cold-crank profile, 4.5 V for 15 ms and
then 6.5 V for 10 s. On a box that shows attitude, also rides through a 50 ms drop to 0 V
(AC 23.1311-1C, para 24.2). A power cut at any instant never stops the next boot: an
emergency master-off is always an unclean cut, so the software uses a read-only root and a
journaled data partition, and an orderly shutdown is a pilot action before master-off. No
supply timer may cut a running attitude display on one wire. The display is fed from the
box's supply, never straight from the bus. About 44 W out at the worst sustained load,
after derating.

**28 V airplanes: not yet recommended.** Neither candidate below clamps a 28 V surge (both
stop near 36 V), and no overvoltage front end has been chosen.

| Candidate | Input | Engine start | Notes | Mark |
|---|---|---|---|---|
| [Mini-Box DCDC-USB-200](https://www.mini-box.com/DCDC-USB-200) | 6-34 V | runs to 6 V; needs a hold-up capacitor for the 4.5 V notch | USB status, open Linux tool; run in DUMB mode, not its ignition-timer mode; reverse polarity not stated, so an ideal diode goes ahead of it; operating environment ends at 65 C | listed |
| [Mean Well RSD-60G-12](https://www.meanwell.com/Upload/PDF/RSD-60/RSD-60-SPEC.PDF) | 9-36 V, railway rated | keeps running to about 6.3 V | reverse-polarity protected; no status signal; derates to 60% at 70 C | listed |
| [Mini-Box OpenUPS2](https://www.mini-box.com/OpenUPS2) | 11-24 V plus its own battery | carried by the battery | battery state over USB; not for 28 V | listed |

Ahead of the supply in the first set: an ideal-diode controller (LM74700-Q1 or LTC4359
class) for reverse polarity, and a 66 mF hold-up (two 33,000 uF 35 V capacitors, charged
through 10 Ohm with a Schottky for discharge). The feed is a 7.5 A breaker and 18 AWG wire
on a 12 V airplane.

## Fan

**Requirement.** Reports its speed (a tach line), so a stopped fan can be detected and
annunciated. Rated life of 50,000 h or more, at a stated temperature. 40 to 60 mm. **The
box must keep showing attitude with the fan stopped** (AC 23.1311-1C, para 27.3): the fan
adds margin; it is never the only thing between the computer and a shutdown. On a computer
whose own fan header Linux cannot read, the front controller reads the tach.

| Candidate | Tach | Life | Mark |
|---|---|---|---|
| Sunon MF60251V1-1000U-G99 (60 mm MagLev) | yes, no PWM | 70,000 h at 40 C | listed |
| Sunon MF40201VX-1000U-G99 (40 mm MagLev) | yes, no PWM | 70,000 h at 40 C | listed |
| Noctua NF-A6x25 PWM (60 mm) | yes, 4-pin PWM | over 150,000 h (temperature not stated) | listed |

## Knob, buttons and light sensor

**Requirement.** A front knob (dual concentric with push), or a remote one; four to eight
front buttons readable at night; an ambient light sensor for automatic dimming. The N150
has no GPIO, so one small USB microcontroller reads the knob, buttons, fan tach and light
sensor. Presented as a USB keyboard, it works with pyEfis's key bindings today
(`src/pyefis/hmi/keys.py`) on a **one-display** box. Have it send keys nothing else is
bound to (F13-F24), and remove the stock `X: exit` binding from a flight config. Bind its
encoder to its own `ENC`/`BTN` keys, not the Knobster's (`ENC3`, `ENC4`, `BTN3` by
default). A second display is a second pyEfis process today, and key presses reach only
the window that has input focus, so a **two-display** box needs the front controller read
by fix-gateway instead (planned).

| Part | Candidates | Mark |
|---|---|---|
| Front knob | Bourns PEC11D dual concentric with push; Propwash Simulations dual concentric kit; Elma E37 | listed |
| Front controller | Adafruit KB2040 (RP2040); Raspberry Pi Pico; SparkFun Pro Micro RP2040; open firmware KMK or QMK | listed |
| Remote knob | Sim Innovations Knobster (fix-gateway `knobster` plugin) | **bench** |
| Remote knob | Octavi IFR-1 (USB HID; needs a generic HID profile) | listed |
| Front buttons | Adafruit rugged pushbutton with LED ring (558); E-Switch PV6; sealed tactile switches behind caps | listed |
| Light sensor | VEML7700, TSL2591, BH1750 (all have mainline Linux IIO drivers) | listed |

## Connectors and storage

**Connectors.** Locking, one family where possible, on one edge facing down, with
ready-made cables. The family is chosen by the cabling design
([MAOS-DESIGN#61](https://github.com/billmallard/MAOS-DESIGN/issues/61)). Candidates: M12
(A-coded for power and CAN, D-coded for Ethernet), Deutsch DTM, sealed RJ45 (Amphenol
RJField), screw-locking USB-C.

**Storage.** 256 GB or more (the terrain, water and road packs on our bench take about
40 GB today). Rated -20 to 85 C or wider preferred. Candidates: the computer's own SSD
(bench); Transcend MTE452T-I (-40 to 85 C); Kingston industrial iTemp.

## A first set

For a first example in a 12 V day-VFR airplane: the Mini S13 12 GB computer, the
Riverdi display, the Mini-Box DCDC-USB-200 behind an ideal diode and a hold-up capacitor, a 60 mm Sunon MagLev fan, a KB2040 front
controller with a Bourns PEC11D knob, six lit buttons and a VEML7700 sensor. On published
figures it draws about 28 W typical and 49 W worst case, all of it heat inside the box,
and in flight it will run nearer the worst case. That is a calculation, not a measurement.
The hard case is a stopped fan in a hot-soaked panel: the box must keep showing attitude
for 30 to 60 minutes, which probably means throttling itself to about 15-20 W.
