# ANR1: active noise reduction from the intercom, for any headset

Study brief for backlog item `ANR1` (pyEfis#743, board AER-7317, epic pyEfis#741,
CAP-718). It changes no code and builds nothing. It feeds the ICOM1 hardware
study (pyEfis#701) and the AUD0 key block (fix-gateway#391, PR fix-gateway#395).

**Nothing here is certified or approved.** It is an engineering study for
Experimental Amateur-Built use. The FHA rows in section 7 are proposals for
Safety and Compliance, not entries in `docs/safety/fha_avionics_stack.md`.

## Decision (Bill, 2026-12-04)

Bill accepted the recommendation on AER-7317:

- **Build option (a) first**, on the bench (ANR3), with option (b) provisioned
  in ICOM1.
- **The open-loop risk is accepted**, bounded by the hardware cap: without a cup
  mic, nothing detects added noise, and the pilot's ear is the detector (S2,
  ANR-2).
- **The recording in section 9 is approved** (ANR2).

The rest of this note is the brief as it was put to him.

## What the pilot hears

You are in cruise at 2,500 RPM behind a three-blade prop, wearing a $200 passive
headset. The loudest thing in your ears is the 125 Hz drone of the prop and the
exhaust, with its overtones at 250 and 375 Hz. A passive cup takes about 15 to
20 dB off that drone. An ANR headset takes off another 15 to 20 dB, and most of
the drone goes away.

With **option (a)**, nothing changes on the headset. Once you are level at cruise
RPM, you open the station's ANR page and tune two controls per tone, by ear,
until the drone is quietest. That takes a few minutes for two or three tones.
Afterwards the drone is 10 to 20 dB quieter, as long as the headset stays where
it was. Lift a cup to talk to the passenger and put it back, and the model says
you keep about 9 dB. Put on sunglasses you did not tune with, and you keep almost
none. About one time in ten, a re-seated headset is
slightly *louder* than with ANR off, until you tune again. Moving the volume knob
on the cup detunes it the same way.

With **option (b)**, you or a builder glue a small microphone inside each cup
(about $10 to $20 in parts per headset) and run it to the panel on a third
plug. The intercom then measures what you actually hear and keeps the drone down
by 20 dB or more, through re-seating, glasses and the volume knob, with no
tuning. Because it measures the result, it can also tell when it is making
things worse, and turn itself off.

## Recommendation

1. **Build option (a) as the first bench prototype**, as Bill's challenge asks.
   It costs nothing per headset, and the ICOM1 hardware needs only a few
   provisions for it (section 8). The model in this brief predicts 14 to 24 dB
   on the strongest tones while the headset stays as it was tuned, and about
   9 to 12 dB median after a re-seat. It also predicts that roughly one re-seat
   in ten makes a tone louder. Treat those as predictions to test: the bench
   measures them.
2. **Provision option (b) in ICOM1 now.** That means one low-frequency input per
   ear at each station, for an optional cup mic. It costs an ADC channel, not a
   design change. If the bench confirms the re-seat drift, (b) is the product,
   and (a) remains the default for headsets nobody has modified.
3. **Do not pursue (c) or (d).** Option (c), feedback ANR from the panel, means
   building an ANR headset whose electronics sit at the end of a cord, with a
   control loop that must be tuned for each headset model and can howl if it is
   not. Option (d), cabin speakers, is irrelevant once the crew wear headsets.
4. **One measurement, on Bill's go-ahead (section 9).** That is a four-channel
   recording in Bill's airplane: the boom mic, a small mic inside a cup, a cabin
   reference mic, and the tach. It settles the two numbers the model cannot: how
   steady the ratio between the boom mic and the ear stays, and how much of the
   noise at the ear is tonal.

## Three premises corrected

- **There is no `RPM` key.** Engine speed is `TACH1` (crankshaft RPM, int, 1 RPM
  steps, `tol` 2000 ms) and `PROP1` (propeller RPM), in fix-gateway
  `src/fixgw/config/database/engine.yaml`. `TACH1` is the right input, but it
  can only *seed* the tone frequencies. It cannot set their phase. At 1 RPM
  resolution the 4th shaft order is uncertain by 0.067 Hz, which drifts
  24 deg/s, and the key's update rate and jitter are whatever the engine monitor
  sends. The phase has to be locked on the audio itself, by a frequency tracker
  (an adaptive notch or PLL) running on the boom mic, which `TACH1` steers. A
  `TACH1` that disagrees with the tracker is also a plausibility check, and
  mutes the anti-noise (section 7).
- **Geared engines have two families of tones.** On a Rotax 912 (gear ratio
  2.43), the prop tones follow `PROP1` (or `TACH1`/2.43) and the firing tones
  follow `TACH1`, and the two sets do not share a low common multiple. On a
  direct-drive engine every tone is a multiple of half the shaft rate. A
  four-stroke fires each cylinder once every two revolutions, so half-orders
  are present. Configure the gear ratio, or read `PROP1` where one is present.
- **Open loop cannot promise "never adds noise".** Without a sensor in the cup,
  nothing measures the result. A cap on the anti-noise level bounds how much a
  wrong anti-noise can add. It cannot detect the addition, so the pilot's ear is
  the detector. Only option (b) can meet the item's "never adds noise" by
  measurement (section 7). This is the one place where the lead option and the
  item's safety line conflict, and it is Bill's call (section 10).

