import os
import sys
import json
import socket
import time
import threading
import ctypes
import tkinter as tk

import numpy as np
import websocket

import algorithm
import dan_scale
import gl_overlay
import interlude_memory
import osu_memory
import source_arbiter
import win_overlay
from graph_fast import FastGraph


def resource_path(relative_path):
    """Get absolute path to resource — works for dev and when compiled with PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    src_dir = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.join(src_dir, relative_path)
    if os.path.exists(candidate):
        return candidate
    assets_candidate = os.path.normpath(os.path.join(src_dir, "..", "assets", relative_path))
    if os.path.exists(assets_candidate):
        return assets_candidate
    return candidate


# --- Constants ---

TOSU_HOST = "localhost"
TOSU_PORT = 24050
TOSU_WS = f"ws://{TOSU_HOST}:{TOSU_PORT}/websocket/v2"
# how often to look for tosu and for osu!, and how often to read osu! directly.
TOSU_RECHECK_S = 1.0
OSU_RECHECK_S = 0.5
NATIVE_POLL_S = 0.03

BREAK_ZERO_THRESHOLD_MS = 400
TIME_JUMP_THRESHOLD_MS = 2000
PAUSE_DETECT_S = 0.25
_OSU_TIMEOUT = 1.0

MODE_COMPACT = 0
MODE_STATISTICS = 1
MODE_FULL = 2
MODE_NAMES = ["compact", "statistics", "full"]

GRAPH_HEIGHT = 250
BAR_HEIGHT = 152
WINDOW_WIDTH = 650

COMPACT_HEIGHT = 98
STATISTICS_HEIGHT = 152
FULL_HEIGHT = GRAPH_HEIGHT + BAR_HEIGHT

COMPACT_WIDTH = 550
STATISTICS_WIDTH = 650
FULL_WIDTH = 650

MODE_HEIGHTS = {
    MODE_COMPACT: COMPACT_HEIGHT,
    MODE_STATISTICS: STATISTICS_HEIGHT,
    MODE_FULL: FULL_HEIGHT,
}
MODE_WIDTHS = {
    MODE_COMPACT: COMPACT_WIDTH,
    MODE_STATISTICS: STATISTICS_WIDTH,
    MODE_FULL: FULL_WIDTH,
}

BG_COLOR = "#000000"
PREFIX_FILL = "#FFFFFF"

FONT_SCALE = float(os.environ.get("DANIEL_FONT_SCALE", "1.0" if os.name == "nt" else "0.67"))


def _font_size(size):
    # negative is pixels, which tk scaling never touches (Windows resets it on a display change).
    return -max(8, int(round(size * FONT_SCALE)))


FONT_PREFIX = ("Segoe UI Semibold", _font_size(30))
FONT_DAN = ("Segoe UI Bold", _font_size(45))
FONT_LIVE = ("Segoe UI Semibold", _font_size(27))
FONT_LIVE_META = ("Segoe UI", _font_size(21))
FONT_SKILLSET = ("Segoe UI Semibold", _font_size(29))
FONT_CONNECTION = ("Segoe UI Semibold", _font_size(18))

PREFIX_Y_OFFSET = 4.1
SKILLSET_RELEVANCE_FRACTION = 0.20

DAN_COLORS = {
    "4th":     "#FFFFFF",
    "5th":     "#FFFFFF",
    "6th":     "#FFFFFF",
    "7th":     "#FFFFFF",
    "8th":     "#FFFFFF",
    "9th":     "#FFFFFF",
    "10th":    "#FFFFFF",
    "Alpha":   "#ff5a5a",
    "Beta":    "#ffd84d",
    "Gamma":   "#00ffd5",
    "Delta":   "#ff7b00",
    "Epsilon": "#ff7a9e",
    "Zeta":    "#D7F7FF",
    "Eta":     "#ff2b2b",
    "Theta":   "#CC00FF",
    "Iota":    "#FFFFFF",
    "Kappa":   "#FFFFFF",
    "Lambda":  "#4dff88",
    "Mu":      "#5aa9ff",
    "Nu":      "#b88aff",
    "Xi":      "#ff66cc",
    "Omicron": "#ffe066",
    "Pi":      "#66ffe0",
    "Rho":     "#ff884d",
    "Sigma":   "#a3ff4d",
    "Tau":     "#4dd2ff",
    "Upsilon": "#d966ff",
    "Phi":     "#ff4d6a",
    "Chi":     "#ffd280",
    "Psi":     "#80ffaa",
    "Omega":   "#ff3385",
    "Aleph":   "#ff6b6b",
    "Bet":     "#feca57",
    "Gimel":   "#48dbfb",
    "Dalet":   "#ff9f43",
    "He":      "#ff9ff3",
    "Vav":     "#54a0ff",
    "Zayin":   "#1dd1a1",
    "Chet":    "#ee5253",
    "Tet":     "#c8d6e5",
    "Yod":     "#00d2d3",
    "Kaf":     "#ff6348",
    "Lamed":   "#7bed9f",
    "Mem":     "#70a1ff",
    "Nun":     "#eccc68",
    "Samekh":  "#ff7f50",
    "Ayin":    "#a29bfe",
    "Pe":      "#fd79a8",
    "Tsadi":   "#55efc4",
    "Qof":     "#81ecec",
    "Resh":    "#fab1a0",
    "Shin":    "#ffeaa7",
    "Tav":     "#ff4757",
}

DAN_MEANS = dan_scale.DAN_MEANS
ORDER = dan_scale.ORDER
DAN_ORDER_START = dan_scale.DAN_ORDER_START


# --- State ---

lock = threading.Lock()

current_map = None
current_rate = 1.0  # clock rate: 1.5 for DT, 0.75 for HT, anything on lazer
last_state = None
current_song_time_ms = 0

_ws_receive_time = 0.0
_ws_song_time_ms = 0
_prev_song_time_ms = 0
_prev_receive_time = 0.0
_last_message_time = 0.0

_paused = False
_pause_time_ms = 0
_frozen_interp_ms = 0.0
_time_changed_at = 0.0

loading = False
loading_step = 0
_last_loading_dot = 0.0

current_strain_data = None
current_skillset_data = None
current_sections = []
connection_phase = "connecting"
source_name = "tosu"  # who is feeding map data: "tosu", "osu!", or "Interlude"
arbiter = source_arbiter.SourceArbiter()
current_no_ln = False
current_interlude_notes = None
current_screen_type = None
current_map_title = ""
_active_tosu_ws = None
_source_switch_event = threading.Event()
_tosu_idle_until = 0.0
_osu_reader = osu_memory.StableReader() if osu_memory.AVAILABLE else None
_interlude_reader = interlude_memory.InterludeReader()

_last_dan_label = "."
_last_dan_numeric = ""
current_mode = MODE_FULL
ln_enabled = True


# --- Window / Overlay setup ---

OVERLAY_MODE = "--window" not in sys.argv
NO_HOOK_FLAG = "--no-hook" in sys.argv
OVERLAY_CONFIG_PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "overlay_config.json"))
_overlay_cfg = win_overlay.load_overlay_config(OVERLAY_CONFIG_PATH)
overlay_locked = OVERLAY_MODE
_overlay_hwnd = 0
_drag_offset = (0, 0)
_topmost_keeper = win_overlay.TopmostKeeper(interval_s=0.5, burst_ticks=6)
_shared_hud = gl_overlay.SharedHudMemory() if (OVERLAY_MODE and not NO_HOOK_FLAG) else None
_hud_renderer = gl_overlay.HudImageRenderer(font_scale=FONT_SCALE, bg_alpha=_overlay_cfg["alpha"]) if _shared_hud else None
_gl_hook_active = False
_hook_shutdown_event = None
_tk_withdrawn = False
_gl_hud_dirty = True
_last_live_hud_state = None

if os.name == "nt" and hasattr(ctypes, "windll"):
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

root = tk.Tk()
root.tk.call("tk", "scaling", 1.0)
root.title("Daniel by TheBagelOfMan")
if OVERLAY_MODE:
    root.overrideredirect(True)
    root.geometry(f"{WINDOW_WIDTH}x{FULL_HEIGHT}+{_overlay_cfg['x']}+{_overlay_cfg['y']}")
    try:
        root.attributes("-alpha", _overlay_cfg["alpha"])
    except Exception:
        pass
else:
    root.geometry(f"{WINDOW_WIDTH}x{FULL_HEIGHT}")
root.resizable(False, False)
root.configure(bg=BG_COLOR)
root.attributes("-topmost", True)


def _set_dark_title_bar(window):
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


root.update_idletasks()
if OVERLAY_MODE:
    _overlay_hwnd = win_overlay.get_toplevel_hwnd(root)
    win_overlay.apply_overlay_styles(_overlay_hwnd, click_through=overlay_locked)
else:
    _set_dark_title_bar(root)

_icon_path = resource_path("icon.ico")
if os.path.exists(_icon_path):
    try:
        root.iconbitmap(_icon_path)
    except Exception:
        pass

_icon_png_path = resource_path("icon.png")
if os.path.exists(_icon_png_path):
    try:
        _icon_img = tk.PhotoImage(file=_icon_png_path)
        root.iconphoto(True, _icon_img)
    except Exception:
        pass

canvas = tk.Canvas(root, width=WINDOW_WIDTH, height=FULL_HEIGHT, bg=BG_COLOR, highlightthickness=0)
canvas.pack(expand=True, fill="both")

graph = FastGraph(canvas, GRAPH_HEIGHT, WINDOW_WIDTH)

text_items = []
live_items = []
skillset_items = []
accent_bar = None
current_bar_color = "#333333"
_connection_items = []
_last_live_key = None


# --- Drawing helpers ---

def rgb(hex_color):
    r, g, b = root.winfo_rgb(hex_color)
    return r // 256, g // 256, b // 256


def lerp_color(c1, c2, t):
    r1, g1, b1 = rgb(c1)
    r2, g2, b2 = rgb(c2)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def draw_text(x, y, text, fill, font, anchor="w"):
    return [canvas.create_text(x, y, text=text, fill=fill, font=font, anchor=anchor)]


def draw_outline_text(x, y, text, fill, outline, font):
    items = []
    for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]:
        items.append(canvas.create_text(x + ox, y + oy, text=text, fill=outline, font=font, anchor="w"))
    items.append(canvas.create_text(x, y, text=text, fill=fill, font=font, anchor="w"))
    return items


# drawn like "? ? ? ? ?": black text outlined in white, with a white bar.
OUTLINED_DANS = ("Iota", "Kappa")


def is_outlined_text(text):
    return text == "? ? ? ? ?" or text.split(" ")[0] in OUTLINED_DANS


def is_loading_text(text):
    return text in (".", "..", "...")


def _get_text_y_offset():
    return GRAPH_HEIGHT if current_mode == MODE_FULL else 0


# --- Connection screen ---

def _draw_connection_screen():
    global _connection_items, _gl_hud_dirty

    for item in _connection_items:
        canvas.delete(item)
    _connection_items.clear()

    if connection_phase == "ready":
        return

    _gl_hud_dirty = True

    if connection_phase == "connecting":
        target = arbiter.mode.capitalize() if arbiter.mode != "auto" else "osu! / Interlude"
        label = f"Waiting for {target}..."
    else:
        label = f"{source_name} connected - waiting for map data"

    cx, cy = MODE_WIDTHS[current_mode] // 2, MODE_HEIGHTS[current_mode] // 2
    if OVERLAY_MODE:
        lock_state = "Locked" if overlay_locked else "Unlocked (drag to move)"
        note = f"Source: {arbiter.mode.capitalize()} | {lock_state}"
        note2 = "Ctrl+Shift+M: Source | L: LN | G: Mode | O: Lock/Move"
    else:
        note = f"Source: {arbiter.mode.capitalize()} | M: switch | L: LN"
        note2 = ""
    title = canvas.create_text(
        cx, cy - 22,
        text=label, fill="#AAAAAA",
        font=FONT_CONNECTION, anchor="center",
    )
    _connection_items.append(title)
    if note:
        _connection_items.append(canvas.create_text(
            cx, cy + 8, text=note, fill="#AAAAAA", font=FONT_CONNECTION, anchor="center",
        ))
    if note2:
        _connection_items.append(canvas.create_text(
            cx, cy + 34, text=note2, fill="#777777", font=("Segoe UI", _font_size(14)), anchor="center",
        ))


def _clear_connection_screen():
    global _connection_items

    for item in _connection_items:
        canvas.delete(item)
    _connection_items.clear()

    if current_mode == MODE_FULL and _last_dan_label not in ("Invalid Beatmap", ".", "..", "..."):
        graph.show()


def _clear_normal_ui():
    global text_items, live_items, skillset_items, accent_bar, _last_live_key

    for item in text_items:
        canvas.delete(item)
    text_items.clear()

    for item in live_items:
        canvas.delete(item)
    live_items.clear()
    _last_live_key = None

    for item in skillset_items:
        canvas.delete(item)
    skillset_items.clear()

    if accent_bar:
        canvas.delete(accent_bar)
        accent_bar = None

    graph.hide()


def _clear_invalid_ui():
    global live_items, skillset_items, _last_live_key
    for item in live_items:
        canvas.delete(item)
    live_items.clear()
    _last_live_key = None
    for item in skillset_items:
        canvas.delete(item)
    skillset_items.clear()
    graph.hide()


# --- UI components ---

def get_relevant_skillsets(skillset_data):
    overall, skillsets = skillset_data
    threshold = overall * SKILLSET_RELEVANCE_FRACTION
    ranked = sorted(((k, v) for k, v in skillsets.items() if v > 0), key=lambda x: x[1], reverse=True)
    # skillsets within the threshold of overall, and always at least the top one.
    return [kv for i, kv in enumerate(ranked) if i == 0 or overall - kv[1] <= threshold][:3]


def draw_skillsets(skillset_data, color):
    global skillset_items
    for item in skillset_items:
        canvas.delete(item)
    skillset_items.clear()

    if current_mode == MODE_COMPACT or skillset_data is None:
        return

    top3 = get_relevant_skillsets(skillset_data)
    if not top3:
        return

    skillset_str = ", ".join(key.capitalize() for key, _ in top3)
    y = _get_text_y_offset() + 118
    skillset_items += draw_text(14, y, skillset_str, "#FFFFFF", FONT_SKILLSET)


def draw_accent_bar():
    global accent_bar
    if accent_bar:
        canvas.delete(accent_bar)
    h = MODE_HEIGHTS[current_mode]
    accent_bar = canvas.create_rectangle(0, 0, 6, h, fill=current_bar_color, outline="")
    return accent_bar


def fade_items(text_item, bar_item, start_color, end_color, steps=14):
    global current_bar_color, _gl_hud_dirty

    def _step(i):
        global current_bar_color, _gl_hud_dirty
        if i < steps:
            color = lerp_color(start_color, end_color, i / steps)
            canvas.itemconfig(text_item, fill=color)
            canvas.itemconfig(bar_item, fill=color)
            current_bar_color = color
            _gl_hud_dirty = True
            root.after(15, lambda: _step(i + 1))
        else:
            canvas.itemconfig(text_item, fill=end_color)
            canvas.itemconfig(bar_item, fill=end_color)
            current_bar_color = end_color
            _gl_hud_dirty = True
            if current_mode == MODE_FULL:
                graph.set_color(end_color)

    _step(0)


def update_dan_text(dan_label, dan_numeric):
    global text_items, current_bar_color, _gl_hud_dirty

    if connection_phase != "ready":
        return

    for item in text_items:
        canvas.delete(item)
    text_items.clear()

    if is_loading_text(dan_label):
        fill = "#888888"
        new_bar_color = "#333333"
    else:
        if dan_label.startswith("<"):
            fill = "#7DF0FF"
            new_bar_color = fill
        else:
            base = dan_label.split()[0]
            fill = DAN_COLORS.get(base, "#FFFFFF")
            new_bar_color = fill

    bar = draw_accent_bar()
    y_off = _get_text_y_offset()
    y = y_off + 26
    prefix_y = y + PREFIX_Y_OFFSET

    prefix = draw_text(14, prefix_y, "Est. Dan:", PREFIX_FILL, FONT_PREFIX)
    text_items.extend(prefix)

    bbox = canvas.bbox(prefix[-1])
    pw = bbox[2] - bbox[0] if bbox else 0
    xpos = 14 + pw + 8

    if is_outlined_text(dan_label):
        dan_items = draw_outline_text(xpos, y, dan_label, fill="#000000", outline="#FFFFFF", font=FONT_DAN)
        new_bar_color = "#FFFFFF"
    else:
        dan_items = draw_text(xpos, y, dan_label, current_bar_color, FONT_DAN)

    text_items.extend(dan_items)

    if not is_loading_text(dan_label) and dan_numeric:
        dan_bbox = canvas.bbox(dan_items[-1])
        numeric_x = (dan_bbox[2] if dan_bbox else xpos) + 10
        text_items.extend(draw_text(numeric_x, prefix_y, f"({dan_numeric})", "#FFFFFF", FONT_PREFIX))

    text_items.extend(draw_ln_label())

    if current_mode != MODE_COMPACT:
        draw_skillsets(current_skillset_data, new_bar_color if not is_loading_text(dan_label) else "#333333")
    else:
        for item in skillset_items:
            canvas.delete(item)
        skillset_items.clear()

    if current_mode == MODE_FULL:
        graph.set_color(
            new_bar_color if (is_loading_text(dan_label) or is_outlined_text(dan_label)) else current_bar_color
        )

    if not is_loading_text(dan_label) and not is_outlined_text(dan_label):
        fade_items(dan_items[-1], bar, current_bar_color, new_bar_color)
    else:
        canvas.itemconfig(bar, fill=new_bar_color)
        current_bar_color = new_bar_color
        if not is_outlined_text(dan_label):
            canvas.itemconfig(dan_items[-1], fill=fill)

    with lock:
        live_ms = _frozen_interp_ms if _paused else _ws_song_time_ms
        live_rate = current_rate
    update_live_section_ui(live_ms, live_rate, force=True)
    _gl_hud_dirty = True


def update_live_section_ui(song_time_ms, rate, force=False):
    """Draw the live per-section Dan row for the active playback position."""
    global live_items, _last_live_key, _last_live_hud_state, _gl_hud_dirty

    if connection_phase != "ready":
        return

    with lock:
        sections = list(current_sections)

    if loading or _last_dan_label in ("Invalid Beatmap", ".", "..", "...") or not sections:
        key = ("idle", current_mode, loading)
        if not force and key == _last_live_key:
            return
        _last_live_key = key
        _last_live_hud_state = None
        _gl_hud_dirty = True
        for item in live_items:
            canvas.delete(item)
        live_items.clear()
        if not loading and _last_dan_label == "Invalid Beatmap":
            return
        y = _get_text_y_offset() + 72
        live_items.extend(draw_text(14, y, "Live: --", "#666666", FONT_LIVE_META))
        return

    match = source_arbiter.find_active_section(sections, song_time_ms, rate)
    key = (match[0] if match is not None else "break", current_mode, round(rate, 3))
    if not force and key == _last_live_key:
        return
    _last_live_key = key
    _gl_hud_dirty = True

    for item in live_items:
        canvas.delete(item)
    live_items.clear()

    y = _get_text_y_offset() + 72
    prefix = draw_text(14, y + 1, "Live:", "#BBBBBB", FONT_LIVE_META)
    live_items.extend(prefix)
    bbox = canvas.bbox(prefix[-1])
    xpos = (bbox[2] if bbox else 64) + 8

    if match is None:
        _last_live_hud_state = {"break": True}
        live_items.extend(draw_text(xpos, y, "Break", "#777777", FONT_LIVE))
        return

    sec_idx, sec = match
    sec_dan = sec["dan"]
    if sec_dan > 0:
        lbl, num = get_dan_from_diff(sec_dan)
    else:
        lbl, num = f"<{ORDER[0]} Low", "N/A"

    if lbl.startswith("<"):
        fill = "#7DF0FF"
    else:
        base = lbl.split()[0]
        fill = DAN_COLORS.get(base, "#FFFFFF")

    if is_outlined_text(lbl):
        dan_items = draw_outline_text(xpos, y, lbl, fill="#000000", outline="#FFFFFF", font=FONT_LIVE)
    else:
        dan_items = draw_text(xpos, y, lbl, fill, FONT_LIVE)
    live_items.extend(dan_items)

    if num != "N/A":
        db = canvas.bbox(dan_items[-1])
        nx = (db[2] if db else xpos) + 8
        live_items.extend(draw_text(nx, y + 1, f"({num})", "#DDDDDD", FONT_LIVE_META))

    t_start_s = source_arbiter.format_time_ms(sec["start"] * rate)
    t_end_s = source_arbiter.format_time_ms(sec["end"] * rate)
    sk = sec.get("skillset") or ""
    if current_mode != MODE_COMPACT and sk:
        meta = f"[{t_start_s}-{t_end_s} · {sk.capitalize()}]"
    else:
        meta = f"[{t_start_s}-{t_end_s}]"
    live_items.extend(draw_text(MODE_WIDTHS[current_mode] - 14, y + 1, meta, "#999999", FONT_LIVE_META, anchor="e"))
    _last_live_hud_state = {
        "break": False,
        "label": lbl,
        "numeric": num,
        "color": fill,
        "outlined": is_outlined_text(lbl),
        "meta": meta,
    }


def draw_ln_label():
    """Draw LN on/off on the skillset row, right-aligned; L toggles it."""
    if current_mode == MODE_COMPACT:
        return []
    eff_ln, label = source_arbiter.effective_ln_state(ln_enabled, current_no_ln)
    fill = "#FFFFFF" if eff_ln else "#888888"
    y = _get_text_y_offset() + 118
    return draw_text(MODE_WIDTHS[current_mode] - 14, y, label, fill, FONT_SKILLSET, anchor="e")


def toggle_ln(event=None):
    global ln_enabled
    ln_enabled = not ln_enabled
    print(f"[LN] {'On' if ln_enabled else 'Off'}")
    if connection_phase == "ready":
        update_dan_text(_last_dan_label, _last_dan_numeric)


def cycle_source_mode(event=None):
    global connection_phase, last_state, _paused, current_map, current_no_ln, current_interlude_notes, current_screen_type, current_sections
    new_mode = arbiter.cycle_mode()
    print(f"[SourceMode] Switched to {new_mode}")
    with lock:
        current_map = None
        current_no_ln = False
        current_interlude_notes = None
        current_screen_type = None
        current_sections = []
    last_state = None
    _paused = False
    connection_phase = "connecting"
    _clear_normal_ui()
    _draw_connection_screen()
    _source_switch_event.set()
    ws = _active_tosu_ws
    if ws is not None:
        try:
            ws.close()
        except Exception:
            pass


def set_dan_text(label, numeric):
    root.after(0, lambda: update_dan_text(label, numeric))


# --- Mode switching ---

def _apply_mode():
    h = MODE_HEIGHTS[current_mode]
    w = MODE_WIDTHS[current_mode]
    root.geometry(f"{w}x{h}")
    canvas.configure(width=w, height=h)

    if current_mode == MODE_FULL:
        with lock:
            strain_snap = current_strain_data
            sec_snap = list(current_sections)
        if strain_snap is not None:
            graph.set_data(*strain_snap)
            graph.set_color(current_bar_color)
        graph.show()
        if sec_snap:
            graph.set_section_markers(sec_snap)
    else:
        graph.hide()

    if connection_phase != "ready":
        _draw_connection_screen()
    else:
        update_dan_text(_last_dan_label, _last_dan_numeric)


def cycle_mode(event=None):
    global current_mode
    current_mode = (current_mode + 1) % 3
    _apply_mode()
    print(f"[Mode] Switched to {MODE_NAMES[current_mode]}")


def _sync_overlay_visibility():
    global _tk_withdrawn, _gl_hud_dirty
    use_gl = OVERLAY_MODE and _gl_hook_active and overlay_locked and _shared_hud is not None
    if use_gl:
        if not _tk_withdrawn:
            root.withdraw()
            _tk_withdrawn = True
            _gl_hud_dirty = True
    else:
        if _shared_hud is not None:
            _shared_hud.hide()
        if _tk_withdrawn:
            root.deiconify()
            _tk_withdrawn = False
            if OVERLAY_MODE:
                win_overlay.apply_overlay_styles(_overlay_hwnd, click_through=overlay_locked)


def _publish_gl_hud():
    if _shared_hud is None or _hud_renderer is None:
        return
    w = MODE_WIDTHS[current_mode]
    h = MODE_HEIGHTS[current_mode]
    px, py = _overlay_cfg["x"], _overlay_cfg["y"]
    if connection_phase != "ready":
        if connection_phase == "connecting":
            target = arbiter.mode.capitalize() if arbiter.mode != "auto" else "osu! / Interlude"
            label = f"Waiting for {target}..."
        else:
            label = f"{source_name} connected - waiting for map data"
        note = f"Source: {arbiter.mode.capitalize()} | GL Hook Active"
        note2 = "Ctrl+Shift+M: Source | L: LN | G: Mode | O: Move"
        rgba = _hud_renderer.render_connection(w, h, label, note, note2)
        _shared_hud.publish(rgba, w, h, px, py, visible=True)
        return

    eff_ln, ln_lbl = source_arbiter.effective_ln_state(ln_enabled, current_no_ln)
    sk_str = ""
    if current_mode != MODE_COMPACT and current_skillset_data is not None:
        top3 = get_relevant_skillsets(current_skillset_data)
        if top3:
            sk_str = ", ".join(k.capitalize() for k, _ in top3)

    graph_rgb, sec_xs, pause_xs = (None, [], [])
    if current_mode == MODE_FULL and _last_dan_label not in ("Invalid Beatmap", ".", "..", "..."):
        graph_rgb, sec_xs, pause_xs = graph.get_hud_state()

    rgba = _hud_renderer.render_hud(
        width=w,
        height=h,
        bar_color=current_bar_color,
        dan_label=_last_dan_label,
        dan_numeric=_last_dan_numeric,
        outlined=is_outlined_text(_last_dan_label),
        is_loading=is_loading_text(_last_dan_label),
        live_state=_last_live_hud_state,
        skillset_str=sk_str,
        ln_label=ln_lbl,
        ln_enabled=eff_ln,
        compact=(current_mode == MODE_COMPACT),
        graph_rgb=graph_rgb,
        graph_height=GRAPH_HEIGHT if current_mode == MODE_FULL else 0,
        section_xs=sec_xs,
        pause_xs=pause_xs,
    )
    _shared_hud.publish(rgba, w, h, px, py, visible=True)


def toggle_overlay_lock(event=None):
    global overlay_locked, _gl_hud_dirty
    if not OVERLAY_MODE:
        return
    overlay_locked = not overlay_locked
    _sync_overlay_visibility()
    if not _tk_withdrawn:
        win_overlay.apply_overlay_styles(_overlay_hwnd, click_through=overlay_locked)
    if overlay_locked:
        canvas.configure(highlightthickness=0)
        if not _tk_withdrawn:
            _overlay_cfg["x"] = root.winfo_x()
            _overlay_cfg["y"] = root.winfo_y()
        win_overlay.save_overlay_config(
            OVERLAY_CONFIG_PATH, _overlay_cfg["x"], _overlay_cfg["y"], _overlay_cfg["alpha"]
        )
        _gl_hud_dirty = True
        print("[Overlay] Locked (click-through ON)")
    else:
        canvas.configure(highlightthickness=1, highlightbackground="#888888")
        print("[Overlay] Unlocked (drag to move, Ctrl+Shift+O to lock)")
    if connection_phase != "ready":
        _draw_connection_screen()


def _on_drag_start(event):
    global _drag_offset
    if not OVERLAY_MODE or overlay_locked:
        return
    _drag_offset = (event.x_root - root.winfo_x(), event.y_root - root.winfo_y())


def _on_drag_motion(event):
    if not OVERLAY_MODE or overlay_locked:
        return
    nx = event.x_root - _drag_offset[0]
    ny = event.y_root - _drag_offset[1]
    _overlay_cfg["x"] = nx
    _overlay_cfg["y"] = ny
    root.geometry(f"+{nx}+{ny}")


def _on_drag_release(event):
    if not OVERLAY_MODE or overlay_locked:
        return
    _overlay_cfg["x"] = root.winfo_x()
    _overlay_cfg["y"] = root.winfo_y()
    win_overlay.save_overlay_config(
        OVERLAY_CONFIG_PATH, _overlay_cfg["x"], _overlay_cfg["y"], _overlay_cfg["alpha"]
    )


_hotkey_poller = win_overlay.GlobalHotkeyPoller({
    win_overlay.VK_M: cycle_source_mode,
    win_overlay.VK_L: toggle_ln,
    win_overlay.VK_G: cycle_mode,
    win_overlay.VK_O: toggle_overlay_lock,
})

canvas.bind("<ButtonPress-1>", _on_drag_start)
canvas.bind("<B1-Motion>", _on_drag_motion)
canvas.bind("<ButtonRelease-1>", _on_drag_release)

root.bind("<Tab>", cycle_mode)
root.bind("<l>", toggle_ln)
root.bind("<L>", toggle_ln)
root.bind("<m>", cycle_source_mode)
root.bind("<M>", cycle_source_mode)
root.bind("<o>", toggle_overlay_lock)
root.bind("<O>", toggle_overlay_lock)


# --- Tick loop ---

def _tick():
    global loading_step, _last_loading_dot, _gl_hud_dirty

    now = time.monotonic()

    if OVERLAY_MODE:
        _hotkey_poller.poll()
        _sync_overlay_visibility()
        if not _tk_withdrawn:
            _topmost_keeper.tick(_overlay_hwnd, now)

    if connection_phase != "ready":
        if OVERLAY_MODE and _gl_hook_active and overlay_locked and _gl_hud_dirty:
            _publish_gl_hud()
            _gl_hud_dirty = False
        root.after(16, _tick)
        return

    if loading and now - _last_loading_dot >= 0.4:
        dots = [".", "..", "..."]
        update_dan_text(dots[loading_step % 3], "")
        loading_step += 1
        _last_loading_dot = now

    with lock:
        ws_time = _ws_song_time_ms
        ws_recv = _ws_receive_time
        prev_time = _prev_song_time_ms
        prev_recv = _prev_receive_time
        md = current_rate
        paused = _paused
        frozen_ms = _frozen_interp_ms

    if paused:
        playback_ms = frozen_ms
    else:
        real_dt = ws_recv - prev_recv
        interp_rate = (ws_time - prev_time) / real_dt if real_dt > 0.01 and ws_time > prev_time else 1000.0
        interp_rate = max(0.0, min(interp_rate, 5000.0))
        playback_ms = ws_time + interp_rate * (now - ws_recv)

    if current_mode == MODE_FULL:
        if graph.update_position(playback_ms, md):
            _gl_hud_dirty = True

    update_live_section_ui(playback_ms, md)

    if OVERLAY_MODE and _gl_hook_active and overlay_locked and _gl_hud_dirty:
        _publish_gl_hud()
        _gl_hud_dirty = False

    root.after(16, _tick)


# --- Source callbacks ---

def on_open(ws_app, name="tosu"):
    global connection_phase, last_state, source_name
    print(f"[Source] Connected to {name}.")
    source_name = name
    last_state = None
    connection_phase = "waiting_map"
    root.after(0, _draw_connection_screen)


def on_message(ws_app, msg):
    try:
        handle_state(json.loads(msg))
    except ValueError:
        pass


def _apply_playback_timing(
    new_map,
    new_rate,
    new_time,
    source_kind,
    screen_type=None,
    no_ln=False,
    interlude_notes=None,
    map_title="",
):
    global current_map, current_rate, current_song_time_ms
    global _ws_receive_time, _ws_song_time_ms, _prev_song_time_ms, _prev_receive_time
    global connection_phase, _paused, _pause_time_ms, _frozen_interp_ms, _time_changed_at
    global current_no_ln, current_interlude_notes, current_screen_type, current_map_title

    now = time.monotonic()
    with lock:
        prev_ws_time = _ws_song_time_ms
        current_map = new_map
        current_rate = new_rate
        current_song_time_ms = new_time
        current_no_ln = bool(no_ln)
        current_screen_type = screen_type
        if interlude_notes is not None or source_kind != "interlude":
            current_interlude_notes = interlude_notes
        if map_title:
            current_map_title = map_title
        if new_time != _ws_song_time_ms:
            _prev_song_time_ms = _ws_song_time_ms
            _prev_receive_time = _ws_receive_time
            _ws_song_time_ms = new_time
            _ws_receive_time = now
            _time_changed_at = now

    sd = current_strain_data
    t_max_ms = float(sd[0][-1]) if (sd is not None and len(sd[0]) > 0) else None
    at_end = (t_max_ms is not None) and (new_time >= t_max_ms - 500)
    time_delta = new_time - prev_ws_time

    clear_markers, add_marker = source_arbiter.should_mark_pause(
        source_kind,
        screen_type,
        prev_ws_time,
        new_time,
        now - _time_changed_at,
        TIME_JUMP_THRESHOLD_MS,
        PAUSE_DETECT_S,
    )

    if clear_markers and not at_end:
        if _paused:
            _paused = False
            _pause_time_ms = 0
        print(f"[Jump] Time jumped {time_delta:+.0f} ms — clearing pause markers")
        root.after(0, graph.clear_all_pause_markers)
    elif add_marker:
        if not _paused and not at_end:
            _paused = True
            _pause_time_ms = new_time
            _frozen_interp_ms = float(new_time)
            print(f"[Pause] Detected at {new_time} ms")
            root.after(0, lambda t=new_time, r=new_rate: graph.add_pause_marker(t, r))
    elif new_time != prev_ws_time:
        if _paused:
            _paused = False
            _pause_time_ms = 0
            print(f"[Pause] Resumed at {new_time} ms")

    if connection_phase != "ready":
        connection_phase = "ready"
        print(f"[{source_kind}] Map data received. Entering normal operation.")
        root.after(0, _clear_connection_screen)


def handle_state(d):
    """Handle one update from tosu's v2 API, osu_memory, or interlude_memory."""
    global connection_phase, last_state, _last_message_time, _tosu_idle_until
    global current_no_ln, current_interlude_notes, current_screen_type

    _last_message_time = time.monotonic()

    try:
        if d.get("source") == "interlude":
            chart_hash = d.get("hash") or ""
            if not chart_hash:
                if connection_phase == "ready":
                    print("[Interlude] Waiting for chart data.")
                    last_state = None
                    with lock:
                        current_no_ln = False
                        current_interlude_notes = None
                        current_screen_type = d.get("screen_type")
                    connection_phase = "waiting_map"
                    root.after(0, _clear_normal_ui)
                    root.after(0, _draw_connection_screen)
                return

            screen_type = d.get("screen_type")
            is_replay = screen_type == 7
            keys = int(d.get("keys") or 0)
            mods_sig = d.get("mods_sig") or ""
            notes = d.get("notes")
            new_map = (
                "interlude",
                d.get("game_dir") or "",
                chart_hash,
                mods_sig,
                keys,
                is_replay,
                notes is not None,
            )
            raw_rate = float(d.get("rate") or 1.0)
            new_rate = round(raw_rate, 3) if raw_rate > 0 else 1.0
            new_time = float(d.get("time_ms") or 0.0)
            title = d.get("title") or chart_hash[:12]
            diff = d.get("diff") or ""
            label = f"{title} [{diff}]" if diff else title
            _apply_playback_timing(
                new_map,
                new_rate,
                new_time,
                "interlude",
                screen_type=screen_type,
                no_ln=bool(d.get("no_ln")),
                interlude_notes=notes,
                map_title=label,
            )
            return

        folder = d.get("folders", {}).get("beatmap")
        file = d.get("files", {}).get("beatmap")

        if not folder or not file:
            if (
                source_name == "tosu"
                and arbiter.mode == "auto"
                and interlude_memory.find_interlude_pid() is not None
            ):
                _tosu_idle_until = time.monotonic() + 2.0
                ws = _active_tosu_ws
                if ws is not None:
                    ws.close()
                return

            if connection_phase == "ready":
                print("[WS] osu closed — no map data.")
                last_state = None
                with lock:
                    current_sections = []
                connection_phase = "waiting_map"
                root.after(0, _clear_normal_ui)
                root.after(0, _draw_connection_screen)
            return

        songs = d["folders"]["songs"]
        new_map = os.path.join(songs, folder, file)
        new_rate = read_rate(d)
        new_time = d.get("beatmap", {}).get("time", {}).get("live", 0)
        _apply_playback_timing(new_map, new_rate, new_time, "osu", no_ln=False, interlude_notes=None)

    except Exception:
        pass


