import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import win_overlay


def test_compute_ex_style_preserves_layered_and_toggles_transparent():
    ws_ex_layered = 0x00080000
    initial = ws_ex_layered | win_overlay.WS_EX_APPWINDOW

    locked = win_overlay.compute_ex_style(initial, click_through=True)
    assert locked & ws_ex_layered
    assert not (locked & win_overlay.WS_EX_APPWINDOW)
    assert locked & win_overlay.WS_EX_TOOLWINDOW
    assert locked & win_overlay.WS_EX_NOACTIVATE
    assert locked & win_overlay.WS_EX_TOPMOST
    assert locked & win_overlay.WS_EX_TRANSPARENT

    unlocked = win_overlay.compute_ex_style(locked, click_through=False)
    assert unlocked & ws_ex_layered
    assert unlocked & win_overlay.WS_EX_TOOLWINDOW
    assert unlocked & win_overlay.WS_EX_NOACTIVATE
    assert unlocked & win_overlay.WS_EX_TOPMOST
    assert not (unlocked & win_overlay.WS_EX_TRANSPARENT)


def test_overlay_config_roundtrip_and_clamp(tmp_path):
    cfg_path = str(tmp_path / "overlay_config.json")
    defaults = win_overlay.load_overlay_config(cfg_path)
    assert defaults == {
        "x": win_overlay.DEFAULT_X,
        "y": win_overlay.DEFAULT_Y,
        "alpha": win_overlay.DEFAULT_ALPHA,
    }

    win_overlay.save_overlay_config(cfg_path, x=145, y=320, alpha=0.82)
    loaded = win_overlay.load_overlay_config(cfg_path)
    assert loaded == {"x": 145, "y": 320, "alpha": 0.82}

    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump({"x": 10, "y": 20, "alpha": 0.05}, f)
    clamped = win_overlay.load_overlay_config(cfg_path)
    assert clamped["alpha"] == 0.35


@pytest.mark.skipif(os.name != "nt", reason="Win32 HWND style check requires Windows")
def test_apply_overlay_styles_sets_64bit_topmost_and_click_through():
    import ctypes
    import tkinter as tk

    root = tk.Tk()
    try:
        root.overrideredirect(True)
        root.attributes("-alpha", 0.88)
        root.update_idletasks()
        hwnd = win_overlay.get_toplevel_hwnd(root)
        assert win_overlay.apply_overlay_styles(hwnd, click_through=True) is True
        ex_style = ctypes.windll.user32.GetWindowLongPtrW(hwnd, win_overlay.GWL_EXSTYLE)
        assert ex_style & win_overlay.WS_EX_TOPMOST
        assert ex_style & win_overlay.WS_EX_TRANSPARENT
        assert ex_style & win_overlay.WS_EX_TOOLWINDOW
        assert ex_style & win_overlay.WS_EX_NOACTIVATE
    finally:
        root.destroy()