## 1. The noise

- **Where it is.** Piston singles run at about 80 to 100 dB(A) in the cabin, and
  up to 110 dB in some (search summary of the NTSB and ERAU sources in section
  12). The noise comes from the propeller, the engine, the exhaust and the
  airflow, filtered by the cabin's response. The propeller tone is strongest at
  the blade-passage frequency (BPF = RPM / 60 x blades), and each higher harmonic
  is 5 to 10 dB weaker (Smith 1989, quoted in NTSB ERA16FA161). At 2700 RPM a
  two-blade prop puts its BPF at 90 Hz. The Lightspeed/AvWeb ANR tutorial (1998)
  puts the prop tones at 80 to 90 Hz for two blades and 120 to 130 Hz for three,
  and says a cockpit carries 25 to 30 dB more noise at 100 Hz than at 1 kHz.
- **Engine tones fall on the same frequencies.** Firing frequency is
  RPM / 120 x cylinders. A direct-drive 4-cylinder with a two-blade prop puts
  firing and BPF both at RPM / 30. A 6-cylinder with a three-blade prop puts both
  at RPM / 20. So the strongest prop and exhaust tones sit on one set of
  harmonics, which is good news for a tonal canceller.
- **Why the tones dominate what the pilot hears.** A passive cup takes 15 to
  20 dB off at 100 Hz and 30 to 40 dB at 1 kHz (section 3.2). The low-frequency
  excess at the ear is therefore larger than in the cabin.
- **What is not settled.** The published sources found for this study do not
  give a measured split between tonal and broadband energy in a light piston
  single, at the ear under a headset. The recording in section 9 measures it. The
  size of the benefit depends on it: if tones carry most of the energy below
  500 Hz, taking 15 dB off the first three harmonics takes most of that off the
  low-frequency level. If broadband dominates, a tonal canceller only removes the
  hum.

## 2. How it is done today

- **ANR headsets** (Bose, Lightspeed, David Clark) use an analog or hybrid
  feedback loop in each cup. A mic in front of the speaker drives a loop with
  microsecond-scale delay. Measured active attenuation peaks at 15 to 22 dB
  between 100 and 250 Hz (DTIC evaluation of four circumaural devices), and is
  small above 500 Hz. The Lightspeed 20K peaked near 110 Hz and a Bose near
  180 Hz (AvWeb).
- **Tonal cancellation in a box on the cord is prior art.** US 6,278,786 (Telex,
  filed 1998, expired 2018) adds digital adaptive tonal cancellation to an analog
  feedback headset. Its electronics sit in a control unit on the cord, and it
  regenerates its reference from the in-cup error signal. It reports tonal peaks
  reduced by more than 20 dB, against 10 to 15 dB up to 500 Hz for the analog
  loop alone. That is option (b)/(c), shipped and now free to use.
- **Cabin ANC in turboprops.** Ultra Electronics UltraQuiet (Saab 340 retrofit;
  standard on the 1998 King Air 350) uses arrays of mics and speakers, referenced
  to the propeller tones. It brought the King Air 350 cabin to just under
  80 dB(A), up to 10 dB lower. That is option (d), recorded here only.
- **Open-source building blocks** (licences checked with `gh api` on 2026-12-04):
  `psykulsk/RpiANC` (MIT, FxLMS on a Raspberry Pi), `iancraz/ANC-Implementation`
  (MIT, narrowband and broadband feedforward simulations in Python), `fhchl/adafilt`
  (MIT, adaptive filters for ANC prototyping), `matousc89/padasip` (MIT),
  `LCAV/pyroomacoustics` (MIT, includes LMS/NLMS/RLS). `markostam/active-noise-cancellation`
  (FxLMS, FuLMS, NLMS in MATLAB and C) has **no licence**, so it is all rights
  reserved: read it, do not copy it. The algorithms themselves are textbook
  (Kuo and Morgan, *Active Noise Control Systems*, 1996; Elliott, *Signal
  Processing for Active Control*, 2001). A narrowband canceller is a few hundred
  lines, and needs no library.

## 3. Option (a) in detail: the boom mic as the reference, no headset change

### 3.1 The reference

**The wavelength argument holds.** The boom mic sits 3 to 8 cm from the cup. The
wavelengths are 4.3 m at 80 Hz, 2.7 m at 125 Hz and 1.4 m at 250 Hz. Even for a
wave travelling straight from the mic to the cup, 5 cm is a phase shift of 4 deg
at 80 Hz, 7 deg at 125 Hz and 13 deg at 250 Hz. Head diffraction is small at
these frequencies: ka for a 9 cm head is 0.4 at 250 Hz. So the field at the mic
and the field at the cup are close, and a fixed correction covers what
difference there is. The correction holds less well at the 3rd and 4th harmonics.

**The mic is the hard part.** Aviation boom mics (the M-55 and its kind) are
*noise-cancelling* electrets: first-order pressure-gradient capsules. A gradient
capsule responds to the pressure *difference* across it, not the pressure. Two
consequences follow.

