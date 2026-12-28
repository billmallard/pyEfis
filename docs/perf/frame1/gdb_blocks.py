# FRAME1 (AER-9297): gdb script. Breaks on libc __fprintf_chk, and for each
# Mesa "Blocking on ..." message prints the GUI thread's native backtrace,
# then lets it run on. Used by gdbstack.sh on a run that is NOT measured
# (every hit stops the process for the backtrace).
import gdb

MAX = 400
hits = [0]


class Blocks(gdb.Breakpoint):
    def stop(self):
        try:
            fmt = gdb.parse_and_eval("(const char *)$x2").string(length=40)
        except gdb.error:
            return False
        if not fmt.startswith("Blocking on"):
            return False
        hits[0] += 1
        if hits[0] > MAX:
            return False
        try:
            name = gdb.parse_and_eval("(const char *)$x3").string(length=40)
            why = gdb.parse_and_eval("(const char *)$x4").string(length=40)
        except gdb.error:
            name = why = "?"
        print("=== block %d: %s BO for %s" % (hits[0], name, why))
        gdb.execute("bt 40")
        return False


gdb.execute("set pagination off")
gdb.execute("set print frame-arguments none")
# Any signal the app gets (timers, children) must not end the "continue":
# the first gdb run detached after 6 s with no block caught. "all" leaves
# SIGINT (timeout's stop) and SIGTRAP (breakpoints) to gdb.
gdb.execute("handle all nostop noprint pass")
Blocks("__fprintf_chk")
