import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import gl_overlay


def test_shared_hud_memory_publish_and_hide():
    tag = f"Local\\DanielOverlayHUD_Test_{os.getpid()}"
    shm = gl_overlay.SharedHudMemory(tagname=tag)
    try:
        rgba = bytes([10, 20, 30, 224]) * (4 * 3)
        seq = shm.publish(rgba, width=4, height=3, pos_x=25, pos_y=40, visible=True)
        assert seq == 1
        hdr = struct.unpack_from(gl_overlay.HEADER_FMT, shm._mm, 0)
        assert hdr == (gl_overlay.HUD_MAGIC, 1, 4, 3, 25, 40, 1, 0)
        shm._mm.seek(gl_overlay.HEADER_SIZE)
        assert shm._mm.read(len(rgba)) == rgba

        shm.hide()
        hdr2 = struct.unpack_from(gl_overlay.HEADER_FMT, shm._mm, 0)
        assert hdr2[1] == 2 and hdr2[6] == 0
    finally:
        shm.close()


def test_hud_image_renderer_produces_valid_rgba():
    renderer = gl_overlay.HudImageRenderer(font_scale=1.0, bg_alpha=0.88)

    conn_bytes = renderer.render_connection(550, 98, "Waiting for Interlude...", "Source: Auto | GL Hook Active")
    assert len(conn_bytes) == 550 * 98 * 4

    graph_rgb = np.zeros((250, 650, 3), dtype=np.uint8)
    graph_rgb[100, 10:200] = (255, 90, 90)
    hud_bytes = renderer.render_hud(
        width=650,
        height=402,
        bar_color="#ff5a5a",
        dan_label="Alpha Mid",
        dan_numeric=11.5,
        outlined=False,
        is_loading=False,
        live_state={"break": False, "label": "Beta Low", "numeric": 12.15, "color": "#ffd84d", "meta": "[0:12-0:24 · Stream]"},
        skillset_str="Stream, Jumpstream",
        ln_label="LN on",
        ln_enabled=True,
        compact=False,
        graph_rgb=graph_rgb,
        graph_height=250,
        section_xs=[120, 300],
        pause_xs=[200],
    )
    assert len(hud_bytes) == 650 * 402 * 4
