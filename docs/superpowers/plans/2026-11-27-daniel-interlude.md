# Daniel Interlude Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an extended Python + .NET ClrMD version of `Daniel` in `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\` that estimates 4K Dan grades, skillsets, and live strain graphs for **Interlude** (`D:\Games\Interlude-win64`)—including modded charts (`NoLN`, `Inverse`, `Randomise`, `MoreNotes`, `ColumnSwap`) and `Replay` mode—while preserving full `osu!` (`tosu` + `osu_memory`) support.

**Architecture:** The app builds on the MIT-licensed upstream Python source of `TheBagelOfMan/Daniel` paired with `xdc1.exe` extracted from `Daniel-v2.1.exe`. A lightweight read-only .NET 10 ClrMD bridge (`InterludeReader`) attaches to `Interlude.exe` (`suspend: false`), emits JSON lines (~30 ms cadence) with screen type, selected/replay rate, song playback time, and modded note sequences (sent only when `(chart_key, mods_sig)` changes), with `charts.db` BLOB decoding as fallback/verification; `daniel.py` arbitrates `tosu`, `osu!.exe`, and `Interlude.exe` via `Auto` (yielding idle `tosu`) and a manual `M` hotkey.

**Tech Stack:** Python 3.13 (`numpy`, `pillow`, `websocket-client`, `tkinter`, `sqlite3`, `pytest`), C++ binary `xdc1.exe`, .NET 10 SDK / C# with `Microsoft.Diagnostics.Runtime` 4.2.x (`ClrMD`), `xunit` (`dotnet test`).

**Spec:** `docs/superpowers/specs/2026-11-27-daniel-interlude-design.md`

---

## Global Constraints
- Read-only access only: never patch `Interlude.exe` or `Daniel-v2.1.exe`, never `suspend: true` `Interlude.exe`, open `charts.db` strictly with `?mode=ro` URI, and require `asInvoker` privileges only.
- 4K only: charts with `Keys != 4` must never be passed to `xdc1.exe`; report `Not a 4k map (keycount=...)` / `Invalid Beatmap`.
- Match static fields in `Interlude.dll` / `Percyqaz.Flux.dll` by name prefix (stripping `@<line>` suffixes) so updates to Interlude do not break field lookup.
- `NoLN` precedence: when Interlude's `NoLN` mod is active, calculate without long notes (`effective_ln = False`) without overwriting the user's `L` toggle preference when switching back to normal charts.
- `Replay` mode: use the replay's original `rate` and `with_mods`, ignoring `playback_speed` for Dan/skillset calculation.
- Source switching (`3B`): `Auto` probes `tosu` (yielding when `tosu` is idle in `waiting_map` with no beatmap) -> `osu!.exe` -> `Interlude.exe` and stays locked until disconnect/exit; pressing `M` cycles `Auto` -> `Interlude` -> `osu!`.

## Review Focus
- **Idle `tosu` in tray while `Interlude.exe` is running**: `Auto` must skip `tosu` when `tosu` sends empty beatmap (`waiting_map`) and connect to `Interlude.exe` -> covered by `test_auto_source_yields_idle_tosu_to_interlude` in Task 5.
- **Unclosed hold note (`HOLDHEAD` without `HOLDTAIL`) or empty `Notes@` array (`< 2` notes)**: must not crash note conversion or hang `xdc1.exe` -> covered by `test_decode_chart_blob_unclosed_hold_and_empty` in Task 2 and `ConvertNotes_HandlesUnclosedHoldAndEmpty` in Task 3.
- **Non-4K Interlude chart (`Keys = 7` or `Keys = 6`)**: must produce `ValueError` / `Invalid Beatmap` cleanly and never feed column indices `>= 4` to `xdc1.exe` -> covered by `test_calculate_notes_rejects_non_4k` in Task 2 and `test_interlude_non_4k_shows_invalid` in Task 5.
- **`NoLN` mod toggled on then off while user has `L` enabled**: must compute rice-only while `NoLN` is active and automatically restore LN calculation when `NoLN` is removed -> covered by `test_noln_overrides_without_mutating_ln_pref` in Task 5.
- **`Interlude.exe` exits/restarts or `InterludeReader` emits truncated JSON on stdout**: Python adapter must ignore malformed lines, cleanly reap child process on `detach()`, and reconnect when `Interlude.exe` restarts -> covered by `test_interlude_reader_handles_bad_json_and_exit` in Task 4.

