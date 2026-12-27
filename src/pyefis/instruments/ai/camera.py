"""
Unified SVS camera (P3 of docs/svs_structural_plan.md).

One view-projection matrix, built once per frame on the CPU, consumed
by every GL shader (terrain, overlays, text). Replaces the six separate
projection implementations of the lat/lon era.

Coordinate frame: ENU metres. East = dlon * M_PER_DEG_LAT * cos(ac_lat),
north = dlat * M_PER_DEG_LAT, up = MSL metres. The longitude scale uses
the aircraft's latitude cosine — the same factor every projection used
historically. The terrain measures from the heightmap patch origin (its
SW corner) and passes the aircraft's position there; the overlays hand
positions already relative to the aircraft and pass (0, 0), which keeps
their numbers small enough for float32 (svs_gl.py, OVERLAY FRAME).

Screen scale preserves the AI's pixels-per-degree semantics: a point at
a small angle off the nose lands at angle_deg * ppd pixels from centre,
identical to the previous perspective shaders, so the pitch ladder and
FPM stay aligned with no AI-widget changes.

Clip space: x/y are linear in camera-frame metres (true perspective —
GL's w-divide and near-plane clipping interpolate correctly, which is
what lets the CPU near-plane clipper be deleted), w = forward distance
in the pitched frame, z = standard perspective depth over
[Z_NEAR, Z_FAR]. The terrain pass depth-tests against it to resolve
terrain SELF-occlusion (a ridge hiding the slope behind it): without
depth, within-level draw order is grid order, and terrain drawn later
paints over nearer crests — straight-edged mesh-period teeth along
every ridge silhouette ("jagged edge"). Overlays still composite in
painter's order (depth test off outside the terrain pass).
"""

import math
import numpy as np

# The terrain's horizontal scale and the bearing -> screen-x function live
# in the core projection module, so the AI widget reaches them without
# importing this one (CERT12 brief U2). Re-exported: svs_gl and the tests
# import them from here.
from pyefis.instruments.ai.projection import (  # noqa: F401
    TERRAIN_HFOV_PITCH_DEG, terrain_horizontal_px)

M_PER_DEG_LAT = 111139.0
M_PER_FT = 0.3048
DEG_PER_RAD = 57.29577951308232
# Geometric earth radius; the curvature drop is d^2 * EARTH_CURVATURE.
EARTH_CURVATURE = 1.0 / (2.0 * 6371000.0)

# Depth range for the z row. Near at 2 m keeps rollout-height ground
# visible to the screen bottom; far at 800 km clears the FL450 horizon.
# 24-bit depth at this ratio resolves ~1.5 m of forward separation at
# 10 km and ~40 m at 50 km — comfortably finer than any terrain
# occlusion the eye can see at those ranges.
Z_NEAR = 2.0
Z_FAR = 800e3


