"""Narrative state tracking for the EchoTrace hub."""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml  # type: ignore[import]


LOGGER = logging.getLogger(__name__)


class NarrativeState:
    """Track triggered fragments and whether the mystery narrative is unlocked.

    Supports optional YAML-based persistence so visitor progress survives hub
    restarts.  Persistence is controlled by the ``persist_state`` config flag
    and an explicit save path passed to the constructor.
    """

    def __init__(
        self,
        required_fragments: int,
        *,
        persist_path: Optional[Path] = None,
        save_interval_seconds: float = 60.0,
    ) -> None:
        self.required_fragments = required_fragments
        self.triggered_whispers: set[str] = set()
        self.unlocked: bool = False

        self._persist_path = persist_path
        self._save_interval = save_interval_seconds
        self._persist_stop = threading.Event()
        self._persist_thread: Optional[threading.Thread] = None

        if persist_path is not None and save_interval_seconds > 0:
            self._start_persistence_loop()

    # -- persistence --------------------------------------------------------

    def _start_persistence_loop(self) -> None:
        """Launch a daemon thread that saves state periodically."""
        self._persist_stop.clear()
        self._persist_thread = threading.Thread(
            target=self._persistence_loop,
            name="narrative-persist",
            daemon=True,
        )
        self._persist_thread.start()

    def _persistence_loop(self) -> None:
        """Background loop that calls ``save`` at a fixed interval."""
        while not self._persist_stop.wait(self._save_interval):
            try:
                self.save(self._persist_path)
            except OSError as exc:
                LOGGER.warning("Failed to persist narrative state: %s", exc)

    def stop_persistence(self) -> None:
        """Stop the background persistence thread and write one final save."""
        self._persist_stop.set()
        if self._persist_thread is not None:
            self._persist_thread.join(timeout=5.0)
            self._persist_thread = None
        # Final flush so nothing is lost on shutdown.
        try:
            self.save(self._persist_path)
        except (OSError, TypeError):
            pass

    def save(self, path: Optional[Path]) -> None:
        """Serialize the current state to a YAML file atomically.

        Writes to a temporary file in the same directory and renames it so
        readers never see a partially-written file.
        """
        if path is None:
            return

        path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "unlocked": self.unlocked,
            "triggered_whispers": sorted(self.triggered_whispers),
            "saved_at": datetime.now(tz=timezone.utc).isoformat(),
        }

        try:
            fd, tmp_path = tempfile.mkstemp(
                dir=str(path.parent), suffix=".tmp", prefix="narrative_state_"
            )
            with os.fdopen(fd, "w") as fh:
                yaml.safe_dump(data, fh)
            Path(tmp_path).replace(path)
        except Exception as exc:  # pragma: no cover - hard to trigger in tests
            LOGGER.error("Failed to save narrative state to %s: %s", path, exc)

    @classmethod
    def load(
        cls,
        required_fragments: int,
        path: Optional[Path] = None,
        *,
        persist_path: Optional[Path] = None,
        save_interval_seconds: float = 60.0,
    ) -> "NarrativeState":
        """Load state from a YAML file or return fresh empty state."""
        if path is not None and path.exists():
            try:
                with path.open("r") as fh:
                    data = yaml.safe_load(fh) or {}

                triggered_whispers: set[str] = set()
                unlocked = False

                if isinstance(data, dict):
                    raw_triggered = data.get("triggered_whispers", [])
                    if isinstance(raw_triggered, list):
                        triggered_whispers = {str(item) for item in raw_triggered}
                    unlocked = bool(data.get("unlocked", False))

                state = cls(
                    required_fragments=required_fragments,
                    persist_path=persist_path,
                    save_interval_seconds=save_interval_seconds,
                )
                state.triggered_whispers = triggered_whispers
                state.unlocked = unlocked
                return state
            except Exception as exc:  # pragma: no cover - corrupt file
                LOGGER.warning("Failed to load narrative state from %s: %s", path, exc)

        # Fallback: fresh empty state.
        return cls(
            required_fragments=required_fragments,
            persist_path=persist_path,
            save_interval_seconds=save_interval_seconds,
        )

    # -- original behaviour -------------------------------------------------

    def register_trigger(self, node_id: str) -> bool:
        """Record that a whisper node has triggered.

        Returns True when the trigger is newly recorded, False for duplicates.
        """
        if node_id in self.triggered_whispers:
            return False
        self.triggered_whispers.add(node_id)
        if not self.unlocked and len(self.triggered_whispers) >= self.required_fragments:
            self.unlocked = True
        return True

    def reset(self) -> None:
        """Clear tracked triggers and reset unlock status."""
        self.triggered_whispers.clear()
        self.unlocked = False

    def snapshot(self) -> dict[str, object]:
        """Return a serialisable view of the current narrative state."""
        return {
            "unlocked": self.unlocked,
            "triggered": self.triggered_list(),
        }

    def triggered_list(self) -> list[str]:
        """Expose the triggered whisper identifiers sorted for readability."""
        return sorted(self.triggered_whispers)


__all__ = ["NarrativeState"]
