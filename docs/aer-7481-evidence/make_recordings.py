"""Write the power-up chime recordings from the shipped player (AER-7481).

    PYTHONPATH=src python3 docs/aer-7481-evidence/make_recordings.py docs/aer-7481-evidence

Every file is what the player writes to the audio device, byte for byte: the
scheduler's chunks, at the default volume, 48 kHz 16-bit mono, with the chime
queued the way TonePlayer queues it at start.
"""
import os
import sys
import wave

from pyefis.instruments.cas import aural, tones as tn

CHUNK_S = tn.CHUNK_FRAMES / float(tn.RATE)

#: (file, [(active tone set, seconds)], what it shows)
SCRIPTS = [
    ("chime.wav", [(set(), 1.5)], "the power-up chime alone"),
    ("chime_then_caution.wav", [(set(), 2.0), ({tn.CAUTION}, 5.0),
                                (set(), 0.5)],
     "the chime, then a caution for comparison"),
    ("caution_at_start.wav", [({tn.CAUTION}, 5.5), (set(), 1.5)],
     "a caution standing at start holds the chime; it plays when the "
     "caution is acknowledged"),
]


class Tape:
    def __init__(self):
        self.data = bytearray()
        self.is_open = True

    def open(self):
        return True

    def write(self, b):
        self.data += b
        return True

    def flush(self):
        pass

    def close(self):
        pass


def record(script):
    tape = Tape()
    p = aural.AuralPlayer(tape, volume=aural.DEFAULT_VOLUME)
    p.chime()
    for active, secs in script:
        p.set_active(active)
        for _ in range(int(round(secs / CHUNK_S))):
            if p.step() is None:
                tape.write(b"\0" * (2 * tn.CHUNK_FRAMES))
    return bytes(tape.data)


def main(out):
    os.makedirs(out, exist_ok=True)
    for name, script, what in SCRIPTS:
        pcm = record(script)
        with wave.open(os.path.join(out, name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(tn.RATE)
            w.writeframes(pcm)
        print("{}: {:.1f} s, {}".format(name, len(pcm) / 2.0 / tn.RATE, what))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
