# QUICK1: how the spike is built

Backlog item QUICK1, [pyEfis#1180](https://github.com/billmallard/pyEfis/issues/1180), board AER-9542. The numbers
are in `README.md`; this page is the controller/view split and the frame pipeline as built.

## One class per registry name stays the controller

Nothing in `src/` changed. The six-pack screen is built by the screen builder from the YAML, as today. Its `HSI` and
`Airspeed` instances are the controllers: they bind their FIX keys, take `apply_options`, and keep every rule about
what to show. `tools/quick1/second.py` lays the screen out once off screen, so each instrument has its size and the
HSI builds its scene, then hides it. Hidden, no instrument paints, and the controllers' setters skip their
`update()` calls.

A view (`tools/quick1/views.py`) reads one controller and sets the properties of one QML item
(`tools/quick1/qml/Hsi.qml`, `Airspeed.qml`). It sets only the properties whose value changed since its last
frame. Qt Quick's render thread draws the item.

| What | Where it comes from |
|---|---|
| HSI rose (disc, ticks) | the controller's own 2x bake, `HSI._rose_image()`, one texture, turned by the card's rotation |
| HSI overlay (ring, lubber, aircraft) | the controller's own image, `HSI.overlay` |
| Heading bug, track diamond | the controller's polygons (`_hdg_bug_polygon`, `_track_diamond_polygon`) turned back to angle 0, drawn as QML shapes the card turns |
| Numerals, readout labels and values, flags | QML `Text` and `Rectangle`, from the controller's state |
| Readout panel shell, source tab, BRG tab, at-rest edit icons | painted by the controller's own methods (`_draw_source_tab`, `_draw_bearing_tab`, `helpers.draw_readout_panel`, `edit_focus.draw_edit_marks`) into one texture, rebuilt only when what it shows changes (a source or focus change) |
| Course pointer, deviation dots and bar, TO/FROM, GS scale and diamond, turn-rate trend | QML shapes and rectangles, geometry from the controller (`r`, `cdippw`, `gsipph`, `tickSize`) |
| Airspeed face (bands, ticks, numbers) | a port of the face half of `Airspeed.paintEvent`, drawn once per size, V-speeds and colour |
| Airspeed needle, XXX | a QML shape turned by a property; QML `Text` |
| Every validity, colour and failure rule | read from the controller: `_heading_valid`, `_hdg_bug_color`, `_course_valid`, `_cdi_shown`, `_gs_expected`, `_gs_flag_shown`, `_hdg_flag_shown`, `_nav_flag_shown`, `_source_color`, `_course_pointer_color`, `_turn_trend_shown`, `_turn_trend_deg`, `helpers.tape_invalid` |

### What the view had to repeat (the split's real cost)

Where a controller keeps a rule inline in its paint method, rather than in a method of its own, the view has to
repeat it. Each is marked `SPLIT:` in `views.py`. A migration owes each controller these extractions, so that the
widget paint and the Qt Quick view call one method:

1. `HSI._draw_readouts`: the HDG, MAG and CRS cells' text and colours under a failed, old or suspect HEAD or
   HEADBUG (`hsi_readout_segments` in the view).
2. `HSI.paintEvent`: the heading bug's visibility (bug enabled, heading valid, a bug colour), the track diamond's
   (item visible, heading valid), the course assembly's (CDI enabled, course valid) and the GS diamond's (GS
   expected, no GS flag). Each combines controller predicates inline.
3. `Airspeed.paintEvent`: a suspect IAS turns the dial amber.

Six rules for two instruments. The HSI's other rules were already methods of the controller, which is why its
view could read them.

Architecture counts a seventh (AER-9571, QK-1): the airspeed face is a port of the face half of its paint, where
the HSI's view takes the controller's own bake. A migration should have each controller bake its own static art
and expose one named view-state surface, rather than views reading private attributes (QK-2).

## The frame: FIX values drain in the window's own frame, right before sync

1. A float arrives from the FIX client. The coalescer marks it pending, as today (FIXCOAL1). The first mark after a
   frame also posts one wake to the window (a wrapper on that coalescer instance's `mark`; production would give the
   coalescer a frame-listener API instead). Quality flags, aux data and bool, int and str values, which reach the
   controllers per message past the coalescer, post the same wake, so a failure on a quiet bus still gets a frame.
2. The wake asks for a polish of one empty item of ours (`QQuickItem.polish`), which asks Qt Quick for a frame.
3. In that frame Qt runs its polish pass on the GUI thread, and calls our item's `updatePolish`. There the coalescer
   drains (`drain(clock=True)`, so its fallback timer stands back, as it does for the attitude indicator's clock),
   the controllers' slots run, and each view sets the properties that changed. The pass goes on to polish the Text
   and Shape items those properties dirtied.
4. The render thread syncs the items (the GUI thread waits) and draws.

A frame no wake asked for skips the views: nothing a view reads has changed.

**Why not `beforeSynchronizing`, which the backlog item names.** Qt emits it on the render thread, with the GUI
thread blocked (Qt 6 docs, `QQuickWindow::beforeSynchronizing`). A drain there would run every FIX slot, all Python,
on the render thread, against RENDER1's rule of no Python on the render thread, and QML properties belong to the GUI
thread. The polish pass is the last GUI-thread step before that sync. The values a frame shows are the ones that
arrived before it.

**Two other drain points were measured and dropped** (Beelink, `README.md`):
- `QQuickWindow.afterAnimating` (`twoqa`), Qt's documented hook for driving QML from outside. In Qt 6.8's threaded
  loop it comes after the polish pass, so a Text or Shape item it changed was polished, and shown, one frame later,
  and every data frame brought a second frame.
- A QML `FrameAnimation` tick (`twoqf`): two frames for every data frame, and the instruments updated less often
  (13-15 a second against 17-18).

## The runtime

- **Pi 5:** Debian trixie's PyQt 6.9 / Qt 6.8.2, pyEfis's own runtime. Qt Quick needs these Debian packages
  from the same archive: `python3-pyqt6.qtquick`, `python3-pyqt6.qtqml`, `qml6-module-qtquick`,
  `qml6-module-qtqml` (with `qml6-module-qtqml-workerscript`), `qml6-module-qtquick-shapes` and
  `libqt6quickshapes6`. For the measurement they were unpacked, not installed, under
  `/data/bench-scratch/aer9542/root`, with a PyQt6 overlay directory (symlinks to the system PyQt6 plus the three
  Qt Quick modules) first on `PYTHONPATH`, `LD_LIBRARY_PATH` and `QML_IMPORT_PATH`. The Pi's system was not
  changed. Every Pi run, widgets included, ran with the same environment.
- **Beelink:** the bench venv's PyPI PyQt 6.8.0 / Qt 6.8.1, which carries Qt Quick and its Shapes module.
- **The dependency change a move would make:** those Debian packages in the image (all in trixie's main archive,
  Qt Quick under LGPL-3.0, PyQt6 under GPL-3.0 as today), QML files as package data, and a licence-map row in
  makerplane-data `docs/LICENSE-AUDIT.md`. Adding them is Bill's call.
- **Two Qt features the views use need Qt 6.7 or later**: per-corner rectangle radii and the Shapes curve
  renderer (Qt 6.6). Ubuntu 24.04's packaged Qt is 6.4; the Beelink runs PyPI wheels, so it is unaffected.

## What the views do not draw

Each is off in the six-pack's config (`bearing1_enabled`, `bearing2_enabled`, `shadow_enabled` false, `readout_layout`
top_panel), so the captures cannot show it missing. A migration would add each:

- the bearing pointers and their corner labels;
- the readout layouts `corners`, `split`, `inside` and `none`, and the plain nav-source label they use;
- the readout panel's and the rose's shadows;
- the focus ring while a readout is being edited (touch and knob editing is QUICK2; the at-rest edit icons are
  drawn).

The rest of the six-pack (attitude indicator, altimeter, turn coordinator, VSI, heading readout, buttons, the CAS
marker) is not in the Qt Quick window. Their controllers still run, hidden, in every configuration measured, so
their FIX work is counted the same way in each.
