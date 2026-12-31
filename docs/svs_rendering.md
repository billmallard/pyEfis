# SVS Terrain Rendering

How the SVS draws terrain: the GPU pipeline, the clipmap terrain mesh, the
heightmap it samples, and the config keys that shape it. Line references
are to `dev`.

## GL-required

The only renderer is the GPU pipeline in
[svs_gl.py](../src/pyefis/instruments/ai/svs_gl.py): a clipmap terrain mesh
plus every overlay (water, obstacles, runways, markings, designators,
airport flags). The CPU tiers (`cpu_sparse`, `cpu_dense`, `cpu_ultra`) and
the `polar` fan are deleted. The `renderer:` config key is accepted and
ignored, with a deprecation warning for any value other than `opengl`
(`svs.py:575-580`).

The terrain draws straight into the AI view's `QOpenGLWidget` surface
between `QPainter.beginNativePainting()` and `endNativePainting()`
(`svs_gl.py:773`): no offscreen context, no FBO, no readback. Pixels the
terrain does not cover keep the AI's painted sky/ground background.

### Failure policy

There is no CPU fallback: a silently degraded terrain picture that omits
obstacles is worse than an honest absence. The SVS disables itself for the
process (`gl_failed`) and the AI widget annunciates **SVS UNAVAIL** when:

- the GL renderer cannot be constructed (one attempt, `svs.py:988-1001`), or
- `SVSGLRenderer.draw()` raises three times (`svs.py:1015-1041`). Each
  failure appends a traceback to `/tmp/svs_gl_failure.log`; after the
  first and second the next frame builds a fresh renderer.

An invalid position gives the same picture but is not latched. While
`LAT`, `LONG` or `TALT` is old, bad or failed the frame pose carries
`position_valid = False` (`background.py:59`) and the SVS skips the draw
(`svs.py:2740`); the AI shows its brown ground and terrain returns when the
keys are valid again. A bad or failed `MAGVAR` does the same, because the
terrain is turned by the variation (`ai_widget.py:436-442`). An old
`MAGVAR` keeps its last value: a `MAGVAR` nothing writes ages to old at
0.0, which is the "no variation published" case.

## Terrain mesh: the clipmap

The terrain is a set of nested square grids ("levels") centred on the
aircraft and pinned to the world. Every level draws the same vertex grid;
only its cell spacing and origin change.

### Levels and cells

| Key | Default | Read at |
|---|---|---|
| `clipmap_cells` | `64` | `svs.py:827` |
| `clipmap_levels` | `7` | `svs.py:828` |

Both are YAML-only: they are not in the editor schema. On a
`virtual_vfr` widget set them as `svs_clipmap_cells` / `svs_clipmap_levels`
or inside a nested `svs:` block (`screenbuilder_factory.py:104-105` strips
the `svs_` prefix).

- **One template grid.** `_build_clipmap_template` (`svs_gl.py:2126-2163`)
  builds a `(cells+1) x (cells+1)` grid of integer cell coordinates, 4,225
  vertices at the default, uploaded once to a static VBO
  (`svs_gl.py:1915-1975`). The vertex shader places a vertex at
  lattice index `(u_level_origin + a_cell) * u_level_scale`, times the
  level-0 cell size (vertex shader `main`, `svs_gl.py`).
- **Spacing doubles per level.** Level `k` has spacing
  `base_m * 2**k` and half-extent `(cells / 2) * spacing`
  (`svs_gl.py:1021-1025`). `base_m` is one heightmap texel: the patch's
  north-south extent over `texels - 1`. Level 0 is therefore at
  heightmap-texel spacing.

Coverage at the defaults (64 cells, 7 levels), from those formulas:

| Heightmap | Texel (`base_m`) | Level 0 half-extent | Level 6 half-extent |
|---|---|---|---|
| GLO-30 (3601 texels after decimation) | ~62 m | ~2.0 km (1.1 NM) | ~126 km (68 NM) |
| SRTM3 (2401 texels) | ~93 m | ~3.0 km (1.6 NM) | ~190 km (102 NM) |

