import json, sys, collections
for p in sys.argv[1:]:
    recs = [json.loads(l) for l in open(p)]
    print(p.split('/')[-2])
    for r in recs:
        m, c = r["ms_per_s"], r["calls_per_s"]
        print("  draw %6.1f ms/s  frames %5.1f/s  subdata %6.1f ms/s (%4.1f/s)  alloc %5.1f ms/s (%4.1f/s)  ovl_prim %6.1f  text %5.1f  drawcalls %5.1f" % (
            m.get("draw", 0), c.get("draw", 0), m.get("buf.write(subdata)", 0), c.get("buf.write(subdata)", 0),
            m.get("buf.allocate(data)", 0), c.get("buf.allocate(data)", 0), m.get("_draw_overlay_primitive", 0), m.get("_draw_text_quads", 0),
            m.get("gl.glDrawArrays", 0) + m.get("gl.glDrawElements", 0)))
