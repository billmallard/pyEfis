# AER-7656 / #766: ADF1 frequency entry waits for the confirming push

Beelink bench (X11), pyEfis staged at 5812f9c4 (`aer-7656/adf-own-preference`)
with `bench-deploy.sh --ref`, 2026-12-10, stock `radio_confirm: true`. The
RADIO screen was opened from the system menu (`SYSMENU` rising edge, then
Screens > RADIO).

The bench's active `preferences.yaml` is an edited copy (mtime 2026-09-12), so
pyEfis never replaces it and it had no `TEXT7`. For this capture the branch's
`TEXT7` block (copied from the `preferences.yaml.dist` it wrote) was appended to
it. The original was backed up with `cp -p` and restored afterwards, and the
bench was returned to `dev` with `--restore`.

- `radio_screen_adf_waiting_for_confirm.png`: the full frame (1920x1080). Every
  digit of 0209.5 has been pushed, and the ADF box (bottom centre, beside OFF)
  is still in edit, waiting for the confirming push. ADF1FREQ read 190.0 over
  netfix.
- `adf_entry_sequence_2x.png`: the ADF box, cropped and upscaled 2x
  (nearest-neighbour). Steps 1 and 2 look the same: nothing on screen marks the
  pending confirm except that the box is still in edit. ADF1FREQ shows the
  difference:
  - after 3a (no push), it is still 190.0;
  - after 3b (one more push), it is 209.5.

Input: `xdotool` on `DISPLAY=:0`, at the ADF box (875, 962):
- a left-click tap opens the entry;
- wheel-up (`click 4`) turns the knob one detent;
- the middle button (`click 2`) is the knob push.

The sequence (`seq2.sh` in the AER-7656 run):

    tap; push; up, push; push; up x9, push; up; push      # 0 2 0 9 . 5
    then either: wait 13 s           -> ADF1FREQ 190.0   (3a)
             or: push                -> ADF1FREQ 209.5   (3b)

ADF1FREQ was read with `@rADF1FREQ` on netfix (127.0.0.1:3490) and reset to
190.0 afterwards.
