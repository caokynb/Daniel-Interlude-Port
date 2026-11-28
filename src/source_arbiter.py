"""Multi-source arbitration, Interlude mod/LN precedence, and pause/chart helpers."""

from __future__ import annotations

from typing import Any

import algorithm
import interlude_db


class SourceArbiter:
    """Arbitrate between tosu, osu! memory, and Interlude with sticky priority + M-key cycle."""

    MODES = ("auto", "interlude", "osu")

    def __init__(self, initial_mode: str = "auto") -> None:
        if initial_mode not in self.MODES:
            raise ValueError(f"Invalid mode: {initial_mode}")
        self.mode = initial_mode

    def cycle_mode(self) -> str:
        idx = self.MODES.index(self.mode)
        self.mode = self.MODES[(idx + 1) % len(self.MODES)]
        return self.mode

    @staticmethod
    def is_tosu_active_map(payload: dict[str, Any] | None) -> bool:
        if not isinstance(payload, dict):
            return False
        folders = payload.get("folders") or {}
        files = payload.get("files") or {}
        return bool(folders.get("songs") and folders.get("beatmap") and files.get("beatmap"))

    def pick_source(
        self,
        tosu_payload: dict[str, Any] | None,
        osu_up: bool,
        interlude_up: bool,
    ) -> str | None:
        if self.mode == "interlude":
            return "interlude" if interlude_up else None

        if self.mode == "osu":
            if self.is_tosu_active_map(tosu_payload):
                return "tosu"
            if osu_up:
                return "osu"
            if tosu_payload is not None:
                return "tosu"
            return None

        # Auto: active osu!/tosu first, yielding idle tosu (waiting_map) when Interlude is running.
        if self.is_tosu_active_map(tosu_payload):
            return "tosu"
        if osu_up:
            return "osu"
        if interlude_up:
            return "interlude"
        if tosu_payload is not None:
            return "tosu"
        return None


def effective_ln_state(user_ln_enabled: bool, no_ln_active: bool) -> tuple[bool, str]:
    """Return (effective_ln, label) without mutating the user's L-key preference."""
    if no_ln_active:
        return False, "LN off (NoLN)"
    enabled = bool(user_ln_enabled)
    return enabled, ("LN on" if enabled else "LN off")


def should_mark_pause(
    source: str,
    screen_type: int | None,
    prev_time_ms: float,
    new_time_ms: float,
    pause_elapsed_s: float,
    jump_threshold_ms: float = 2000.0,
    pause_detect_s: float = 0.25,
) -> tuple[bool, bool]:
    """Return (clear_markers, add_marker) for playback progress updates."""
    time_delta = new_time_ms - prev_time_ms
    jumped = abs(time_delta) > jump_threshold_ms and not (0 < time_delta < jump_threshold_ms)
    if jumped:
        return True, False
    if new_time_ms == prev_time_ms and pause_elapsed_s >= pause_detect_s:
        if source == "interlude" and screen_type not in (4, 5, 7):
            return False, False
        return False, True
    return False, False


def should_commit_calculation_result(
    connection_phase: str,
    active_map: Any,
    calc_map: Any,
) -> bool:
    """Reject stale calculation results if the source disconnected or map changed mid-run."""
    return connection_phase == "ready" and active_map == calc_map


def find_active_section(
    sections: list[dict[str, Any]] | None,
    song_time_ms: float,
    rate: float = 1.0,
) -> tuple[int, dict[str, Any]] | None:
    """Return (index, section) containing song_time_ms at clock rate, or None during breaks."""
    if not sections:
        return None
    adj_time = float(song_time_ms) / (rate if rate > 0 else 1.0)
    for idx, sec in enumerate(sections):
        if sec["start"] <= adj_time <= sec["end"]:
            return idx, sec
    return None


def format_time_ms(ms: float) -> str:
    """Format milliseconds (clamped >= 0) as m:ss."""
    total_s = max(0, int(round(ms / 1000.0)))
    return f"{total_s // 60}:{total_s % 60:02d}"


def compute_interlude_chart(
    game_dir: str,
    chart_hash: str,
    keys: int,
    rate: float,
    effective_ln: bool,
    notes: list[Any] | None = None,
):
    """Compute XDC1 rating, strain graph, and skillsets for an Interlude 4K chart."""
    if keys != 4:
        raise ValueError(f"Not a 4k map (keycount={keys})")

    if notes is not None:
        raw_notes = [(int(n[0]), float(n[1]), float(n[2])) for n in notes]
        return algorithm.calculate_notes(raw_notes, keys, rate=rate, ln=effective_ln)

    loaded = interlude_db.load_chart_notes(game_dir, chart_hash)
    if loaded is None:
        raise ValueError("Interlude chart not found in memory or charts.db")
    db_keys, db_notes = loaded
    if db_keys != 4:
        raise ValueError(f"Not a 4k map (keycount={db_keys})")
    return algorithm.calculate_notes(db_notes, db_keys, rate=rate, ln=effective_ln)
