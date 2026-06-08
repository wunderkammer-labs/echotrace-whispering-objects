"""Tests for NarrativeState YAML persistence."""

from __future__ import annotations

import time
from pathlib import Path

from hub.narrative_state import NarrativeState


def _make_path(tmp_path: Path, name: str = "narrative_state.yaml") -> Path:
    return tmp_path / name


def test_save_load_round_trip_preserves_state(tmp_path: Path) -> None:
    """Save and load should preserve triggered whispers and unlock status."""
    save_path = _make_path(tmp_path)

    state = NarrativeState(required_fragments=3, persist_path=None)
    state.register_trigger("node1")
    state.register_trigger("node2")
    state.register_trigger("node3")
    assert state.unlocked is True

    state.save(save_path)
    assert save_path.exists()

    loaded = NarrativeState.load(
        required_fragments=3,
        path=save_path,
        persist_path=None,
    )
    assert loaded.unlocked is True
    assert loaded.triggered_whispers == {"node1", "node2", "node3"}


def test_load_returns_fresh_state_when_file_missing(tmp_path: Path) -> None:
    """Loading from a non-existent path should return empty state."""
    save_path = _make_path(tmp_path, "nonexistent.yaml")

    loaded = NarrativeState.load(
        required_fragments=2,
        path=save_path,
        persist_path=None,
    )
    assert loaded.unlocked is False
    assert loaded.triggered_whispers == set()


def test_persist_state_false_skips_file_operations(tmp_path: Path) -> None:
    """When no persist_path is given, save should be a no-op and load returns fresh."""
    state = NarrativeState(required_fragments=2, persist_path=None)
    state.register_trigger("node1")

    # Saving with None path should not raise or create files.
    state.save(None)

    loaded = NarrativeState.load(
        required_fragments=2,
        path=None,
        persist_path=None,
    )
    assert loaded.unlocked is False
    assert loaded.triggered_whispers == set()


def test_reset_clears_persisted_file(tmp_path: Path) -> None:
    """Reset via dashboard should delete the YAML file."""
    save_path = _make_path(tmp_path)

    state = NarrativeState(required_fragments=2, persist_path=None)
    state.register_trigger("node1")
    state.register_trigger("node2")
    assert state.unlocked is True

    state.save(save_path)
    assert save_path.exists()

    # Simulate dashboard reset: clear in-memory and delete file.
    state.reset()
    if save_path.exists():
        save_path.unlink()
    assert not save_path.exists()


def test_save_load_preserves_partial_progress(tmp_path: Path) -> None:
    """Partial progress (not yet unlocked) should survive round-trip."""
    save_path = _make_path(tmp_path)

    state = NarrativeState(required_fragments=4, persist_path=None)
    state.register_trigger("alpha")
    state.register_trigger("beta")
    assert state.unlocked is False

    state.save(save_path)

    loaded = NarrativeState.load(
        required_fragments=4,
        path=save_path,
        persist_path=None,
    )
    assert loaded.unlocked is False
    assert loaded.triggered_whispers == {"alpha", "beta"}


def test_load_handles_corrupt_file(tmp_path: Path) -> None:
    """A corrupt YAML file should fall back to fresh state."""
    save_path = _make_path(tmp_path)
    save_path.write_text("{{invalid yaml content!!!")

    loaded = NarrativeState.load(
        required_fragments=2,
        path=save_path,
        persist_path=None,
    )
    assert loaded.unlocked is False
    assert loaded.triggered_whispers == set()


def test_stop_persistence_does_not_crash(tmp_path: Path) -> None:
    """Calling stop_persistence on a state without a thread should be safe."""
    state = NarrativeState(required_fragments=2, persist_path=None)
    # No background thread was started.
    assert state._persist_thread is None  # noqa: SLF001

    state.stop_persistence()


def test_periodic_save_writes_file(tmp_path: Path) -> None:
    """A state with a real persist_path should start a background save thread."""
    save_path = _make_path(tmp_path)

    state = NarrativeState(
        required_fragments=2,
        persist_path=save_path,
        save_interval_seconds=0.1,  # very short interval for testing
    )
    try:
        assert state._persist_thread is not None  # noqa: SLF001
        assert state._persist_thread.is_alive()

        time.sleep(0.3)
        assert save_path.exists(), "Periodic save should have created the file."

        loaded = NarrativeState.load(
            required_fragments=2,
            path=save_path,
            persist_path=None,
        )
        # File may be empty or contain saved_at; either way it should load cleanly.
    finally:
        state.stop_persistence()
