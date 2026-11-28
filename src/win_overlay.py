"""Windows HUD overlay helpers: Win32 topmost styles, click-through, global hotkeys, and position persistence."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import time
from typing import Callable

GWL_EXSTYLE = -20

WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_NOSENDCHANGING = 0x0400

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_G = 0x47
VK_L = 0x4C
VK_M = 0x4D
VK_O = 0x4F

DEFAULT_ALPHA = 0.88
DEFAULT_X = 20
DEFAULT_Y = 20


def compute_ex_style(current_style: int, click_through: bool) -> int:
    """Return Win32 extended window style flags for a non-activating topmost HUD overlay."""
    style = (current_style & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST
    if click_through:
        style |= WS_EX_TRANSPARENT
    else:
        style &= ~WS_EX_TRANSPARENT
    return style


def _user32():
    if os.name != "nt" or not hasattr(ctypes, "windll"):
        return None
    u32 = ctypes.windll.user32
    if not getattr(u32, "_daniel_configured", False):
        u32.GetParent.argtypes = [wintypes.HWND]
        u32.GetParent.restype = wintypes.HWND
        u32.GetForegroundWindow.argtypes = []
        u32.GetForegroundWindow.restype = wintypes.HWND
        u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u32.GetAsyncKeyState.restype = ctypes.c_short
        u32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        u32.SetWindowPos.restype = wintypes.BOOL
        if hasattr(u32, "GetWindowLongPtrW"):
            u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
            u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        else:
            u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            u32.GetWindowLongW.restype = ctypes.c_long
            u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            u32.SetWindowLongW.restype = ctypes.c_long
        u32._daniel_configured = True
    return u32


def get_toplevel_hwnd(window) -> int:
    """Return the outer Win32 HWND for a Tk window (works with or without overrideredirect)."""
    u32 = _user32()
    wid = int(window.winfo_id())
    if u32 is None:
        return wid
    parent = int(u32.GetParent(wid))
    return parent if parent else wid


def _get_ex_style(u32, hwnd: int) -> int:
    if hasattr(u32, "GetWindowLongPtrW"):
        return int(u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE))
    return int(u32.GetWindowLongW(hwnd, GWL_EXSTYLE))


def _set_ex_style(u32, hwnd: int, style: int) -> None:
    if hasattr(u32, "SetWindowLongPtrW"):
        u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ctypes.c_ssize_t(style))
    else:
        u32.SetWindowLongW(hwnd, GWL_EXSTYLE, ctypes.c_long(style))


def apply_overlay_styles(hwnd: int, click_through: bool) -> bool:
    """Apply topmost, toolwindow, no-activate, and optional click-through styles on Windows."""
    u32 = _user32()
    if u32 is None or not hwnd:
        return False
    try:
        cur = _get_ex_style(u32, hwnd)
        new_style = compute_ex_style(cur, click_through=click_through)
        _set_ex_style(u32, hwnd, new_style)
        u32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        return True
    except Exception:
        return False


def reinforce_topmost(hwnd: int) -> bool:
    """Re-assert HWND_TOPMOST without activating or stealing focus."""
    u32 = _user32()
    if u32 is None or not hwnd:
        return False
    try:
        u32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOSENDCHANGING,
        )
        return True
    except Exception:
        return False


class TopmostKeeper:
    """Periodically re-assert HWND_TOPMOST, with burst re-asserts whenever foreground window changes."""

    def __init__(self, interval_s: float = 0.5, burst_ticks: int = 5) -> None:
        self.interval_s = interval_s
        self.burst_ticks = burst_ticks
        self._last_fg = 0
        self._burst_left = 0
        self._last_assert = 0.0

    def tick(self, hwnd: int, now: float | None = None) -> bool:
        u32 = _user32()
        if u32 is None or not hwnd:
            return False
        t = time.monotonic() if now is None else now
        try:
            fg = int(u32.GetForegroundWindow())
        except Exception:
            fg = 0
        if fg != self._last_fg:
            self._last_fg = fg
            if fg != hwnd:
                self._burst_left = self.burst_ticks
        if self._burst_left > 0:
            self._burst_left -= 1
            self._last_assert = t
            return reinforce_topmost(hwnd)
        if t - self._last_assert >= self.interval_s:
            self._last_assert = t
            return reinforce_topmost(hwnd)
        return False


class GlobalHotkeyPoller:
    """Edge-triggered global Ctrl+Shift+<key> poller via Win32 GetAsyncKeyState."""

    def __init__(self, bindings: dict[int, Callable[[], None]]) -> None:
        self._bindings = dict(bindings)
        self._was_down: dict[int, bool] = {vk: False for vk in bindings}

    def poll(self) -> list[int]:
        u32 = _user32()
        if u32 is None:
            return []
        ctrl_down = bool(u32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        shift_down = bool(u32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
        fired: list[int] = []
        for vk, cb in self._bindings.items():
            combo_down = ctrl_down and shift_down and bool(u32.GetAsyncKeyState(vk) & 0x8000)
            if combo_down and not self._was_down.get(vk, False):
                fired.append(vk)
                cb()
            self._was_down[vk] = combo_down
        return fired


def load_overlay_config(path: str) -> dict:
    """Load overlay position/alpha config from JSON, falling back to defaults."""
    cfg = {"x": DEFAULT_X, "y": DEFAULT_Y, "alpha": DEFAULT_ALPHA}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            if isinstance(raw.get("x"), (int, float)):
                cfg["x"] = int(raw["x"])
            if isinstance(raw.get("y"), (int, float)):
                cfg["y"] = int(raw["y"])
            if isinstance(raw.get("alpha"), (int, float)):
                cfg["alpha"] = max(0.35, min(1.0, float(raw["alpha"])))
    except Exception:
        pass
    return cfg


def save_overlay_config(path: str, x: int, y: int, alpha: float = DEFAULT_ALPHA) -> None:
    """Persist overlay screen coordinates and opacity to JSON."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"x": int(x), "y": int(y), "alpha": round(float(alpha), 2)}, f, indent=2)
    except Exception:
        pass
