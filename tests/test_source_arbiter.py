import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from source_arbiter import (
    SourceArbiter,
    compute_interlude_chart,
    effective_ln_state,
    should_commit_calculation_result,
    should_mark_pause,
)


def test_auto_source_yields_idle_tosu_to_interlude():
    arb = SourceArbiter()
    assert arb.mode == "auto"
    idle_tosu = {"folders": {"songs": "", "beatmap": ""}, "files": {"beatmap": ""}}
    assert arb.pick_source(tosu_payload=idle_tosu, osu_up=False, interlude_up=True) == "interlude"
    active_tosu = {"folders": {"songs": "Songs", "beatmap": "123"}, "files": {"beatmap": "map.osu"}}
    assert arb.pick_source(tosu_payload=active_tosu, osu_up=True, interlude_up=True) == "tosu"


def test_manual_source_cycle_m_key():
    arb = SourceArbiter()
    assert arb.cycle_mode() == "interlude"
    assert (
        arb.pick_source(
            tosu_payload={"folders": {"songs": "S", "beatmap": "B"}, "files": {"beatmap": "M"}},
            osu_up=True,
            interlude_up=True,
        )
        == "interlude"
    )
    assert arb.cycle_mode() == "osu"
    assert arb.pick_source(tosu_payload=None, osu_up=True, interlude_up=True) == "osu"
    assert arb.cycle_mode() == "auto"


def test_noln_overrides_without_mutating_ln_pref():
    eff, label = effective_ln_state(user_ln_enabled=True, no_ln_active=True)
    assert eff is False and "NoLN" in label
    eff2, label2 = effective_ln_state(user_ln_enabled=True, no_ln_active=False)
    assert eff2 is True and label2 == "LN on"
    eff3, label3 = effective_ln_state(user_ln_enabled=False, no_ln_active=False)
    assert eff3 is False and label3 == "LN off"


def test_interlude_non_4k_shows_invalid():
    with pytest.raises(ValueError, match="4k"):
        compute_interlude_chart(
            r"D:\Games\Interlude-win64",
            "DEAD",
            keys=7,
            rate=1.0,
            effective_ln=True,
            notes=[[0, 100, -1], [1, 200, -1]],
        )


def test_interlude_in_memory_modded_notes_calculate():
    # Synthetic 4K stream notes in memory (non-existent hash/game_dir proves in-memory path is used)
    raw = [[c % 4, 100 + i * 40, -1] for i, c in enumerate(range(80))]
    rating, grid, strain, details = compute_interlude_chart(
        r"C:\nonexistent",
        "INMEM",
        keys=4,
        rate=1.25,
        effective_ln=True,
        notes=raw,
    )
    assert details["rating_raw"] > 0.0
    assert rating > 0.0
    assert len(grid) > 0 and len(grid) == len(strain)
    assert "skillsets" in details


def test_interlude_pause_rules():
    # Menu / LevelSelect (screen_type=3) must never add pause markers
    clear, add = should_mark_pause(
        "interlude",
        screen_type=3,
        prev_time_ms=5000,
        new_time_ms=5000,
        pause_elapsed_s=1.0,
        jump_threshold_ms=2000,
        pause_detect_s=0.25,
    )
    assert add is False
    # Gameplay (screen_type=4) held time adds pause marker
    clear_gp, add_gp = should_mark_pause(
        "interlude",
        screen_type=4,
        prev_time_ms=5000,
        new_time_ms=5000,
        pause_elapsed_s=0.3,
        jump_threshold_ms=2000,
        pause_detect_s=0.25,
    )
    assert clear_gp is False and add_gp is True
    # Backward seek in Practice/Replay (screen_type=5 or 7) clears pause markers
    clear2, add2 = should_mark_pause(
        "interlude",
        screen_type=7,
        prev_time_ms=30000,
        new_time_ms=10000,
        pause_elapsed_s=0.0,
        jump_threshold_ms=2000,
        pause_detect_s=0.25,
    )
    assert clear2 is True and add2 is False


def test_stale_calculation_rejected_after_source_switch():
    calc_map = ("interlude", r"D:\Games\Interlude-win64", "HASH1", "", 4, False, True)
    # Source switched away via M -> connection_phase="connecting", current_map=None
    assert should_commit_calculation_result("connecting", None, calc_map) is False
    # Different map selected while previous calculation was running
    other_map = ("interlude", r"D:\Games\Interlude-win64", "HASH2", "", 4, False, True)
    assert should_commit_calculation_result("ready", other_map, calc_map) is False
    # Matching ready state commits cleanly
    assert should_commit_calculation_result("ready", calc_map, calc_map) is True


def test_find_active_section_and_time_formatting():
    import source_arbiter

    sections = [
        {"start": 1000.0, "end": 10000.0, "dan": 10.5, "rating_raw": 100.0, "notes": 120, "skillset": "stream"},
        {"start": 14000.0, "end": 24000.0, "dan": 14.2, "rating_raw": 220.0, "notes": 160, "skillset": "chordjack"},
    ]
    # Before first section -> None
    assert source_arbiter.find_active_section(sections, 500.0, rate=1.0) is None
    # At rate=1.5, song_time_ms=9000 -> adj_time=6000 -> section 0
    hit0 = source_arbiter.find_active_section(sections, 9000.0, rate=1.5)
    assert hit0 is not None and hit0[0] == 0 and hit0[1]["skillset"] == "stream"
    # Break between 10000 and 14000 adj_time (18000 / 1.5 = 12000) -> None
    assert source_arbiter.find_active_section(sections, 18000.0, rate=1.5) is None
    # Section 1 (27000 / 1.5 = 18000) -> section 1
    hit1 = source_arbiter.find_active_section(sections, 27000.0, rate=1.5)
    assert hit1 is not None and hit1[0] == 1 and hit1[1]["skillset"] == "chordjack"

    assert source_arbiter.format_time_ms(-500) == "0:00"
    assert source_arbiter.format_time_ms(65400) == "1:05"
