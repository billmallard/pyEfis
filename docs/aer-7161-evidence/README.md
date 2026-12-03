# AER-7161 (MAPTRK1, #700): bench evidence

Beelink bench (X11), live pyEfis PFD screen, map pane in TRK UP. X-Plane was
off (the sim bench only flies 23:00-06:00 Central, and its profiles start
airborne, so it cannot park an aircraft). Instead `park_feed.py` replays
Bill's parked-Baron sample over netfix: 3 s taxiing at 40 kt on TRACK 087,
then 20 s at GS 0.005 kt with a new random TRACK every second, at KSBA. It
takes an x11grab frame every 1.5 s.

Each strip shows the map pane (x 1250-1920) in frames 0, 4, 7 and 10, scaled
to 50%. Frame 0 is the taxi frame; the rest are parked.

- `before_dev_3625d7d0.png`: pyEfis `dev` @ 3625d7d0. The map turns to each
  noise track (TRK 240, 160, 272).
- `after_branch_0e9e2d0e.png`: this branch @ 0e9e2d0e. The map, the TRK box
  and the ownship hold TRK 075, the last taxi track. Map-pane frames 2-13
  are pixel-identical (frame 1 differs only in the GS/ETE text).

The `*.bus.log` files hold the TRACK values written and a netfix read-back
at each grab: for example, after_04 was taken with TRACK 251.9 on the bus.

To regenerate, on the Beelink, under the bench lock:

    flock -w 120 /tmp/pyefis-bench.lock python3 park_feed.py <outdir> <label>

then crop (1250, 30, 1920, 1080) from each frame.
