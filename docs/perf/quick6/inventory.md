# QUICK6 inventory: the Qt capabilities in `src`

Built by `tools/quick6/inventory.py`. A file counts once per row; the example is its first hit.

| Row | Capability | Files | Example |
|---|---|---|---|
| D1 | Text drawn with QPainter | 43 | `src/pyefis/fix_watchdog.py:298` |
| D2 | Font metrics for layout | 28 | `src/pyefis/instruments/ai/ai_widget.py:1325` |
| D3 | Paths, polygons, arcs, rounded rects | 38 | `src/pyefis/fix_watchdog.py:293` |
| D4 | Clips (rect, path, region) | 4 | `src/pyefis/instruments/data_status/__init__.py:1451` |
| D5 | Gradients | 4 | `src/pyefis/instruments/ai/ai_widget.py:734` |
| D6 | Composition modes | 6 | `src/pyefis/instruments/helpers/__init__.py:417` |
| D7 | Transforms and rotated text | 15 | `src/pyefis/instruments/NumericalDisplay/__init__.py:394` |
| D8 | Images and pixmaps drawn | 14 | `src/pyefis/instruments/ai/ai_widget.py:1982` |
| D9 | Painter and item opacity | 4 | `src/pyefis/instruments/ai/ai_widget.py:784` |
| D10 | QGraphicsView scenes and items | 11 | `src/pyefis/instruments/NumericalDisplay/__init__.py:32` |
| D11 | Blur and drop-shadow effects | 1 | `src/pyefis/instruments/helpers/__init__.py:427` |
| D12 | Bundled application fonts | 1 | `src/pyefis/bundled_fonts.py:27` |
| D13 | Offscreen bakes: QPainter on a QImage | 12 | `src/pyefis/instruments/ai/svs_gl.py:791` |
| D14 | Pixel access and numpy buffers | 6 | `src/pyefis/instruments/ai/highway_db.py:43` |
| S1 | OpenGL surface: QOpenGLWidget | 6 | `src/pyefis/instruments/ai/ai_widget.py:940` |
| S2 | QtOpenGL classes (program, buffer, VAO) | 1 | `src/pyefis/instruments/ai/svs_gl.py:52` |
| S3 | PyOpenGL calls | 1 | `src/pyefis/instruments/ai/svs_gl.py:40` |
| S4 | GL inside a QPainter pass | 1 | `src/pyefis/instruments/ai/svs_gl.py:1024` |
| S5 | GL context and surface format | 2 | `src/pyefis/instruments/ai/ai_widget.py:951` |
| M1 | Touch pinch, pan and rotate | 1 | `src/pyefis/instruments/map/__init__.py:16` |
| M2 | PDF pages (approach plates) | 1 | `src/pyefis/instruments/flight_plan/plate_render.py:7` |
| M3 | Partial repaint regions | 1 | `src/pyefis/instruments/map/__init__.py:15` |
| I1 | Mouse and touch handlers | 23 | `src/pyefis/instruments/ai/ai_widget.py:2259` |
| I2 | Wheel (the mouse knob) | 14 | `src/pyefis/instruments/ai/ai_widget.py:2333` |
| I3 | Key bindings | 12 | `src/pyefis/gui.py:355` |
| I4 | Event filters | 9 | `src/pyefis/fix_watchdog.py:270` |
| I5 | One focus for the panel | 17 | `src/pyefis/gui.py:31` |
| I6 | Input pass-through | 7 | `src/pyefis/fix_watchdog.py:268` |
| P1 | Stock widgets (button, label, check box) | 5 | `src/pyefis/hmi/menu.py:71` |
| P2 | Tables | 1 | `src/pyefis/instruments/listbox/__init__.py:47` |
| P3 | Scroll areas | 2 | `src/pyefis/instruments/about/__init__.py:55` |
| P4 | Tabs and stacked pages | 1 | `src/pyefis/instruments/tab_section/__init__.py:51` |
| P5 | Layouts | 4 | `src/pyefis/instruments/about/__init__.py:55` |
| P6 | Style sheets | 16 | `src/pyefis/hmi/menu.py:157` |
| P7 | Overlays over the whole window | 9 | `src/pyefis/fix_watchdog.py:310` |
| P8 | Custom-painted keypads and modals | 4 | `src/pyefis/instruments/flight_plan/__init__.py:7` |
| W1 | Main window, full screen | 1 | `src/pyefis/gui.py:19` |
| W2 | Screens (two displays, metrics) | 1 | `src/pyefis/gui.py:435` |
| W3 | Platform checks (eglfs, xcb, wayland) | 2 | `src/pyefis/gui.py:447` |
| W4 | Native window handle | 2 | `src/pyefis/instruments/weston/__init__.py:43` |
| Y1 | Screen builder: place a widget by name | 12 | `src/pyefis/flightplan/ndb_ident.py:19` |
| Y2 | Options set on the instance | 7 | `src/pyefis/instruments/annunciator/__init__.py:297` |
| Y3 | Screenshots and widget grabs | 2 | `src/pyefis/instruments/touch_adjust.py:383` |
| Y4 | Frame monitor (paint events) | 4 | `src/pyefis/fix_watchdog.py:245` |
| Y5 | Configurator preview render | 7 | `src/pyefis/editor/__init__.py:20` |
| Y6 | Timers, signals, QObject | 39 | `src/pyefis/fix_coalesce.py:68` |
| Y7 | Child processes | 2 | `src/pyefis/instruments/data_status/__init__.py:38` |
| Y8 | Object lifetime checks | 3 | `src/pyefis/instruments/cas/__init__.py:439` |
| Y9 | User-described instruments | 6 | `src/pyefis/instruments/described/loader.py:42` |
| Y11 | Widget lifecycle and geometry | 35 | `src/pyefis/fix_watchdog.py:284` |

