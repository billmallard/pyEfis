# A described horizontal bar against `HorizontalBar` (INS9)

INS9's definition of done asks for a described horizontal bar compared op for op with the
shipped `HorizontalBar` under live, old, bad and fail, with the differences listed against
the INS8 ruling. This is that comparison. It is pinned, both sides per state, by
`tests/instruments/described/test_horizontal_bar_parity.py` (INSD-PAR-001), so neither side can
drift from this table without the test going red.

**How it is measured.** Both draw the same FIX key at 200 x 100 px. `HorizontalBar` is painted
through a recording `QPainter` (every `drawRect` and `drawText`, with the pen and brush colour
at the call). The description,
[`tests/instruments/described/horizontal_bar_gauge.yaml`](../tests/instruments/described/horizontal_bar_gauge.yaml),
restates the widget's layout (the bar from 2.7 to 7.2 twelfths of the height, the indicator
4 px wide and 4 px past the bar) and is evaluated. Each side is reduced to what a pilot sees:
the bar's colour runs after overdraw, the indicator's x and colour, and each text with its
colour. The key is the test database's: range 0 to 100, `lowAlarm` 10, `lowWarn` 20,
`highWarn` 80, `highAlarm` 90.

## Where they agree

While the value is live (`NUMOK` 50.91, `NUMLOWWARN` 18.46, `NUMHIGHALARM` 95.19,
`NUMANNUNCIATE` 62.55):
- the bar runs are the same: 0-20, 20-40, 40-160, 160-180 and 180-200 px;
- the indicator is at the same x (101.82, 36.92, 190.38, 125.1 px) and the same white;
- the value text is the same string (`50.9`, `18.5`, `95.2`, `62.5`) and turns red past an
  alarm limit and red on annunciate, as the widget's does. The name and units turn red on
  annunciate on both sides.

## Where they differ

| State | `HorizontalBar` | Described | Why |
|---|---|---|---|
| live | caution regions and a value past a warn limit in yellow `#ffff00` | in amber `#ffaa00` | The style contract's `state.caution` is amber (`color_tokens.py`); `AbstractGauge` predates it. Not a ruling: the shipped widget's own colour |
| live | units text from the key (`°C`) | literal text in the file (`degC`) | A description reads only a key's value, flags and limits (B3). A unit is the builder's literal; the format has no field for a key's units |
| bad | bar, indicator, name and units grey (`#808080`, `#a0a0a4`); last value in amber `#ffb000` (IFLAG2) | bar in full colour; indicator and value amber; name and units white; last value | INS8 ruling (Bill, 2026-11-26, packet AER-6670): the IFLAG reference look, amber on bad. The widget's number took it in IFLAG2 (Bill, 2026-12-23); its bar and indicator stay grey |
| old | as fail, since IFLAG2 (Bill, 2026-12-23): indicator parked at 0, grey; value `xxx` grey | indicator removed; value replaced by red `XXX`; bands at 40 percent alpha | Ruling: old draws as fail. The two sides now differ on old only as they do on fail |
| fail | indicator parked at 0 (x 0), grey; value `xxx` grey | indicator removed; red `XXX`; bands at 40 percent alpha | Ruling: a pointer parked at zero on a dead sender reads as zero (study section 6, AC 23.1311-1C 18.1) |
| bad, old, fail | name and units grey | name and units stay white | The family dims only value-bound elements and bands; a label is static text |
| all | overlapping rects: the whole bar green, then warn and alarm painted over it | one region per limit, side by side | Same visible bar; the described list has no hidden overdraw |
| all | a limit of 0 is treated as absent (`if self.lowWarn:`) | a limit of 0 is a limit | The description reads `null` as absent, not 0 |

The dimmed band look (40 percent alpha) and the absence of an `XXX` on a gauge with no readout
are looks the project owner rules on from the bench captures (spec section 10).
