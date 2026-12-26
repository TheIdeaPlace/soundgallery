"""Tests for tools/voicing.py, which joins an app's tone and a voice for the voicing schemes."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import voicing  # noqa: E402


def tone(seconds: float = 0.1, level: int = 9830) -> list[int]:
    return [int(level * math.sin(2 * math.pi * 440 * n / 44100)) for n in range(int(seconds * 44100))]


def voice(rate: int, before: float = 0.2, spoken: float = 0.5, after: float = 0.4) -> list[int]:
    sound = [int(6000 * math.cos(2 * math.pi * 200 * n / rate)) for n in range(int(spoken * rate))]
    return [0] * int(before * rate) + sound + [0] * int(after * rate)


@pytest.mark.parametrize("rate", [24000, 44100])
def test_a_finished_file_is_the_tone_then_80_ms_then_the_voice(rate: int) -> None:
    first = tone()
    done = voicing.join(first, voice(rate), rate)
    assert voicing.problems(first, done) == []
    assert done[voicing.FADE:len(first)] == first[voicing.FADE:]
    # 30 ms before the voice, the voice, and 150 ms after it.
    expected = len(first) + voicing.GAP + 1323 + 0.5 * 44100 + 6615
    assert abs(len(done) - expected) <= 5
    assert max(done[len(first):]) == 16384


def test_check_finds_what_is_wrong() -> None:
    first = tone()
    done = voicing.join(first, voice(24000), 24000)
    assert voicing.problems(first, done[:len(first)]) == ["it's too short to hold the tone, the gap and a voice"]
    assert "it doesn't start with this tone, at its own level" in voicing.problems([v // 2 for v in first], done)
    quiet = done[:len(first)] + [v // 2 for v in done[len(first):]]
    assert any("the voice peaks at 0.250" in p for p in voicing.problems(first, quiet))
    early = done[:len(first)] + done[len(first) + 2000:]
    assert "the 80 ms after the tone aren't silent" in voicing.problems(first, early)


def test_the_command_line_builds_and_checks(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    names = [str(tmp_path / n) for n in ("tone.wav", "voice.wav", "out.wav")]
    voicing.write(Path(names[0]), tone())
    voicing.write(Path(names[1]), voice(44100))
    assert voicing.main(["build", *names]) == 0
    assert voicing.main(["check", names[0], names[2]]) == 0
    assert "in the right form" in capsys.readouterr().out
    assert voicing.main(["build", names[0], str(tmp_path / "missing.wav"), names[2]]) == 1


def test_the_schemes_own_voicing_files_start_and_end_as_the_tool_makes_them() -> None:
    """Half full scale, at 44.1 kHz, from silence to silence: the levels the tool's were measured from."""
    root = Path(__file__).resolve().parent.parent
    for folder in ("quickmail/schemes/maya-voicing-glass", "thechatplace/schemes/river-voicing-glass"):
        for path in sorted((root / folder / "sounds").glob("*.wav")):
            samples, rate = voicing.read(path)
            assert rate == voicing.RATE and samples[0] == samples[-1] == 0, path.name
            assert max(abs(v) for v in samples) == 16384, path.name
