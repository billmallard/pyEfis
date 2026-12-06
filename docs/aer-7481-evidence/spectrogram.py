"""Draw the spectrogram of chime_then_caution.wav (AER-7481): the rising
power-up chime, then the falling caution, as the player writes them.
python3 spectrogram.py <dir>"""
import sys, wave
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

d = sys.argv[1] if len(sys.argv) > 1 else "."
with wave.open(d + "/chime_then_caution.wav") as w:
    rate = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2") / 32768.0
# A floor under digital silence, so it plots black rather than blank.
x = x + np.random.default_rng(0).normal(0, 1e-6, x.size)
fig, ax = plt.subplots(figsize=(10, 4), dpi=110)
ax.specgram(x, NFFT=1024, Fs=rate, noverlap=768, cmap="magma", vmin=-110)
ax.set_ylim(0, 3000)
ax.set_xlim(0, 3.5)
ax.set_xlabel("seconds")
ax.set_ylabel("Hz")
for t, y, label in [(0.0, 2900, "power-up chime: 784, 988, 1175 Hz, rising"),
                    (2.0, 2900, "caution, for comparison:\n1100 then 880 Hz, "
                                "falling")]:
    ax.axvline(t, color="cyan", lw=1, ls="--")
    ax.text(t + 0.05, y, label, color="cyan", fontsize=9, va="top")
ax.set_title("chime_then_caution.wav: the bytes the player writes")
fig.tight_layout()
fig.savefig(d + "/chime_spectrogram.png")
