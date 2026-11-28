"""OpenGL injected HUD support: DLL injector, shared-memory frame publisher, and Pillow RGBA renderer."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import mmap
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HUD_MAGIC = 0x444E4C48  # "DNLH"
MAX_HUD_W = 700
MAX_HUD_H = 450
HEADER_FMT = "<IIIIiiII"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 32 bytes
SHM_SIZE = HEADER_SIZE + MAX_HUD_W * MAX_HUD_H * 4
SHM_NAME = "Local\\DanielOverlayHUD_v1"
SHUTDOWN_EVENT_NAME = "Local\\DanielOverlayShutdown_v1"
DLL_NAME = "DanielHook.dll"

PROCESS_ACCESS = (
    0x0002  # PROCESS_CREATE_THREAD
    | 0x0400  # PROCESS_QUERY_INFORMATION
    | 0x0008  # PROCESS_VM_OPERATION
    | 0x0020  # PROCESS_VM_WRITE
    | 0x0010  # PROCESS_VM_READ
)
MEM_COMMIT_RESERVE = 0x3000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010


def resolve_hook_dll_path() -> str:
    """Return path to DanielHook.dll for PyInstaller bundles and source runs."""
    if hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "DanielHook", DLL_NAME)
        if os.path.exists(bundled):
            return bundled
    src_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(src_dir, "..", "assets", "DanielHook", DLL_NAME))


class _MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD),
        ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
        ("modBaseSize", wintypes.DWORD),
        ("hModule", wintypes.HMODULE),
        ("szModule", wintypes.WCHAR * 256),
        ("szExePath", wintypes.WCHAR * 260),
    ]


def is_dll_loaded(pid: int, dll_name: str = DLL_NAME) -> bool:
    """Return True if dll_name is currently loaded inside process pid."""
    if os.name != "nt" or not pid:
        return False
    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == wintypes.HANDLE(-1).value or not snap:
        return False
    try:
        me = _MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(_MODULEENTRY32W)
        if not k32.Module32FirstW(snap, ctypes.byref(me)):
            return False
        target = dll_name.lower()
        while True:
            if me.szModule.lower() == target:
                return True
            if not k32.Module32NextW(snap, ctypes.byref(me)):
                break
        return False
    finally:
        k32.CloseHandle(snap)


def reset_shutdown_event() -> int | None:
    """Create/open the DLL shutdown event in non-signaled state so hook stays active."""
    if os.name != "nt":
        return None
    k32 = ctypes.windll.kernel32
    k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateEventW.restype = wintypes.HANDLE
    k32.ResetEvent.argtypes = [wintypes.HANDLE]
    k32.ResetEvent.restype = wintypes.BOOL
    ev = k32.CreateEventW(None, True, False, SHUTDOWN_EVENT_NAME)
    if ev:
        k32.ResetEvent(ev)
    return ev or None


def signal_shutdown_event(ev_handle: int | None = None) -> None:
    """Signal DanielHook.dll to unhook and unload cleanly."""
    if os.name != "nt":
        return
    k32 = ctypes.windll.kernel32
    k32.SetEvent.argtypes = [wintypes.HANDLE]
    k32.SetEvent.restype = wintypes.BOOL
    k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenEventW.restype = wintypes.HANDLE
    handle = ev_handle
    opened = False
    if not handle:
        handle = k32.OpenEventW(0x0002, False, SHUTDOWN_EVENT_NAME)  # EVENT_MODIFY_STATE
        opened = bool(handle)
    if handle:
        k32.SetEvent(handle)
        if opened:
            k32.CloseHandle(handle)


def inject_hook(pid: int, dll_path: str | None = None) -> bool:
    """Inject DanielHook.dll into pid via LoadLibraryW. Returns True if loaded."""
    if os.name != "nt" or not pid:
        return False
    path = os.path.abspath(dll_path or resolve_hook_dll_path())
    if not os.path.isfile(path):
        return False
    if is_dll_loaded(pid, os.path.basename(path)):
        return True

    k32 = ctypes.windll.kernel32
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.VirtualAllocEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    k32.VirtualAllocEx.restype = ctypes.c_void_p
    k32.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    k32.VirtualFreeEx.restype = wintypes.BOOL
    k32.WriteProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
    ]
    k32.WriteProcessMemory.restype = wintypes.BOOL
    k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    k32.GetProcAddress.argtypes = [wintypes.HMODULE, ctypes.c_char_p]
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.CreateRemoteThread.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    k32.CreateRemoteThread.restype = wintypes.HANDLE
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL

    proc = k32.OpenProcess(PROCESS_ACCESS, False, pid)
    if not proc:
        return False

    remote_mem = None
    thread = None
    try:
        raw_path = (path + "\0").encode("utf-16-le")
        remote_mem = k32.VirtualAllocEx(proc, None, len(raw_path), MEM_COMMIT_RESERVE, PAGE_READWRITE)
        if not remote_mem:
            return False
        written = ctypes.c_size_t(0)
        if not k32.WriteProcessMemory(proc, remote_mem, raw_path, len(raw_path), ctypes.byref(written)):
            return False
        h_k32 = k32.GetModuleHandleW("kernel32.dll")
        load_lib = k32.GetProcAddress(h_k32, b"LoadLibraryW")
        if not load_lib:
            return False
        tid = wintypes.DWORD(0)
        thread = k32.CreateRemoteThread(proc, None, 0, load_lib, remote_mem, 0, ctypes.byref(tid))
        if not thread:
            return False
        k32.WaitForSingleObject(thread, 3000)
        return is_dll_loaded(pid, os.path.basename(path))
    except Exception:
        return False
    finally:
        if thread:
            k32.CloseHandle(thread)
        if remote_mem:
            k32.VirtualFreeEx(proc, remote_mem, 0, MEM_RELEASE)
        k32.CloseHandle(proc)


class SharedHudMemory:
    """Publish RGBA HUD frames into Windows named shared memory for DanielHook.dll."""

    def __init__(self, tagname: str = SHM_NAME) -> None:
        self._tagname = tagname
        self._seq = 0
        self._mm: mmap.mmap | None = mmap.mmap(-1, SHM_SIZE, tagname=tagname) if os.name == "nt" else None
        if self._mm is not None:
            struct.pack_into(HEADER_FMT, self._mm, 0, HUD_MAGIC, 0, 0, 0, 0, 0, 0, 0)

    def publish(self, rgba_bytes: bytes, width: int, height: int, pos_x: int, pos_y: int, visible: bool = True) -> int:
        if self._mm is None:
            return 0
        if width <= 0 or height <= 0 or width > MAX_HUD_W or height > MAX_HUD_H:
            return self._seq
        expected = width * height * 4
        if len(rgba_bytes) != expected:
            raise ValueError(f"Expected {expected} RGBA bytes, got {len(rgba_bytes)}")
        self._seq += 1
        # Write pixel buffer and metadata first, then bump seq so reader never observes partial frame.
        self._mm.seek(HEADER_SIZE)
        self._mm.write(rgba_bytes)
        ack = struct.unpack_from("<I", self._mm, 28)[0]
        struct.pack_into(
            HEADER_FMT,
            self._mm,
            0,
            HUD_MAGIC,
            self._seq,
            width,
            height,
            int(pos_x),
            int(pos_y),
            1 if visible else 0,
            ack,
        )
        return self._seq

    def hide(self) -> None:
        if self._mm is None:
            return
        self._seq += 1
        struct.pack_into("<II", self._mm, 0, HUD_MAGIC, self._seq)
        struct.pack_into("<I", self._mm, 24, 0)

    def ack_seq(self) -> int:
        if self._mm is None:
            return 0
        return struct.unpack_from("<I", self._mm, 28)[0]

    def close(self) -> None:
        if self._mm is not None:
            try:
                self.hide()
            except Exception:
                pass
            self._mm.close()
            self._mm = None


def _load_font(filename: str, px_size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        os.path.join(r"C:\Windows\Fonts", filename),
        filename,
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, px_size)
            except Exception:
                pass
    return ImageFont.load_default()


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


class HudImageRenderer:
    """Render the Daniel HUD (graph + Dan + Live section + Skillsets) into RGBA bytes via Pillow."""

    def __init__(self, font_scale: float = 1.0, bg_alpha: float = 0.88) -> None:
        self.bg_alpha = max(80, min(255, int(round(bg_alpha * 255))))
        self.font_prefix = _load_font("seguisb.ttf", max(10, int(round(30 * font_scale))))
        self.font_dan = _load_font("segoeuib.ttf", max(12, int(round(45 * font_scale))))
        self.font_live = _load_font("seguisb.ttf", max(10, int(round(27 * font_scale))))
        self.font_live_meta = _load_font("segoeui.ttf", max(9, int(round(21 * font_scale))))
        self.font_skillset = _load_font("seguisb.ttf", max(10, int(round(29 * font_scale))))
        self.font_conn = _load_font("seguisb.ttf", max(10, int(round(18 * font_scale))))
        self.font_conn_small = _load_font("segoeui.ttf", max(8, int(round(14 * font_scale))))

    def render_connection(self, width: int, height: int, title: str, note: str, note2: str = "") -> bytes:
        img = Image.new("RGBA", (width, height), (0, 0, 0, self.bg_alpha))
        draw = ImageDraw.Draw(img)
        cx, cy = width // 2, height // 2
        draw.text((cx, cy - 22), title, fill=(170, 170, 170, 255), font=self.font_conn, anchor="mm")
        if note:
            draw.text((cx, cy + 8), note, fill=(170, 170, 170, 255), font=self.font_conn, anchor="mm")
        if note2:
            draw.text((cx, cy + 34), note2, fill=(119, 119, 119, 255), font=self.font_conn_small, anchor="mm")
        return img.tobytes()

    def render_hud(
        self,
        width: int,
        height: int,
        bar_color: str,
        dan_label: str,
        dan_numeric: str | float,
        outlined: bool,
        is_loading: bool,
        live_state: dict | None,
        skillset_str: str,
        ln_label: str,
        ln_enabled: bool,
        compact: bool,
        graph_rgb=None,
        graph_height: int = 0,
        section_xs: list[int] | None = None,
        pause_xs: list[int] | None = None,
    ) -> bytes:
        img = Image.new("RGBA", (width, height), (0, 0, 0, self.bg_alpha))
        y_off = 0
        if not compact and graph_rgb is not None and graph_height > 0:
            # Place graph RGB into top region with bg_alpha on black background pixels.
            gh, gw = graph_rgb.shape[0], graph_rgb.shape[1]
            g_img = Image.fromarray(graph_rgb, mode="RGB").convert("RGBA")
            # Keep background subtly translucent while keeping bright graph strokes opaque.
            arr_a = (graph_rgb.max(axis=2) > 12)
            alpha_plane = g_img.split()[3]
            import numpy as np
            a_np = np.where(arr_a, 245, self.bg_alpha).astype(np.uint8)
            alpha_plane = Image.fromarray(a_np, mode="L")
            g_img.putalpha(alpha_plane)
            img.paste(g_img, (0, 0))
            draw_g = ImageDraw.Draw(img)
            for sx in (section_xs or ()):
                draw_g.line([(sx, 8), (sx, gh - 6)], fill=(55, 55, 55, 220), width=1)
            for px in (pause_xs or ()):
                draw_g.rectangle([px - 1, 8, px + 1, gh - 6], fill=(255, 59, 59, 240))
            y_off = graph_height

        draw = ImageDraw.Draw(img)
        bar_rgba = _hex_to_rgba(bar_color, 255)
        draw.rectangle([0, 0, 5, height], fill=bar_rgba)

        # Row 1: Est. Dan
        y1 = y_off + 26
        prefix_y = y1 + 4
        draw.text((14, prefix_y), "Est. Dan:", fill=(255, 255, 255, 255), font=self.font_prefix, anchor="lm")
        pb = draw.textbbox((14, prefix_y), "Est. Dan:", font=self.font_prefix, anchor="lm")
        xpos = pb[2] + 8

        if is_loading:
            dan_fill = (136, 136, 136, 255)
        elif dan_label.startswith("<"):
            dan_fill = (125, 240, 255, 255)
        else:
            dan_fill = bar_rgba

        if outlined:
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                draw.text((xpos + ox, y1 + oy), dan_label, fill=(255, 255, 255, 255), font=self.font_dan, anchor="lm")
            draw.text((xpos, y1), dan_label, fill=(0, 0, 0, 255), font=self.font_dan, anchor="lm")
        else:
            draw.text((xpos, y1), dan_label, fill=dan_fill, font=self.font_dan, anchor="lm")

        if not is_loading and dan_numeric != "":
            db = draw.textbbox((xpos, y1), dan_label, font=self.font_dan, anchor="lm")
            draw.text((db[2] + 10, prefix_y), f"({dan_numeric})", fill=(255, 255, 255, 255), font=self.font_prefix, anchor="lm")

        # Row 2: Live section
        y2 = y_off + 72
        if live_state is None:
            draw.text((14, y2 + 1), "Live: --", fill=(102, 102, 102, 255), font=self.font_live_meta, anchor="lm")
        else:
            draw.text((14, y2 + 1), "Live:", fill=(187, 187, 187, 255), font=self.font_live_meta, anchor="lm")
            lb = draw.textbbox((14, y2 + 1), "Live:", font=self.font_live_meta, anchor="lm")
            lx = lb[2] + 8
            if live_state.get("break"):
                draw.text((lx, y2), "Break", fill=(119, 119, 119, 255), font=self.font_live, anchor="lm")
            else:
                lbl = live_state["label"]
                num = live_state["numeric"]
                l_outlined = live_state.get("outlined", False)
                l_color = _hex_to_rgba(live_state.get("color", "#FFFFFF"), 255)
                if l_outlined:
                    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        draw.text((lx + ox, y2 + oy), lbl, fill=(255, 255, 255, 255), font=self.font_live, anchor="lm")
                    draw.text((lx, y2), lbl, fill=(0, 0, 0, 255), font=self.font_live, anchor="lm")
                else:
                    draw.text((lx, y2), lbl, fill=l_color, font=self.font_live, anchor="lm")
                if num != "N/A":
                    ldb = draw.textbbox((lx, y2), lbl, font=self.font_live, anchor="lm")
                    draw.text((ldb[2] + 8, y2 + 1), f"({num})", fill=(221, 221, 221, 255), font=self.font_live_meta, anchor="lm")
                meta = live_state.get("meta", "")
                if meta:
                    draw.text((width - 14, y2 + 1), meta, fill=(153, 153, 153, 255), font=self.font_live_meta, anchor="rm")

        # Row 3: Skillsets & LN
        if not compact:
            y3 = y_off + 118
            if skillset_str:
                draw.text((14, y3), skillset_str, fill=(255, 255, 255, 255), font=self.font_skillset, anchor="lm")
            ln_fill = (255, 255, 255, 255) if ln_enabled else (136, 136, 136, 255)
            draw.text((width - 14, y3), ln_label, fill=ln_fill, font=self.font_skillset, anchor="rm")

        return img.tobytes()