## Every Qt class named in `src`

| Class | Files | Row |
|---|---|---|
| `QColor` | 62 | D1-D9 |
| `QRectF` | 53 | Y6 |
| `QFont` | 50 | D1 |
| `QPainter` | 50 | D1-D9 |
| `QPen` | 46 | D3 |
| `QWidget` | 45 | Y1 |
| `QPointF` | 37 | Y6 |
| `QTimer` | 33 | Y6 |
| `QBrush` | 27 | D3 |
| `QPolygonF` | 21 | D3 |
| `QFontMetricsF` | 20 | D2 |
| `QObject` | 16 | Y6 |
| `QImage` | 15 | D8, D13 |
| `QPainterPath` | 14 | D3 |
| `QEvent` | 13 | I1-I4 |
| `QGraphicsView` | 9 | D10 |
| `QGraphicsScene` | 8 | D10 |
| `QApplication` | 7 | W1 |
| `QFontMetrics` | 7 | D2 |
| `QOpenGLWidget` | 7 | S1 |
| `QTextOption` | 7 | D1 |
| `QTransform` | 6 | D7 |
| `QLineF` | 5 | D3 |
| `QPixmap` | 5 | D8 |
| `QPoint` | 5 | Y6 |
| `QPushButton` | 5 | P1 |
| `QCoreApplication` | 4 | Y6 |
| `QRect` | 4 | Y6 |
| `QLabel` | 3 | P1 |
| `QLinearGradient` | 3 | D5 |
| `QByteArray` | 2 | Y6 |
| `QGraphicsDropShadowEffect` | 2 | D11 |
| `QGraphicsItem` | 2 | D10 |
| `QGuiApplication` | 2 | W1 |
| `QKeySequence` | 2 | I3 |
| `QPolygon` | 2 | D3 |
| `QProcess` | 2 | Y7 |
| `QRadialGradient` | 2 | D5 |
| `QScreen` | 2 | W2 |
| `QScrollArea` | 2 | P3 |
| `QSurfaceFormat` | 2 | S5 |
| `QWindow` | 2 | W4 |
| `QAbstractItemView` | 1 | P2 |
| `QBuffer` | 1 | Y6 |
| `QCheckBox` | 1 | P1 |
| `QDataStream` | 1 | Y6 |
| `QFontDatabase` | 1 | D12 |
| `QFontInfo` | 1 | D2 |
| `QFrame` | 1 | P1 |
| `QGesture` | 1 | M1 |
| `QGradient` | 1 | D5 |
| `QGraphicsBlurEffect` | 1 | D11 |
| `QGraphicsEffect` | 1 | D11 |
| `QGraphicsSimpleTextItem` | 1 | D10 |
| `QGridLayout` | 1 | P5 |
| `QHeaderView` | 1 | P2 |
| `QMainWindow` | 1 | W1 |
| `QMatrix4x4` | 1 | S2 |
| `QMouseEvent` | 1 | I1 |
| `QOpenGLBuffer` | 1 | S2 |
| `QOpenGLContext` | 1 | S5 |
| `QOpenGLExtensions` | 1 | S5 |
| `QOpenGLShader` | 1 | S2 |
| `QOpenGLShaderProgram` | 1 | S2 |
| `QOpenGLVertexArrayObject` | 1 | S2 |
| `QPainterPathStroker` | 1 | D3 |
| `QPalette` | 1 | P6 |
| `QPdfDocument` | 1 | M2 |
| `QPinchGesture` | 1 | M1 |
| `QProcessEnvironment` | 1 | Y7 |
| `QQmlComponent` | 1 | Y4 |
| `QQmlEngine` | 1 | Y4 |
| `QRegion` | 1 | M3 |
| `QRgb` | 1 | D14 |
| `QSignalBlocker` | 1 | Y6 |
| `QSize` | 1 | Y6 |
| `QStackedWidget` | 1 | P4 |
| `QTabBar` | 1 | P4 |
| `QTableView` | 1 | P2 |
| `QTableWidget` | 1 | P2 |
| `QTableWidgetItem` | 1 | P2 |
| `QUrl` | 1 | Y6 |
| `QWheelEvent` | 1 | I2 |
