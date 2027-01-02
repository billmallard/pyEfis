# QUICK6 probe results

Built by `docs/perf/quick6/make_tables.py` from `raw-beelink.tgz` and `raw-pi5.tgz`.
`pass` / **FAIL**, with the probe's detail under each table. An empty cell: not run there.

## `gl-node`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink offscreen | Beelink llvmpipe |
|---|---|---|---|---|---|
| frames presented | pass | pass | pass | pass | pass |
| grab | pass | pass | pass | pass | pass |
| GL context | pass | pass | pass | **FAIL** | pass |
| no GL errors after the draws | pass | pass | pass | pass | pass |
| GL draw thread is the render thread, not the GUI thread | pass | pass | pass | **FAIL** | pass |
| field green (GL over the item under it) | pass | pass | pass | **FAIL** | pass |
| depth test hides the square behind | pass | pass | pass | **FAIL** | pass |
| control: the same square in front shows | pass | pass | pass | **FAIL** | pass |
| texture sampled | pass | pass | pass | **FAIL** | pass |
| translucent item over GL blends | pass | pass | pass | **FAIL** | pass |
| opaque item over GL covers it | pass | pass | pass | pass | pass |
| GL draw raised nothing |  |  |  | **FAIL** |  |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | offscreen, PyQt 6.8.0 / Qt 6.8.1, software, loop (default) | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) |

- Beelink X11, frames presented: 5 frames
- Beelink X11, grab: 400x300
- Beelink X11, GL context: Mesa Intel(R) Graphics (ADL-N) / 4.6 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink X11, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 6 calls
- Beelink X11, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink X11, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink X11, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink X11, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi labwc, frames presented: 5 frames
- Pi labwc, grab: 400x300
- Pi labwc, GL context: V3D 7.1.10.2 / 3.1 Mesa 25.0.7-2+rpt4 / ES=False; PyOpenGL platform (its default)
- Pi labwc, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 7 calls
- Pi labwc, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi labwc, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi labwc, translucent item over GL blends: at (70,70) got (132, 125, 0) want (128, 128, 0)
- Pi labwc, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, grab: 1920x1080
- Pi eglfs, GL context: V3D 7.1.10.2 / OpenGL ES 3.1 Mesa 25.0.7-2+rpt4 / ES=True; PyOpenGL platform (its default)
- Pi eglfs, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 8 calls
- Pi eglfs, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi eglfs, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi eglfs, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi eglfs, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Beelink offscreen, frames presented: 5 frames
- Beelink offscreen, grab: 400x300
- Beelink offscreen, GL context: Traceback (most recent call last):   File "/home/pyefis/bench-scratch/aer9706/pyEfis/tools/quick6/probe.py", line 212, in draw     self.init()   File "/home/pyefis/bench-scratch/aer9706/pyEfis/tools/quick6/probe.py", line 178, in init     gl.glGetString(gl.GL_RENDERER).decode(),     ^^^^^^^^^^^^^^^^...
- Beelink offscreen, GL draw raised nothing: Traceback (most recent call last):   File "/home/pyefis/bench-scratch/aer9706/pyEfis/tools/quick6/probe.py", line 212, in draw     self.init()   File "/home/pyefis/bench-scratch/aer9706/pyEfis/tools/quick6/probe.py", line 178, in init     gl.glGetString(gl.GL_RENDERER).decode(),     ^^^^^^^^^^^^^^^^...
- Beelink offscreen, GL draw thread is the render thread, not the GUI thread: the GUI thread, 1 calls
- Beelink offscreen, field green (GL over the item under it): at (390,150) got (0, 0, 255) want (0, 255, 0)
- Beelink offscreen, depth test hides the square behind: at (200,150) got (0, 0, 255) want (0, 255, 0)
- Beelink offscreen, control: the same square in front shows: at (40,150) got (0, 0, 255) want (255, 0, 255)
- Beelink offscreen, texture sampled: at (340,240) got (0, 0, 255) want (255, 255, 0)
- Beelink offscreen, translucent item over GL blends: at (70,70) got (127, 0, 128) want (128, 128, 0)
- Beelink offscreen, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Beelink llvmpipe, frames presented: 5 frames
- Beelink llvmpipe, grab: 400x300
- Beelink llvmpipe, GL context: llvmpipe (LLVM 20.1.2, 256 bits) / 4.5 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink llvmpipe, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 6 calls
- Beelink llvmpipe, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink llvmpipe, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink llvmpipe, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink llvmpipe, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)