- **Far-field rejection.** In a plane wave, a gradient capsule that is flat at
  mid-band falls 6 dB per octave below about 1 kHz. Against its own 1 kHz
  sensitivity it is 22 dB down at 80 Hz, 18 dB at 125 Hz and 12 dB at 250 Hz.
  Published boom-mic responses start at about 100 Hz, so there is some further
  roll-off at the BPF.
- **That rejection cannot simply be inverted.** A cabin is a small room. Its
  first length mode is at 343 / (2 x length): 86 to 114 Hz for a two-seat cabin
  1.5 to 2 m long, and 43 to 49 Hz for a 3.5 to 4 m six-seat cabin. Near or below
  its first modes the pressure is almost uniform, so the gradient is small, and
  the gradient's phase is about 90 deg from the pressure. The gradient's size
  also depends on where the mic sits in the mode shape. A real capsule also has
  some pressure response, from imbalance between its two ports, and that differs
  from unit to unit. So the boom mic's output at a harmonic is not a calibrated
  pressure. It is, for a given seat, harmonic and boom position, some fixed
  complex multiple of the pressure. Calibration by ear (3.3) absorbs that
  multiple. The open question is whether it *stays* fixed: when the pilot moves
  the boom, turns their head, or changes power so that the mix of prop, exhaust
  and structure-borne noise shifts. The model in this brief takes that drift as
  an input (0.5 dB / 3 deg, or 1.5 dB / 10 deg). The recording in section 9
  measures it.

**Reference SNR per harmonic.** The table below is computed by
`docs/anr1-evidence/anr_model.py`, with its assumptions stated there and in its
README. The BPF tone is taken as 102 dB SPL at the head, each harmonic 7 dB
lower. The capsule is a plane-wave gradient with a 100 Hz roll-off, electrical
noise is 10 dB SPL in 1 Hz, and the canceller estimates each tone in a 1 Hz band.

| Harmonic | Freq. | Tone at head | Gradient | Roll-off | SNR in 1 Hz |
|---|---|---|---|---|---|
| 1 (BPF) | 125 Hz | 102 dB | -18.1 dB | -1.5 dB | 72 dB |
| 2 | 250 Hz | 95 dB | -12.0 dB | -0.1 dB | 73 dB |
| 3 | 375 Hz | 88 dB | -8.5 dB | 0 dB | 70 dB |
| 4 | 500 Hz | 81 dB | -6.0 dB | 0 dB | 65 dB |

A modal cabin can lower the pickup by another 10 to 20 dB, and the tone levels
are assumptions, but the margin is large. Electrical SNR is not what limits (a).
Cabin broadband noise reaches the boom mic through the same gradient response as
the tones, so the boom mic keeps the ratio between them that exists at the head.
That ratio is the measurement in section 9.

**Take the signal before the squelch.** The VOX gate (`AUDSQL`, AUD0) closes the
mic most of the time, and the canceller needs the reference all the time. So the
ANR tap sits after the ADC, before the gate, and the ICOM1 mic preamp must not
high-pass the signal below the ADC. Today's intercoms do roll off low frequencies
there. Any high-pass belongs in the digital speech path, after the tap.

**Keep speech out.**

- **The output contains no speech.** The anti-noise is synthesized: a sum of
  sinusoids at the tracked harmonic frequencies, with a gain and phase for each.
  Nothing from the mic is passed through to the headset.
- **Speech can only bias the estimates.** Each harmonic's amplitude and phase is
  estimated in a band about 1 Hz wide, centred on the tracked frequency, with a
  time constant of about a second. A male voice's fundamental (85 to 180 Hz)
  overlaps the BPF, but it glides through any given 1 Hz bin in a few tens of
  milliseconds.
- **Hold the estimates while the station talks.** The VOX detector that already
  opens the station's mic is the voice-activity detector. While it is open, the
  canceller holds its last estimates. The tones are steady over the length of a
  sentence, so holding is harmless.

### 3.2 The model: what a per-headset profile has to carry

A lumped model of one ear cup is in `docs/anr1-evidence/anr_model.py`. It has the
cup cavity, the cup moving on its cushion, a slit leak under the cushion, and the
speaker as a volume source. It makes one point that shapes the whole option:

> The anti-noise drive that cancels the tone exactly is **U = -P_out / Z_p**,
> where Z_p is the path impedance from outside to inside: the cup on its cushion,
> in parallel with the leak. The cavity volume drops out.

So an open-loop canceller has to know Z_p at each harmonic, in magnitude and
phase. Z_p is partly the headset model (cup mass, cushion stiffness, speaker
sensitivity) and partly **this fit, today** (the leak, the clamping force, the
head under it). The profile carries the first part. Nothing carries the second
part in open loop except a calibration made after the headset is on.

**What a profile holds.** For each headset model: the speaker's sensitivity in
the cup (Pa per volt) at 50 to 500 Hz, in magnitude and phase; the passive
transfer (inside over outside) at nominal fit, in magnitude and phase; whether
the model has a volume knob on the cup, and whether it is an ANR headset (in
which case intercom ANR defaults off). The configurator chooses the profile per
station. That is the AUD3 follow-on, drafted in section 10.

**How a profile is measured.**