def on_close(ws_app, close_status_code, close_msg):
    global connection_phase, last_state, _paused, current_sections
    print(f"[Source] Disconnected from {source_name}.")
    last_state = None
    _paused = False
    with lock:
        current_sections = []
    connection_phase = "connecting"
    root.after(0, _clear_normal_ui)
    root.after(0, _draw_connection_screen)


def on_error(ws_app, error):
    print(f"[WS] Error: {error}")


def read_rate(d):
    """Get the clock rate of the current mods, including lazer's custom speeds."""
    try:
        rate = float(d.get("play", {}).get("mods", {}).get("rate") or 1.0)
    except (TypeError, ValueError):
        return 1.0
    # lazer stores rates as floats (1.2 reads as 1.2000000477).
    return round(rate, 3) if rate > 0 else 1.0


# --- Calculation loop ---

def calculation_loop():
    global last_state, loading, loading_step
    global current_strain_data, current_skillset_data, current_sections
    global _last_dan_label, _last_dan_numeric

    while True:
        if connection_phase != "ready":
            time.sleep(0.1)
            continue

        with lock:
            state = (current_map, current_rate, ln_enabled, current_no_ln)
            notes_snap = current_interlude_notes
            title_snap = current_map_title

        mp, rate, ln, no_ln_flag = state

        if not mp:
            time.sleep(0.1)
            continue

        is_interlude = isinstance(mp, tuple) and mp[0] == "interlude"
        if not is_interlude and not os.path.exists(mp):
            time.sleep(0.1)
            continue

        if state == last_state:
            time.sleep(0.1)
            continue

        try:
            loading = True
            loading_step = 0

            if is_interlude:
                _, game_dir, chart_hash, _mods_sig, keys, is_replay, _has_notes = mp
                eff_ln, ln_label = source_arbiter.effective_ln_state(ln, no_ln_flag)
                rating, times, strain, details = source_arbiter.compute_interlude_chart(
                    game_dir, chart_hash, keys, rate, eff_ln, notes=notes_snap
                )
                display_name = f"{title_snap}{' [Replay]' if is_replay else ''}"
                ln_tag = ln_label
            else:
                import osu_file_parser as osu_parser
                _p = osu_parser.parser(mp)
                _p.process()
                if _p.get_parsed_data()[0] != 4:
                    raise ValueError(f"Not a 4k map (keycount={_p.get_parsed_data()[0]})")

                rating, times, strain, details = algorithm.calculate(mp, rate, ln)
                display_name = os.path.basename(mp)
                ln_tag = f"LN {'on' if ln else 'off'}"

            t_arr = np.asarray(times, dtype=float)
            d_arr = np.asarray(strain, dtype=float)

            sections = details.get("sections", [])
            with lock:
                if not source_arbiter.should_commit_calculation_result(connection_phase, current_map, mp):
                    loading = False
                    continue
                current_strain_data = (t_arr, d_arr)
                current_skillset_data = (details["rating_raw"], details["skillsets_raw"])
                current_sections = sections

            dan_label, dan_numeric = get_dan_from_diff(rating)

            _last_dan_label = dan_label
            _last_dan_numeric = dan_numeric

            print(f"\n[XDC1 Skillsets] {display_name} [{rate:g}x] [{ln_tag}]")
            for k, v in details["skillsets"].items():
                print(f"{k:<10}: {v:.2f}")
            print(f"Rating    : {rating:.4f}")
            print(f"Rice      : {details['rice']:.4f}")
            print(f"Dan       : {dan_label} ({dan_numeric})")
            if sections:
                print(f"[Sections] ({len(sections)})")
                for idx, sec in enumerate(sections, 1):
                    ts0 = source_arbiter.format_time_ms(sec["start"] * rate)
                    ts1 = source_arbiter.format_time_ms(sec["end"] * rate)
                    if sec["dan"] > 0:
                        slbl, snum = get_dan_from_diff(sec["dan"])
                    else:
                        slbl, snum = f"<{ORDER[0]} Low", "N/A"
                    sk = sec.get("skillset") or "-"
                    print(f"  {idx:>2}. {ts0}-{ts1} | {slbl} ({snum}) | {sk}")
            print()

            loading = False
            last_state = state

            def _apply_calc_ui(_t=t_arr, _d=d_arr, _sec=sections, _mp=mp, _lbl=dan_label, _num=dan_numeric):
                if not source_arbiter.should_commit_calculation_result(connection_phase, current_map, _mp):
                    return
                if current_mode == MODE_FULL:
                    graph.set_data(_t, _d)
                    graph.set_color(current_bar_color)
                    graph.show()
                    graph.set_section_markers(_sec)
                update_dan_text(_lbl, _num)

            root.after(0, _apply_calc_ui)

        except Exception as e:
            loading = False
            with lock:
                if not source_arbiter.should_commit_calculation_result(connection_phase, current_map, mp):
                    continue
                current_skillset_data = None
                current_strain_data = None
                current_sections = []
            last_state = state
            print("Calculation error:", e)
            _last_dan_label = "Invalid Beatmap"
            _last_dan_numeric = ""

            def _apply_err_ui(_mp=mp):
                if not source_arbiter.should_commit_calculation_result(connection_phase, current_map, _mp):
                    return
                _clear_invalid_ui()
                update_dan_text("Invalid Beatmap", "")

            root.after(0, _apply_err_ui)

        time.sleep(0.1)


