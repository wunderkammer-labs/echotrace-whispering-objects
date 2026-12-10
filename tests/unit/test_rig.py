from pathlib import Path

import pytest

from sim.rig import run, wav_bytes
from sim.trace import load

TRACES = Path("sim/traces")


def test_the_loader_accepts_a_named_case() -> None:
    lines = load(TRACES / "two-languages.trace")
    assert [line.kind for line in lines][:3] == ["open", "distance", "beacon"]
    assert lines[2].subject == "t1"


def test_the_loader_rejects_out_of_order_and_unknown_input(tmp_path: Path) -> None:
    late = tmp_path / "late.trace"
    late.write_text("10 node-01 distance mm=500\n5 node-01 distance mm=400\n")
    with pytest.raises(ValueError, match="out of time order"):
        load(late)
    unknown = tmp_path / "unknown.trace"
    unknown.write_text("0 node-01 explode mm=1\n")
    with pytest.raises(ValueError, match="unknown kind"):
        load(unknown)
    missing = tmp_path / "missing.trace"
    missing.write_text("0 node-01 distance\n")
    with pytest.raises(ValueError, match="missing"):
        load(missing)


def test_two_languages_take_turns_in_simulation(tmp_path: Path) -> None:
    outcomes = run(TRACES / "two-languages.trace", tmp_path)
    kinds = [line.split()[2] for line in outcomes]
    assert kinds.count("playback.started") == 2
    assert "whisper.heard" in kinds
    started = [line for line in outcomes if line.split()[2] == "playback.started"]
    assert "journey=11111111-1111-1111-1111-111111111111" in started[0]
    assert "language=en" in started[0]
    assert "language=fr" in started[1]
    assert kinds.index("audio.silent") > len(kinds) - 1 - kinds[::-1].index("whisper.heard")


def test_a_late_arrival_is_replayed_in_simulation(tmp_path: Path) -> None:
    outcomes = run(TRACES / "late-arrival.trace", tmp_path)
    started = [line for line in outcomes if line.split()[2] == "playback.started"]
    assert len(started) == 2
    waits = [line for line in outcomes if line.split()[2] == "playback.late_arrival"]
    assert len(waits) == 1
    kinds = [line.split()[2] for line in outcomes]
    assert kinds.index("audio.silent") > len(kinds) - 1 - kinds[::-1].index("whisper.heard")
    assert waits[0].split()[3] == started[1].split()[3]


def silence_after(outcomes: list[str], cut_ms: int) -> int:
    sound = [line.split() for line in outcomes if line.split()[2].startswith("audio.")]
    assert sound[-1][2] == "audio.silent"
    assert all(int(at) < cut_ms for at, _, kind in sound if kind == "audio.on")
    return int(sound[-1][0]) - cut_ms


def test_a_lost_link_silences_the_node_within_five_seconds(tmp_path: Path) -> None:
    outcomes = run(TRACES / "link-loss.trace", tmp_path)
    assert 0 < silence_after(outcomes, 3000) <= 5000


def test_silent_packet_loss_silences_the_node_by_the_lease_deadline(tmp_path: Path) -> None:
    outcomes = run(TRACES / "silent-loss.trace", tmp_path)
    assert 0 < silence_after(outcomes, 3000) <= 5000
    assert not [line for line in outcomes if line.split()[2] == "playback.started"][1:]


def test_closing_mid_playback_fades_at_once(tmp_path: Path) -> None:
    outcomes = run(TRACES / "close-mid-playback.trace", tmp_path)
    assert 0 < silence_after(outcomes, 3000) <= 2000


def test_returning_after_hearing_replays_in_simulation(tmp_path: Path) -> None:
    outcomes = run(TRACES / "leave-return.trace", tmp_path)
    started = [line for line in outcomes if line.split()[2] == "playback.started"]
    assert len(started) == 2


def test_a_withdrawn_language_keeps_the_start_time_credit(tmp_path: Path) -> None:
    outcomes = run(TRACES / "language-withdrawn.trace", tmp_path)
    heard = [line for line in outcomes if line.split()[2] == "whisper.heard"]
    assert heard and "language=en" in heard[0]


def test_ten_objects_play_independently(tmp_path: Path) -> None:
    outcomes = run(TRACES / "ten-objects.trace", tmp_path)
    started = [line for line in outcomes if line.split()[2] == "playback.started"]
    assert len(started) == 10
    assert len({line.split()[1] for line in started}) == 10


def test_the_simulated_clip_is_a_real_wav() -> None:
    data = wav_bytes(1)
    assert data[:4] == b"RIFF"
    assert data[8:12] == b"WAVE"


def test_a_dead_battery_does_not_disturb_the_other_journey(tmp_path: Path) -> None:
    outcomes = run(TRACES / "dead-battery.trace", tmp_path)
    started = [line for line in outcomes if line.split()[2] == "playback.started"]
    heard = [line for line in outcomes if line.split()[2] == "whisper.heard"]
    assert len(started) == 2
    assert [line.split()[3] for line in heard] == [
        "journey=88888888-8888-8888-8888-888888888888"
    ]