- **Published specs are not enough.** ANSI S3.19 and S12.6 data start at
  125 Hz, and EN 352 data at 63 Hz. Both give magnitude only, with no phase.
  Speaker sensitivity is published at 1 kHz.
- **What the profile needs is a fixture measurement.** A head-and-torso
  simulator (an IEC 60318-7 HATS, or a KEMAR) is the reference. A builder-grade
  substitute is a flat plate, or a foam head, with a measurement mic at the ear
  position, inside a sealed box with a woofer, plus a second mic outside the cup.
  Measure speaker-to-ear-mic, and outside-to-inside, with a sine sweep. That is
  about a $150 rig (a measurement mic, a small amplifier and a USB interface) and
  half an hour per headset model.
- **A profile is a starting point.** Its job is to give calibration by ear a
  sensible start, and to set the anti-noise cap. It is not what makes (a) cancel.

**What fit spread costs, in dB.** The model's cushion stiffness, slit leak and
cup mass were chosen to reproduce published data:

- a good cup's low-frequency attenuation (3M Peltor Optime III, EN 352:
  20.8 dB +/- 3.1 at 63 Hz, 17.4 dB +/- 2.1 at 125 Hz);
- the loss from a wide spectacle temple under the cushion (9 to 14 dB at low
  frequencies, in the studies collected in section 12).

The model gives 18.5 dB with a 2.4 dB SD at 63 Hz, and 16.7 dB with a 2.5 dB SD
at 125 Hz, for a good seal. With glasses it gives 10.3 dB at 63 Hz. Its glasses
loss at 125 Hz (about 1 dB) is smaller than the published figures, which makes
the model *optimistic* for option (a). The Optime III is an industrial earmuff.
Aviation passive headsets attenuate less, which changes the drone's level but not
the fit-spread argument.

![Modelled cup vs published data](anr1-evidence/passive_model_check.png)

*The modelled cup against the EN 352 Optime III points. The bands are the 10th
to 90th percentile over sampled fits.*

**The error budget.** Cancelling a tone takes the anti-noise's level and phase
both close to exact. The surface below holds for any canceller, independent of
the model:

| Level error alone | Reduction | Phase error alone | Reduction |
|---|---|---|---|
| 0.5 dB | 24.5 dB | 3 deg | 25.6 dB |
| 1 dB | 18.3 dB | 6 deg | 19.6 dB |
| 2 dB | 11.7 dB | 10 deg | 15.2 dB |
| 3 dB | 7.7 dB | 20 deg | 9.2 dB |
| 6 dB | 0 dB | 60 deg | 0 dB |

Past 6 dB of level error (too loud), or past 60 deg of phase error, the
anti-noise **adds** noise. At 180 deg it adds up to 6 dB.

![Error budget](anr1-evidence/error_budget.png)

*Tone reduction against level and phase error of the anti-noise. Below the 0 dB
contour the anti-noise makes the tone louder.*

### 3.3 Without an error signal: calibration by ear, and the safeguards

**The method, for Bill to judge.** It is a null search: two controls per harmonic,
tuned by ear at steady RPM.

1. Level at cruise, with the RPM steady. A constant-speed prop holds it. With a
   fixed-pitch prop, hold the airspeed and the throttle. Seat the headset the
   way it will be worn, with glasses on if you wear them. Do not touch the cup's
   volume knob afterwards.
2. Choose harmonic 1 on the station's ANR page. The canceller plays it at the
   profile's starting gain, capped (below).
3. Turn **PHASE** slowly through a full turn. The drone gets louder (up to 6 dB
   if the gain is near right) and then quieter. Stop at the quietest point.
4. Turn **GAIN** to the quietest point. Then go back and touch up phase, and then
   gain, once more. Near the null the two errors are nearly independent (the
   contours above are ellipses on the axes), so two passes converge.
5. Repeat for harmonics 2 and 3. Store the result per station.

**What the model says it buys.** Calibration by ear removes the profile error
and the fit, as they were at the moment of tuning. What is left after that:

| At 125 Hz | Median | Worst 10 % | Re-seats that add noise |
|---|---|---|---|
| Same fit, reference steady to 0.5 dB / 3 deg | 23.8 dB | 18.5 dB | 0 % |
| Same fit, reference steady to 1.5 dB / 10 deg | 13.8 dB | 8.4 dB | 0 % |
| Re-seated (good seal both times) | 8.6 dB | 0.5 dB | 8.8 % |
| Tuned without glasses, flown with them | 2.0 dB | -2.6 dB | 26.8 % |
| Re-seated, cup volume knob moved +6 dB | 0 dB | -8.2 dB | 50 % |

At 80 Hz a re-seat leaves 9.9 dB median (7 % add noise), and the glasses case
leaves -0.6 dB. At 250 Hz a re-seat leaves 11.5 dB. All rows assume the by-ear
null was perfect at the moment of tuning. How deep a human actually tunes a null,
against other tones and broadband noise, is a second unknown that the prototype
measures (its in-cup mic acts as the judge, section 10).

![Open-loop reduction after calibration by ear](anr1-evidence/open_loop_cdf_125hz.png)

