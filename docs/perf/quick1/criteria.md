# QUICK1: the go/no-go line, written before the Pi's numbers

Committed after the Beelink's first matrix and before any Pi 5 run of QUICK1. The Pi is the target; the Beelink's
SVS clock caps it at 30 a second, which hides part of any gain there.

The comparison that decides is like for like: the Qt Quick window (`twoq`, and `twoqf` for the second drain point)
against the widget window holding the same two instruments (`twow`). Today's six-pack (`six`) is the reference for
"today's two-display run"; its extra four instruments make it no measure of the stack.

**GO for QUICK2** when, on the Pi 5, all of these hold:

1. **The window's GUI-thread cost falls to a third or less.** The Qt Quick window's GUI-thread time (its view
   passes, frame start and polish/sync rows, from the attribution run) is at most a third of what the same two
   instruments cost as widgets (the second window's HSI and airspeed paints and its flush, from `twow`'s
   attribution run). RENDER1 measured a sixteenth for the spike; a third leaves room for real instruments.
2. **No frame rate gets worse.** SVS /s with the Qt Quick window is at least `twow`'s (worst repeat against best
   repeat within run-to-run spread), and the moved instruments update at least as often as in `twow`, and at least
   at the 15 a second floor.
3. **The GPU does not take back the gain.** The V3D render engine's busy share rises by no more than 10 points over
   `twow`'s.
4. **Design finds no difference that changes what the pilot reads** in the captures (Design's verdict, recorded on the
   PR).

**NO-GO** if 2 or 4 fails. If only 1 or 3 falls short, the record says by how much, and the call is Bill's.
