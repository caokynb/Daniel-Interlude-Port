# Daniel — Interlude Edition

> **A live 4K Dan & skillset overlay for [Interlude (YAVSRG)](https://yavsrg.net/)**, ported from [TheBagelOfMan/Daniel](https://github.com/TheBagelOfMan/Daniel).

This fork extends the original **Daniel** overlay to support **Interlude** as a live source alongside osu!mania, with no game file modifications and no administrator privileges required.

---

## Features

- 🎮 **Interlude support** — reads the currently playing chart directly from game memory (modded notes included)
- 🎯 **osu!mania support** — original Daniel behaviour via `tosu` / `osu_memory`, fully preserved
- 🔄 **Auto source switching** — idle osu! automatically yields to Interlude; press `M` to cycle manually
- ⏪ **Replay-aware rate** — when watching a replay in Interlude, the overlay uses the replay's original rate (not playback speed)
- 🚫 **NoLN mode** — press `N` to treat all long notes as taps without touching your in-game LN setting
- 📊 **Live skillset graph** — Jacks, Chordstream, Stream, Stamina, Technical, LN, and overall rating

---

## Requirements

| Component | Version |
|-----------|---------|
| Python | 3.11+ |
| .NET SDK | 10.0+ |
| Interlude | Any recent build at a fixed path (default: `D:\Games\Interlude-win64`) |
| osu! + tosu | Optional — only needed for osu!mania source |

> **Windows only.** The ClrMD memory reader targets Windows x64.

---

## Installation

### 1. Clone the repo

```bat
git clone https://github.com/<your-username>/daniel-interlude.git
cd daniel-interlude
```

### 2. Create a Python virtual environment and install dependencies

```bat
python -m venv .venv
.venv\Scripts\pip install numpy pillow websocket-client
```

### 3. Build the Interlude memory bridge

```bat
dotnet build InterludeReader/InterludeReader.csproj -c Release -o assets/InterludeReader
```

This produces `assets\InterludeReader\InterludeReader.exe`, which is called automatically at runtime.

---

## Running

```bat
run_daniel.bat
```

Or, to keep a console window open (useful for seeing logs):

```bat
run_daniel.bat --console
```

The overlay window opens automatically. It will show a **"Waiting…"** screen until a supported game is detected.

---

## Interlude path configuration

By default the overlay looks for Interlude at `D:\Games\Interlude-win64`.

If your Interlude is installed elsewhere, open `src/source_arbiter.py` and change:

```python
INTERLUDE_DEFAULT_DIR = r"D:\Games\Interlude-win64"
```

---

## Keyboard shortcuts

| Key | Action |
|-----|--------|
| `M` | Cycle source mode: **Auto → Interlude → osu!** |
| `N` | Toggle **NoLN** (treat LNs as taps) |

### Source modes

| Mode | Behaviour |
|------|-----------|
| **Auto** | Interlude takes priority when playing; falls back to osu! via tosu when idle |
| **Interlude** | Always read from Interlude (osu! is ignored) |
| **osu!** | Always read from osu! via tosu (Interlude is ignored) |

---

## How it works

```
Interlude.exe (running)
       │
       │  ClrMD (read-only attach, no suspend)
       ▼
InterludeReader.exe   ──(JSON over stdout)──▶   src/interlude_memory.py
                                                        │
                                                        ▼
                                               src/source_arbiter.py
                                                        │
                                               src/algorithm.py  ──▶  assets/xdc1.exe
                                                        │
                                                        ▼
                                                   src/daniel.py  (Tk overlay)
```

- **InterludeReader.exe** attaches to `Interlude.exe` with ClrMD in read-only mode (no suspend, no elevation needed) and dumps the current screen state, modded chart notes, and replay rate as a JSON frame every ~100 ms.
- **source_arbiter.py** decides which source is active, applies the NoLN override, and validates that the chart is 4K.
- **algorithm.py** feeds the note sequence into **xdc1.exe** (the original Daniel rating engine) and parses the results.
- **daniel.py** renders the Tk overlay window and the skillset graph.

---

## Project structure

```
daniel-interlude/
├── src/
│   ├── daniel.py            # Main overlay window (Tkinter)
│   ├── algorithm.py         # Dan/skillset calculation
│   ├── source_arbiter.py    # Multi-source switching logic
│   ├── interlude_memory.py  # Interlude memory reader (subprocess wrapper)
│   ├── interlude_db.py      # charts.db BLOB decoder (read-only fallback)
│   ├── osu_memory.py        # osu! memory reader (original Daniel)
│   ├── osu_file_parser.py   # .osu file parser (original Daniel)
│   ├── dan_scale.py         # Dan scale definitions (original Daniel)
│   └── graph_fast.py        # Skillset graph renderer (original Daniel)
├── InterludeReader/         # C# .NET 10 ClrMD bridge
│   ├── ClrInterludeProbe.cs # Memory inspection logic
│   ├── NotesConverter.cs    # Raw bytes → note sequence
│   └── Program.cs           # JSON stdout emitter
├── InterludeReader.Tests/   # xUnit tests for the bridge
├── tests/                   # Python pytest tests
├── assets/
│   ├── xdc1.exe             # Rating engine (from original Daniel)
│   └── icon.ico
└── run_daniel.bat           # Launcher script
```

---

## Running the tests

```bat
rem Python tests (17 tests)
.venv\Scripts\pytest tests/ -v

rem C# tests (4 tests)
dotnet test InterludeReader.Tests/InterludeReader.Tests.csproj
```

---

## Credits & License

- **Original Daniel** — [TheBagelOfMan/Daniel](https://github.com/TheBagelOfMan/Daniel) (MIT License)  
  The rating engine (`xdc1.exe`), skillset algorithm, graph renderer, osu! memory reader, and dan scale are taken directly from the original project.

- **Interlude (YAVSRG)** — [YAVSRG/YAVSRG](https://github.com/YAVSRG/YAVSRG)  
  This project reads Interlude's process memory in a read-only, non-invasive manner using [ClrMD](https://github.com/microsoft/clrmd). No game files are modified.

- **ClrMD** — [microsoft/clrmd](https://github.com/microsoft/clrmd) (MIT License)

This project is released under the **MIT License** — see [LICENSE](LICENSE) for details.