*Each curve is 20,000 trials of the model at 125 Hz. Read across at 0.5 for the
median, and left of the dashed line for the trials where the anti-noise adds
noise.*

**What follows for the procedure:**

- **Tune each time the headset goes on.** "Restore last calibration" is a
  starting point, not a result. Re-tune after any re-seat, glasses change or knob
  move.
- **The headset's own volume knob must stay where it was.** The anti-noise
  passes through it, so a 6 dB turn moves the anti-noise 6 dB. A profile flag
  warns of headsets that have a knob on the cup. That covers most GA headsets.
- **Passenger stations have no controls.** AUD0 puts every control on the two
  Tessera heads, and neither head is tied to a station (epic ruling 4). A
  passenger cannot tune their own null, and a passenger station left on the
  profile alone is worse off than the "re-seated" row. Recommend: intercom ANR
  at passenger stations only with option (b).

**Open-loop safeguards** (requirements in section 7):

- a per-station switch, off at power-up;
- a hardware cap on the anti-noise level, and a hardware low-pass on the
  anti-noise path;
- each harmonic's gain and phase tunable and stored per station;
- automatic mute on any internal fault, and a hold during voice and RPM
  transients.

None of these can tell that a correctly running canceller is adding noise.

### 3.4 Latency

A broadband feedback loop has to act within tens of microseconds, because it
cancels noise it cannot predict. A steady tone is predictable, and that changes
the requirement:

- **A constant delay is just a phase shift.** It is absorbed by the per-harmonic
  phase, or computed exactly as 2 pi f tau from the tracked frequency, so it
  stays right as the RPM changes.
- **What is left is the change during the delay.** If the frequency is changing
  at a rate f', the residual phase error is about pi f' tau^2. At 10 Hz/s (a brisk
  throttle movement, at the 3rd harmonic) and tau = 20 ms, that is 0.7 deg, which
  is negligible.
- **Delay jitter is what matters.** Keeping 5 deg at 250 Hz needs the delay held
  to within about 55 us.

So **latency does not rule out the Pi**: a single I2S codec, with the ADC and DAC
on one clock and a fixed period, has constant delay. What rules out Linux on the
Pi is robustness. One dropped or added ALSA period (256 frames at 48 kHz) is a
240 deg jump at 125 Hz, which puts the anti-noise close to *in phase* with the
drone until the tracker relocks. A dedicated DSP or microcontroller with a fixed
sample clock cannot drop a period. That, plus the fail-silent requirements and
the item's architecture line, keeps ANR on a modest DSP next to the converters.
The ANR's compute is trivial for any DSP: 8 stations x 4 harmonics, an
oscillator and two adaptive weights each.

## 4. The options

