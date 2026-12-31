"""SVSLOWRES1 (AER-9540): the SVS terrain drawn at a fraction of the AI's
linear size, then scaled up into the AI's surface.

GPUSPLIT1 (docs/perf/gpusplit1) found the Pi 5's GPU time follows pixel
count, and the terrain's fragment shader is its largest single part. Below
scale 1 the SVS draws only the terrain mesh into an offscreen target
``scale`` times the viewport's width and height (``svs_gl.ScaledTarget``),
and scales it up (bilinear) into the AI's surface. Everything drawn after the terrain -- water, roads, obstacles,
runways and their markings, airport flags, PAPI, traffic, every SVS label,
and the AI's own symbology -- stays at full resolution.

The scale is the SVS option ``render_scale`` (YAML ``svs_render_scale``).
Its default, 1.0, never builds the target: the frame is the one from before
this module, pixel for pixel. The target is single-sample, with a depth
buffer for the terrain's own self-occlusion; it is built once and rebuilt
only when its size changes.

If the target cannot be built on this GL stack, the SVS draws at full
resolution and logs once: an efficiency option never costs the SVS.

This module holds what needs no GL (svs.py reads the option without
loading GL); the target itself is in svs_gl.py.
"""

import math

DEFAULT_RENDER_SCALE = 1.0
# Below this the terrain is a few blocks per hill; a typo such as 0.07 for
# 0.7 is held here rather than drawn.
RENDER_SCALE_MIN = 0.25


def render_scale(value):
    """The config's ``render_scale`` as a scale in [RENDER_SCALE_MIN, 1.0].
    Anything unreadable, non-finite or absent is full resolution."""
    try:
        s = float(value)
    except (TypeError, ValueError):
        return DEFAULT_RENDER_SCALE
    if not math.isfinite(s):
        return DEFAULT_RENDER_SCALE
    return min(1.0, max(RENDER_SCALE_MIN, s))


def scaled_size(w_px, h_px, scale):
    """The target's size in pixels for a *w_px* x *h_px* viewport."""
    return (max(1, int(round(w_px * scale))),
            max(1, int(round(h_px * scale))))


UP_VERT_BODY = """
in vec2 a_ndc;
out vec2 v_uv;
void main() {
    v_uv = a_ndc * 0.5 + 0.5;
    gl_Position = vec4(a_ndc, 0.0, 1.0);
}
"""

# The target holds the terrain over transparent black, so its texels are
# premultiplied by coverage (a resolved MSAA edge, or a bilinear tap across
# the silhouette): blend ONE, ONE_MINUS_SRC_ALPHA.
UP_FRAG_BODY = """
in vec2 v_uv;
uniform sampler2D u_tex;
out vec4 outColor;
void main() {
    outColor = texture(u_tex, v_uv);
}
"""