---

## File Structure
- `assets/xdc1.exe`, `assets/icon.ico`: extracted verbatim from `C:\Users\Admin\Downloads\Daniel-v2.1.exe` (verified by SHA-256).
- `InterludeReader/InterludeReader.csproj`, `InterludeReader/NotesConverter.cs`, `InterludeReader/ClrInterludeProbe.cs`, `InterludeReader/Program.cs`: C# ClrMD bridge + pure conversion logic.
- `InterludeReader.Tests/InterludeReader.Tests.csproj`, `InterludeReader.Tests/NotesConverterTests.cs`: xUnit tests for note-array conversion, `NoLN` detection, `Replay` state selection, and JSON formatting.
- `src/algorithm.py`, `src/dan_scale.py`, `src/daniel.py`, `src/graph_fast.py`, `src/osu_file_parser.py`, `src/osu_memory.py`: upstream `TheBagelOfMan/Daniel` modules, with `algorithm.py` refactored to share `calculate_notes(...)` and `daniel.py` extended for multi-source + Interlude.
- `src/interlude_db.py`: read-only `charts.db` BLOB decoder & lookup helper.
- `src/interlude_memory.py`: subprocess manager & state adapter for `InterludeReader.exe`.
- `src/source_arbiter.py`: pure-logic source priority / `M`-key cycling / `NoLN` & pause-marker state helper (keeps `daniel.py` modular and easy to unit test without requiring a display).
- `tests/test_interlude_db.py`, `tests/test_interlude_memory.py`, `tests/test_source_arbiter.py`: pytest suites.
- `run_daniel.bat`: Windows launcher invoking Python 3.13 venv with `src/daniel.py`.

---