| | (a) Boom mic, open loop | (b) Cup error mic, adaptive | (c) Feedback + feedforward per cup | (d) Cabin speakers |
|---|---|---|---|---|
| **Tone reduction** | 14 to 24 dB while the fit is unchanged; about 9 to 12 dB median after a re-seat, about 1 re-seat in 10 louder; about 0 with a glasses or knob change (model, 3.3) | 20 dB or more on tonal peaks (Telex US 6,278,786). Re-seating, glasses and knob changes are tracked: the loop converges at every modelled fit, worst profile phase error 37 deg at 80 Hz, against a 90 deg limit | Broadband 15 to 22 dB peak at 100 to 250 Hz, as ANR headsets (DTIC), plus the tonal gain of (b) | Up to 10 dB in a turboprop cabin (King Air 350); negligible at the ear under a headset |
| **Broadband** | none | none | yes, below about 500 Hz | some |
| **Latency tolerance** | ms-scale constant delay is fine; jitter under about 50 us | as (a) | feedback loop delay in the tens of us: a low-latency ANC codec (ADAU1787: 5 us analog in to out) per ear | as (a) |
| **Headset change** | none (leave the cup's volume knob alone) | one electret capsule per cup and a new cord or a third plug (section 6) | as (b), plus a loop tuned for each headset model | none |
| **Parts per station** | about $5: an anti-noise level cap and a fail-safe mute, if ICOM1's DSP and station channel carry it | about $10 to $20 per headset, plus one LF ADC channel per ear at the panel | two ANC codecs (one per ear), plus (b) | many mics and speakers per cabin |
| **Can it know it is adding noise?** | no: the pilot's ear is the detector | yes: it measures the residual | yes | yes |
| **Verdict** | build first, on the bench | provision now; the likely product | no: per-model loop tuning, and a howl if it is wrong | record only |

Parts costs are order-of-magnitude estimates for comparing the options. ICOM1
owns the bill of materials.

## 5. Hardware for 8 stations

- **Channels.** Each station already needs a mic input and a headset output
  (stereo, or mono) for the intercom. Option (a) needs **no new converters**, only
  a mic path that keeps the low frequencies up to the ADC, and an output stage
  that reproduces 50 to 500 Hz at full level. Option (b) adds two low-frequency
  inputs per station: 16 at 8 stations. Low-frequency, low-bandwidth inputs can
  share TDM codecs (multi-channel audio codecs carry 4 to 8 ADC channels each),
  so the count is two to four extra codec packages for 8 stations.
- **DSP.** One SigmaDSP-class part (ADAU1452/1467 class), or a Cortex-M7 MCU, runs
  the narrowband ANC for all 8 stations alongside the mixing. Option (c) would
  instead need a low-latency ANC codec per ear (16), with the feedback loop local
  to each one.
- **Power.** On the order of 1 to 2 W for the DSP and codecs, beside the headset
  amplifiers the intercom needs anyway. That is not a separate breaker question.
  The anti-noise is a few milliwatts per cup at these levels.
- **Where it sits.** Inside the ICOM1 mixer, on the digital side of the failover
  relays. When the relays drop to the analog path (epic ruling 5), the DSP and
  its anti-noise are out of the path by construction.

## 6. The headset retrofit for option (b)

- **The work.** Open each cup and glue a 6 mm omni electret capsule beside the
  speaker grille, facing the ear canal. Run thin shielded wire down the cord.
  It takes basic soldering and about an hour per headset, and it voids the
  warranty. The cup's acoustics are unchanged, and the headset still works in
  any aircraft.
- **Use a separate plug, never the existing ones.** The GA mic plug (PJ-068) has
  ring = mic+, sleeve = mic-, and the **tip is the press-to-talk contact**, a
  holdover from hand mics. Some panels wire that tip to the PTT circuit. A
  headset that put an error mic on the tip would key the radio when plugged into
  such a panel. The PJ-055 phone plug uses all three of its contacts (left,
  right, ground). The LEMO 6-pin panel-power connector uses all six: power,
  ground, left, right, mic hi, mic lo.
- **Recommend: a small third plug,** a 3.5 mm TRS for the left and right error
  mics over a common ground, with bias supplied from the panel through resistors
  (the "plug-in power" scheme consumer electrets use). With it unplugged, the
  station runs option (a). With it plugged in, option (b). Sharing the boom mic
  conductor below 300 Hz was considered and rejected: option (a) needs that band
  of the boom mic, and the two signals would add.

## 7. Safety

### 7.1 Requirements (proposed; no IDs exist yet)

- **S1, off by default.** ANR is off at power-up, at every station. It is turned
  on per station, by request (AUD0's `AUDCMD`). On failover (`AUDMIXER` ANALOG),
  the anti-noise is absent by construction.
- **S2, hardware level cap.** After the DAC, the anti-noise passes through a
  fixed analog limiter and a low-pass (second order, about 500 Hz) before it is
  summed. The cap is set so that the largest possible anti-noise in the cup is no
  more than the loudest tone it cancels, plus 3 dB. A software fault then cannot
  produce a loud tone, or anything in the speech band.
- **S3, a separate summing input.** The anti-noise is summed *after* the station
  volume (`AUDhVOL`), as AUD0 already does for alerts (2.6). The volume control
  then neither detunes it nor carries it, and no fault on the anti-noise path can
  attenuate COM, intercom or alert audio.
- **S4, mute on fault, hold on transient.** The anti-noise ramps to mute within
  about 50 ms on any of these: the DSP watchdog; `TACH1` old or missing; `TACH1`
  disagreeing with the tracked frequency by more than a set margin; the tracker
  losing lock; clipping; a converter overrun. It holds (keeps the last estimates
  and keeps playing) while the station's VOX is open, and fades out while the RPM
  slews faster than the tracker follows.
- **S5, the mute is hardware and fails safe.** It is an analog switch that is
  open when unpowered, or when the DSP's heartbeat stops, in the same spirit as
  the failover relays.
- **S6, a residual check (option (b) only).** With anti-noise on, the cup mic
  measures each tone. If a tone is louder than the canceller's estimate of it
  with anti-noise off (estimated during a brief off-gap, or from the boom-mic
  ratio), it mutes that station and reports a fault. This is the only
  requirement that meets "never adds noise" by measurement.
- **S7, state on the bus.** The mixer reports each station's ANR state, and the
  display shows it (section 8). An ANR fault is advisory: ANR is a comfort
  function.

### 7.2 FHA rows (proposed, for Safety and Compliance)

In the shape and terms of `docs/safety/fha_avionics_stack.md` section 3.2. The
severities are proposals. AC 23.1309-1E Appendix 1 has no row for a comfort
function.

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| ANR-1 | Intercom active noise reduction (planned: ANR1 study; not built) | L | Min (proposed) | DSP, codec or firmware fault; `TACH1` lost; failover to the analog path; the station switch off. The headset reverts to passive attenuation, 10 to 20 dB louder at the tones: noticeable, more fatiguing, and the way most GA flying is done today | S1, S4, S5 (a fault mutes, so the loss is silent and obvious); S7 (state shown) | Not built. Severity for Safety and Compliance |
| ANR-2 | Intercom active noise reduction | M (anti-noise wrong, adds noise) | Min (proposed) | Option (a): a re-seat, glasses or a cup volume-knob move after calibration detunes the anti-noise. The model puts a re-seat louder about 1 time in 10. With the knob turned up 6 dB, half of re-seats are louder, and the worst tenth by 8 dB or more at a tone. Any option: a wrong profile; tones tracked on the wrong harmonic | S2 (the cap bounds the addition); S1 and the per-station switch; S6 detects and mutes it (option (b) only) | Option (a) has no detector: the pilot's ear decides. A louder drone is obvious, not misleading, but it can raise COM volume demand. Severity for Safety and Compliance |
| ANR-3 | Intercom active noise reduction | M (fault injects signal) | Maj without S2 and S5; Min with them (proposed) | A DSP fault, a numeric overflow or an unstable loop (option (c) especially) drives a loud tone or an oscillation into the crew headsets. It can mask ATC and alert tones (CAS-8, AUD-3) at a critical phase | S2 (hardware cap and low-pass: a fault cannot exceed the cap or reach the speech band); S5 (a fail-safe mute on lost heartbeat); S3 (COM and alerts are summed independently and never attenuated); the failover relays (ruling 5) | The cap's setting is an installation measurement (as the AUD0 alert floor). Severity for Safety and Compliance |

## 8. What this asks of ICOM1, AUD0/AUD1 and AUD3

**ICOM1 (pyEfis#701, board AER-7316):**

- No analog high-pass ahead of the mic ADC. Speech filtering is digital, after
  the ANR tap and before the VOX gate.
- An output stage that reproduces 50 to 500 Hz at full level into 150 to 600 ohm
  headsets.
- A summing input per station for the anti-noise, after the station volume,
  behind a hardware cap, low-pass and fail-safe mute (S2, S3, S5).
- Provision for option (b): one low-frequency input per ear, on a 3.5 mm TRS
  jack per station, with bias.
- The DSP on a fixed sample clock shared by the ADCs and DACs, with headroom for
  narrowband ANC on 8 stations.
- `TACH1` (and `PROP1`, or a configured gear ratio) delivered to the mixer by
  the provider.

**AUD0/AUD1 (fix-gateway#391/#392; brief in PR fix-gateway#395).** These are
proposals for the key block. Engine state goes on the bus, so the mixer reports
what it is doing, and no display works it out.

| Key | Type | Writer | Request |
|---|---|---|---|
| `AUDhANR` | bool, initial false | `audio` | `ANR s on` / `ANR s off` |
| `AUDhANRS` | int, enum: 0 OFF, 1 ACTIVE, 2 HOLD, 3 FAULT, 4 NOT CALIBRATED, 5 NO REFERENCE (`TACH1` absent) | mixer provider | none |

Calibration (the gain and phase per harmonic, per station) is mixer state, set
through `AUDCMD` verbs (`ANRCAL s k gain phase`) and read back. It is not one
key per value: 8 stations x 4 harmonics x 2 would add 64 keys for a setup
procedure.

**AUD3 (makerplane-data#294).** A headset-model list per station (the profile in
3.2), with "ANR headset: intercom ANR off" and "volume knob on cup" flags.

## 9. The measurement Bill is asked to approve

**One recording session in Bill's airplane.** It needs four synchronous channels
on a portable multitrack recorder:

1. the boom mic, from a Y-tap at the headset plug (pre-squelch by definition);
2. a miniature omni electret (lavalier type) taped inside one cup at the ear
   canal entrance, with its lead under the cushion at the same spot as a
   glasses temple would be;
3. a small omni at head height in the cabin (the cabin reference);
4. a tach signal (the engine monitor's tach pickup, or an optical prop sensor on
   the ground run).

The sequence: a ground run-up at three RPMs, then climb, cruise at two power
settings, and a descent. In cruise, record: head still, head turned, the boom
moved, the headset re-seated five times, and glasses on and off.

The analysis is a script, `tools/anr_recording_analysis.py` (ANR2, section 10;
the run sheet and segment file are in `docs/anr2-evidence/README.md`). It
extracts each harmonic's phasor on all channels, locked to the tach, and gives:

- the boom-to-ear ratio's spread per harmonic across those conditions, which is
  the model's "reference drift" input;
- the re-seat spread, which is the model's fit term;
- the tonal versus broadband split at the ear.

Those three numbers turn the predictions in 3.3 into measurements, before any
hardware is built. It is about an hour of flying plus $100 to $200 of mics and
cables, if a recorder is to hand.

## 10. BACKLOG drafts

Drafted into `makerplane/BACKLOG.md` (maos-workspace e096a9a) as `needs-Bill`
rows, ANR2 to ANR5, with this brief as their source:

- **ANR2**, the recording and its analysis (section 9). pyEfis `tools/` and
  `docs/`. Size M.
- **ANR3**, option (a) on a bench prototype. One station on a dev board, with a
  headset on a fixture, a judge mic in the cup, and recorded cabin noise played
  through a woofer. It has the `TACH1`-seeded tracker, the synthesized
  harmonics, two by-ear controls per harmonic, the hardware cap and the mute. It
  measures what by-ear tuning achieves, and what a re-seat costs. Size M.
- **ANR4**, option (b) on the same prototype. The error mic is in the cup,
  running narrowband FxLMS with the residual check (S6). A side-by-side against
  ANR3 over the same re-seats. Size M.
- **ANR5**, the ANR keys in AUD1 and the headset-profile list in AUD3. After ANR3
  shows a gain worth shipping. Two repos, size M.

## 11. Not covered

- A measured spectrum from a MakerPlane-class aircraft (section 9 gets one).
- Hearing-conservation numbers: the A-weighted dose change from removing
  low-frequency tones is smaller than the unweighted change. ANR's main benefits
  are fatigue and speech masking, which allows lower COM volume. Neither is
  quantified here.
- The psychoacoustics of tuning a null by ear among several tones. The prototype
  measures it.
- Interaction with an ANR headset's own loop. Recommend: intercom ANR off for
  ANR headsets, by profile.
- Certification: none. This is an Experimental Amateur-Built comfort feature.

## 12. Sources

- NTSB, *Sound Spectrum Study, ERA16FA161* (C. Babcock, 2016-10-17): BPF definition;
  "the strongest at the fundamental blade passage frequency (BPF) with higher
  harmonics decaying by 5-10 decibels", citing M. Smith, *Aircraft Noise*,
  Cambridge University Press, 1989; 90 Hz BPF at 2700 RPM for a two-blade prop.
  https://data.ntsb.gov/Docket/Document/docBLOB?ID=40460095&FileExtension=.PDF&FileName=Sound+Spectrum+Study-Master.PDF
- *ANR 101: A Tutorial on Active Noise Reduction Headsets*, Sections 2 and 3
  (AvWeb with Lightspeed, 1998-12-08): prop tones at 80 to 90 Hz for two blades
  and 120 to 130 Hz for three; 25 to 30 dB more noise at 100 Hz than at 1 kHz.
  https://avweb.com/?p=118515
- Cabin levels of 80 to 110 dB in piston aircraft: the search summary of the NASA
  *Interior Noise in General Aviation* (NTRS 19770027014, a scanned PDF with no
  text layer, not read in full) and an ERAU Daytona Beach thesis (fetch refused).
  Treat as a range, not a measurement.
- 3M Peltor Optime III H540A, EN 352 attenuation data (63 Hz: 20.8 +/- 3.1 dB;
  125 Hz: 17.4 +/- 2.1 dB), via the 3M technical data sheet.
  https://multimedia.3m.com/mws/media/2237254O/3m-anz-2022-tech-data-sheet-3m-peltor-optime-iii-series-earmuffs.pdf
- Spectacles under earmuff cushions: a 6 mm temple drops attenuation by 9 to
  12 dB; up to 14 dB in the low frequencies; 2 mm or thinner has no significant
  effect. Offshore Norge, *Real-world attenuation of muff-type hearing
  protectors: the effect of spectacles*; Honeywell, *SoundSource: earmuffs and
  eyewear*.
  https://offshorenorge.no/globalassets/dokumenter/drift/stoyprosjekt/artikler-og-rapporter/real-world-attenuation-of-muff-type-hearing-protectors-the-effect-of-spectacles.pdf
- NATO RTO-EN-HFM-111, *Personal Hearing Protection including Active Noise
  Reduction*, chapter 2: earmuffs give about 10 dB from 20 to 100 Hz.
  https://www.sto.nato.int/publications/STO%20Educational%20Notes/RTO-EN-HFM-111/EN-HFM-111-02.pdf
- DTIC evaluations of ANR in the HGU-56/P helmet (ADB222028, ADB220453): maximum
  active attenuation 15 to 22 dB, at 100 to 250 Hz, in four circumaural devices.
- AvWeb, *LightSPEED 20K Active Noise Reduction Headset*: about 20 dB maximum
  active reduction, near 110 Hz; the Bose near 180 Hz. https://avweb.com/?p=117684
- US 6,278,786 B1, *Active noise cancellation aircraft headset system* (Telex,
  filed 1998-07-29, expired 2018): hybrid analog plus adaptive digital tonal
  cancellation in an external unit; tonal peaks reduced by over 20 dB.
  https://patents.google.com/patent/US6278786B1/en
- Aviation Week, *Active Noise Control Now Standard in the King Air 350*; AOPA
  Pilot, *Calming the Cacophonous Cabin* (1998-06); Flight Global, *Quiet cabin
  retrofit for Saab 340s*.
- Analog Devices ADAU1787 product page: FastDSP, 5 us analog-in to analog-out
  group delay at 768 kHz, aimed at noise-cancelling headsets.
  https://www.analog.com/en/products/adau1787.html
- Bose 6-pin LEMO installation data (pin 1 power 7 to 32 V DC, 2 ground, 3 left,
  4 right, 5 mic hi, 6 mic lo), via the Bose install-kit pages and Van's Air
  Force forum thread 192595.
- PJ-068 contacts (tip PTT, ring mic+, sleeve mic-): PPRuNe Tech Log thread
  507910. Check against the panel's own wiring before relying on it.
- S. M. Kuo and D. R. Morgan, *Active Noise Control Systems: Algorithms and DSP
  Implementations*, Wiley, 1996. S. J. Elliott, *Signal Processing for Active
  Control*, Academic Press, 2001. Both are textbooks: the FxLMS and narrowband
  methods, and the 90 deg secondary-path phase condition.
- Repositories and licences: `gh api repos/<owner>/<repo>`, 2026-12-04.
- fix-gateway `dev`, `src/fixgw/config/database/engine.yaml` (`TACHe`, `PROPe`),
  read 2026-12-04. AUD0 brief: fix-gateway PR #395, `doc/audio_panel_keys.md`.