# --- Dan boundary tables ---

_precompute_dan_boundaries = dan_scale.precompute_dan_boundaries
_DAN_BOUNDARIES = dan_scale._DAN_BOUNDARIES
get_dan_from_diff = dan_scale.get_dan_from_diff


# --- Data sources ---

def _tosu_running():
    # 127.0.0.1, not localhost: Windows tries ::1 first and each refused try costs time.
    try:
        with socket.create_connection(("127.0.0.1", TOSU_PORT), timeout=0.3):
            return True
    except OSError:
        return False


_tosu_up = threading.Event()


def _tosu_watcher():
    """Check for tosu off the reading thread, as a refused connect blocks on Windows."""
    while True:
        if _tosu_running():
            _tosu_up.set()
        else:
            _tosu_up.clear()
        time.sleep(TOSU_RECHECK_S)


def _run_tosu():
    global _active_tosu_ws
    print("[WS] Connecting to tosu...")
    ws = websocket.WebSocketApp(
        TOSU_WS,
        on_open=on_open,
        on_message=on_message,
        on_close=on_close,
        on_error=on_error,
    )
    _active_tosu_ws = ws
    try:
        ws.run_forever()
    finally:
        if _active_tosu_ws is ws:
            _active_tosu_ws = None


def _run_native(reader):
    """Read osu! until it closes, tosu starts, or user switches source mode."""
    on_open(None, "osu!")
    while True:
        if arbiter.mode == "interlude" or _source_switch_event.is_set():
            reader.detach()
            break
        d = reader.read()
        if d is None:
            print("[osu!] osu! closed.")
            break
        handle_state(d)
        if arbiter.mode == "auto" and _tosu_up.is_set():
            print("[osu!] tosu started, switching to it.")
            reader.detach()
            break
        time.sleep(NATIVE_POLL_S)
    on_close(None, None, None)