Raising `clipmap_cells` doubles each level's extent, so every distance
band is served by a level one step finer, at roughly 4x the terrain vertex
cost. Raising `clipmap_levels` adds one coarser ring per step.

### World-snapped grid

Each level's origin is snapped to its own spacing every frame, as a whole
number of the level's cells from the patch SW corner (`level_placement`,
`svs_gl.py`):

    cx = floor(grid_e / spacing) - cells / 2
    cy = floor(grid_n / spacing) - cells / 2

A vertex therefore always sits on the same ground point. Turning changes
nothing in the mesh; forward flight only swaps cells at a level's edge
when the aircraft crosses a cell boundary. The terrain is sampled at
identical points every frame, so it does not swim.

**The grid frame is fixed to the patch, not to the aircraft.** `grid_e` is
`(lon - patch_lon) * M_PER_DEG_LAT * cos(patch centre latitude)`: constant
for a longitude until the heightmap patch is rebuilt. The camera frame
(`camera.py`) scales east by the cosine of the AIRCRAFT's latitude, so the
vertex shader lays the mesh out and samples the heightmap in grid metres
(`gxy`) and converts to camera metres with `u_east_scale`, the ratio of
the two cosines. Until 2026-12 the mesh was laid out in the camera frame:
a vertex at a fixed cell index was then a different longitude at every
aircraft latitude, and the whole mesh slid east-west over the heightmap as
the aircraft flew north or south (about 1 m/s at 190 kt and 36 N). Outer
levels sample the heightmap one vertex per kilometre, so the far terrain
re-lit itself continuously.

