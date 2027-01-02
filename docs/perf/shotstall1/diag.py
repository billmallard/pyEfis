# AER-9727 SHOTSTALL1 diagnosis launcher (scratch, never committed as-is):
# times each part of save_screenshot and each widget's own grab, and the
# longest GUI-thread gap seen by a 20 ms probe timer.
import json, os, sys, time
import pyefis.main as main

OUT = os.environ.get("DIAG_OUT", "/tmp/aer9727/diag.jsonl")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

def emit(rec):
    rec["t"] = round(time.time(), 3)
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")

_orig = main.save_screenshot
_n = [0]

def diag_save(target, path):
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget
    from PyQt6.QtWidgets import QWidget
    _n[0] += 1
    rec = {"ev": "shot", "n": _n[0]}
    if os.environ.get("DIAG_ATTR") == "1" and _n[0] == 1:
        def depth(w):
            d = 0
            while w.parentWidget() is not None:
                w = w.parentWidget(); d += 1
            return d
        ws = [w for w in target.findChildren(QWidget) if w.isVisible()]
        ws.sort(key=depth, reverse=True)
        kids = []; tot = 0.0
        for w in ws:
            a = time.perf_counter()
            if isinstance(w, QOpenGLWidget):
                w.grabFramebuffer()
            elif type(w).__name__ == "FlightPlan":
                import cProfile, pstats, io
                pr = cProfile.Profile(); pr.enable(); w.grab(); pr.disable()
                sio = io.StringIO(); st = pstats.Stats(pr, stream=sio); st.sort_stats("cumulative").print_stats(12); st.print_callers("addText|resizeEvent|grab"); st.print_callees("grab")
                import traceback
                _stk = []
                _orig_re = {}
                from pyefis.instruments import altimeter as _alt
                _c = _alt.__dict__
                
                open("/tmp/aer9727/fpl_profile.txt", "w").write(sio.getvalue())
                pr = cProfile.Profile(); pr.enable(); w.grab(); pr.disable()
                sio = io.StringIO(); pstats.Stats(pr, stream=sio).sort_stats("cumulative").print_stats(15)
                open("/tmp/aer9727/fpl_profile2.txt", "w").write(sio.getvalue())
            else:
                w.grab()
            d = time.perf_counter() - a; tot += d
            if d > 0.02:
                kids.append([type(w).__name__, w.objectName(), [w.width(), w.height()], depth(w), round(d, 3)])
        rec["kids_first"] = kids; rec["kids_total_s"] = round(tot, 3); rec["n_widgets"] = len(ws)
    t0 = time.perf_counter()
    pix = target.grab()
    t1 = time.perf_counter()
    ok = pix.save(path, "PNG")
    t2 = time.perf_counter()
    for glw in target.findChildren(QOpenGLWidget):
        glw.update()
    t3 = time.perf_counter()
    rec.update(grab_s=round(t1 - t0, 3), save_s=round(t2 - t1, 3),
               update_s=round(t3 - t2, 3), ok=bool(ok),
               size=[pix.width(), pix.height()], dpr=pix.devicePixelRatio())
    if os.environ.get("DIAG_ATTR") == "1":
        a = time.perf_counter(); img = pix.toImage(); rec["toimage_s"] = round(time.perf_counter() - a, 3)
        for q in (100, 90, 50):
            a = time.perf_counter(); img.save("/tmp/aer9727/q%d.png" % q, "PNG", q)
            rec["png_q%d_s" % q] = round(time.perf_counter() - a, 3)
        a = time.perf_counter(); img.save("/tmp/aer9727/x.bmp", "BMP"); rec["bmp_s"] = round(time.perf_counter() - a, 3)
    emit(rec)
    return ok

main.save_screenshot = diag_save

emit({"ev": "start", "pid": os.getpid()})
main.main()
