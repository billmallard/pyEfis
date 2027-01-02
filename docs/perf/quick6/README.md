# QUICK6: does Qt Quick have every core capability pyEfis uses in Qt?

Backlog item QUICK6, [pyEfis#1235](https://github.com/billmallard/pyEfis/issues/1235), board AER-9706, epic
[pyEfis#1179](https://github.com/billmallard/pyEfis/issues/1179). Probed 2027-01-02 on both benches, under the bench
lock, with every bench restored. Probes: `tools/quick6/` (nothing in `src/` changed). The capability list:
`inventory.md`, built from `src/` on `dev` by `tools/quick6/inventory.py`. Every probe result: `results.md`, built by
`make_tables.py` from `raw-beelink.tgz` and `raw-pi5.tgz`. This record asks whether Qt Quick can do each job. It does
not ask how fast, or what moving costs (QUICK7).

## The answer

Architecture reviewed this record (AER-9710, verdict on pyEfis#1239, register Q6-1 to Q6-6). It accepted the answer
and the eight verdicts, and asked for corrections, which are applied below: D6's live uses, the draw-thread check,
the Y11 row, the render-thread constraint, the CI cost of Y5, and what W4 does and does not reopen.

**Nothing core is missing.** Every Qt capability pyEfis uses today has a Qt Quick way. Each one that is missing from
Qt Quick's own items, or that a flight display cannot do without, was run on both benches, on the runtimes they ship.
All of those probes passed. No capability stops a full move.

Eight capabilities are done another way, and they set the work:

1. **The synthetic vision's own OpenGL works inside Qt Quick, three ways, on today's PyQt.** The probe ran the SVS's
   GL stack in miniature (QtOpenGL's shader program, buffer and vertex array, a texture, the depth test, PyOpenGL
   calls). It ran inside the scene graph with an item under it, a translucent item over it and an opaque item over it.
   It passed on the Beelink (X11), and on the Pi under labwc and under eglfs. The ways are a `QSGRenderNode` in its
   place among the items, an underlay drawn under every item, and a `QQuickFramebufferObject`. `QQuickRhiItem` is
   not needed: neither bench's PyQt binds it, and the three ways above do the job.
2. **That GL runs on Qt Quick's render thread, unless the basic render loop is chosen.** Under the default threaded
   loop, the Python draw ran on a thread other than the GUI thread on every platform. With `QSG_RENDER_LOOP=basic` it
   ran on the GUI thread, and every check still passed (both asserted). RENDER1's default stands into QUICK7: no
   Python on the render thread (RND-5). In pyEfis the threaded loop buys less than it would in C++. The render
   thread's Python shares the one interpreter lock with the SVS's spatial collectors, so a collector burst (#74) stalls
   a Python `render()` there just as it stalls the GUI thread. The data handoff fits either loop: the AI hands the
   renderer a frozen `FramePose` (`AI.frame_pose()`, through `background.py`), so `render()` need touch only state
   copied in `updatePaintNode`. One observation: `grabWindow` under the threaded loop, with a Python render node, did
   not deadlock in the probes (Y3). That is evidence against RND-5's mechanism for that one call, from short runs. It
   is not proof that it cannot happen.
3. **Composition modes and the blur have no item of their own.** Four uses, and the one blur, are offscreen `QImage`
   bakes: the chart tiles, airspace, roads and the shadow tint (`helpers/__init__.py:417-450`). `QPainter` on a `QImage`
   stays available under Qt Quick, on any thread, and the result is shown as a texture (probed). The live equivalents
   also work: `MultiEffect` blurs, casts a shadow and masks, both normal (`DestinationIn`) and inverted
   (`DestinationOut`). Three uses are live:
   - the tapes' edge fade (`render_view_edge_faded`, `helpers/__init__.py:508-600`) renders the tape's scene on every
     paint and fades it with `DestinationIn`. Once the tapes are item trees (item 4) there is no scene to render; the
     route is a `MultiEffect` gradient mask (probed). Kept as a bake it would upload one texture per tape per frame;
   - the chart layer sets `Source` only to skip blending an opaque image, which Qt Quick does by itself for an
     opaque texture;
   - the turn coordinator draws its background with `ColorDodge` over whatever is under it (`tc/__init__.py:150`,
     when it is not drawn as a dial). Qt Quick has no blend mode on an item; that needs a `ShaderEffect` with our own
     fragment shader, or Qt5Compat's `Blend`. It is a look, not a function, so it was not probed.
4. **`QGraphicsView` scenes become item trees.** The attitude indicator, the tapes, the numerical displays and the
   list box are scenes today. They have to be rewritten as items. `ItemIgnoresTransformations` has no flag in Qt
   Quick; an item that must stay upright counter-rotates.
5. **Pages lose style sheets, and vertical tab bars are built differently.** Qt Quick Controls have buttons, labels,
   check boxes, tables, scroll views, tab bars and stacked pages (probed), but no style sheets. Sixteen files style
   widgets with them. They would set control properties and delegates instead. Qt Quick's `TabBar` lays its tabs out
   in a row, so `tab_section`'s `left` and `right` positions need a column of tab buttons. A builder would see no
   difference if that is done.
6. **The configurator's preview and tests without a GPU need Mesa's software GL, not Qt's offscreen platform.** The
   offscreen platform renders Qt Quick with its software back end, which drops our GL and every `MultiEffect` (probed).
   The same probes passed under Mesa's software GL (llvmpipe) on the Beelink, at the benches' Qt version, and in this
   record's sandbox, which has no GPU. Two workflows run on the offscreen platform today: `ci.yml:151` and
   `editor-assets.yml:62` (the configurator preview build). Moving each to Xvfb with Mesa is a CI change that QUICK7
   should cost. Tests that need neither GL nor effects (the builder probe's test) can stay on offscreen.
7. **The Pi needs Qt Quick installed.** It has `libqt6quick6` and `libqt6qml6` already. It lacks the Python binding
   and the QML modules (list below), all Debian trixie packages at Qt 6.8.2. The Beelink's PyPI PyQt has everything.
   A new dependency is Bill's call and needs a licence-map row (RENDER1).
8. **Whole-window repaints replace partial ones.** The moving map repaints only what changed (`QRegion`). Qt Quick's
   GPU renderer draws the whole window on every frame it renders. The pilot sees nothing different. What it costs is
   a QUICK7 question.

One gain: **under eglfs, two full-screen Qt Quick windows ran, one on each HDMI output of the Pi.** Today pyEfis builds
one display under eglfs, because eglfs gives a widget application one output (`gui.py:475`, DSP3a). RENDER1 noted
this might not hold for Qt Quick. It does not: both windows presented frames. What this does and does not change
(Architecture, Q6-6):
- DSP3b's model, a window per display (`gui.py:41,246`), is independent of the backend; a `QQuickWindow` per display
  fits it as it is. The `gui.py:475` guard stays right while any display is a widget window; under a Qt Quick backend
  it becomes a per-backend check, not a deletion.
- It confirms `briefs/display_model.md:158` (only OpenGL windows reach a second output under eglfs), rather than
  overturning it.
- It reopens why a two-display Pi leaves eglfs for labwc (DSP3h; labwc's cost, `display_model.md:69`). That ruling is
  Bill's, and it matters only after a full move: an input to QUICK7.
- With pyEfis's own KMS config (`~/eglfs_hdmi.json`) only HDMI2 came up. Two outputs under eglfs need a KMS config
  that lists both, a deploy-config change.

## How "available" was checked

Each capability was checked three ways, separately:

1. **Qt Quick has it.** Named by its QML type or class, from the Qt 6.8 documentation.
2. **PyQt6 exposes it to Python.** A QML type needs no binding. A class was looked for in the bench's own
   `QtQuick.pyi` (Pi: Debian `python3-pyqt6.qtquick` 6.9.0-2; Beelink: PyPI PyQt6 6.8.0). Both list the same Qt Quick
   classes, including `QSGRenderNode`, `QQuickFramebufferObject`, `QSGGeometryNode`, `QSGTextNode`,
   `QQuickImageProvider` and `QQuickRenderControl`, and neither lists `QQuickRhiItem`.
3. **It runs on the benches' versions.** The Pi: Debian trixie's PyQt 6.9.0 on Qt 6.8.2, pyEfis's own runtime, with
   Debian's Qt Quick packages unpacked (not installed). The Beelink: the bench venv's PyPI PyQt 6.8.0, which ships
   **Qt 6.8.1**, not 6.8.2 as the backlog item says.

Nothing here needs a newer Qt or PyQt. The one class a newer PyQt would add, `QQuickRhiItem` (PyQt 6.12 binds it,
RENDER1), is not needed.

## The full table

**Verdicts:** **same**, Qt Quick has it; **different**, it is done another way; **missing**, no way found (none).
**Files** counts the files in `src/` that use it (`inventory.md`). **Probe** names the check in `results.md` that
passed on the Beelink (X11) and on the Pi under labwc and eglfs. "Doc" marks a row settled from the documentation.
"QML" under PyQt means a QML type, which needs no binding.

### Drawing

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| D1 | Text drawn with `QPainter` (43) | same | `Text`; `QSGTextNode` from Python (bound in 6.8 and 6.9) | probe `text`, rose text in `effects` |
| D2 | Font metrics for layout (28) | same | `QFontMetricsF` is still there; QML `FontMetrics`, `TextMetrics`. A `Text`'s width equals `QTextLayout`'s natural width exactly. It can be up to 2 px wider than `horizontalAdvance` (a last glyph's overhang; 40 px DejaVu) | probe `text` |
| D3 | Paths, polygons, arcs, rounded rects (38) | same | `Shape`/`ShapePath` (`PathSvg`, `PathPolyline`, arcs), `Rectangle.radius`; `QSGGeometryNode` | probe `effects`: even-odd hole |
| D4 | Clips: rect, path, region (4) | rect same, path different | `Item.clip` for a rectangle; a path clip through a `MultiEffect` mask or the bake | probe `effects`: clip, mask |
| D5 | Gradients (4) | same | `LinearGradient`, `RadialGradient`, `ConicalGradient` fills; `Rectangle.gradient` | probe `effects` |
| D6 | Composition modes (6 files): 4 bakes (`helpers/__init__.py:417-450`, `chart_tiles.py`, `airspace.py`, `roads.py`); 3 live uses (`helpers/__init__.py:586-594` edge fade, `charts.py:153`, `tc/__init__.py:150`) | different | bakes: keep them, show the image as a texture. The tapes' edge fade renders a live scene per paint: a `MultiEffect` gradient mask on the tape's items (a bake would upload a texture per tape per frame). `charts.py:153`'s `Source` skips a blend Qt Quick skips anyway for an opaque texture. `tc/__init__.py:150`'s `ColorDodge` over the content below: a `ShaderEffect` with our own shader (shipped compiled, `qsb`), or Qt5Compat `Blend` | probe `builder`: worker image; `effects`: mask. `ColorDodge`: doc, not probed |
| D7 | Transforms and rotated text (15) | same | `rotation`, `transform` (`Rotation`, `Scale`, `Matrix4x4`) | rose text in `effects` |
| D8 | Images and pixmaps (14) | same | `Image` with a `QQuickImageProvider`, `QSGImageNode`, `createTextureFromImage` | probe `builder` |
| D9 | Opacity (4) | same | `opacity` | probe `gl-*`: translucent item |
| D10 | `QGraphicsView` scenes (11) | different | an item tree per instrument; no `ItemIgnoresTransformations` (counter-rotate). `QGraphicsScene` stays usable as a bake engine in the same process | doc |
| D11 | Blur and drop shadow (1, a bake) | same | `MultiEffect` blur and shadow, or the bake | probe `effects` |
| D12 | Bundled fonts (1) | same | `QFontDatabase.addApplicationFont` serves Qt Quick too | probe `text`: B612 resolves |
| D13 | Offscreen bakes, `QPainter` on `QImage` (12) | same | unchanged (QtGui), any thread | probe `builder`: worker thread |
| D14 | Pixel access, numpy buffers (6) | same | unchanged (QtGui) | doc |

### Synthetic vision

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| S1 | `QOpenGLWidget` viewport under the AI's scene (`ai_widget.py:940`) | different | `QSGRenderNode` in its place among the items (under some, under translucent and opaque others); or an underlay from `beforeRenderPassRecording`; or `QQuickFramebufferObject`. All bound in 6.8 and 6.9 | probes `gl-node`, `gl-underlay`, `gl-fbo` |
| S2 | QtOpenGL program, buffer, VAO (1) | same | unchanged inside the node's `render()` | probe `gl-*` |
| S3 | PyOpenGL (1) | same, with `svs_gl.py`'s rules | texture calls through PyOpenGL; vertex attributes and uniforms through Qt's program object. Under eglfs PyOpenGL's stateful calls find no context, and `glClearDepthf` does not resolve (below) | probe `gl-*` under eglfs |
| S4 | GL inside a `QPainter` pass, `beginNativePainting` (`svs_gl.py:1024`) | different | the render node's `render()`; GL state restored through `changedStates()` | probe `gl-node` |
| S5 | Context and surface format (2) | different | `QQuickWindow.setGraphicsApi(OpenGL)` before the first window (the default is Direct3D 11 on Windows); `QSurfaceFormat.setDefaultFormat` for depth and samples | doc; the probes set the GL API |
| S6 | Which thread draws | different | threaded loop: the render thread; `QSG_RENDER_LOOP=basic`: the GUI thread. RND-5 (no Python on the render thread) stands into QUICK7; the render thread's Python shares the interpreter lock with the collectors (#74) | probe `gl-*` and `gl-*-basic` (asserted) |

### Moving map

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| M1 | Pinch, pan, rotate (`grabGesture`, `map/__init__.py:246`) | same | `PinchHandler` (`activeScale`, `activeRotation`, `activeTranslation`); `DragHandler`, `WheelHandler` | probe `input-live`: a real two-finger pinch on the Beelink's touchscreen |
| M2 | PDF plates through QtPdf (`plate_render.py:67-109`) | same | `QPdfDocument.render` to a `QImage` is QtPdf, not widgets; QML `PdfDocument` also exists | probe `builder` |
| M3 | Partial repaints (`QRegion`, 1) | different | the GPU renderer draws the whole window each frame (only the software back end does partial updates) | doc |
| M4 | Layers baked on workers | same | as D13 | probe `builder` |

### Input

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| I1 | Mouse and touch handlers (23) | same | `QQuickItem` event handlers in Python; `TapHandler`, `DragHandler` | probe `input`; `input-live` |
| I2 | Wheel, the mouse knob (14) | same | `QQuickItem.wheelEvent`, `WheelHandler` | probe `input`; `input-live`: a real mouse wheel on the Pi, labwc and eglfs |
| I3 | Key bindings (12) | same | `keyPressEvent` in Python with `QKeySequence.matches`; `Keys`; `Shortcut` | probe `input`; `input-live`: a real keyboard on the Pi |
| I4 | Event filters (9) | same | an application filter sees events at the `QQuickWindow` and at each item. `edit_focus` acts only at a widget (`edit_focus.py:230`), so it must learn items (QUICK2) | probe `input`, `input-live` |
| I5 | One focus for the panel (17) | same | one `activeFocusItem` per window; the panel-wide focus stays `edit_focus`'s (QUICK2, DSP3k) | probe `input` |
| I6 | Input pass-through (7) | same | an item with no handler passes input on; `enabled: false` | doc |

### Pages and controls

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| P1 | Buttons, labels, check boxes (5) | same | Qt Quick Controls `Button`, `Label`, `CheckBox` | probe `builder`: Controls |
| P2 | Tables (1) | same | `TableView`, `HorizontalHeaderView` | probe `builder` |
| P3 | Scroll areas (2) | same | `ScrollView`, `Flickable` (kinetic by default; tunable) | probe `builder` |
| P4 | Tabs and stacked pages (1) | different for left/right | `TabBar` and `StackLayout`. `TabBar` is a row; `tab_position: left/right` (`tab_section/__init__.py:63-69`) needs a column of `TabButton`s | probe `builder`; doc |
| P5 | Layouts (4) | same | `QtQuick.Layouts` | probe `builder` |
| P6 | Style sheets (16; e.g. `button/__init__.py:417`, `listbox/__init__.py:188`) | different | no style sheets in Qt Quick; control properties and delegates (`background`, `contentItem`). No screen option takes raw CSS: the sheets are built from options in code | probe `builder`: a styled `Button`; doc |
| P7 | Overlays over the window (`SystemMenu`) | same in a whole Qt Quick window | an item at the top, `Popup` or `Overlay`. In a mixed window the rules are QUICK2's | doc; QUICK2 |
| P8 | Custom-painted keypads and modals (4) | same | as D1-D9 | as above |

### Windows and platforms

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| W1 | Main window, full screen (1) | same | `QQuickWindow.showFullScreen` | probe `windows` |
| W2 | Two displays | same, and more under eglfs | one `QQuickWindow` per `QScreen`. Presented on both outputs on X11 (HDMI-2 forced on), labwc and eglfs | probe `windows`, `windows-two` |
| W3 | X11, labwc, eglfs | same | every probe ran on all three | all probes |
| W4 | eglfs allows one OpenGL window | better | two windows, one per output, under `eglfs_kms` (a config that names the display card and both outputs; pyEfis's own config brings up only HDMI2). DSP3b unchanged; an input to DSP3h for QUICK7 | probe `windows` under eglfs |
| W5 | Windows for development | same (doc; not probed) | PyPI PyQt6 carries Qt Quick (the Beelink's venv is that wheel); set the GL API, since Windows defaults to Direct3D 11 | doc |
| W6 | Native window handle (2) | same | a `QQuickWindow` is a `QWindow` | doc |

### The rest of the system

| Row | pyEfis uses (files) | Verdict | Qt Quick way; PyQt | Evidence |
|---|---|---|---|---|
| Y1 | Screen builder places a widget by name (12) | different | a component per name created from Python (`QQmlComponent`), parented and placed after creation. A second placement backend under the same YAML (RENDER1) | probe `builder` |
| Y2 | Options set on the instance (7) | same | `setProperty`. It returns False for an undeclared name, so a typo is detectable | probe `builder` |
| Y3 | Screenshots and grabs (2) | same | `QQuickWindow.grabWindow` (it grabbed our GL on all three platforms, eglfs included); `grabToImage` (asynchronous) for `touch_adjust`'s magnifier, or a live `ShaderEffectSource` | probes `gl-*`, `builder`; QUICK2 |
| Y4 | Frame monitor (4) | different | arms on a widget paint, or on a Qt Quick window's first `frameSwapped`, and asks each watched Qt Quick window to present (QUICK4, `docs/perf/quick4/README.md`) | doc |
| Y5 | Configurator preview (7) | different | offscreen platform: software back end, no GL, no `MultiEffect`; Mesa llvmpipe: everything. `ci.yml:151` and `editor-assets.yml:62` move to Xvfb with Mesa, a CI change each | probes `offscreen-*`, `llvmpipe-*` |
| Y6 | Timers, signals, `QObject` (39) | same | unchanged (QtCore) | doc |
| Y7 | Child processes (2) | same | unchanged (QtCore) | doc |
| Y8 | Object lifetime checks (3) | same | unchanged (`sip`) | doc |
| Y9 | User-described instruments (6) | same | items built at run time from the description | probe `builder` |
| Y10 | Tests without a GPU | different | as Y5: Xvfb with Mesa | probes `llvmpipe-*`; the sandbox |
| Y11 | Widget lifecycle and geometry: `resizeEvent`, `setGeometry`, `showEvent`, `hideEvent`, `setCursor`, background attributes (35) | same | `geometryChange`, `itemChange` for visibility, `x`/`y`/`width`/`height`, `cursorShape`, `Rectangle.color` | doc |

`inventory.md`'s second table lists every Qt class named in `src/` with the row that covers it. No class is left
uncovered, and `tests/tools/test_quick6.py` pins that on every later PR, naming `CLASS_ROW` and `ROWS` in
`tools/quick6/inventory.py` when it fails. The pin is class-level: methods and attributes of a covered class (Y11)
are rows only when listed.

## The probes

`tools/quick6/probe.py <case>` opens one window, runs its checks, and prints one JSON line per check. Pixel checks read
the window's own grab (`QQuickWindow.grabWindow`). The cases:

| Case | What it does | Beelink X11 | Pi labwc | Pi eglfs |
|---|---|---|---|---|
| `gl-node` | the SVS's GL stack in miniature in a `QSGRenderNode`: a blue item under it, a translucent red and an opaque white item over it, a magenta square behind the field that the depth test must hide, the same square in front as the control, a textured square | 11/11 | 11/11 | 11/11 |
| `gl-node`, basic loop | the same on the GUI thread | 11/11 | 11/11 | 11/11 |
| `gl-underlay` | the same GL under every item, from `beforeRenderPassRecording` | 11/11 | 11/11 | 11/11 |
| `gl-fbo` | the same GL in a `QQuickFramebufferObject`; and on the GUI thread | 11/11, 11/11 | 11/11, 11/11 | 11/11, 11/11 |
| `effects` | `MultiEffect` blur, shadow, mask and inverted mask; an even-odd `Shape`; linear and radial gradients; a clip; rose text | 9/9 | 9/9 | 9/9 |
| `text` | `Text` width against `QTextLayout` and `QFontMetricsF`, three render types, B612 and DejaVu, 12-40 px; a `QFont` with stretch set from Python | 12/12 | 12/12 | 12/12 |
| `builder` | two instruments built by name with options as properties; a described instrument; an image painted on a worker thread; a PDF page; a live magnifier; an item grab; the Controls | 11/11 | 11/11 | 11/11 |
| `input` | a wheel, a press and keys sent to the window; `Keys`, `QKeySequence`; one focus (run as the first part of `input-live`) | 6/6 | 6/6 | 6/6 |
| `input-live` | real input through the kernel's input nodes: on the Beelink a two-finger pinch on the touchscreen; on the Pi the USB mouse's wheel and the keyboard. The application filter's view of them | pinch: scale 1.77 (sent 2.0), rotation 26 deg (sent 30), pan 40 px (sent 40) | 3 notches reached the item; A reached it; B fired a `Shortcut`; the filter saw wheel and key at the window and at the item | the same |
| `windows` | one full-screen window per screen | HDMI-1; with HDMI-2 forced on, both | HDMI-A-1 and HDMI-A-2 | HDMI1 and HDMI2; with pyEfis's own KMS config, HDMI2 |

The Beelink also ran four cases under Mesa's software GL (all pass) and four on the offscreen platform (`builder` and
`text` pass; `gl-node` and `effects` fail, as Y5 says).

**What the probes found about our own GL, not about Qt Quick.** The first eglfs runs failed three times, each on a
PyOpenGL call `svs_gl.py` already avoids:
- `glVertexAttribPointer` stores its pointer per context and finds no context under eglfs. `svs_gl.py` uses Qt's
  `setAttributeBuffer` (its header says why, `svs_gl.py:34-39`).
- `glClearDepthf` does not resolve there. `svs_gl.py` clears with the default depth.
- Then the checks themselves: eglfs makes every window full screen, and the GL item filled it. The probe now draws at a
  fixed 400x300.

The probe follows `svs_gl.py` in all three. A port keeps those rules.

**Synthetic touch does not work from Python.** A `QTouchEvent` built in Python did not reach a `PinchHandler`: its
`QPointingDevice` is not registered with the platform. The pinch was measured only with real touch.

**The GL context differs by platform on the Pi.** Under labwc Qt Quick got desktop OpenGL 3.1 on the V3D; under eglfs,
OpenGL ES 3.1. Both passed. The SVS chooses its shader header from the context today (`svs_gl.py:2261`).

## Captures

Each probe's own window grab, 1:1, on the three platforms. These are the pixels the checks read. In the GL rows, the
olive square is the translucent red item over the GL field, the white square the opaque item over it, the magenta
square the depth check's control, and the yellow square the texture.

![The GL probe drawn three ways, the effects probe and the builder probe, on the Beelink (X11) and the Pi (labwc, eglfs), 1:1](https://raw.githubusercontent.com/billmallard/pyEfis/ac5d03a54dcf3271042ae3a53f7bc20cc54489e4/docs/images/aer-9706/probes.png)

## Versions and packages

| | Pi 5 | Beelink |
|---|---|---|
| Runtime | Debian trixie PyQt 6.9.0, Qt 6.8.2 (pyEfis's venv over the system packages) | PyPI PyQt 6.8.0, Qt 6.8.1 (`~/pyefis-venv`) |
| Qt Quick today | `libqt6quick6`, `libqt6qml6` installed; nothing else | in the wheel |
| To add | `python3-pyqt6.qtquick` (with `python3-pyqt6.qtqml`), `qml6-module-qtquick`, `qml6-module-qtquick-window`, `qml6-module-qtqml`, `qml6-module-qtqml-models`, `qml6-module-qtqml-workerscript`, `qml6-module-qtquick-shapes` + `libqt6quickshapes6`, `qml6-module-qtquick-effects`, `qml6-module-qtquick-layouts`, `qml6-module-qtquick-controls` + `qml6-module-qtquick-templates` + `libqt6quickcontrols2-6` + `libqt6quicktemplates2-6`; for QML PDF views `qml6-module-qtquick-pdf` + `libqt6pdfquick6` (the `QImage` path needs only the installed `libqt6pdf6`) | nothing |
| GL | V3D 7.1.10.2, Mesa 25.0.7 | Intel ADL-N, Mesa 25.2.8; llvmpipe from the same Mesa |

## Not covered

- **Touch on the Pi.** The Pi has no touchscreen, so the pinch ran only on the Beelink (X11). eglfs reads touch through
  the same input layer as the mouse, which passed there. Not shown.
- **Windows.** Not probed. The row rests on the PyPI wheel's contents and Qt's documentation.
- **The real SVS, instruments and pages.** The probes are miniatures: the SVS's GL calls, one instrument built by name,
  the Controls. No instrument was ported (out of scope).
- **The eglfs screenshot under load.** `grabWindow` grabbed the GL probe under eglfs, but not with the SVS's memory use.
  pyEfis skips the screenshot under eglfs for lack of CMA headroom (`CLAUDE.md`); this does not change that.
- **Speed, soak, stall injection, a lost GPU context.** Out of scope (QUICK7, QUICK4).
- **Qt's documentation was not re-fetched this run.** The "doc" rows name the Qt 6.8 type or class; the probes back
  every row a flight display cannot do without.

## Benches: every change, and the restore

- **Pi 5, 2027-01-02 CST, under `/tmp/pyefis-bench.lock`,** `~/.bench-session` written for each hold:
  - holds: 06:26-06:28, 06:30-06:31, 06:32-06:33, 06:34-06:36, 06:37-06:38, 06:39-06:40, a one-minute GL debug at
    about 06:41, 06:42-06:44, and 06:57-06:59 (the record run after the review, `20270102T065716`). Each was a few minutes; the earlier ones were
    probe fixes.
  - during each: `pyefis.service` stopped; labwc stopped for the eglfs half.
  - after each: labwc and `pyefis.service` active, `NRestarts=0`, the live checkout unchanged (`ac097aa2`).
  - Debian's Qt Quick packages unpacked under `/data/bench-scratch/aer9706/root`, nothing installed. The mouse and
    keyboard nodes were written (the wheel, A, B). No FIX key was written.
- **Beelink, 2027-01-02 UTC, the same lock,** with the sim bench's `/health` idle before each hold:
  - holds: 12:27-12:28, 12:30-12:31, 12:32-12:33, 12:35-12:36, 12:42-12:43, 12:44-12:45, 12:57-12:58 (the record
    run after the review, `20270102T125718`).
  - during each: `pyefis.service` stopped, a transient X on `:0`, HDMI-2 forced on for the last case; the touchscreen
    node written (the pinch).
  - after each (`docs/perf/frame1/bl-down.sh`): X stopped, HDMI-2 back to `detect`, `pyefis.service` active with 0
    restarts, the live checkout unchanged (`ce4496e8`).
- **No QUICK6 code ran in either live service.**

## Reproduce

```sh
# Pi 5: a clone of this branch at /data/bench-scratch/aer9706/pyEfis; Debian's packages (the table above)
#   downloaded with apt-get download and unpacked with dpkg-deb -x under $D/root; a PyQt6 overlay $D/py of
#   symlinks to /usr/lib/python3/dist-packages/PyQt6/* and $D/root/usr/lib/python3/dist-packages/PyQt6/*
(setsid nohup sh tools/quick6/pi.sh > pi.log 2>&1 < /dev/null &)
# Beelink: a clone at ~/bench-scratch/aer9706/pyEfis
(setsid nohup sh tools/quick6/bl.sh > bl.log 2>&1 < /dev/null &)
# tables, inventory, sheet
python3 docs/perf/quick6/make_tables.py <beelink run> <pi5 run> > docs/perf/quick6/results.md
python3 tools/quick6/inventory.py src > docs/perf/quick6/inventory.md
QT_QPA_PLATFORM=offscreen python3 tools/quick6/sheet.py <beelink run> <pi5 run> docs/images/aer-9706/probes.png
# one case anywhere with a display: python3 tools/quick6/probe.py gl-node [out dir]
```

`raw-*.tgz` hold the record runs (every probe's JSON lines and stderr, the input logs), the runner logs, and no PNGs.
Probe revision of the record runs: `837c6634` on both benches (after Architecture's review: the draw-thread check
asserted).