def view_projection(ac_e, ac_n, ac_u, heading_deg, pitch_deg, roll_deg,
                    pixels_per_deg, viewport_w, viewport_h,
                    pixels_per_deg_h=None, roll_pivot_px=0.0,
                    lens_shift_px=0.0):
    """Build the 4x4 view-projection matrix (numpy float64, row-major)
    mapping ENU-metre world positions to GL clip space.

    Composition: translate(-aircraft) -> heading -> pitch -> pixel
    scale -> roll. Roll is about the forward axis, which for a camera is
    exactly a rotation of the image, so it is applied last, in pixel
    space -- the same way the AI widget rolls its pitch ladder. Applying
    it before the scale (as this function used to) is only equivalent
    when the two scales are equal; with them unequal a horizon rolled by
    phi lands at atan((sy/sx) tan phi) (pyEfis #304).

    *roll_pivot_px* is the screen point the roll turns about, in pixels
    above the viewport centre. Pass the AI widget's horizon offset so the
    terrain rolls about the same point as the ladder (horizon_position).

    *lens_shift_px* moves the principal point (where the boresight lands)
    that many pixels above the viewport centre: an off-axis lens shift,
    applied to the projected image before the roll. Pass the AI widget's
    horizon offset so the boresight sits on its raised reference and the
    terrain horizon lands at offset - tan(pitch) (scaled to pixels), next
    to the ladder's linear offset - pitch. Depressing the camera by the offset as an
    angle instead sends the offset through the tangent too, and the two
    drift apart with nose-down pitch (AER-5122).

    *pixels_per_deg_h* (AER-1806) lets the horizontal (terrain HFOV)
    scale be set independently of the vertical pitch-ladder scale;
    None (every call site today) keeps them equal -- the coupling
    this parameter exists to let a caller break.
    """
    if pixels_per_deg_h is None:
        pixels_per_deg_h = pixels_per_deg
    ch, sh = math.cos(math.radians(heading_deg)), math.sin(math.radians(heading_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cr, sr = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))

    T = np.eye(4)
    T[0, 3], T[1, 3], T[2, 3] = -ac_e, -ac_n, -ac_u

    # (e, n, u) -> (right, fwd, up)
    H = np.array([[ch, -sh, 0, 0],
                  [sh,  ch, 0, 0],
                  [0,    0, 1, 0],
                  [0,    0, 0, 1.0]])
    # pitch: positive = nose up; ground moves down-screen
    P = np.array([[1, 0,   0,  0],
                  [0, cp, sp,  0],
                  [0, -sp, cp, 0],
                  [0, 0,   0,  1.0]])
    # No unit factor here: clip x/y and clip w are both in camera-frame
    # metres, so the ratio GL forms at the divide is the pure tangent —
    # DEG_PER_RAD * ppd then maps small angles to angle_deg * ppd pixels.
    sx = DEG_PER_RAD * pixels_per_deg_h * 2.0 / viewport_w
    sy = DEG_PER_RAD * pixels_per_deg * 2.0 / viewport_h
    # rows: clip.x = sx*right, clip.y = sy*up, clip.w = fwd,
    # clip.z = za*fwd + zb — ndc z spans [-1, +1] over [Z_NEAR, Z_FAR]
    # (za + zb/fwd, monotonic in fwd). Points nearer than Z_NEAR are
    # clipped at z = -w exactly where w-clipping used to let them
    # through to degenerate projections.
    za = (Z_FAR + Z_NEAR) / (Z_FAR - Z_NEAR)
    zb = -2.0 * Z_FAR * Z_NEAR / (Z_FAR - Z_NEAR)
    C = np.array([[sx, 0,  0,  0],
                  [0,  0,  sy, 0],
                  [0,  za, 0,  zb],
                  [0,  1,  0,  0.0]])

    M = C @ P @ H @ T
    if lens_shift_px:
        # Pixel-space translation on clip y; rides on clip w, so it stays
        # linear in homogeneous clip space like the roll below.
        L = np.eye(4)
        L[1, 3] = 2.0 * lens_shift_px / viewport_h
        M = L @ M
    if not roll_deg:
        return M
    # Roll in pixel space: clip (x, y) -> pixels (x*W/2, y*H/2), rotate
    # about (0, roll_pivot_px), back to clip. Linear in homogeneous clip
    # space (translations ride on clip w), so it is still one matrix and
    # GL clipping, depth and the perspective divide are unchanged.
    S = np.diag([viewport_w / 2.0, viewport_h / 2.0, 1.0, 1.0])
    S_inv = np.diag([2.0 / viewport_w, 2.0 / viewport_h, 1.0, 1.0])
    up = np.eye(4)
    up[1, 3] = roll_pivot_px
    down = np.eye(4)
    down[1, 3] = -roll_pivot_px
    rot = np.array([[cr, -sr, 0, 0],
                    [sr,  cr, 0, 0],
                    [0,   0,  1, 0],
                    [0,   0,  0, 1.0]])
    return S_inv @ up @ rot @ down @ S @ M


def project(vp, e, n, u):
    """Project one ENU point through *vp*. Returns (ndc_x, ndc_y, w);
    the point is in front of the camera when w > 0. Convenience for
    CPU-side checks and tests — the GL pipeline does this in-shader."""
    clip = vp @ np.array([e, n, u, 1.0])
    return clip[0], clip[1], clip[3]