def _run_interlude(reader):
    """Read Interlude until it closes or user switches source mode."""
    global _gl_hook_active, _hook_shutdown_event, _gl_hud_dirty
    if OVERLAY_MODE and not NO_HOOK_FLAG:
        pid = interlude_memory.find_interlude_pid()
        if pid:
            _hook_shutdown_event = gl_overlay.reset_shutdown_event()
            if gl_overlay.inject_hook(pid):
                _gl_hook_active = True
                _gl_hud_dirty = True
                print(f"[GLHook] Injected DanielHook.dll into Interlude (PID {pid}).")
                root.after(0, _sync_overlay_visibility)
            else:
                print("[GLHook] Injection failed — falling back to Win32 overlay.")
    on_open(None, "Interlude")
    try:
        while True:
            if arbiter.mode == "osu" or _source_switch_event.is_set():
                reader.detach()
                break
            if not reader.is_alive():
                print("[Interlude] Interlude closed.")
                reader.detach()
                break
            d = reader.read()
            if d is not None:
                handle_state(d)
            time.sleep(NATIVE_POLL_S)
    finally:
        _gl_hook_active = False
        if _shared_hud is not None:
            _shared_hud.hide()
        root.after(0, _sync_overlay_visibility)
    on_close(None, None, None)


def _source_loop():
    """Arbitrate between tosu, osu! stable memory, and Interlude."""
    global connection_phase
    _tosu_up.wait(timeout=1.0)  # let the watcher's first check land
    while True:
        _source_switch_event.clear()
        mode = arbiter.mode
        tosu_ready = _tosu_up.is_set() and time.monotonic() >= _tosu_idle_until

        if mode in ("auto", "osu") and tosu_ready:
            _run_tosu()
            _tosu_up.clear()  # the watcher sets it again if tosu is still there
            continue
        if mode in ("auto", "osu") and _osu_reader is not None and _osu_reader.attach():
            _run_native(_osu_reader)
            continue
        if mode in ("auto", "interlude") and _interlude_reader.attach():
            _run_interlude(_interlude_reader)
            continue

        if connection_phase != "connecting":
            connection_phase = "connecting"
            root.after(0, _clear_normal_ui)
            root.after(0, _draw_connection_screen)
        _source_switch_event.wait(timeout=OSU_RECHECK_S)