## `gl-node-basic`

| Check | Beelink X11 | Pi labwc | Pi eglfs |
|---|---|---|---|
| frames presented | pass | pass | pass |
| grab | pass | pass | pass |
| GL context | pass | pass | pass |
| no GL errors after the draws | pass | pass | pass |
| GL draw thread is the GUI thread (basic loop) | pass | pass | pass |
| field green (GL over the item under it) | pass | pass | pass |
| depth test hides the square behind | pass | pass | pass |
| control: the same square in front shows | pass | pass | pass |
| texture sampled | pass | pass | pass |
| translucent item over GL blends | pass | pass | pass |
| opaque item over GL covers it | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop basic | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop basic | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop basic |

- Beelink X11, frames presented: 5 frames
- Beelink X11, grab: 400x300
- Beelink X11, GL context: Mesa Intel(R) Graphics (ADL-N) / 4.6 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink X11, GL draw thread is the GUI thread (basic loop): the GUI thread, 6 calls
- Beelink X11, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink X11, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink X11, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink X11, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi labwc, frames presented: 5 frames
- Pi labwc, grab: 400x300
- Pi labwc, GL context: V3D 7.1.10.2 / 3.1 Mesa 25.0.7-2+rpt4 / ES=False; PyOpenGL platform (its default)
- Pi labwc, GL draw thread is the GUI thread (basic loop): the GUI thread, 6 calls
- Pi labwc, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi labwc, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi labwc, translucent item over GL blends: at (70,70) got (132, 125, 0) want (128, 128, 0)
- Pi labwc, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, grab: 1920x1080
- Pi eglfs, GL context: V3D 7.1.10.2 / OpenGL ES 3.1 Mesa 25.0.7-2+rpt4 / ES=True; PyOpenGL platform (its default)
- Pi eglfs, GL draw thread is the GUI thread (basic loop): the GUI thread, 7 calls
- Pi eglfs, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi eglfs, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi eglfs, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi eglfs, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)

## `gl-underlay`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink llvmpipe |
|---|---|---|---|---|
| frames presented | pass | pass | pass | pass |
| grab | pass | pass | pass | pass |
| GL context | pass | pass | pass | pass |
| no GL errors after the draws | pass | pass | pass | pass |
| GL draw thread is the render thread, not the GUI thread | pass | pass | pass | pass |
| field green (GL over the item under it) | pass | pass | pass | pass |
| depth test hides the square behind | pass | pass | pass | pass |
| control: the same square in front shows | pass | pass | pass | pass |
| texture sampled | pass | pass | pass | pass |
| translucent item over GL blends | pass | pass | pass | pass |
| opaque item over GL covers it | pass | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) |

- Beelink X11, frames presented: 5 frames
- Beelink X11, grab: 400x300
- Beelink X11, GL context: Mesa Intel(R) Graphics (ADL-N) / 4.6 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink X11, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 6 calls
- Beelink X11, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink X11, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink X11, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink X11, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi labwc, frames presented: 5 frames
- Pi labwc, grab: 400x300
- Pi labwc, GL context: V3D 7.1.10.2 / 3.1 Mesa 25.0.7-2+rpt4 / ES=False; PyOpenGL platform (its default)
- Pi labwc, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 7 calls
- Pi labwc, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi labwc, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi labwc, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi labwc, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, grab: 1920x1080
- Pi eglfs, GL context: V3D 7.1.10.2 / OpenGL ES 3.1 Mesa 25.0.7-2+rpt4 / ES=True; PyOpenGL platform (its default)
- Pi eglfs, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 8 calls
- Pi eglfs, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi eglfs, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi eglfs, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi eglfs, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Beelink llvmpipe, frames presented: 5 frames
- Beelink llvmpipe, grab: 400x300
- Beelink llvmpipe, GL context: llvmpipe (LLVM 20.1.2, 256 bits) / 4.5 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink llvmpipe, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 6 calls
- Beelink llvmpipe, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink llvmpipe, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink llvmpipe, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink llvmpipe, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)

