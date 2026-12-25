# NAVCRS1: the course on each NAV radio (pyEfis #1018)

`before_after_2x.png`: the `nav_radio` on `dev` (left) and on this branch
(right), at 574x150, 320x200 and 240x150 px, scaled 2x nearest-neighbour.
The real widget, offscreen, with the record's preview values (RZS 114.90,
standby 110.30, course 090). The standby box is cut to 60% of its row and the
CRS box takes the rest. The standby frequency is drawn at the same size:
measured with the widget's own font fit, 97% to 101% of its `dev` point size
from 200x120 to 480x240 (the fit's own tolerance is 2%).

Made with:

    git worktree add /tmp/devwt origin/dev
    QT_QPA_PLATFORM=offscreen python3 docs/images/aer8978_navcrs1/render.py /tmp/devwt

The sandbox render uses DejaVu Sans; the panel's DejaVu Sans Condensed is
narrower, which leaves the boxes more room, not less.
