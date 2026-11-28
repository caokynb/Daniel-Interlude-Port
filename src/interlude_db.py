import os
from pathlib import Path
import sqlite3
import struct

NOTE_NORMAL = 1
NOTE_HOLDHEAD = 2
NOTE_HOLDBODY = 3
NOTE_HOLDTAIL = 4


def decode_chart_blob(blob: bytes) -> list[tuple[int, int, int]]:
    """Decode an Interlude Chart BLOB into (col, head_ms, tail_ms) tuples (tail_ms=-1 for taps)."""
    if len(blob) < 4:
        return []

    (n_rows,) = struct.unpack_from("<i", blob, 0)
    offset = 4
    pending_head: dict[int, int] = {}
    notes: list[tuple[int, int, int]] = []

    for _ in range(n_rows):
        time_ms_f, mask = struct.unpack_from("<fH", blob, offset)
        offset += 6
        t_ms = round(float(time_ms_f), 3)

        for col in range(16):
            if not (mask & (1 << col)):
                continue
            note_type = blob[offset]
            offset += 1

            if note_type == NOTE_NORMAL:
                notes.append((col, t_ms, -1))
            elif note_type == NOTE_HOLDHEAD:
                prev_head = pending_head.get(col)
                if prev_head is not None:
                    notes.append((col, prev_head, -1))
                pending_head[col] = t_ms
            elif note_type == NOTE_HOLDBODY:
                pass
            elif note_type == NOTE_HOLDTAIL:
                head_ms = pending_head.pop(col, None)
                if head_ms is not None:
                    notes.append((col, head_ms, t_ms))

    for col, head_ms in pending_head.items():
        notes.append((col, head_ms, -1))

    notes.sort(key=lambda n: (n[1], n[0]))
    return notes


def load_chart_notes(game_dir: str, chart_hash: str) -> tuple[int, list[tuple[int, int, int]]] | None:
    """Load (keycount, raw_notes) for chart_hash from <game_dir>/Songs/charts.db read-only."""
    if not game_dir or not chart_hash:
        return None

    db_path = os.path.join(game_dir, "Songs", "charts.db")
    if not os.path.isfile(db_path):
        return None

    uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        row = con.execute(
            "SELECT Keys, Chart FROM charts WHERE Id = ?",
            (chart_hash,),
        ).fetchone()
    finally:
        con.close()

    if row is None:
        return None

    keycount, blob = row
    return int(keycount), decode_chart_blob(bytes(blob))