def _on_app_close():
    global _gl_hook_active
    _gl_hook_active = False
    if _shared_hud is not None:
        _shared_hud.close()
    gl_overlay.signal_shutdown_event(_hook_shutdown_event)
    if OVERLAY_MODE:
        if not _tk_withdrawn:
            _overlay_cfg["x"] = root.winfo_x()
            _overlay_cfg["y"] = root.winfo_y()
        win_overlay.save_overlay_config(
            OVERLAY_CONFIG_PATH, _overlay_cfg["x"], _overlay_cfg["y"], _overlay_cfg["alpha"]
        )
    _source_switch_event.set()
    ws = _active_tosu_ws
    if ws is not None:
        try:
            ws.close()
        except Exception:
            pass
    if _osu_reader is not None:
        _osu_reader.detach()
    _interlude_reader.detach()
    root.destroy()


root.protocol("WM_DELETE_WINDOW", _on_app_close)


# --- Boot ---

root.after(100, _draw_connection_screen)


def _message_timeout_watcher():
    global connection_phase, last_state
    while True:
        time.sleep(1)
        if connection_phase != "ready":
            continue
        elapsed = time.monotonic() - _last_message_time
        if elapsed > _OSU_TIMEOUT:
            print(f"[Watcher] No message for {elapsed:.1f}s — osu likely closed.")
            last_state = None
            connection_phase = "waiting_map"
            root.after(0, _clear_normal_ui)
            root.after(0, _draw_connection_screen)


threading.Thread(target=calculation_loop, daemon=True).start()
threading.Thread(target=_tosu_watcher, daemon=True).start()
threading.Thread(target=_source_loop, daemon=True).start()
threading.Thread(target=_message_timeout_watcher, daemon=True).start()

root.after(16, _tick)
root.mainloop()