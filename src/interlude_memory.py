"""Subprocess wrapper for InterludeReader.exe (Windows ClrMD JSON-line bridge)."""

import ctypes
import json
import os
import subprocess
import sys
import threading
from ctypes import wintypes

AVAILABLE = sys.platform == "win32"

if AVAILABLE:
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _TH32CS_SNAPPROCESS = 0x2

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
    _k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
    _k32.CloseHandle.argtypes = (wintypes.HANDLE,)


def find_interlude_pid() -> int | None:
    """Return the PID of a running Interlude.exe process on Windows, or None."""
    if not AVAILABLE:
        return None

    snap = _k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return None
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == "interlude.exe":
                return int(entry.th32ProcessID)
            ok = _k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snap)
    return None


def _default_exe_path() -> str:
    """Resolve InterludeReader.exe for both PyInstaller bundles and source runs."""
    if hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "InterludeReader", "InterludeReader.exe")
        if os.path.exists(bundled):
            return bundled
    src_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(src_dir, "..", "assets", "InterludeReader", "InterludeReader.exe"))


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _as_float(value, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


class InterludeReader:
    """Manage the InterludeReader.exe subprocess and cache per-chart note arrays."""

    def __init__(self, exe_path: str | None = None, pid_finder=None):
        self.exe_path = exe_path if exe_path is not None else _default_exe_path()
        self._pid_finder = pid_finder or find_interlude_pid
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._reader_thread: threading.Thread | None = None
        self._latest_frame: dict | None = None
        self._notes_cache: tuple[tuple[str, str, bool], list] | None = None
        self._exited = False
        self._generation = 0

    def _build_command(self, pid: int) -> list[str]:
        if self.exe_path.lower().endswith(".py"):
            return [sys.executable, self.exe_path, str(pid)]
        return [self.exe_path, str(pid)]

    def attach(self, pid: int | None = None) -> bool:
        """Spawn InterludeReader for the target PID and start reading frames."""
        if self.is_alive():
            return True
        self.detach()

        target_pid = pid if pid is not None else self._pid_finder()
        if target_pid is None or not os.path.exists(self.exe_path):
            return False

        cmd = self._build_command(int(target_pid))
        popen_kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)
        except OSError:
            return False

        with self._lock:
            self._generation += 1
            gen = self._generation
            self._proc = proc
            self._latest_frame = None
            self._notes_cache = None
            self._exited = False
            thread = threading.Thread(
                target=self._reader_loop,
                args=(proc, gen),
                daemon=True,
            )
            self._reader_thread = thread
            thread.start()
        return True

    def detach(self) -> None:
        """Terminate the helper process, close stdout, and reset cached state."""
        with self._lock:
            self._generation += 1
            proc = self._proc
            thread = self._reader_thread
            self._proc = None
            self._reader_thread = None
            self._latest_frame = None
            self._notes_cache = None
            self._exited = False

        if proc is not None:
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                        proc.wait(timeout=1.0)
                    except OSError:
                        pass
                except OSError:
                    pass
            if proc.stdout is not None:
                try:
                    proc.stdout.close()
                except OSError:
                    pass

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def is_alive(self) -> bool:
        """Return True while the helper subprocess is running and has not reported exit."""
        with self._lock:
            proc = self._proc
            exited = self._exited
        return proc is not None and not exited and proc.poll() is None

    def read(self) -> dict | None:
        """Return the latest normalized Interlude frame, or None when unavailable."""
        with self._lock:
            if self._proc is None or self._exited or self._latest_frame is None:
                return None
            frame = dict(self._latest_frame)
            if frame["notes"] is not None:
                frame["notes"] = list(frame["notes"])
            return frame

    def _normalize_frame(self, raw: dict) -> dict:
        screen_type = _as_int(raw.get("screen_type"), 0)
        chart_hash = raw.get("hash") or ""
        mods_sig = raw.get("mods_sig") or ""
        cache_key = (chart_hash, mods_sig, screen_type == 7)

        raw_notes = raw.get("notes")
        if raw_notes is not None:
            notes = raw_notes
            self._notes_cache = (cache_key, notes)
        elif self._notes_cache is not None and self._notes_cache[0] == cache_key:
            notes = self._notes_cache[1]
        else:
            self._notes_cache = None
            notes = None

        return {
            "source": "interlude",
            "game_dir": raw.get("game_dir") or "",
            "screen_type": screen_type,
            "hash": chart_hash,
            "keys": _as_int(raw.get("keys"), 0),
            "title": raw.get("title") or "",
            "diff": raw.get("diff") or "",
            "rate": _as_float(raw.get("rate"), 1.0),
            "time_ms": _as_float(raw.get("time_ms"), 0.0),
            "playing": bool(raw.get("playing", False)),
            "state_tag": _as_int(raw.get("state_tag"), 0),
            "loading": bool(raw.get("loading", False)),
            "mods_sig": mods_sig,
            "no_ln": bool(raw.get("no_ln", False)),
            "notes": notes,
        }

    def _reader_loop(self, proc: subprocess.Popen, gen: int) -> None:
        try:
            if proc.stdout is None:
                return
            for line in proc.stdout:
                with self._lock:
                    if self._generation != gen:
                        return
                text = line.strip()
                if not text:
                    continue
                try:
                    raw = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(raw, dict):
                    continue
                if not raw.get("ok"):
                    with self._lock:
                        if self._generation == gen:
                            self._exited = True
                            self._latest_frame = None
                    return
                with self._lock:
                    if self._generation != gen:
                        return
                    self._latest_frame = self._normalize_frame(raw)
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                if self._generation == gen:
                    self._exited = True
                    self._latest_frame = None
