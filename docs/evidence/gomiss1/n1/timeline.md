# n1: timeline from the decision

Decision: the MAP's suspend, at 2097 ft.

| t (s) | Event | Alt (ft) | Lateral | Vertical | Plan | Message |
|---|---|---|---|---|---|---|
| -0.1 | modes | 2097 | ROL | ALT | leg 3 | NAV lost: SUSP |
| 0.0 | decision | 2097 | ROL | ALT | leg 3, state 3 | NAV lost: SUSP |
| 2.2 | **power: throttle full** | 2093 | ROL | ALT | leg 3, state 3 | NAV lost: SUSP |
| 3.6 | modes | 2090 | ROL | ALT | leg 3 | Speed low: add power |
| 5.2 | **LVL** | 2091 | ROL | ALT | leg 3, state 3 | Speed low: add power |
| 5.3 | modes | 2092 | LVL | ALT | leg 3 | Speed low: add power |
| 5.6 | modes | 2093 | LVL | LVL | leg 3 | Speed low: add power |
| 8.2 | **ALT SEL 2000 (the first climb altitude)** | 2112 | LVL | LVL | leg 3, state 3 | Speed low: add power |
| 11.5 | **Fly the missed** | 2131 | LVL | LVL | leg 3, state 3 | Speed low: add power |
| 13.5 | modes | 2140 | LVL | LVL | leg 5 |  |
| 14.5 | **VS rate +700** | 2143 | LVL | LVL | leg 5, state 1 |  |
| 17.5 | **VS** | 2149 | LVL | LVL | leg 5, state 1 |  |
| 17.8 | modes | 2149 | LVL | VS | leg 5 |  |
| 20.5 | busy: 45 s (a call to ATC) | 2156 | LVL | VS | leg 5, state 1 |  |
| 65.5 | **NAV** | 2678 | LVL | VS | leg 5, state 1 |  |
| 65.6 | modes | 2680 | LVL (GPS armed) | VS | leg 5 |  |
| 68.7 | **ALT SEL 4600 (the missed's top altitude)** | 2716 | LVL (GPS armed) | VS | leg 5, state 1 |  |
| 68.8 | engine: leg 5 BOYVA TERM | 2716 | LVL (GPS armed) | VS | state 1; SEQ ALT -> BOYVA |  |
| 188.8 | NAV has not taken the missed after 120 s |  | LVL (GPS armed) | VS (ALT armed) | leg 5, state 1 |  |
| 189.0 | **HDG bug 182** | 4123 | LVL (GPS armed) | VS (ALT armed) | leg 5, state 1 |  |
| 192.0 | **HDG** | 4159 | LVL (GPS armed) | VS (ALT armed) | leg 5, state 1 |  |
| 192.3 | modes | 4162 | HDG (GPS armed) | VS | leg 5 |  |
| 195.2 | **Activate Leg: the hold** | 4196 | HDG (GPS armed) | VS (ALT armed) | leg 5, state 1 |  |
| 200.7 | **NAV (recovery)** | 4257 | HDG (GPS armed) | VS (ALT armed) | leg 6, state 1 |  |
| 200.8 | modes | 4259 | HDG | VS | leg 6 |  |
| 203.9 | engine: leg 6 BOYVA TERM | 4294 | HDG | VS | state 1; SEQ ALT -> BOYVA |  |
| 216.1 | in the hold | 4438 | HDG | VS (ALT armed) | leg 6, state 1 |  |
| 216.2 | engine: leg 6 BOYVA HOLD | 4438 | HDG | VS | state 1; SEQ ALT -> BOYVA |  |
| 232.7 | modes | 4601 | HDG | ALT | leg 6 |  |
| 232.9 | engine: leg 6 BOYVA HOLD | 4601 | HDG | ALT | state 1; SEQ ALT -> BOYVA |  |

- Pilot actions after the decision: 12, the last at 200.7 s.
- Lowest IAS in the first 120 s: 85 kt.
- NAV flying a missed leg from: never.
- The engine in its hold phase (FPLPHASE HOLD) from: 216 s.
