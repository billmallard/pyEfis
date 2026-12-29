# FRAME1 (AER-9297): gdb script. Breaks on libc __fprintf_chk, and for each
# Mesa "Blocking on ..." message prints the GUI thread's native backtrace,
# then lets it run on. Used by gdbstack.sh on a run that is NOT measured
# (every hit stops the process for the backtrace).
import gdb

MAX = 400
hits = [0]


class Blocks(gdb.Breakpoint):
    def stop(self):
        # Any exception here stops the inferior and ends the run's
        # "continue" (a fixed-length read past a short string's NUL raised
        # ValueError on the first attempt), so catch them all.
        try:
            fmt = gdb.parse_and_eval("(const char *)$x2").string()
        except Exception:
            return False
        if not fmt.startswith("Blocking on"):
            return False
        hits[0] += 1
        if hits[0] > MAX:
            return False
        try:
            name = gdb.parse_and_eval("(const char *)$x3").string()
            why = gdb.parse_and_eval("(const char *)$x4").string()
        except Exception:
            name = why = "?"
        print("=== block %d: %s BO for %s" % (hits[0], name, why))
        try:
            gdb.execute("bt 40")
        except Exception as e:
            print("bt failed: %r" % e)
        return False


gdb.execute("set pagination off")
gdb.execute("set print frame-arguments none")
# Any signal the app gets (timers, children) must not end the "continue":
# the first gdb run detached after 6 s with no block caught. "all" leaves
# SIGINT (timeout's stop) and SIGTRAP (breakpoints) to gdb.
gdb.execute("handle all nostop noprint pass")
Blocks("__fprintf_chk")