## `gl-fbo`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink llvmpipe |
|---|---|---|---|---|
| frames presented | pass | pass | pass | pass |
| grab | pass | pass | pass | pass |
| GL context | pass | pass | pass | pass |
| no GL errors after the draws | pass | pass | pass | pass |
| GL draw thread is the render thread, not the GUI thread | pass | pass | pass | pass |
| field green (GL over the item under it) | pass | pass | pass | pass |
| depth test hides the square behind | pass | pass | pass | pass |
| control: the same square in front shows | pass | pass | pass | pass |
| texture sampled | pass | pass | pass | pass |
| translucent item over GL blends | pass | pass | pass | pass |
| opaque item over GL covers it | pass | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) |

- Beelink X11, frames presented: 12 frames
- Beelink X11, grab: 400x300
- Beelink X11, GL context: Mesa Intel(R) Graphics (ADL-N) / 4.6 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink X11, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 25 calls
- Beelink X11, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink X11, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink X11, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink X11, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi labwc, frames presented: 5 frames
- Pi labwc, grab: 400x300
- Pi labwc, GL context: V3D 7.1.10.2 / 3.1 Mesa 25.0.7-2+rpt4 / ES=False; PyOpenGL platform (its default)
- Pi labwc, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 9 calls
- Pi labwc, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi labwc, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi labwc, translucent item over GL blends: at (70,70) got (132, 125, 0) want (128, 128, 0)
- Pi labwc, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, grab: 1920x1080
- Pi eglfs, GL context: V3D 7.1.10.2 / OpenGL ES 3.1 Mesa 25.0.7-2+rpt4 / ES=True; PyOpenGL platform (its default)
- Pi eglfs, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 17 calls
- Pi eglfs, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi eglfs, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi eglfs, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi eglfs, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Beelink llvmpipe, frames presented: 6 frames
- Beelink llvmpipe, grab: 400x300
- Beelink llvmpipe, GL context: llvmpipe (LLVM 20.1.2, 256 bits) / 4.5 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink llvmpipe, GL draw thread is the render thread, not the GUI thread: thread(s) other than the GUI thread, 12 calls
- Beelink llvmpipe, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink llvmpipe, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink llvmpipe, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink llvmpipe, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink llvmpipe, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)

## `gl-fbo-basic`

| Check | Beelink X11 | Pi labwc | Pi eglfs |
|---|---|---|---|
| frames presented | pass | pass | pass |
| grab | pass | pass | pass |
| GL context | pass | pass | pass |
| no GL errors after the draws | pass | pass | pass |
| GL draw thread is the GUI thread (basic loop) | pass | pass | pass |
| field green (GL over the item under it) | pass | pass | pass |
| depth test hides the square behind | pass | pass | pass |
| control: the same square in front shows | pass | pass | pass |
| texture sampled | pass | pass | pass |
| translucent item over GL blends | pass | pass | pass |
| opaque item over GL covers it | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop basic | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop basic | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop basic |

