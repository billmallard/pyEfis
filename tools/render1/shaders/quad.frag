#version 440
// The atlas is premultiplied; a white sprite takes the vertex colour.
layout(location = 0) in vec2 v_uv;
layout(location = 1) in vec4 v_col;
layout(location = 0) out vec4 frag;
layout(binding = 1) uniform sampler2D tex;
void main()
{
    frag = texture(tex, v_uv) * v_col;
}