### Task 1: Project Setup, Upstream Daniel Fetch & Asset Extraction

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\LICENSE`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\src\{algorithm.py,dan_scale.py,daniel.py,graph_fast.py,osu_file_parser.py,osu_memory.py}`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\assets\{xdc1.exe,icon.ico}`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\.gitignore`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\tests\test_upstream_smoke.py`

**Interfaces:**
- Produces: baseline `algorithm.calculate(file_path: str, rate: float = 1.0, ln: bool = True) -> tuple[float, np.ndarray, np.ndarray, dict]` and verified `assets/xdc1.exe` (SHA-256 `66157526ba1d2e4c10fbe27265e8f97c76b88abc2b9a4096befa0d1456c9498c`).

- [ ] **Step 1: Initialize git repo, Python 3.13 `.venv`, and fetch upstream `TheBagelOfMan/Daniel` files**

Create `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude`, initialize git (`git init`), create `.venv` with `py -3.13 -m venv .venv`, install `numpy pillow websocket-client pytest`, download `LICENSE` and `src/*.py` from `https://raw.githubusercontent.com/TheBagelOfMan/Daniel/main/...`, and extract `xdc1.exe` and `icon.ico` from `C:\Users\Admin\Downloads\Daniel-v2.1.exe` verifying `xdc1.exe` SHA-256 equals `66157526ba1d2e4c10fbe27265e8f97c76b88abc2b9a4096befa0d1456c9498c`. Update `algorithm._resolve_xdc1_command` / `daniel.resource_path` to also locate `assets/xdc1.exe` and `assets/icon.ico` when run from source.

- [ ] **Step 2: Write smoke test `tests/test_upstream_smoke.py`**

```python
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import algorithm

def test_upstream_xdc1_runs_on_4k_osu():
    osu_file = r"D:\Games\Interlude-win64\Songs\.origins\90\90390EA67F7FADA812F034F3ACB926194DFA4593705A5F4ABB16345E630C0537.osu"
    dan, grid, strain, details = algorithm.calculate(osu_file, rate=1.0, ln=True)
    assert dan > 0.0
    assert len(grid) > 0 and len(grid) == len(strain)
    assert "skillsets" in details and "rating_raw" in details
```

- [ ] **Step 3: Run smoke test to verify upstream pipeline works**

Run: `.venv\Scripts\pytest.exe tests/test_upstream_smoke.py -v`
Expected: `1 passed`

- [ ] **Step 4: Commit baseline**

```bash
git add .gitignore LICENSE assets/ src/ tests/test_upstream_smoke.py docs/
git commit -m "chore: import Daniel v2.1 upstream source and extract xdc1.exe"
```

---

### Task 2: Direct Note-Sequence Runner in `algorithm.py` & `charts.db` Decoder (`src/interlude_db.py`)

**Files:**
- Modify: `src/algorithm.py`
- Create: `src/interlude_db.py`
- Test: `tests/test_interlude_db.py`

**Interfaces:**
- Consumes: `algorithm._apply_rate(t, rate)`, `algorithm.run_xdc1(note_seq)`, `algorithm._apply_proximity_envelope`, `algorithm.smooth_D_for_graph`.
- Produces:
  - `algorithm.calculate_notes(raw_notes: list[tuple[int, int, int]], keycount: int, rate: float = 1.0, ln: bool = True) -> tuple[float, np.ndarray, np.ndarray, dict]`
  - `interlude_db.decode_chart_blob(blob: bytes) -> list[tuple[int, int, int]]`
  - `interlude_db.load_chart_notes(game_dir: str, chart_hash: str) -> tuple[int, list[tuple[int, int, int]]] | None`

- [ ] **Step 1: Write failing tests in `tests/test_interlude_db.py`**

```python
import os, sqlite3, struct, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import algorithm
import interlude_db

def _make_blob(rows):
    buf = bytearray(struct.pack("<i", len(rows)))
    for t_ms, col_types in rows:
        mask = 0
        vals = []
        for col in sorted(col_types):
            mask |= (1 << col)
            vals.append(col_types[col])
        buf += struct.pack("<fH", float(t_ms), mask) + bytes(vals)
    return bytes(buf)

def test_decode_chart_blob_tap_and_ln():
    blob = _make_blob([
        (100.0, {0: 1, 2: 2}),
        (200.0, {2: 3, 3: 1}),
        (300.0, {2: 4}),
    ])
    notes = interlude_db.decode_chart_blob(blob)
    assert notes == [(0, 100, -1), (2, 100, 300), (3, 200, -1)]

def test_decode_chart_blob_unclosed_hold_and_empty():
    assert interlude_db.decode_chart_blob(_make_blob([])) == []
    # Unclosed HOLDHEAD without HOLDTAIL falls back to tap instead of dropping/crashing
    blob = _make_blob([(150.0, {1: 2})])
    assert interlude_db.decode_chart_blob(blob) == [(1, 150, -1)]

def test_calculate_notes_rejects_non_4k():
    with pytest.raises(ValueError, match="4k"):
        algorithm.calculate_notes([(0, 100, -1), (1, 200, -1)], keycount=7, rate=1.0, ln=True)

def test_interlude_blob_matches_origin_osu_xdc1():
    game_dir = r"D:\Games\Interlude-win64"
    cid = "90390EA67F7FADA812F034F3ACB926194DFA4593705A5F4ABB16345E630C0537"
    loaded = interlude_db.load_chart_notes(game_dir, cid)
    assert loaded is not None
    keys, raw_notes = loaded
    assert keys == 4
    dan_blob, _, _, det_blob = algorithm.calculate_notes(raw_notes, keys, rate=1.15, ln=True)
    osu_path = os.path.join(game_dir, "Songs", ".origins", cid[:2], f"{cid}.osu")
    dan_osu, _, _, det_osu = algorithm.calculate(osu_path, rate=1.15, ln=True)
    assert abs(dan_blob - dan_osu) < 0.02
    assert abs(det_blob["rating_raw"] - det_osu["rating_raw"]) < 0.02
```

- [ ] **Step 2: Run tests to verify failure**

Run: `.venv\Scripts\pytest.exe tests/test_interlude_db.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'interlude_db'` / `AttributeError: module 'algorithm' has no attribute 'calculate_notes'`)

- [ ] **Step 3: Refactor `src/algorithm.py` and implement `src/interlude_db.py`**

- In `src/algorithm.py`: extract `calculate_notes(raw_notes, keycount, rate=1.0, ln=True)` that validates `keycount == 4`, applies `_apply_rate(head, rate)` / `_apply_rate(tail, rate)` (converting `tail` to `-1` when `not ln`), clamps/sorts `(col, head, tail)` by `(head, col)`, validates `len(note_seq) >= 2`, and runs `run_xdc1` -> `_apply_proximity_envelope` -> `smooth_D_for_graph`. Have `calculate(file_path, rate=1.0, ln=True)` parse `.osu` with `osu_file_parser` and delegate to `calculate_notes(...)` so zero calculation logic is duplicated.
- In `src/interlude_db.py`: implement `decode_chart_blob(blob: bytes)` parsing `n_rows`, `float32 time_ms`, `uint16 bitmask`, and note-type bytes (`1=NORMAL`, `2=HOLDHEAD`, `3=HOLDBODY`, `4=HOLDTAIL`), rounding `time_ms` to `int(round(time_ms))` and flushing any unclosed `HOLDHEAD` as tap `(col, head, -1)`. Implement `load_chart_notes(game_dir, chart_hash)` opening `<game_dir>/Songs/charts.db` read-only via `sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)`.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\pytest.exe tests/test_interlude_db.py -v`
Expected: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add src/algorithm.py src/interlude_db.py tests/test_interlude_db.py
git commit -m "feat: add direct note-sequence calculation and read-only charts.db BLOB decoder"
```

---

### Task 3: `InterludeReader` C# / ClrMD Live Bridge (`InterludeReader/`)

**Files:**
- Create: `InterludeReader/InterludeReader.csproj`
- Create: `InterludeReader/NotesConverter.cs`
- Create: `InterludeReader/ClrInterludeProbe.cs`
- Create: `InterludeReader/Program.cs`
- Create: `InterludeReader.Tests/InterludeReader.Tests.csproj`
- Create: `InterludeReader.Tests/NotesConverterTests.cs`

**Interfaces:**
- Produces: executable `assets/InterludeReader/InterludeReader.exe` (accepts `<pid>` or finds `Interlude` automatically; writes one JSON object per line to `stdout` at ~30 ms intervals):
  ```json
  {"ok":true,"game_dir":"...","screen_type":4,"hash":"...","keys":4,"title":"...","diff":"...","rate":1.075,"time_ms":1234.5,"playing":true,"state_tag":2,"loading":false,"mods_sig":"noln=0|...","no_ln":false,"notes":[[0,100,-1]]}
  ```
  (`notes` is included **only** when `(chart_key, mods_sig)` changes or on first send, otherwise omitted/`null` to keep 30 ms frames compact.)

- [ ] **Step 1: Scaffold `InterludeReader` and `InterludeReader.Tests` and write failing xUnit tests**

Create `InterludeReader.Tests/NotesConverterTests.cs` testing:
1. `ConvertRows_TapsAndHolds_ProducesExpectedTuples`: converts raw `(float timeMs, byte[] row)` slices into `[col, headMs, tailMs]`.
2. `ConvertRows_HandlesUnclosedHoldAndEmpty`: empty list -> empty array; unclosed `HOLDHEAD` (2) without `HOLDTAIL` (4) -> `[col, headMs, -1]`.
3. `DetectNoLnMod_CaseInsensitive`: detects `"noln"` / `"NoLN"` in mod key list -> `true`, unrelated mods -> `false`, deterministic `mods_sig` ordering.
4. `SelectRate_UsesReplayRateOnReplayScreen`: when `screenType == 7` (Replay), picks `replayRate` instead of `selectedRate`.

- [ ] **Step 2: Run `dotnet test` to verify compilation fails before implementation**

Run: `dotnet test InterludeReader.Tests/InterludeReader.Tests.csproj`
Expected: FAIL (missing `NotesConverter` types)

- [ ] **Step 3: Implement `NotesConverter.cs`, `ClrInterludeProbe.cs`, and `Program.cs`**

- `NotesConverter.cs`: pure static methods `ConvertNoteRows(IReadOnlyList<(float TimeMs, byte[] Row)> rows, int keys)`, `BuildModsSignature(IEnumerable<string> modNames)`, `IsNoLnActive(IEnumerable<string> modNames)`, `SelectEffectiveRate(int screenType, float selectedRate, float replayRate, float songPlayerRate)`, and `InterludeFrame` DTO (`System.Text.Json`).
- `ClrInterludeProbe.cs`:
  - `DataTarget.AttachToProcess(pid, suspend: false, new DataTargetOptions { SymbolCachePath = ... })` -> `clr.CreateRuntime()`.
  - Lookup modules `Interlude.dll` and `Percyqaz.Flux.dll`; resolve fields by prefix (`CACHE_DATA@`, `_rate@`, `WITH_MODS@`, `current_type@`, `current@`, `Song@`).
  - Read `ScreenType` (`current_type@`). When `ScreenType == 7` (`Replay`), find `Interlude.Features.Play.Replay.ReplayControls` from `current@` (bounded BFS up to depth 4, fallback heap scan for `ReplayControls`) and read its `rate` + `with_mods` (`ModdedChart`); otherwise read `SelectedChart._rate@` + `WITH_MODS@`.
  - Read `ModsSelected@` / `ModsApplied@` keys from the `FSharpMap` tree (`MapTree` root node traversal) to compute `mods_sig` and `no_ln`.
  - When `(chartKey, modsSig)` changed and `ModdedChart.Notes@` is non-null, read the `TimeItem<byte[]>[]` managed array from CLR heap and convert via `NotesConverter.ConvertNoteRows(...)`.
  - Read `SongPlayer` (`time_at_start_of_frame`, `rate`, `loading`, `state._tag`, `song.Playing@`).
- `Program.cs`: parse optional PID arg, resolve `game_dir` from `Process.MainModule.FileName`, loop every 30 ms calling `FlushCachedData()` + `probe.ReadFrame()` and writing JSON lines to `stdout` (exiting cleanly with `{"ok":false,"error":"process_exited"}` when target process ends).
- Build/publish into `assets/InterludeReader/` (`dotnet build -c Release -o assets/InterludeReader`).

- [ ] **Step 4: Run `dotnet test` and verify live read against running `Interlude.exe` (if open)**

Run: `dotnet test InterludeReader.Tests/InterludeReader.Tests.csproj`
Expected: `4 passed` (and if `Interlude.exe` is running, run `assets\InterludeReader\InterludeReader.exe --once` to confirm live JSON output).

- [ ] **Step 5: Commit**

```bash
git add InterludeReader/ InterludeReader.Tests/
git commit -m "feat: add ClrMD InterludeReader bridge and unit tests"
```

---

### Task 4: Python Subprocess Wrapper `src/interlude_memory.py`

**Files:**
- Create: `src/interlude_memory.py`
- Test: `tests/test_interlude_memory.py`

**Interfaces:**
- Consumes: `assets/InterludeReader/InterludeReader.exe` JSON-line protocol.
- Produces:
  - `interlude_memory.find_interlude_pid() -> int | None`
  - `interlude_memory.InterludeReader(exe_path: str | None = None)`: `.attach() -> bool`, `.detach() -> None`, `.read() -> dict | None` (returns normalized state dict with keys `source="interlude"`, `game_dir`, `hash`, `keys`, `title`, `diff`, `rate`, `time_ms`, `playing`, `screen_type`, `state_tag`, `loading`, `mods_sig`, `no_ln`, `notes` (cached per `(hash, mods_sig)` so callers always have the latest decoded note list or `None` if not yet ready)).

- [ ] **Step 1: Write failing tests in `tests/test_interlude_memory.py`**

Test using a mock stream / fake helper script:
1. `test_interlude_reader_caches_notes_across_compact_frames`: first JSON frame sends `notes`, second frame omits `notes` with same `(hash, mods_sig)` -> `.read()` still returns the cached `notes`; changing `mods_sig` with empty `notes` clears stale notes until new `notes` arrives.
2. `test_interlude_reader_handles_bad_json_and_exit`: malformed stdout line is skipped without crashing; EOF/`{"ok":false}` causes `.read()` to return `None` and cleans up subprocess on `detach()`.

- [ ] **Step 2: Run tests to verify failure**

Run: `.venv\Scripts\pytest.exe tests/test_interlude_memory.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'interlude_memory'`)

- [ ] **Step 3: Implement `src/interlude_memory.py`**

Implement `find_interlude_pid()` using Win32 `CreateToolhelp32Snapshot` looking for `interlude.exe`, and `InterludeReader` spawning `InterludeReader.exe <pid>` with `CREATE_NO_WINDOW`, a background daemon reader thread updating the latest frame under a `threading.Lock`, sticky per-`(hash, mods_sig)` `notes` caching, and `detach()` terminating/waiting cleanly on the child process.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\pytest.exe tests/test_interlude_memory.py -v`
Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add src/interlude_memory.py tests/test_interlude_memory.py
git commit -m "feat: add Python InterludeReader subprocess adapter"
```

---

### Task 5: Multi-Source Orchestration, `NoLN`/`L`, Replay & Pause Handling in `src/daniel.py` + `src/source_arbiter.py`

**Files:**
- Create: `src/source_arbiter.py`
- Modify: `src/daniel.py`
- Create: `run_daniel.bat`
- Test: `tests/test_source_arbiter.py`

**Interfaces:**
- Consumes: `algorithm.calculate`, `algorithm.calculate_notes`, `interlude_db.load_chart_notes`, `interlude_memory.InterludeReader`, `osu_memory.StableReader`.
- Produces:
  - `source_arbiter.SourceArbiter`: `cycle_mode() -> str`, `pick_source(tosu_payload: dict | None, osu_up: bool, interlude_up: bool) -> str | None`, `is_tosu_active_map(payload: dict) -> bool`
  - `source_arbiter.effective_ln_state(user_ln_enabled: bool, no_ln_active: bool) -> tuple[bool, str]`
  - `source_arbiter.should_mark_pause(source: str, screen_type: int | None, prev_time_ms: float, new_time_ms: float, pause_elapsed_s: float, jump_threshold_ms: float = 2000.0, pause_detect_s: float = 0.25) -> tuple[bool, bool]` (returns `(clear_markers, add_marker)`)
  - Updated `src/daniel.py` binding `<m>`/`<M>` to cycle source mode (`Auto` / `Interlude` / `osu!`), handling Interlude map/mod/replay calculation and live `FastGraph` tracking.

- [ ] **Step 1: Write failing tests in `tests/test_source_arbiter.py`**

```python
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from source_arbiter import SourceArbiter, effective_ln_state, should_mark_pause

def test_auto_source_yields_idle_tosu_to_interlude():
    arb = SourceArbiter()
    assert arb.mode == "auto"
    idle_tosu = {"folders": {"songs": ""}, "files": {"beatmap": ""}}
    assert arb.pick_source(tosu_payload=idle_tosu, osu_up=False, interlude_up=True) == "interlude"

def test_manual_source_cycle_m_key():
    arb = SourceArbiter()
    assert arb.cycle_mode() == "interlude"
    assert arb.cycle_mode() == "osu"
    assert arb.cycle_mode() == "auto"

def test_noln_overrides_without_mutating_ln_pref():
    eff, label = effective_ln_state(user_ln_enabled=True, no_ln_active=True)
    assert eff is False and "NoLN" in label
    eff2, label2 = effective_ln_state(user_ln_enabled=True, no_ln_active=False)
    assert eff2 is True and label2 == "LN on"

def test_interlude_non_4k_and_pause_rules():
    # Menu / LevelSelect (screen_type=3) must never add pause markers
    clear, add = should_mark_pause("interlude", screen_type=3, prev_time_ms=5000, new_time_ms=5000, pause_elapsed_s=1.0, jump_threshold_ms=2000, pause_detect_s=0.25)
    assert add is False
    # Backward seek in Practice/Replay (screen_type=5 or 7) clears pause markers
    clear2, add2 = should_mark_pause("interlude", screen_type=7, prev_time_ms=30000, new_time_ms=10000, pause_elapsed_s=0.0, jump_threshold_ms=2000, pause_detect_s=0.25)
    assert clear2 is True and add2 is False
```

Plus a headless test `test_interlude_non_4k_shows_invalid` verifying `calculation_loop` helper/dispatcher maps `keys=7` to `Invalid Beatmap` state without invoking `xdc1.exe`.

- [ ] **Step 2: Run tests to verify failure**

Run: `.venv\Scripts\pytest.exe tests/test_source_arbiter.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'source_arbiter'`)

- [ ] **Step 3: Implement `src/source_arbiter.py`, update `src/daniel.py`, and add `run_daniel.bat`**

- `src/source_arbiter.py`: implement `SourceArbiter` (`auto` / `interlude` / `osu`), `is_tosu_active_map`, `effective_ln_state`, `should_mark_pause`, and `compute_interlude_chart(...)` (preferring in-memory modded `notes` when present, falling back to `interlude_db.load_chart_notes(game_dir, chart_hash)`).
- `src/daniel.py`:
  - Bind `<m>` and `<M>` to cycle `SourceArbiter.mode`, forcing immediate UI reset and source switch.
  - Update `_source_loop` to probe `tosu` (only yielding immediately if `tosu` stays idle without map data when `Interlude.exe` is running), `osu!.exe`, and `Interlude.exe` according to `SourceArbiter`.
  - Update `handle_state` to support normalized Interlude frames (`screen_type`, `hash`, `mods_sig`, `no_ln`, `notes`, `rate`, `time_ms`, `playing`), suppress `LevelSelect` pause markers, and clear pause markers on backward seeks.
  - Update `calculation_loop` to calculate Interlude charts via `compute_interlude_chart` with `effective_ln_state(ln_enabled, current_no_ln)`, and update `draw_ln_label` to render `LN off (NoLN)` when `no_ln` is active.
  - Ensure `root.protocol("WM_DELETE_WINDOW", ...)` cleanly calls `interlude_reader.detach()` on exit so no orphan `InterludeReader.exe` stays alive.
- `run_daniel.bat`: launches `.venv\Scripts\pythonw.exe src\daniel.py` (with fallback console mode `--console` or error check).

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\pytest.exe tests/test_source_arbiter.py -v`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add src/source_arbiter.py src/daniel.py run_daniel.bat tests/test_source_arbiter.py
git commit -m "feat: integrate Interlude live source, modded notes, Replay rate, and source switching"
```

---

### Task 6: Full Suite Verification & Live Interlude Integration Check

**Files:**
- Test: `tests/test_upstream_smoke.py`, `tests/test_interlude_db.py`, `tests/test_interlude_memory.py`, `tests/test_source_arbiter.py`, `InterludeReader.Tests/NotesConverterTests.cs`

- [ ] **Step 1: Run all Python and .NET unit tests**

Run:
`.venv\Scripts\pytest.exe tests/ -v && dotnet test InterludeReader.Tests/InterludeReader.Tests.csproj`
Expected: all Python tests and all 4 .NET tests PASS.

- [ ] **Step 2: Verify live `InterludeReader` + `daniel.py` calculation against running `Interlude.exe`**

With `Interlude.exe` running on `D:\Games\Interlude-win64`, run a quick non-GUI integration check via `.venv\Scripts\python.exe` that attaches `InterludeReader`, reads the live chart + `rate` + `notes`, runs `algorithm.calculate_notes(...)`, and prints the resulting Dan label, rating, and skillsets cleanly, then `detach()`es cleanly with zero lingering processes.

- [ ] **Step 3: Check `git status` and commit any final test/launcher polish**

Run: `git status`
Expected: clean working tree with all tasks committed.
