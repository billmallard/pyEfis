"""MESATILE1 (AER-9470, pyEfis#1136): does the Mesa in this process store and
load texels exactly?

Uploads seeded random texels with glTexImage2D and glTexSubImage2D (the call
Qt's backing-store compose makes), draws each texture 1:1 into a framebuffer
with nearest sampling, reads it back with glReadPixels and compares every byte
with what was uploaded. The cases cover the V3D layouts Mesa picks by size
(LINEARTILE, UBLINEAR, UIF), 1 and 4 bytes a texel (glyph cache, backing
store), and sub-rectangles at odd offsets. Prints one line per case with a
hash of the read-back bytes, so two Mesa builds can also be compared to each
other, and exits 1 on any mismatch.

    QT_QPA_PLATFORM=wayland python3 texcheck.py
"""
import hashlib
import sys

import numpy as np
import OpenGL
OpenGL.STORE_POINTERS = False
OpenGL.ERROR_ON_COPY = True
from OpenGL import GL as gl  # noqa: E402
from PyQt6.QtGui import (  # noqa: E402
    QGuiApplication, QOffscreenSurface, QOpenGLContext, QSurfaceFormat,
)

VS = """#version 300 es
void main() {
    vec2 p = vec2(float((gl_VertexID & 1) << 2), float((gl_VertexID & 2) << 1)) - 1.0;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""
FS = """#version 300 es
precision highp float;
uniform highp sampler2D tex;
uniform int one;
out vec4 color;
void main() {
    vec4 t = texelFetch(tex, ivec2(gl_FragCoord.xy), 0);
    color = one == 1 ? vec4(t.r, 0.0, 0.0, 0.0) : t;
}
"""

# (texture w, h, bytes a texel, [(x, y, w, h) sub-uploads after the full one])
CASES = [
    (4, 4, 4, [(1, 1, 2, 3)]),
    (8, 8, 4, [(3, 0, 5, 8)]),
    (16, 64, 4, [(1, 7, 13, 50)]),
    (61, 37, 4, [(3, 3, 55, 31)]),
    (256, 256, 4, [(0, 0, 256, 256), (17, 9, 101, 203)]),
    (1248, 1200, 4, [(0, 0, 1248, 1200)]),
    (1920, 1200, 4, [(0, 0, 1910, 1200), (0, 0, 1248, 1200), (1255, 577, 652, 618)]),
    (1920, 1080, 4, [(0, 0, 1920, 1080)]),
    (8, 8, 1, [(1, 2, 5, 5)]),
    (64, 64, 1, [(3, 5, 41, 29)]),
    (512, 512, 1, [(0, 0, 512, 512), (77, 13, 300, 299)]),
]


def shader(kind, src):
    s = gl.glCreateShader(kind)
    gl.glShaderSource(s, src)
    gl.glCompileShader(s)
    if not gl.glGetShaderiv(s, gl.GL_COMPILE_STATUS):
        raise RuntimeError(gl.glGetShaderInfoLog(s))
    return s


def main():
    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES)
    fmt.setVersion(3, 0)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QGuiApplication(sys.argv)  # noqa: F841
    ctx = QOpenGLContext()
    ctx.setFormat(fmt)
    if not ctx.create():
        print("no GL context"); return 2
    surf = QOffscreenSurface()
    surf.setFormat(ctx.format())
    surf.create()
    ctx.makeCurrent(surf)
    print("GL_VENDOR %s | GL_RENDERER %s | GL_VERSION %s" % tuple(
        gl.glGetString(e).decode() for e in (gl.GL_VENDOR, gl.GL_RENDERER, gl.GL_VERSION)))
    # Every build reports the same GL_VERSION: name the library actually mapped.
    print("mapped", sorted({ln.split()[-1] for ln in open("/proc/self/maps") if "libgallium" in ln}))

    prog = gl.glCreateProgram()
    gl.glAttachShader(prog, shader(gl.GL_VERTEX_SHADER, VS))
    gl.glAttachShader(prog, shader(gl.GL_FRAGMENT_SHADER, FS))
    gl.glLinkProgram(prog)
    gl.glUseProgram(prog)
    gl.glUniform1i(gl.glGetUniformLocation(prog, "tex"), 0)
    one_loc = gl.glGetUniformLocation(prog, "one")
    vao = gl.glGenVertexArrays(1)
    gl.glBindVertexArray(vao)
    gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)

    rng = np.random.default_rng(1136)
    bad = 0
    for w, h, cpp, subs in CASES:
        ifmt, efmt = (gl.GL_RGBA8, gl.GL_RGBA) if cpp == 4 else (gl.GL_R8, gl.GL_RED)
        want = rng.integers(0, 256, (h, w, cpp), dtype=np.uint8)
        tex = gl.glGenTextures(1)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
        for p in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, p, gl.GL_NEAREST)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, ifmt, w, h, 0, efmt, gl.GL_UNSIGNED_BYTE, want.tobytes())
        for x, y, sw, sh in subs:
            patch = rng.integers(0, 256, (sh, sw, cpp), dtype=np.uint8)
            gl.glTexSubImage2D(gl.GL_TEXTURE_2D, 0, x, y, sw, sh, efmt, gl.GL_UNSIGNED_BYTE, patch.tobytes())
            want[y:y + sh, x:x + sw] = patch

        rb = gl.glGenRenderbuffers(1)
        gl.glBindRenderbuffer(gl.GL_RENDERBUFFER, rb)
        gl.glRenderbufferStorage(gl.GL_RENDERBUFFER, gl.GL_RGBA8, w, h)
        fbo = gl.glGenFramebuffers(1)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo)
        gl.glFramebufferRenderbuffer(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_RENDERBUFFER, rb)
        gl.glViewport(0, 0, w, h)
        gl.glUniform1i(one_loc, 1 if cpp == 1 else 0)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        got = np.frombuffer(gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE),
                            dtype=np.uint8).reshape(h, w, 4)[:, :, :cpp]
        diff = int(np.count_nonzero(np.any(got != want, axis=2)))
        bad += diff
        print("%5dx%-5d cpp%d subs=%d texels=%d mismatched=%d sha256=%s" % (
            w, h, cpp, len(subs), w * h, diff, hashlib.sha256(got.tobytes()).hexdigest()[:16]))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glDeleteFramebuffers(1, np.array([fbo], dtype=np.uint32))
        gl.glDeleteRenderbuffers(1, np.array([rb], dtype=np.uint32))
        gl.glDeleteTextures(1, np.array([tex], dtype=np.uint32))
    err = gl.glGetError()
    print("GL error 0x%x; %s" % (err, "ALL EXACT" if bad == 0 and err == 0 else "MISMATCH"))
    return 0 if bad == 0 and err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
