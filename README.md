# Daniel — Interlude port

> **Daniel for [Interlude (YAVSRG)](https://yavsrg.net/)**, ported from [TheBagelOfMan/Daniel](https://github.com/TheBagelOfMan/Daniel).

This fork extends the original **Daniel** overlay to support **Interlude** as a live source alongside osu!mania.

---

## Features

- **Source switching** — idle osu! automatically yields to Interlude; press `M` to cycle manually
- **Replay rate** — when watching a replay in Interlude, the overlay uses the replay's original rate (not playback speed)

---

## Requirements

| Component | Version |
|-----------|---------|
| Python | 3.11+ |
| .NET SDK | 10.0+ |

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

Daniel launches by default as a frameless, click-through **HUD overlay**. When **Interlude** is active, `DanielHook.dll` hooks `glfw3.dll`'s OpenGL `SwapBuffers` via shared memory so the HUD renders directly inside Interlude in **Windowed, Borderless, and Fullscreen** modes. Pass `--window` to run as a regular window, `--no-hook` to disable DLL injection, or `--console` to keep a console window open:

```bat
run_daniel.bat --console
run_daniel.bat --window
run_daniel.bat --no-hook
```

### 4. (Optional) Build the OpenGL hook DLL (already included or build with MinGW g++)

```bat
g++ -shared -O2 -std=c++17 -static -o assets/DanielHook/DanielHook.dll DanielHook/dllmain.cpp -lopengl32 -lgdi32
```

The overlay opens automatically and shows **"Waiting…"** until a supported game is detected.

---

## Keyboard shortcuts

### Global hotkeys (work while playing Interlude / osu!)

| Hotkey | Action |
|--------|--------|
| `Ctrl+Shift+O` | Toggle **Lock / Unlock** overlay (click-through ↔ drag to move) |
| `Ctrl+Shift+M` | Cycle source mode: **Auto → Interlude → osu!** |
| `Ctrl+Shift+L` | Toggle **LN** (on / off) |
| `Ctrl+Shift+G` | Cycle display mode: **Compact → Statistics → Full** |

*(When unlocked or in `--window` mode, `O`, `M`, `L`, `Tab` also work directly when focused.)*

### Source modes

| Mode | Behaviour |
|------|-----------|
| **Auto** | Interlude takes priority when playing; falls back to osu! via tosu when idle |
| **Interlude** | Always read from Interlude (osu! is ignored) |
| **osu!** | Always read from osu! via tosu (Interlude is ignored) |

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