- Beelink X11, frames presented: 5 frames
- Beelink X11, grab: 400x300
- Beelink X11, GL context: Mesa Intel(R) Graphics (ADL-N) / 4.6 (Compatibility Profile) Mesa 25.2.8-0ubuntu0.24.04.2 / ES=False; PyOpenGL platform (its default)
- Beelink X11, GL draw thread is the GUI thread (basic loop): the GUI thread, 6 calls
- Beelink X11, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Beelink X11, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Beelink X11, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Beelink X11, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Beelink X11, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi labwc, frames presented: 5 frames
- Pi labwc, grab: 400x300
- Pi labwc, GL context: V3D 7.1.10.2 / 3.1 Mesa 25.0.7-2+rpt4 / ES=False; PyOpenGL platform (its default)
- Pi labwc, GL draw thread is the GUI thread (basic loop): the GUI thread, 6 calls
- Pi labwc, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi labwc, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi labwc, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi labwc, translucent item over GL blends: at (70,70) got (132, 125, 0) want (128, 128, 0)
- Pi labwc, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, grab: 1920x1080
- Pi eglfs, GL context: V3D 7.1.10.2 / OpenGL ES 3.1 Mesa 25.0.7-2+rpt4 / ES=True; PyOpenGL platform (its default)
- Pi eglfs, GL draw thread is the GUI thread (basic loop): the GUI thread, 7 calls
- Pi eglfs, field green (GL over the item under it): at (390,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, depth test hides the square behind: at (200,150) got (0, 255, 0) want (0, 255, 0)
- Pi eglfs, control: the same square in front shows: at (40,150) got (255, 0, 255) want (255, 0, 255)
- Pi eglfs, texture sampled: at (340,240) got (255, 255, 0) want (255, 255, 0)
- Pi eglfs, translucent item over GL blends: at (70,70) got (128, 127, 0) want (128, 128, 0)
- Pi eglfs, opaque item over GL covers it: at (70,230) got (255, 255, 255) want (255, 255, 255)

## `effects`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink offscreen | Beelink llvmpipe |
|---|---|---|---|---|---|
| frames presented | pass | pass | pass | pass | pass |
| blur spreads past the shape | pass | pass | pass | **FAIL** | pass |
| shadow darkens below-right | pass | pass | pass | **FAIL** | pass |
| mask cuts the corner | pass | pass | pass | **FAIL** | pass |
| inverted mask punches the centre | pass | pass | pass | **FAIL** | pass |
| even-odd hole | pass | pass | pass | pass | pass |
| linear gradient | pass | pass | pass | pass | pass |
| radial gradient | pass | pass | pass | pass | pass |
| rectangular clip | pass | pass | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | offscreen, PyQt 6.8.0 / Qt 6.8.1, software, loop (default) | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) |

- Beelink X11, frames presented: 5 frames
- Beelink X11, blur spreads past the shape: 5 px outside: (43, 43, 43)
- Beelink X11, shadow darkens below-right: shadow (0, 0, 0), grey (128, 128, 128)
- Beelink X11, mask cuts the corner: corner (0, 0, 0) centre (0, 255, 0)
- Beelink X11, inverted mask punches the centre: centre (0, 0, 0) corner (0, 255, 0)
- Beelink X11, even-odd hole: hole (0, 0, 0) ring (238, 154, 16)
- Beelink X11, linear gradient: left (244, 157, 10) right (7, 5, 246)
- Beelink X11, radial gradient: centre (251, 251, 251) corner (0, 0, 0)
- Beelink X11, rectangular clip: inside (255, 0, 0) outside (0, 0, 0)
- Pi labwc, frames presented: 5 frames
- Pi labwc, blur spreads past the shape: 5 px outside: (41, 44, 41)
- Pi labwc, shadow darkens below-right: shadow (0, 0, 0), grey (132, 130, 132)
- Pi labwc, mask cuts the corner: corner (0, 0, 0) centre (0, 255, 0)
- Pi labwc, inverted mask punches the centre: centre (0, 0, 0) corner (0, 255, 0)
- Pi labwc, even-odd hole: hole (0, 0, 0) ring (239, 154, 16)
- Pi labwc, linear gradient: left (247, 158, 8) right (8, 4, 247)
- Pi labwc, radial gradient: centre (255, 251, 255) corner (0, 0, 0)
- Pi labwc, rectangular clip: inside (255, 0, 0) outside (0, 0, 0)
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, blur spreads past the shape: 5 px outside: (43, 43, 43)
- Pi eglfs, shadow darkens below-right: shadow (0, 0, 0), grey (128, 128, 128)
- Pi eglfs, mask cuts the corner: corner (0, 0, 0) centre (0, 255, 0)
- Pi eglfs, inverted mask punches the centre: centre (0, 0, 0) corner (0, 255, 0)
- Pi eglfs, even-odd hole: hole (0, 0, 0) ring (238, 154, 16)
- Pi eglfs, linear gradient: left (244, 157, 10) right (7, 5, 247)
- Pi eglfs, radial gradient: centre (251, 251, 251) corner (0, 0, 0)
- Pi eglfs, rectangular clip: inside (255, 0, 0) outside (0, 0, 0)
- Beelink offscreen, frames presented: 5 frames
- Beelink offscreen, blur spreads past the shape: 5 px outside: (0, 0, 0)
- Beelink offscreen, shadow darkens below-right: shadow (128, 128, 128), grey (128, 128, 128)
- Beelink offscreen, mask cuts the corner: corner (0, 0, 0) centre (0, 0, 0)
- Beelink offscreen, inverted mask punches the centre: centre (0, 0, 0) corner (0, 0, 0)
- Beelink offscreen, even-odd hole: hole (0, 0, 0) ring (238, 154, 17)
- Beelink offscreen, linear gradient: left (244, 158, 11) right (8, 5, 247)
- Beelink offscreen, radial gradient: centre (251, 251, 251) corner (0, 0, 0)
- Beelink offscreen, rectangular clip: inside (255, 0, 0) outside (0, 0, 0)
- Beelink llvmpipe, frames presented: 5 frames
- Beelink llvmpipe, blur spreads past the shape: 5 px outside: (43, 43, 43)
- Beelink llvmpipe, shadow darkens below-right: shadow (0, 0, 0), grey (128, 128, 128)
- Beelink llvmpipe, mask cuts the corner: corner (0, 0, 0) centre (0, 255, 0)
- Beelink llvmpipe, inverted mask punches the centre: centre (0, 0, 0) corner (0, 255, 0)
- Beelink llvmpipe, even-odd hole: hole (0, 0, 0) ring (238, 154, 16)
- Beelink llvmpipe, linear gradient: left (244, 157, 10) right (8, 5, 247)
- Beelink llvmpipe, radial gradient: centre (251, 251, 251) corner (0, 0, 0)
- Beelink llvmpipe, rectangular clip: inside (255, 0, 0) outside (0, 0, 0)

