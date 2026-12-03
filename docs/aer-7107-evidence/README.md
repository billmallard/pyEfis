# HSIO1 evidence: heading-up renders unchanged (AER-7107, pyEfis#687)

HSIO1 removes the HSI's `orientation` option and its arc paint path. The
heading-up rose must render exactly as before.

`render_heading_up.py` renders the HSI, heading-up, in all four readout layouts
(`top_panel`, `corners`, `split`, `none`), in seven data states (VOR CDI with
glideslope, GPS with both bearing pointers, the ADF on pointer 2, standard-rate
and capped turns, HEAD failed, CDI bad with GSI old), at two sizes (432 x 425,
the Pi 5 panel's HSI, and 300 x 300). That is 56 renders. It hashes each
image's raw pixels with SHA-256.

- `sha256_dev.txt`: the script run against `dev` at ee7b25dc.
- `sha256_branch.txt`: the same script against the HSIO1 branch.

The two files are identical: `diff sha256_dev.txt sha256_branch.txt` prints
nothing. The 56 hashes are all different from each other, so every state
draws something of its own.

`heading_up_sheet.png` shows four of the branch renders at 432 x 425, 1:1.

Regenerate (offscreen Qt; `HSI_FONT` points at a DejaVu TTF where DejaVu is
not installed, as in the sandbox these were made in):

```sh
git worktree add /tmp/dev-wt ee7b25dc
mkdir -p /tmp/dev-wt/docs/aer-7107-evidence
cp docs/aer-7107-evidence/render_heading_up.py /tmp/dev-wt/docs/aer-7107-evidence/
(cd /tmp/dev-wt && QT_QPA_PLATFORM=offscreen PYTHONPATH=src HSI_FONT=DejaVuSans.ttf \
    python3 docs/aer-7107-evidence/render_heading_up.py /tmp/before)
QT_QPA_PLATFORM=offscreen PYTHONPATH=src HSI_FONT=DejaVuSans.ttf \
    python3 docs/aer-7107-evidence/render_heading_up.py /tmp/after
diff /tmp/before/sha256.txt /tmp/after/sha256.txt && echo IDENTICAL
```

The hashes depend on the font and the Qt build, so compare two runs on the same
machine. Do not compare against the files here from another host.