**A vertex is a whole number before it is a position.** The shader forms
each vertex's index on the level-0 lattice, `(u_level_origin + a_cell) *
u_level_scale`, and derives both the heightmap coordinate and the metre
position from that. Two levels reach a ground point they share through
the same whole number, so their texture coordinates are bit-identical. The
Pi's V3D point-samples the float heightmap; when the two levels each
summed `origin + cell * spacing` in metres, the last bits differed and
V3D could hand them different texels for one point, which showed as a
faint lit strip at a ring edge after a snap (0.6 to 1.0% of the frame in
the worst cases measured, against 0.001% with whole numbers).

### Draw order, depth, and the annulus index buffers

Levels draw coarse to fine (`svs_gl.py:1022`), so a finer level overdraws
the coarser ground beneath it; there is no seam stitching. Within a level
the depth buffer resolves self-occlusion (a ridge in front hides the
ground behind it); depth is cleared before each level so the finer level
still overdraws unconditionally (`svs_gl.py:1004-1023`). Depth testing is
turned off again before the overlays (`svs_gl.py:1055`), which composite
in painter's order on top of the terrain.

Two index buffers share the one vertex buffer (`svs_gl.py:1951-1968`):

- **Full** (`_ibo`): every cell, `cells * cells * 2` triangles. Drawn for
  level 0 only (`svs_gl.py:1042-1046`).
- **Annulus** (`_ibo_annulus`): the full grid minus a centre hole of
  `2 * (cells / 4 - 1)` cells per side (30 of 64 at the default,
  `svs_gl.py:2153-2162`). Drawn for every outer level. The next-finer level
  covers 32 of this level's cells, so the hole leaves one coarse cell of
  overlap on each side against the two levels' independent snapping: no
  gaps, and the near field is not drawn twice.

At the defaults that is 8,192 + 6 x 6,392 = 46,544 terrain triangles per
frame.

### Reduced-resolution terrain: `render_scale` (SVSLOWRES1)

The terrain's fragment shader is the largest single GPU cost on the Pi 5,
and that cost follows pixel count (GPUSPLIT1, `docs/perf/gpusplit1`). The
`render_scale` option (YAML `svs_render_scale`, `svs_lowres.py`) draws the
terrain mesh, and only it, into an offscreen target that fraction of the
viewport's width and height, then scales it up (bilinear, premultiplied)
into the AI's surface before the overlays. Water, roads, obstacles,
runways and markings, airport flags, PAPI, traffic, every SVS label and the
AI's symbology still draw at full resolution, in the same order.

- **Default 1.0 builds nothing**: the frame is the one from before the
  option, byte for byte (`_render_frame` draws the terrain directly).
- **The target is single-sample**, whatever the AI surface's MSAA, with
  its own depth buffer for the per-level self-occlusion. A 4x target cost 5
  of the 8.4 ms that 0.7 saves on the Pi 5 for little visible gain: the
  hazard-band edges come from the shader, which MSAA never smoothed, and
  the scale-up softens the silhouettes. It is built on the first scaled
  frame and rebuilt only when its size changes (`svs_gl.ScaledTarget`); its
  depth buffer is invalidated once used, so a tiled GPU never writes it
  back.
- **Values** are clamped to 0.25 to 1; anything unreadable is 1.
- **If the target cannot be built** on a GL stack, the SVS logs once and
  draws at full resolution. The option never costs the SVS.
- **The sky pass** (SVSNIGHT1) still multiplies the host's sky at full
  resolution, before the terrain.

The saving and the look at each scale on the Pi 5: `docs/perf/svslowres1`. It saves
GPU time (0.7: 33.3 against 39.0 ms per frame), but the Pi's GUI thread sets
its frame rate, and the scaled frame costs that thread a little more, so the
SVS rate falls by about 2 frames a second there today.

### Geomorphing: `MORPH_START` / `LIGHT_MORPH_START` / `MORPH_END`

Near its outer edge a level blends each vertex onto what the next-coarser
level draws at the same place, so terrain changes gradually instead of
popping as a feature crosses a ring seam (vertex shader `main`,
`svs_gl.py`):

- Distance is the Chebyshev distance from the AIRCRAFT over the level's
  half-extent, `max(|dx|, |dy|) / half`. It is not measured from the level
  centre: the centre is snapped to whole cells, so a weight measured from
  it stepped in every band vertex each time the level re-centred (1/8 of
  the fine-to-coarse difference at 64 cells, once a second or so at
  cruise).
- The height weight ramps from 0 at `MORPH_START = 0.70` to 1 at
  `MORPH_END = 0.95`. The light (the Lambert term) ramps over the outer
  part only, from `LIGHT_MORPH_START = 0.85`: most of the relief is in the
  shading, so the full-detail light is kept as far out as a continuous
  hand-over allows. The water flag follows the height.
- `morph_band(cells)` pulls the band in for small `clipmap_cells`. The
  level centre trails the aircraft by up to a cell, so the nearest edge is
  `cells / 2 - 1` cells away, and the band must complete inside it. Every
  edge vertex is then fully coarse, and the row of cells a snap adds or
  drops at the edge is drawn the same by either level.
- The coarse target is the point ON the coarser level's triangles, with
  their interpolated light. A coarse cell is two triangles split along its
  north-to-east diagonal (`_build_clipmap_template`), so a vertex between
  coarse vertices takes the mean of the two coarse vertices it lies
  between along a triangle edge: east and west, north and south, or the
  two ends of the diagonal (`u_level_parity` says which). A bilinear blend
  of the four corners is off the triangles at a cell centre.
- The outermost level has no coarser level to match; `u_morph_on` is 0
  there.

The three constants are module constants in `svs_gl.py` and are not config
keys. `tests/instruments/ai/test_svs_clipmap.py` pins the rules above.

### Earth curvature and haze

The vertex shader drops each vertex by `d^2 / (2 R_earth)` when
`earth_curvature` is true (default, `svs.py:800`; `svs_gl.py:211-216`, `svs_gl.py:886-889`).

Distance haze fogs terrain toward a horizon tone
(`haze`, default true, `svs.py:599`). `haze_distance_nm` (default 40,
`svs.py:600`) is a floor: the effective distance is stretched to 90% of
the visual horizon for the current altitude, capped at 200 NM
(`svs_gl.py:890-901`).

### The terrain meets the runway (SVSRWY1)

A runway is drawn as the threshold-to-threshold rectangle at its published
width, its height a straight line between the two NASR end elevations
(`_build_runway_polygons`). The terrain comes from the DEM, and the two do
not agree: GLO-30 is a surface model with its own error, and the straight
line is not the runway's real profile. Overlays are not depth-tested, so
before pyEfis #1044 a runway above the drawn ground floated over a gap and
one below it was hidden. Measured with `tools/svs_runway_probe.py`: 2 to
10 ft at Aspen, up to 25 ft at Telluride, up to 68 ft on level 2.

The terrain vertex shader now meets the runway (`runway_terrain.py`, its
GLSL inserted into `_VERT_BODY`):

- **Which vertices move.** A vertex takes the runway's plane height when
  any mesh cell it is a corner of touches the runway rectangle (the
  separating-axis test of the square of the level's cell size around the
  vertex against the rectangle). Every triangle that covers part of the
  runway then has all three corners on the plane, and the plane is linear
  in position, so the triangle is drawn exactly on it.
- **The shoulder** is the next ring of cells: one corner on the plane, the
  others on the DEM, a one-cell ramp. Nothing beyond it moves.
- **The footprint grows with the ring,** because a level's cells do: one
  62 m cell around the runway on level 0, 123 m on level 1. Where runways
  meet, the highest plane wins.
- **Levels 0 and 1 only** (`RWY_MAX_LEVEL_SCALE` = 2): a runway within
  about 2 NM. The gate is on the lattice being sampled: level 0's geomorph
  target (level 1's lattice) is moved, level 1's (level 2's lattice) is
  not, so through level 1's band (about 1.5 to 2 NM) a runway fades back
  to the float it has on level 2, without a step. This is the project
  owner's ruling (2026-12-28, on pyEfis #1044). Built first for levels 0 to 2,
  level 2's 247 m cells moved real terrain a long way to meet a 30 m
  runway: a valley wall beside Aspen's runway drawn 180 ft low, the canyon
  off the Telluride mesa up to 767 ft high. From about 2 NM out the runway
  floats as before (up to 68 ft at Telluride).
- **Both directions.** Where the DEM is above the runway the terrain comes
  down to it within the same footprint: at most 27 ft lower (Aspen, level
  1) and 139 ft higher (Telluride, level 1) across the airports probed
  (`docs/images/svsrwy1/probe_beelink.txt`). Safety and Compliance review
  the lowered case under TER-3 (`docs/safety/fha_avionics_stack.md`).
- **Not trusted:** a runway with an end elevation more than
  `MAX_END_GAP_FT` (75 ft) from the DEM at that end (a missing NASR
  elevation reads 0 ft), and a runway without both elevations.
- A moved vertex is land (a water flag would paint it blue) and keeps the
  DEM's light, so the shading around a runway does not change.
- **The planes** are the `RWY_MAX` (32) runways nearest the aircraft that
  level 1 can reach, rebuilt from the airports list when it changes, the
  patch changes or the aircraft moves 0.01 degree. Three `vec4` uniforms
  each.

**The camera floor reads the ground as drawn.** `floor_camera_alt`
(SVSFLOOR1) keeps the camera the eye height over `surface_elevation_ft`,
which is now level 0 of the drawn mesh, runway planes included
(`SVSGLRenderer.drawn_surface_ft`, `runway_terrain.drawn_floor_m`), and the
runway polygon where that is higher. It takes the higher of the linear
fetch (the Beelink) and the point-sampled one (the Pi 5's V3D), whose
meshes differ east-west because lattice points sit off texel centres.
Without a heightmap yet it falls back to the DEM. Before this, the floor
read the DEM: rolled off the side of Aspen 15 the camera sat 0.9 ft under
the drawn shoulder cell and the terrain went above the aircraft, up to
20.8 ft under at Telluride. The probe and the floor share the same mesh
code.

Not covered: the runway's own profile. The plane between two end
elevations is up to 5 ft off the real runway at Aspen (USGS 3DEP), and
only a per-runway profile in the navdata pack can fix that.

`tests/instruments/ai/test_svs_runway_terrain.py` evaluates the GLSL
`runway_height()` against its numpy twin and emulates the mesh on a
synthetic heightmap. `tools/svs_runway_probe.py` prints runway minus drawn
terrain per runway from the installed packs, before and after, at levels 0
to 2 and level 1's geomorph target, and how far the moved vertices went.

## Overlays: the frame they are drawn in

Runways and their markings, water, roads, obstacles, airport flags, PAPI
and traffic are collected as `(lat, lon, elev_ft)` and converted once per
upload (`SVSGLRenderer._to_enu`) to float32:

    x = (lon - anchor_lon) * 111139        not yet metres
    y = (lat - anchor_lat) * 111139        metres north
    z = metres MSL

The vertex shaders turn `x` into metres east of the aircraft with this
frame's `cos(aircraft latitude)` (`u_east_scale`) and hand a
camera-relative matrix a position already relative to the aircraft.

- **The anchor** is the aircraft's position when it was last more than
  `OVERLAY_ANCHOR_REACH_DEG` (0.05 degrees, about 5 km) from the previous
  one (`overlay_anchor`). Moving it re-uploads every cached overlay
  buffer, so it moves once per several kilometres flown.
- **A buffer holds nothing that changes as the aircraft moves**, so a
  cached one is never stale. A cached layer re-uploads when its array or
  the anchor changes, and for no other reason.
- **The numbers are small.** Within the anchor's reach a float32 holds a
  millimetre, and the matrix has no horizontal translation to cancel.
- **Runway, PAPI and road geometry stays float64 until that upload.** A
  float32 latitude is good to 0.42 m and a longitude in the contiguous US
  to about 0.7 m; water, obstacles and flags are still collected in
  float32, where that does not show.

Until pyEfis #1049 the buffers were in metres from the heightmap patch
corner, scaled by the cosine at upload and re-uploaded only when it
changed in its fourth decimal. Flying north or south a runway slid east or
west (0.4 m/s at Aspen at 65 kt) and jumped back on the re-upload: 3 m,
150 px on a 1080-line display, at 58 ft. The terrain mesh keeps the
patch-corner frame and its own matrix; the two agree to a few centimetres,
the terrain's share of it (`test_svs_overlay_frame.py`).

## Position: the pose source

`LAT`, `LONG` and `TALT` reach the camera through `pose.PoseSource`, which
the AI samples once per frame. Between fixes the pose moves with `GS` and
`TRACK` (the height with `VS`), for at most 2 s after the last fix.

A fix does not move the pose. It sets how far the pose is from where the
fix says the aircraft is, and that distance closes with time constant
`position_smoothing_s` (default 1 s; 0 goes to each fix at once). A fix
more than 100 m or 150 ft away, or one that follows a hold, is taken as it
is. Each fix is carried forward from the time it arrived
(`fix_coalesce.value_time()`), not from the frame tick that delivered it.

The reason is short final. From 50 ft the runway at the bottom of the
glass is about 30 m away, and X-Plane's float32 position is on a 0.42 m by
0.7 m grid, a GDL 90 ownship report on a 2.4 m one. Taken at once, each
fix moved the runway 16 px between frames at 50 to 100 ft on a 1080-line
display; closed over a second, 0.4 px.

`tools/svs_approach_probe.py` measures both: `runway` the renderer, with
exact poses against a double-precision projection, and `feed` the pose
path at a feed's rate and resolution.

## Heightmap patch

The vertex shader samples a single R32F texture covering a 2x2-degree patch
of terrain tiles (`_PATCH_TILES = 2`, `svs_gl.py:687`).

- **Patch origin and rebuild.** The origin is
  `floor(ac_lat - 0.5), floor(ac_lon - 0.5)` (`svs_gl.py:1977-1990`). The
  texture is rebuilt only when that origin changes
  (`_ensure_heightmap`, `svs_gl.py:1992-2041`), which happens at
  half-integer degree crossings. At every rebuild the aircraft is at least
  0.5 deg (~30 NM north-south) from every patch edge.
- **Assembly.** `_build_patch` (`svs_gl.py:2060-2124`) assembles the four
  tiles at the finest resolution present, without duplicating the shared
  tile edges: a patch is `2 * (N - 1) + 1` samples per side, 7201 for
  GLO-30 (3601-sample tiles) and 2401 for SRTM3 (1201-sample tiles). A
  coarser tile in a mixed tree is resampled up. A missing tile is filled
  with zeros.
- **Decimation.** The patch is decimated by powers of two until it fits
  `heightmap_max_px` (default 4096, `svs.py:593`) and the driver's
  `GL_MAX_TEXTURE_SIZE` (`svs_gl.py:2106-2120`). GLO-30 lands at 3601
  texels (~62 m). Because the shared edges are not duplicated, every
  rebuild's texels fall on the same global sample grid, so the scene does
  not reshape at a rebuild.
- **Edges.** The sampler is `GL_CLAMP_TO_EDGE` (`svs_gl.py:2026-2029`).
  Outer clipmap levels can reach past the patch; there they repeat the
  patch's edge heights.

CPU elevation sampling (AGL, auto-range, line-of-sight masking) reads the
native tiles from the tile cache, not this texture.

## Azimuthal Extent (HFOV)

There is no configured forward-fan angle. The terrain drawn horizontally
spans whatever pixels-per-degree the GL camera is given, because the same
roll/pitch/yaw transform used for the pitch ladder and FPM projects
terrain too:

    HFOV_deg = 2 * atan(viewport_width_px * TERRAIN_HFOV_PITCH_DEG
                        / (2 * DEG_PER_RAD * viewport_height_px))

(the camera is a tangent projection; the linear
`viewport_width_px * TERRAIN_HFOV_PITCH_DEG / viewport_height_px` reads a
degree or two high on common panel shapes)

`TERRAIN_HFOV_PITCH_DEG = 30.0` (`projection.py:24`) pins the terrain's
horizontal scale: `svs_gl.py:877` passes `h / _TERRAIN_HFOV_PITCH_DEG` as
`camera.view_projection`'s `pixels_per_deg_h`. `pitchDegreesShown`
(`ai_widget.py:104`, 50) sets only the pitch ladder's vertical gain. The
matrix's vertical scale still follows the live `pitchDegreesShown`, so the
terrain stays registered with the ladder's degree marks: raising it shows
more sky and ground vertically; it does not widen the picture
horizontally. The cost is shape: terrain is drawn at
`TERRAIN_HFOV_PITCH_DEG / pitchDegreesShown` of its true height-to-width
ratio, 0.6 at 50 and true only at 30 (SVSFOV1, pyEfis #1046;
pinned by `TestTerrainShapeAtPitchDegreesShown` in
`tests/instruments/ai/test_camera.py`). The widget's own default is 50,
which the plain `atitude_indicator` keeps; `build_virtual_vfr` sets 30
(`screenbuilder_factory.SVS_PITCH_DEGREES_SHOWN`, SVSFOV2, pyEfis #1061), so
the synthetic-vision view draws true-shape terrain unless a panel sets
otherwise.

So the total HFOV a panel draws changes with the widget's aspect ratio:
47.1 deg on an 800x480 panel, 48.2 deg on 1024x600, 33.7 deg on
1248x1080, 38.5 deg for `tools/svs_capture.py`'s 800x600 default. Compute it for the viewport in
question from `TERRAIN_HFOV_PITCH_DEG`, not from `pitchDegreesShown`.

The clipmap itself covers 360 degrees around the aircraft; what is on
screen is set only by the camera.

## Range and Auto-Range

`range_nm` (default 50, `svs.py:586`) and `auto_range` (default true,
`svs.py:726`) set the range `_auto_range_nm` returns
(`svs.py:834-869`):

    auto_range true:   min(range_nm, max(min_range_nm, 1.22 * sqrt(AGL_ft)))
    auto_range false:  range_nm

`1.22 * sqrt(h_ft)` is the distance to the visual horizon in NM;
`min_range_nm` defaults to 8 (`svs.py:727`).

That range bounds the overlay collectors (water, obstacles, runways,
markings, airport flags, roads; `svs_gl.py:1525` onward). The terrain
mesh's extent is set by the clipmap levels above, not by `range_nm`.

## Grid Lines Overlay (removed)

The mesh-wireframe overlay was deleted; nothing in `src/pyefis` reads the
`grid_lines` key. The world-anchored surface grid on the terrain is a
different feature, set by `terrain_grid` (`svs.py:622`).

## Config

```yaml
svs:
    enabled: true
    tile_path: /media/terrain/srtm3
    range_nm: 50
    auto_range: true
    min_range_nm: 8
    heightmap_max_px: 4096
    clipmap_cells: 64
    clipmap_levels: 7
    position_smoothing_s: 1.0
