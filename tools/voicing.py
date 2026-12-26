"""Make a sound for a voicing scheme (River Voicing Glass, Maya Voicing Glass): an app's own tone, then a
voice saying what it was, in the form and at the levels the schemes' existing files have.

    python tools/voicing.py build TONE.wav VOICE.wav OUT.wav    join the two
    python tools/voicing.py check TONE.wav FINISHED.wav         say whether a finished file has that form

TONE.wav is the app's Glass sound from app-kit's sounds/ folder: 16-bit mono, 44.1 kHz. VOICE.wav is the voice
alone, 16-bit mono at any rate (Kokoro speaks at 24 kHz). Only the standard library is used.

Measured from the files already here, a finished file is 16-bit mono at 44.1 kHz, and holds:

1. the tone exactly as it is, at its own level;
2. 80 ms of silence;
3. the voice, brought to 44.1 kHz by linear interpolation, trimmed to 30 ms before it starts and 150 ms after
   it ends, with its peak at half of full scale;
4. a 5 ms fade in at the very start and out at the very end.
"""

from __future__ import annotations

import argparse
import struct
import sys
import wave
from pathlib import Path

RATE = 44100
GAP = 3528      # 80 ms
LEAD = 1323     # 30 ms kept before the voice starts
TAIL = 6615     # 150 ms kept after it ends
FADE = 220      # 5 ms
PEAK = 0.5
# Where the voice starts and ends: the first and last sample above this part of its peak. The existing files
# were trimmed at about this level (0.3% to 0.6% of the peak).
QUIET = 0.004


class Problem(Exception):
    """A file that can't be used, with the reason."""


def read(path: Path) -> tuple[list[int], int]:
    try:
        with wave.open(str(path), "rb") as w:
            if (w.getnchannels(), w.getsampwidth()) != (1, 2):
                raise Problem(f"{path}: must be 16-bit mono")
            count = w.getnframes()
            samples = list(struct.unpack(f"<{count}h", w.readframes(count)))
            rate = w.getframerate()
    except (OSError, EOFError, wave.Error, struct.error) as e:
        raise Problem(f"{path}: {e}") from e
    if not any(samples):
        raise Problem(f"{path}: is empty or silent")
    return samples, rate


def read_tone(path: Path) -> list[int]:
    samples, rate = read(path)
    if rate != RATE:
        raise Problem(f"{path}: the tone must be {RATE} Hz, as app-kit makes it")
    return samples


def resample(samples: list[int], rate: int) -> list[float]:
    if rate == RATE:
        return [float(v) for v in samples]
    out = []
    for n in range(max(1, (len(samples) - 1) * RATE // rate + 1)):
        whole, part = divmod(n * rate, RATE)
        after = samples[min(whole + 1, len(samples) - 1)]
        out.append(samples[whole] + (after - samples[whole]) * part / RATE)
    return out


def trim(voice: list[float]) -> list[float]:
    quiet = QUIET * max(abs(v) for v in voice)
    heard = [n for n, v in enumerate(voice) if abs(v) > quiet]
    return voice[max(0, heard[0] - LEAD):heard[-1] + 1 + TAIL]


def join(tone: list[int], voice: list[int], voice_rate: int) -> list[int]:
    """The finished file's samples."""
    spoken = trim(resample(voice, voice_rate))
    peak = max(abs(v) for v in spoken)
    mix = [v / 32768 for v in tone] + [0.0] * GAP + [v / peak * PEAK for v in spoken]
    for n in range(FADE):
        mix[n] *= n / (FADE - 1)
        mix[len(mix) - 1 - n] *= n / (FADE - 1)
    return [int(round(v * 32767)) for v in mix]


def write(path: Path, samples: list[int]) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def problems(tone: list[int], done: list[int]) -> list[str]:
    """What's different about a finished file from the form above; empty if nothing is."""
    found = []
    if len(done) <= len(tone) + GAP:
        return ["it's too short to hold the tone, the gap and a voice"]
    if any(abs(a - b) > 1 for a, b in zip(tone[FADE:], done[FADE:len(tone)])):
        found.append("it doesn't start with this tone, at its own level")
    if any(done[len(tone):len(tone) + GAP]):
        found.append("the 80 ms after the tone aren't silent")
    peak = max(abs(v) for v in done[len(tone) + GAP:])
    if abs(peak / 32767 - PEAK) > 0.001:
        found.append(f"the voice peaks at {peak / 32767:.3f}, not {PEAK}")
    if done[0] or done[-1]:
        found.append("it doesn't start and end at silence")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make or check a voicing scheme's sound.")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="join a tone and a voice into a finished file")
    for name in ("tone", "voice", "out"):
        build.add_argument(name, type=Path)
    check = commands.add_parser("check", help="say whether a finished file has the right form")
    for name in ("tone", "finished"):
        check.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        tone = read_tone(args.tone)
        if args.command == "build":
            done = join(tone, *read(args.voice))
            write(args.out, done)
            path = args.out
        else:
            path = args.finished
            done, rate = read(path)
            if rate != RATE:
                raise Problem(f"{path}: must be {RATE} Hz")
    except Problem as e:
        print(e, file=sys.stderr)
        return 1
    found = problems(tone, done)
    for problem in found:
        print(f"{path}: {problem}", file=sys.stderr)
    if not found:
        print(f"{path}: {len(done) / RATE:.2f} seconds, in the right form")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