## `text`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink offscreen |
|---|---|---|---|---|
| font B612 present | pass | pass | pass | pass |
| font B612 Mono present | pass | pass | pass | pass |
| font DejaVu Sans Condensed present | pass | pass | pass | pass |
| font DejaVu Sans present | pass | pass | pass | pass |
| Text width equals QTextLayout's natural width (qt rendering) | pass | pass | pass | pass |
| Text width equals QTextLayout's natural width (native rendering) | pass | pass | pass | pass |
| Text width equals QTextLayout's natural width (curve rendering) | pass | pass | pass | pass |
| Text width against QFontMetricsF.horizontalAdvance (qt rendering) | pass | pass | pass | pass |
| Text width against QFontMetricsF.horizontalAdvance (native rendering) | pass | pass | pass | pass |
| Text width against QFontMetricsF.horizontalAdvance (curve rendering) | pass | pass | pass | pass |
| a QFont set from Python keeps its stretch | pass | pass | pass | pass |
| a QFont set from Python keeps its pixel size | pass | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | offscreen, PyQt 6.8.0 / Qt 6.8.1, software, loop (default) |

- Beelink X11, font B612 present: resolves to B612
- Beelink X11, font B612 Mono present: resolves to B612 Mono
- Beelink X11, font DejaVu Sans Condensed present: resolves to DejaVu Sans
- Beelink X11, font DejaVu Sans present: resolves to DejaVu Sans
- Beelink X11, Text width equals QTextLayout's natural width (qt rendering): worst difference 0.00 px
- Beelink X11, Text width equals QTextLayout's natural width (native rendering): worst difference 0.00 px
- Beelink X11, Text width equals QTextLayout's natural width (curve rendering): worst difference 0.00 px
- Beelink X11, Text width against QFontMetricsF.horizontalAdvance (qt rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink X11, Text width against QFontMetricsF.horizontalAdvance (native rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink X11, Text width against QFontMetricsF.horizontalAdvance (curve rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink X11, a QFont set from Python keeps its stretch: set 75 got 75
- Beelink X11, a QFont set from Python keeps its pixel size: got 20
- Pi labwc, font B612 present: resolves to B612
- Pi labwc, font B612 Mono present: resolves to B612 Mono
- Pi labwc, font DejaVu Sans Condensed present: resolves to DejaVu Sans Condensed
- Pi labwc, font DejaVu Sans present: resolves to DejaVu Sans
- Pi labwc, Text width equals QTextLayout's natural width (qt rendering): worst difference 0.00 px
- Pi labwc, Text width equals QTextLayout's natural width (native rendering): worst difference 0.00 px
- Pi labwc, Text width equals QTextLayout's natural width (curve rendering): worst difference 0.00 px
- Pi labwc, Text width against QFontMetricsF.horizontalAdvance (qt rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi labwc, Text width against QFontMetricsF.horizontalAdvance (native rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi labwc, Text width against QFontMetricsF.horizontalAdvance (curve rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi labwc, a QFont set from Python keeps its stretch: set 75 got 75
- Pi labwc, a QFont set from Python keeps its pixel size: got 20
- Pi eglfs, font B612 present: resolves to B612
- Pi eglfs, font B612 Mono present: resolves to B612 Mono
- Pi eglfs, font DejaVu Sans Condensed present: resolves to DejaVu Sans Condensed
- Pi eglfs, font DejaVu Sans present: resolves to DejaVu Sans
- Pi eglfs, Text width equals QTextLayout's natural width (qt rendering): worst difference 0.00 px
- Pi eglfs, Text width equals QTextLayout's natural width (native rendering): worst difference 0.00 px
- Pi eglfs, Text width equals QTextLayout's natural width (curve rendering): worst difference 0.00 px
- Pi eglfs, Text width against QFontMetricsF.horizontalAdvance (qt rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi eglfs, Text width against QFontMetricsF.horizontalAdvance (native rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi eglfs, Text width against QFontMetricsF.horizontalAdvance (curve rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Pi eglfs, a QFont set from Python keeps its stretch: set 75 got 75
- Pi eglfs, a QFont set from Python keeps its pixel size: got 20
- Beelink offscreen, font B612 present: resolves to B612
- Beelink offscreen, font B612 Mono present: resolves to B612 Mono
- Beelink offscreen, font DejaVu Sans Condensed present: resolves to DejaVu Sans
- Beelink offscreen, font DejaVu Sans present: resolves to DejaVu Sans
- Beelink offscreen, Text width equals QTextLayout's natural width (qt rendering): worst difference 0.00 px
- Beelink offscreen, Text width equals QTextLayout's natural width (native rendering): worst difference 0.00 px
- Beelink offscreen, Text width equals QTextLayout's natural width (curve rendering): worst difference 0.00 px
- Beelink offscreen, Text width against QFontMetricsF.horizontalAdvance (qt rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink offscreen, Text width against QFontMetricsF.horizontalAdvance (native rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink offscreen, Text width against QFontMetricsF.horizontalAdvance (curve rendering): worst difference 2.00 px (DejaVu Sans 40px '-0.5 NM XTK': Text 247.16, QFontMetricsF 245.16)
- Beelink offscreen, a QFont set from Python keeps its stretch: set 75 got 75
- Beelink offscreen, a QFont set from Python keeps its pixel size: got 20

## `builder`

| Check | Beelink X11 | Pi labwc | Pi eglfs | Beelink offscreen |
|---|---|---|---|---|
| instrument built by name, options set as properties | pass | pass | pass | pass |
| an unknown option is detectable | pass | pass | pass | pass |
| a described instrument built at run time | pass | pass | pass | pass |
| QtPdf renders a page to an image | pass | pass | pass | pass |
| frames presented | pass | pass | pass | pass |
| worker-thread image shown | pass | pass | pass | pass |
| placed instrument drawn at its geometry | pass | pass | pass | pass |
| live magnifier (ShaderEffectSource) shows the readout | pass | pass | pass | pass |
| the PDF page drawn | pass | pass | pass | pass |
| item grab (asynchronous) | pass | pass | pass | pass |
| Controls: TabBar, StackLayout, ScrollView, TableView, CheckBox, Button | pass | pass | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | offscreen, PyQt 6.8.0 / Qt 6.8.1, software, loop (default) |

- Beelink X11, instrument built by name, options set as properties: 2 placed
- Beelink X11, an unknown option is detectable: setProperty on an undeclared name returns False (QObject adds a dynamic property; the builder must check metaObject().indexOfProperty)
- Beelink X11, a described instrument built at run time: []
- Beelink X11, QtPdf renders a page to an image: status Ready, 1 pages, 100x130
- Beelink X11, frames presented: 5 frames
- Beelink X11, worker-thread image shown: centre (255, 165, 0)
- Beelink X11, placed instrument drawn at its geometry: bar at (15,70) (0, 255, 0)
- Beelink X11, live magnifier (ShaderEffectSource) shows the readout: 2x of the readout's corner, at (500,40): (32, 40, 48)
- Beelink X11, the PDF page drawn: red ink found
- Beelink X11, item grab (asynchronous): 200x40
- Pi labwc, instrument built by name, options set as properties: 2 placed
- Pi labwc, an unknown option is detectable: setProperty on an undeclared name returns False (QObject adds a dynamic property; the builder must check metaObject().indexOfProperty)
- Pi labwc, a described instrument built at run time: []
- Pi labwc, QtPdf renders a page to an image: status Ready, 1 pages, 100x130
- Pi labwc, frames presented: 5 frames
- Pi labwc, worker-thread image shown: centre (255, 166, 0)
- Pi labwc, placed instrument drawn at its geometry: bar at (15,70) (0, 255, 0)
- Pi labwc, live magnifier (ShaderEffectSource) shows the readout: 2x of the readout's corner, at (500,40): (33, 40, 49)
- Pi labwc, the PDF page drawn: red ink found
- Pi labwc, item grab (asynchronous): 200x40
- Pi eglfs, instrument built by name, options set as properties: 2 placed
- Pi eglfs, an unknown option is detectable: setProperty on an undeclared name returns False (QObject adds a dynamic property; the builder must check metaObject().indexOfProperty)
- Pi eglfs, a described instrument built at run time: []
- Pi eglfs, QtPdf renders a page to an image: status Ready, 1 pages, 100x130
- Pi eglfs, frames presented: 5 frames
- Pi eglfs, worker-thread image shown: centre (255, 165, 0)
- Pi eglfs, placed instrument drawn at its geometry: bar at (15,70) (0, 255, 0)
- Pi eglfs, live magnifier (ShaderEffectSource) shows the readout: 2x of the readout's corner, at (500,40): (32, 40, 48)
- Pi eglfs, the PDF page drawn: red ink found
- Pi eglfs, item grab (asynchronous): 200x40
- Beelink offscreen, instrument built by name, options set as properties: 2 placed
- Beelink offscreen, an unknown option is detectable: setProperty on an undeclared name returns False (QObject adds a dynamic property; the builder must check metaObject().indexOfProperty)
- Beelink offscreen, a described instrument built at run time: []
- Beelink offscreen, QtPdf renders a page to an image: status Ready, 1 pages, 100x130
- Beelink offscreen, frames presented: 5 frames
- Beelink offscreen, worker-thread image shown: centre (255, 165, 0)
- Beelink offscreen, placed instrument drawn at its geometry: bar at (15,70) (0, 255, 0)
- Beelink offscreen, live magnifier (ShaderEffectSource) shows the readout: 2x of the readout's corner, at (500,40): (32, 40, 48)
- Beelink offscreen, the PDF page drawn: red ink found
- Beelink offscreen, item grab (asynchronous): 200x40

## `input-live`

| Check | Beelink X11 | Pi labwc | Pi eglfs |
|---|---|---|---|
| wheel reaches the item under the pointer (the knob) | pass | pass | pass |
| press reaches the item | pass | pass | pass |
| one active focus item | pass | pass | pass |
| keys reach the focused item in Python | pass | pass | pass |
| QKeySequence.matches in a Python key handler | pass | pass | pass |
| QML Keys.onPressed | pass | pass | pass |
| live window | pass | pass | pass |
| live pinch scale (PinchHandler, real touchscreen) | pass |  |  |
| live pinch rotation | pass |  |  |
| live pinch pan | pass |  |  |
| live events the application filter saw | pass | pass | pass |
| live wheel reaches the knob item |  | pass | pass |
| live key reaches the focused item |  | pass | pass |
| live QML Shortcut (B) |  | pass | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) |

- Beelink X11, wheel reaches the item under the pointer (the knob): angle 120
- Beelink X11, press reaches the item: 1 presses
- Beelink X11, one active focus item: KnobItem
- Beelink X11, keys reach the focused item in Python: [65, 86, 'paste']
- Beelink X11, QKeySequence.matches in a Python key handler: [65, 86, 'paste']
- Beelink X11, QML Keys.onPressed: 'av'
- Beelink X11, live window: on HDMI-1, 400x300
- Beelink X11, live pinch scale (PinchHandler, real touchscreen): max scale 1.77 (sent 2.0)
- Beelink X11, live pinch rotation: max rotation 26.0 deg (sent 30)
- Beelink X11, live pinch pan: max pan 40.0 px (sent 40)
- Beelink X11, live events the application filter saw: [('MouseButtonPress', 'QQuickItem'), ('TouchBegin', 'QQuickView')]
- Pi labwc, wheel reaches the item under the pointer (the knob): angle 120
- Pi labwc, press reaches the item: 1 presses
- Pi labwc, one active focus item: KnobItem
- Pi labwc, keys reach the focused item in Python: [65, 86, 'paste']
- Pi labwc, QKeySequence.matches in a Python key handler: [65, 86, 'paste']
- Pi labwc, QML Keys.onPressed: 'av'
- Pi labwc, live window: on HDMI-A-2, 1920x1200
- Pi labwc, live wheel reaches the knob item: angle 360 (sent 3 notches)
- Pi labwc, live key reaches the focused item: [65]
- Pi labwc, live QML Shortcut (B): 1 hits
- Pi labwc, live events the application filter saw: [('KeyPress', 'KnobItem'), ('KeyPress', 'QQuickItem'), ('KeyPress', 'QQuickView'), ('Wheel', 'KnobItem'), ('Wheel', 'QQuickView')]
- Pi eglfs, wheel reaches the item under the pointer (the knob): angle 120
- Pi eglfs, press reaches the item: 1 presses
- Pi eglfs, one active focus item: KnobItem
- Pi eglfs, keys reach the focused item in Python: [65, 86, 'paste']
- Pi eglfs, QKeySequence.matches in a Python key handler: [65, 86, 'paste']
- Pi eglfs, QML Keys.onPressed: 'av'
- Pi eglfs, live window: on HDMI1, 1920x1080
- Pi eglfs, live wheel reaches the knob item: angle 360 (sent 3 notches)
- Pi eglfs, live key reaches the focused item: [65]
- Pi eglfs, live QML Shortcut (B): 1 hits
- Pi eglfs, live events the application filter saw: [('KeyPress', 'KnobItem'), ('KeyPress', 'QQuickItem'), ('KeyPress', 'QQuickView'), ('Wheel', 'KnobItem'), ('Wheel', 'QQuickView')]

## `windows`

| Check | Beelink X11 | Pi labwc | Pi eglfs |
|---|---|---|---|
| screens | pass | pass | pass |
| window on HDMI-1 presents | pass |  |  |
| window on HDMI-A-2 presents |  | pass |  |
| window on HDMI-A-1 presents |  | pass |  |
| window on HDMI1 presents |  |  | pass |
| window on HDMI2 presents |  |  | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) | wayland, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) |

- Beelink X11, screens: HDMI-1 1920x1080
- Beelink X11, window on HDMI-1 presents: 143 frames, on HDMI-1
- Pi labwc, screens: HDMI-A-2 1920x1200; HDMI-A-1 1920x1080
- Pi labwc, window on HDMI-A-2 presents: 178 frames, on HDMI-A-2
- Pi labwc, window on HDMI-A-1 presents: 178 frames, on HDMI-A-1
- Pi eglfs, screens: HDMI1 1920x1080; HDMI2 1920x1200
- Pi eglfs, window on HDMI1 presents: 150 frames, on HDMI1
- Pi eglfs, window on HDMI2 presents: 149 frames, on HDMI2

## `windows-two`

| Check | Beelink X11 |
|---|---|
| screens | pass |
| window on HDMI-1 presents | pass |
| window on HDMI-2 presents | pass |
| *runtime* | xcb, PyQt 6.8.0 / Qt 6.8.1, (default), loop (default) |

- Beelink X11, screens: HDMI-1 1920x1080; HDMI-2 1920x1200
- Beelink X11, window on HDMI-1 presents: 140 frames, on HDMI-1
- Beelink X11, window on HDMI-2 presents: 140 frames, on HDMI-2

## `windows-pyefis-kms`

| Check | Pi eglfs |
|---|---|
| screens | pass |
| window on HDMI2 presents | pass |
| *runtime* | eglfs, PyQt 6.9.0 / Qt 6.8.2, (default), loop (default) |

- Pi eglfs, screens: HDMI2 1920x1200
- Pi eglfs, window on HDMI2 presents: 149 frames, on HDMI2