```

The values shown are the defaults except `tile_path`.

## Terrain data sources

Tile resolution is per-file: 1201x1201 (SRTM3, 3 arc-sec, 60N-56S) and
3601x3601 (1 arc-sec) HGT tiles coexist in one tile tree.

**Copernicus GLO-30** is the preferred source: true global coverage
(no SRTM hole above 60N) at 30 m:

    python tools/fetch_glo30.py  --dest <raw-dir> \
        --min-lat 14 --max-lat 72 --min-lon -170 --max-lon -52   # ~88 GB for NA
    python tools/convert_glo30.py --src <raw-dir> --dest <tile-root>

See "Heightmap patch" above for how the GL patch decimates GLO-30 tiles.

## History: the polar fan (deleted)

> **Not current.** This section records the renderers the clipmap
> replaced. None of it describes today's code, and none of these keys are
> read.

**CPU tiers.** `cpu_sparse`, `cpu_dense` and `cpu_ultra` rasterised a
rectangular lat/lon grid of `±range_nm` in Python/NumPy and QPainter.
About half of each grid was behind the aircraft, and every cell had the
same ground footprint, so the near field was blocky while horizon cells
were sub-pixel.

**Polar tier.** `renderer: polar` rebuilt the grid as a forward fan in
(range, azimuth) coordinates with a radial warp,
`r_i = r_min + (r_max - r_min) * (i / (n_range - 1))**p`, so cells got
finer toward the aircraft and nothing was spent behind it. Its keys
`n_range`, `n_az`, `fov_deg`, `radial_warp` and `r_min_nm` are dead.

**GL fan.** The first GPU renderer ran the same polar fan topology on the
GPU (a 64x96 fan sampling the heightmap texture), first through an
offscreen context and FBO blit, then directly into the widget surface. On
a Pi 5 at 800x600 it measured about 5.1 ms/frame (~196 FPS) across KSBA
offshore, KASE short final and KASE at 10,000 ft MSL. The fan was
camera-anchored: its vertices moved with the aircraft, so the terrain
surface was resampled at different points every frame and swam in turns,
and it drew nothing outside the forward wedge. The clipmap replaced it.

## Related

- Spec: `docs/requirements.md` EFIS-SVS-001 through EFIS-SVS-015
- Issues: #19 (rendering tiers), #24 (vectorise sample_elevations)
- Probes (offscreen, numbers not impressions): `tools/svs_snap_probe.py`
  for what a terrain ring re-centre repaints, `tools/svs_approach_probe.py`
  for how still a runway holds on short final, `tools/svs_runway_probe.py`
  for how far each runway is drawn from the terrain under it.
- Visual harness: `tests/visual_svs_test.py`. Env vars include
  `SVS_TILE_PATH`, `SVS_LAT`, `SVS_LON`, `SVS_ALT`, `SVS_HEAD`,
  `SVS_PITCH`, `SVS_ROLL`, `SVS_RANGE`, `SVS_AUTO_RANGE`, `SVS_W`,
  `SVS_H`, `SVS_TERRAIN_ONLY` and `SVS_SCREENSHOT`; its docstring lists
  the rest.
