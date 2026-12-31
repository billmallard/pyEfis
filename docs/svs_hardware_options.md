# SVS Hardware Options

Hardware research notes for SVS performance benchmarking and potential
aircraft installation. Companion to [`svs_planning.md`](svs_planning.md)
section 4.

Prices and exact SKUs shift; verify everything before ordering.

## Verdict (2026-12): **an Intel N150 is the reference computer for the main PFD**

The main PFD is a 1920x1200 display with synthetic vision. On that display the
Intel N150 holds the 30 frames a second the SVS is clocked at, and the
Raspberry Pi 5 does not.

| Computer | Display | SVS frames a second | Measured | Record |
|---|---|---|---|---|
| Intel N150 (Beelink Mini S13, 12 GB LPDDR5) | one 1920x1200 | 30.3 (GPU never the limit) | 2026-12-30 | [GPUSPLIT1, section 5](perf/gpusplit1/README.md#5-the-beelink) |
| Intel N150 (same box) | one 1920x1200 | 29.9-30.2 | 2026-12-24 | [DSP3j, answer 4](perf/dsp3j/README.md#4-does-the-beelink-pass-the-same-test-and-by-what-margin) |
| Raspberry Pi 5, 8 GB | one 1920x1200 | 21.5, with its GPU busy 981 ms of every second | 2026-12-30 | [GPUSPLIT1, section 1](perf/gpusplit1/README.md#1-is-43-ms-right-on-todays-dev) |
| Raspberry Pi 5, 8 GB | one 1600x1000 | 27.6 | 2026-12-30 | [GPUSPLIT1, section 3](perf/gpusplit1/README.md#3-how-it-scales-with-pixels) |
| Raspberry Pi 5, 8 GB | one 1280x800 | 29.9 (the 30/s clock), GPU 64% busy | 2026-12-30 | [GPUSPLIT1, section 3](perf/gpusplit1/README.md#3-how-it-scales-with-pixels) |
| Intel N150 (same box) | 1920x1200 + a 1920x1080 six-pack | 24.1 | 2026-12-30 | [GPUSPLIT1, section 5](perf/gpusplit1/README.md#5-the-beelink) |
| Raspberry Pi 5, 8 GB | 1920x1200 + a 1920x1080 six-pack | 13.6 | 2026-12-30 | [GPUSPLIT1, section 1](perf/gpusplit1/README.md#1-is-43-ms-right-on-todays-dev) |

- **Main PFD: an N150.** It is the only computer measured that holds 30 frames a
  second at 1920x1200.
- **The Pi 5 suits a smaller or secondary display.** At 1280x800 it held the
  30/s clock. The Pi's GPU cost follows the pixel count, and 30/s fits it up to
  about 1.64 megapixels (about 1620x1010 at 16:10) as pyEfis draws today
  ([GPUSPLIT1, section 3](perf/gpusplit1/README.md#3-how-it-scales-with-pixels)).
  Those are SVS frames. An earlier run at 1280x800 (2026-12-24, before the GUI
  thread stopped waiting on the GPU each frame) found the Pi's air-data tapes
  at 14.3 updates a second, under DSP3j's floor of 15
  ([DSP3j, answer 1](perf/dsp3j/README.md#1-can-the-pi-5-meet-the-pass-line-with-two-displays));
  the tapes have not been re-measured since.
- **Two displays: neither computer reaches 30 today.** The figures above are
  for one pyEfis process driving both. [DSP3j](perf/dsp3j/README.md#5-which-hardware-do-we-recommend)
  has the configurations that meet its frame-rate floor on the N150 (the second
  display as its own process, or a 1280x800 main display); none does on the Pi 5.
- **Which N150 was measured.** A Beelink Mini S13 with 12 GB of LPDDR5-4800,
  soldered, on four channels. The 16 GB Mini S13 uses one DDR4 SO-DIMM channel
  and is unmeasured, as is any other N150 build with single-channel memory. The
  N150 shares one power budget between its CPU and its graphics, so other power
  limits or cooling also make a different machine
  ([display box, Computer](hardware/display_box_10in.md#computer)).
- **Nothing else is measured.** N100, N200, N97, other N-series parts, the CM5,
  Compulab and Onlogic boxes are untested
  ([DSP3j, answer 5](perf/dsp3j/README.md#5-which-hardware-do-we-recommend)).
- **This choice is reviewed when the Qt Quick work reports**
  ([pyEfis#1179](https://github.com/billmallard/pyEfis/issues/1179)). A faster
  drawing path may widen the options.

None of these computers is aircraft-rated.

### History: the 2026-05 measurement at 800x600

The first GPU terrain renderer measured about 5.1 ms per frame (~196 FPS) on a
Pi 5 at **800x600**, against 153 ms (~6.5 FPS) for the CPU renderer it replaced
([svs_rendering.md](svs_rendering.md)). That was the terrain alone, in a small
window, on a renderer since replaced by the clipmap. It led to the verdict
"Pi 5 is enough", which the 1920x1200 measurements above supersede.

## Two distinct purposes

A **lab box** for benchmarking and a candidate **aircraft-installable** unit
have different priorities. Buy the lab box first; only escalate to
aircraft-rated hardware after profiling proves it's needed.

---

## Lab / desk experimentation — Intel N100 class

Mini-PCs for the desk. Only the Beelink Mini S13 in its 12 GB LPDDR5 build has
been measured (see Verdict); the rest are unmeasured. None are aircraft-rated.

| Model | Chip | Price (approx) | Notes |
|---|---|---|---|
| Beelink Mini S13 | N150 | ~$170 | Has a fan; 12V barrel. The measured build is 12 GB LPDDR5; the 16 GB build is single-channel DDR4 and unmeasured |
| Beelink EQ14 | N150 | ~$200 | More I/O than the S-series |
| MeLE Quieter 4C | N100 | ~$220 | Smaller than Beelink, 12V |
| Trigkey Speed S5 / Mini K | N100 | ~$160 | Often the cheapest path to "real x86 perf" |

**Recommendation for the desk**: Beelink Mini S13, 12 GB LPDDR5 build, the
measured reference computer. For fanless, wide-input N150 computers, see the
candidates in [the 10-inch display box](hardware/display_box_10in.md#computer);
those are listed from their makers' pages, not measured.

---

## Aircraft-installable — 12V / 24V, fanless, vibration-tolerant

Aircraft-electrical-system-friendly. Three tiers; cost climbs steeply.

### Tier 1: DIY — Pi 5 + aviation power conditioning (~$150 total) — smaller or secondary displays

- **Raspberry Pi 5 8GB**, official active cooler (mandatory in an enclosed
  installation; passive cooling will throttle).
- DC step-down / conditioner:
  - **TracoPower TEN 8-2411WIN** — 9-36V → 5V, ~$30. Covers 12V and 24V
    aircraft systems with brownout tolerance during engine start.
  - **Mean Well DDR-15G-5** — 24-28V → 5V, DIN rail, ~$25.
- Add an EMI filter if alternator noise is rough.
- Cheapest and smallest. It holds 30 frames a second at 1280x800 but
  not at 1920x1200, where its GPU is full (see Verdict). Use it for a
  smaller or secondary display, not the main PFD.

### Tier 2: Compulab Fitlet 3 / 4 (~$400-600)

- Fanless x86. Older **Fitlet 3** uses Atom/Celeron; newer **Fitlet 4**
  uses N100 / N305. Neither has been measured with pyEfis.
- **8-32V DC input** native — covers both 12V and 24V aircraft systems
  without external converter.
- Industrial temperature range. Conformal coating options.
- Israeli-made; reasonable track record in industrial / automotive use.

This is the sweet spot for experimental amateur-built aviation IMO. Not
overkill, not undersized.

### Tier 3: Onlogic (formerly Logic Supply) — ~$700-1500

- **HX310** / **CL210G** / **K430** — purpose-built fanless industrial PCs.
- Wide-input DC (typically 9-36V), rugged enclosure, certified vibration
  ratings.
- The closest to "aviation-grade" without going through TSO certification.
- Real spend; only justified if benchmarking proves x86 is required AND
  you've committed to a real installation.

---

## Other things to plan around when flying it

These are not covered by the box itself.

- **Vibration mounting** — Lord shock mounts on whatever box you pick. Even
  fanless designs have SSDs and connectors that hate vibration; modern NVMe
  is reasonably robust but isolation matters.
- **Display** — separate decision. Most experimental builders use a 7"-10"
  HDMI panel. Sunlight readability is the big one. Vendors: Faytech,
  Beetronics, PiHut, sometimes industrial OEMs.
- **Power sequencing / brownouts** — engine start can dip a 12V bus to
  ~7V momentarily. Make sure the supply has hold-up capacitance or "no
  brownout" rating. This bites people more than expected.
- **Heat** — fanless boxes need airflow. In a tightly-cowled installation
  with radiative-only cooling, an N100 can throttle on a hot day. Plan to
  temperature-log a hot-day flight test before committing.

---

## Recommended order of purchase

Updated after the 2026-12 measurements at 1920x1200 (see Verdict above):

1. **An Intel N150 for the main PFD.** The measured one is a Beelink Mini
   S13, 12 GB LPDDR5 (~$170). Fanless, wide-input N150 candidates are in
   [the 10-inch display box](hardware/display_box_10in.md#computer), listed,
   not measured.
2. **Raspberry Pi 5 8GB + TracoPower TEN 8-2411WIN (~$150)** for a smaller
   or secondary display, 1280x800 or below.
3. **Compulab Fitlet 4** only if you want a hardened fanless x86
   installation and will measure it first: its N100 / N305 are untested.
4. **Onlogic** is for a TSO / PMA path or for unusually harsh
   installations. Also untested with pyEfis.

---

## Open questions to resolve while researching

- **12V vs 24V aircraft system**: which one are you building for? Most
  small experimental aircraft are 12V; the answer narrows the power-supply
  choice.
- **Display already chosen?** Many of these mini-PCs come barebones —
  display is a separate ~$100-300 spend. Resolution and brightness drive
  the choice.
- **Display size and count**: at 1920x1200 the main PFD needs an N150; the
  Pi 5 holds 30 frames a second only up to about 1620x1010. With two
  displays, neither computer reaches 30 today (see Verdict).
- **Certification path**: experimental amateur-built only? Or any
  expectation of a TSO / PMA path later? The latter changes hardware
  selection significantly (Onlogic territory).
