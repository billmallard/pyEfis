#version 440
// RENDER1: one textured, coloured triangle batch in window pixels.
layout(location = 0) in vec2 pos;
layout(location = 1) in vec2 uv;
layout(location = 2) in vec4 col;
layout(location = 0) out vec2 v_uv;
layout(location = 1) out vec4 v_col;
layout(std140, binding = 0) uniform buf { vec4 xf; };
void main()
{
    v_uv = uv;
    v_col = col;
    gl_Position = vec4(pos.x * xf.x + xf.z, pos.y * xf.y + xf.w, 0.0, 1.0);
}
