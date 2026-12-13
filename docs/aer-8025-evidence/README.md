# FPLX6 evidence (AER-8025)

`rehearsal_take.png`: the FPL page from this branch, offscreen on the Beelink,
just after it took an X-Plane edit off the XFPL block (2026-12-13). The edit
came from a stand-in for the in-sim plugin, not from X-Plane. It was the bench
driver's route, KSBA RZS GVO V27 AVOLS KSMX, with FAA positions from the
bench's 2612 packs. The stand-in, the session hook and the importer runner are
in the AVIONICS workspace (`AER-8025/kit/`). The steps:

```sh
# on the Beelink, in a directory holding the kit: fgw/ is fix-gateway #542's
# src (git archive), pyefis/ this branch's src
setsid nohup python3 fake_xp.py 25 > fake.out 2>&1 < /dev/null &
XP=127.0.0.1 sh session.sh start take     # private gateway (netfix 3492) + xf6_glass.py
# 25 s later the stand-in reports the edit; xf6_glass.py grabs the page
# (QWidget.grab, 600x900) to glass_NN_change.png at each change of the
# crossfill or route keys, and logs them to steps.jsonl
sh session.sh stop
```

The X-Plane sessions' results are added here when they have flown.
