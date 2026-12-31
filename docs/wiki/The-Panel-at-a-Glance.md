# The Panel at a Glance

This page is about flying a panel built in the configurator. It covers what is
where, how you move around it, and how you change a value with touch and the
knob. The instruments each have their own page, linked below.

> **Advisory use.** pyEFIS is experimental software for Experimental /
> Amateur-Built aircraft. Use it alongside the aircraft's required
> instruments, not in place of them. It shows what fix-gateway feeds it. When
> a source is lost it flags the value, but it cannot invent data.

![The bench panel climbing out on the missed approach at about 96 kt and 650 ft/min: synthetic vision with the mode strip across the top, the airspeed tape, altitude tape and VSI, the HSI bottom centre, the autopilot panel beside it, and the tab column on the right showing the moving map toward HANNU](../images/panel/bench_panel_climb.png)

## What is where

The picture is the simulator bench's panel: one screen, 200 columns by 110
rows, as the configurator lays it out. Yours may differ, because every
position and option is yours to set in the
[Panel Editor](Designing-Your-Panel#the-panel-editor).

| Area | Instrument | Page |
|---|---|---|
| Background, left two-thirds | Synthetic vision: attitude, terrain, runways, the flight path marker | [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision) |
| Left edge | Airspeed tape | [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed) |
| Right of centre | Altitude tape, with the selected altitude at the top and the altimeter setting at the bottom, and the VSI beside it | [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed) |
| Under the airspeed tape | Wind: `HW`/`TW` and `RX`/`LX` | [below](#wind) |
| Bottom centre | The HSI | [The HSI](The-HSI) |
| Right-hand third | A tab column: **Map**, **Flight Plan**, **Engine**, **Radio** | [below](#the-tab-column) |

## Start-up

On the ground, pyEFIS opens on the
[Data Status](Data-Status-Updates-and-Notices) screen; **Continue** takes you to
the flight screen, the one marked as the default in the configurator. If the
aircraft is moving, or airspeed is not valid, it opens straight on the flight
screen. A strip across the bottom reads *"pyEfis is experimental software
for Experimental / Amateur-Built aircraft. It is not certified. It is provided
as-is with no warranty, and any use of it is at your own risk."* It needs no
tap. Touches pass through it to the instruments, and it clears by itself: after
8 seconds once the notice has been accepted on this install, after 20 seconds
if not. In flight nothing at start-up waits for a tap, so a restart puts you
back on the instruments at once. How the notice is accepted is on
[Data Status, Updates and Notices](Data-Status-Updates-and-Notices#the-software-notice-at-start-up).

## The tab column

A **tab section** puts several pages in one area of the screen. Touch a tab
to show its page. On the bench panel:

- **Map:** the [moving map](Moving-Map).
- **Flight Plan:** the [flight plan](Flight-Plan), where you build and edit the route.
- **Engine:** the [engine instruments](Engine-Monitoring); on the bench, four CHT and four EGT bars.
- **Radio:** empty on the bench panel.

Things to know:

- **The knob does not step through tabs.** It works the instruments on the
  page that is showing, and skips the hidden pages.
- **The panel opens on the same tab every time:** the section's **Default
  tab**, not the last one you picked.
- **pyEFIS can change the tab for you.** **Info** or **Create WPT** on the
  map opens its page on the flight plan instrument, so the Flight Plan tab
  comes up. The Tessera flight plan keys do the same. A panel key that selects
  a value (below) brings forward the tab holding it when no showing value
  takes it.

The tab bar can sit on any edge of the section. See
[Designing Your Panel](Designing-Your-Panel#tab-sections).

## Moving between screens

A panel can have several screens. How you move between them depends on how the
panel was built:

- **A configurator panel with more than one screen** gets a **SCREEN >** button
  on each screen. Touch it to step to the next screen.
- **A configurator panel with one screen**, like the bench's, replaces the
  device's default screen. The stock screens stay loaded behind it. See
  [Setting Up a Device](Setting-Up-a-Device#5-pull-your-panel).
- **The stock screens** carry a bar of buttons to jump between them. The button
  for the screen you are on takes you back to the PFD.
- **With a keyboard attached**, `S` is the next screen, `A` the previous one and
  `P` the PFD.
- **From any screen**, the system menu's **Screens** page lists every screen
  (below).

Changing screens ends any edit in progress (below).

## The system menu

Every panel has a system menu, whatever its screens carry. To open it, put a
finger on the top-right corner of the glass, right at the top edge, and swipe
down and to the left, the way a phone opens its control centre. It shows over
the screen you are on:

| Entry | What it does |
|---|---|
| **Data Status** | Opens the [Data Status](Data-Status-Updates-and-Notices#the-data-status-screen) screen. **Continue** brings you back to the screen you were on. |
| **About** | Opens the [About](Data-Status-Updates-and-Notices#the-about-screen) screen. **Back** brings you back to the screen you were on. |
| **Screens** | Lists every loaded screen except Data Status and About, which have their own entries; the one you are on is outlined. Touch one to go there. Above 6 screens the list is two columns. **Back** returns to the menu. |
| **Setup** | Installation values, set rarely. Today it holds one: **Pitch Offset**, below. **Back** returns to the menu. |
| **Disarm Freeze Monitor** / **Arm Freeze Monitor** | Turns the [freeze monitor](Customizing-Beyond-the-Configurator#the-freeze-monitor) off, or back on, and closes the menu. **Disarm** shows while the monitor is armed or waiting to arm. **Arm** shows after you disarmed it, after its crash-loop guard turned it off, or after its helper process stopped. With the monitor turned off in the configuration, or not running under systemd, neither shows. |
| **Close** | Closes the menu. |

A touch anywhere outside the menu closes it too, and it closes by itself after
10 seconds untouched. Opening it ends any edit in progress. It works in flight
and on the ground. Every entry only shows information or changes the screen,
except the pitch offset and the freeze monitor entry, and the Data Status
**Update** button keeps its own rules.

### Pitch offset

**Setup > Pitch Offset** trims the attitude for how the AHRS is mounted: the
gateway adds the offset to the sensor's pitch before the PFD shows it. The page
shows what the gateway holds now, zero included, and the limit of +/-10 deg.

1. Touch **-0.1°** or **+0.1°** to step a new value. The page shows
   `New: +0.3°` and `Not set until Confirm`. Nothing is sent yet.
2. Touch **Confirm** to send it. The page shows
   `Sent; waiting for the gateway...`, then asks the gateway for the value and
   shows `Gateway now holds +0.3°`, so a value the gateway clamped or refused
   is visible. If the gateway does not answer within 2 seconds, the page says
   `No reply from the gateway: the offset is not confirmed`.

Closing the menu, a touch outside it, the 10-second timeout and **Back** all
drop a value you have not confirmed. **Back** returns to Setup. Confirm is
not offered past +/-10 deg, or when the value is what the gateway holds now.
If the gateway has no valid `PITCHSET`, Setup shows **Pitch Offset unavailable**
and nothing can be sent. The value survives a restart of pyEfis and the gateway.

The offset works in flight too, and it moves the attitude as soon as you
confirm it. Nothing on the PFD shows a non-zero offset, so check the attitude
against your standby instrument after you change it. Only the `rpi_bno055`
attitude source applies the offset. With any other source, such as CAN-FIX,
MAVLink, Dynon, Stratux or a simulator, the setting is stored and does
nothing.

The swipe has to start within about 8 mm of the top edge and 25 mm of the right
edge, move at least 15 mm down and 4 mm left, and finish within 1.5 seconds.
On a small screen the corner is capped at a quarter of the width and 12% of
the height. A swipe that goes more than twice as far left as down is not the
menu. A
tap on a button in that corner is still a tap, and a pan or pinch on the map or
a scroll on the flight plan page does not open the menu. A gateway key opens
the same menu, so a control head or a knob can be set up to open it too
([FIX Database Keys](FIX-Database-Keys#buttons-controls-and-system), `SYSMENU`).

## Touch a value, then turn the knob

Some values can be set by touching them: on the bench panel, the HSI's **HDG**
and **CRS**, the **selected altitude** and the **altimeter setting**. A touched
value gets a **cyan ring**, with a small **circular-arrow icon** on its corner.
That means the knob now changes it.

- **Inner knob:** small steps. **Outer ring:** big steps.
- **Push the knob:** each value has its own push action, listed below.
- **Leave it alone for about 10 seconds** and the ring goes away by itself, so a
  knob bumped later cannot change anything. A radio's standby frequency is
  the exception: it keeps the knob until you touch elsewhere or change
  screens, as on a real radio.
- **Touching anywhere else** also clears it, and that touch still acts on
  whatever it lands on. Changing screens clears it too.
- Only one value is selected at a time. Touching another value moves the ring.
- A panel key can select a value as a touch would: the stock **HDG BUG**,
  **BARO** and **MAP RNG** buttons (`TSBTN{id}32`, `TSBTN{id}36`,
  `TSBTN{id}39`) select the heading bug, the altimeter setting and the map
  range. The stock **ALT SEL**, **VS SEL** and **IAS SEL** buttons
  (`TSBTN{id}41` to `TSBTN{id}43`) select the autopilot targets, **COM1
  STBY** and **COM2 STBY** (`TSBTN{id}51`, `TSBTN{id}52`) a COM radio's
  standby frequency, and **NAV1 STBY** and **NAV2 STBY** (`TSBTN{id}64`,
  `TSBTN{id}65`) a NAV radio's. **KNOB FREE** (`TSBTN{id}40`) lets go of whatever holds the knob.
  See [the `focus` action](Widgets-Text-and-Interactive#actions).

| Value | Inner knob | Outer ring | Push |
|---|---|---|---|
| HSI **HDG** (heading bug) | 1° | 10° | Bug to current heading |
| HSI **CRS** (NAV radio only) | 1° | 10° | Course to the station, TO |
| **Selected altitude** | 100 ft | 1000 ft | Current altitude, rounded to 100 ft |
| **Selected airspeed** (airspeed tape) | 1 kt | 10 kt | Current airspeed, rounded to 1 kt |
| **Selected vertical speed** (VSI) | 100 ft/min | 500 ft/min | Current vertical speed, rounded to 100 ft/min |
| **Altimeter setting** | 0.01 inHg / 1 hPa | 0.10 inHg / 10 hPa | Standard; push again to undo |
| COM **standby frequency** | One channel (25 or 8.33 kHz) | 1 MHz | Asks the radio to swap active and standby |
| NAV **standby frequency** | One 50 kHz channel | 1 MHz | Asks the radio to swap active and standby |
| NAV **CRS** (on the NAV radio) | 1° | 10° | Course to the station, TO |

The details are on [The HSI](The-HSI#setting-heading-and-course),
[Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed),
[`com_radio`](Widgets-Text-and-Interactive#com_radio) and
[`nav_radio`](Widgets-Text-and-Interactive#nav_radio).

While nothing is selected, the same icon shows **dimmed** on every value you can
select, so you can see where the knob can go. A panel turns this off with
`editIconAtRest: false` in its `main:` settings.

**With a mouse instead of a knob** (a bench unit or a desktop run), point at
the selected value:

| Mouse, pointer on the selected value | Same as |
|---|---|
| Scroll wheel, one click | Inner knob, one step |
| Shift + scroll wheel, or tilting the wheel sideways | Outer ring, one step |
| Middle-click (press the wheel) | Pushing the knob |

The wheel only edits the selected value, and only while the pointer is on it.
Anywhere else the wheel works as usual, so the map still zooms.

**With a finger instead of a knob** (if the knob fails, or the panel has none),
first touch the value to select it. Then put your finger back on it and drag:

| Finger, starting on the selected value | Same as |
|---|---|
| Drag up, 4 mm | Inner knob, one step up |
| Drag down, 4 mm | Inner knob, one step down |
| Drag right or left, 4 mm (values with an outer ring) | Outer ring, one step |

- **The first touch only selects.** A drag on a value that is not selected
  never changes it, so a stray touch or a swipe across the glass changes
  nothing.
- The step size is the same on any screen: it is measured in millimetres on
  the glass, not in pixels. There is no acceleration and no coasting. Drag
  back the way you came and the value steps back as far.
- The first few millimetres of travel decide the direction for the whole
  drag. Up or down turns the inner knob, and right or left the outer ring.
  To switch, lift and drag again.
- Your finger may leave the value's box once the drag has started. While it is
  down, a magnified copy of the value shows above it, so your finger never
  hides it. The attitude indicator's bank bug moves along its arc instead and
  gets no copy.
- Holding your finger still does not push the knob. A push that would set a
  new value (baro to standard, a heading, altitude or course sync, a radio
  swap) is never made by touch: drag to the value instead, and use the radio's
  flip-flop button. The one exception is digit entry on a number box, where
  holding still for about 0.7 s moves to the next digit and confirms the last.
- A second finger cancels the drag, so a pinch never turns a value.
- The timeout, touching elsewhere to clear, the knob and the mouse all work as
  before. The flight-plan page keeps its list scrolling: a drag there scrolls
  and never turns the knob. A swipe that starts at the very top-right corner
  opens the system menu and does not drag a value under it.
- A panel turns finger dragging off with `touchDrag: false` in its `main:`
  settings.

### The knob without touch

On a panel with an encoder, turning the knob while nothing is selected moves an
**orange** highlight between the instruments that take part, in the order the
panel gives them (`encoder_order`). Push to start editing the highlighted one;
from then on a push is that instrument's own push action. The knob's FIX keys come from the `HMI_ENCODER_BUTTONS`
include: `ENC3` (inner), `ENC4` (outer) and `BTN3` (push), with a 10-second
timeout.

## Wind

The wind readout shows two components, as whole knots:

- `HW` headwind or `TW` tailwind, from `HWIND`.
- `RX` crosswind from the right or `LX` from the left, from `XWIND`.

A grey `---` means the wind has failed or is not published; an orange `X` means
it is flagged bad or has stopped updating (old).

## When a value is flagged

Every value carries fix-gateway's quality flags, and each instrument shows them.

| You see | It means |
|---|---|
| A grey **sky** on the attitude display | An attitude input (pitch, roll, lateral acceleration or true airspeed) is bad. |
| A dark grey attitude display with a red **XXX** | An attitude input has failed or is old (stopped updating). |
| An amber frame round a tape, its readout blank | The airspeed, altitude or vertical speed is bad: sent, but flagged as suspect. |
| A red **X** across a tape, its scale gone | The airspeed, altitude or vertical speed has failed or is old (stopped updating). |
| A red **XXX** in a readout | That value has failed. |
| A grey selected altitude, altimeter setting or bug | That value is old or bad. |
| An amber **SVS UNAVAIL** | Synthetic vision is on but has no usable position, so the ground is drawn plain brown. |
| An amber **SVS HGT** | The GPS altitude put the synthetic-vision view more than 30 ft under the terrain or runway drawn there; the view is lifted above it. See [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision#when-data-is-missing). |
| A red value on a gauge | That item is annunciating. See [Engine Monitoring](Engine-Monitoring). |
| An amber **LINK MON OFF** box at the top centre of every screen | The FIX link watchdog is not running, so pyEFIS would not flag the values if fix-gateway stopped answering. It stays until pyEFIS restarts with the watchdog running, and touches pass through it. See the [link watchdog](Customizing-Beyond-the-Configurator#the-data). |
| An amber **FREEZE MONITOR OFF** box under the **LINK MON OFF** position | The [freeze monitor](Customizing-Beyond-the-Configurator#the-freeze-monitor) is off, so a frozen screen would not be restarted. It also shows while the monitor waits to arm again after a freeze restart or a re-arm from the system menu. Touches pass through it. |
| A white **CAS NOT SHOWN** box at the bottom centre of every screen | fix-gateway is publishing crew alerts but no screen carries a CAS window or marker, so no alert can show. Touches pass through it. See [System & Containers](Widgets-System#cas_window). |

Apart from **LINK MON OFF**, **FREEZE MONITOR OFF** and **CAS NOT SHOWN**, these come from the data, not from the display:
check the sensor or its fix-gateway plugin. If every value fails at once, pyEFIS has heard nothing from
fix-gateway for 2 s (the default); see the
[link watchdog](Customizing-Beyond-the-Configurator#the-data).

## Units and brightness

Neither is on the bench panel; both come with the stock screens.

- **Units** toggles temperature (°C / °F), pressure (inHg / hPa) and altitude
  (ft / m) together, on the instruments set to switch. While the buttons are
  hidden it reads **Show Menu**, and touching it brings them back.
- The **dimmer** steps `DIM` up and down, repeating while held. pyEFIS only
  writes the key; the backlight change is up to whatever reads it.

## See also

- [Designing Your Panel](Designing-Your-Panel): building the panel.
- [Legacy](Legacy): the stock screens.
- [Widget Reference](Widget-Reference): every instrument's options.
