# NAVCRS1 on the Beelink with live frequencies, 2026-12-26

Same bench and build as `../bench/` (pyEfis 7ceab78e staged, the same radio and
HSI code as PR head 30e696e7). X-Plane was off, so `feed.py` wrote the NAV
receiver keys at 5 Hz over netfix (RZS 114.90 VOR, standby 110.30; ISBA
109.50 LOC, standby 117.95; `VOR1BRG` 77.4) while the grabs were taken, to
show the CRS box beside fresh frequencies. `live.png` crops the HSI readout and
the two radios from `G_live_rest.png` and `H_live_nav1_crs_focused.png` at 1:1.
Bus read back: `NAV1CRS` 77, then 88 after one inner and one outer detent;
`COURSE` followed both. `NAVSRC`, `NAV1CRS` and `NAV2CRS` were restored to 2,
0, 0 afterwards. This branch only hosts the images; it is not for merge.
