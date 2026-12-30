// RENDER1: the same batch and shading as quad.vert / quad.frag, for wgpu.
struct VOut { @builtin(position) pos: vec4<f32>, @location(0) uv: vec2<f32>, @location(1) col: vec4<f32> };
@group(0) @binding(0) var<uniform> xf: vec4<f32>;
@group(0) @binding(1) var tex: texture_2d<f32>;
@group(0) @binding(2) var smp: sampler;
@vertex fn vs(@location(0) pos: vec2<f32>, @location(1) uv: vec2<f32>, @location(2) col: vec4<f32>) -> VOut {
    var o: VOut;
    o.pos = vec4<f32>(pos.x * xf.x + xf.z, pos.y * xf.y + xf.w, 0.0, 1.0);
    o.uv = uv;
    o.col = col;
    return o;
}
@fragment fn fs(i: VOut) -> @location(0) vec4<f32> {
    return textureSample(tex, smp, i.uv) * i.col;
}
