import os
import sqlite3
import struct
import sys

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
    blob = _make_blob([(150.0, {1: 2})])
    assert interlude_db.decode_chart_blob(blob) == [(1, 150, -1)]


def test_calculate_notes_rejects_non_4k():
    with pytest.raises(ValueError, match="4k"):
        algorithm.calculate_notes([(0, 100, -1), (1, 200, -1)], keycount=7, rate=1.0, ln=True)


def test_calculate_notes_ln_false_and_too_few_notes():
    with pytest.raises(ValueError, match="Not enough notes"):
        algorithm.calculate_notes([(0, 100, -1)], keycount=4, rate=1.0, ln=True)

    game_dir = r"D:\Games\Interlude-win64"
    cid = "90390EA67F7FADA812F034F3ACB926194DFA4593705A5F4ABB16345E630C0537"
    loaded = interlude_db.load_chart_notes(game_dir, cid)
    assert loaded is not None
    keys, raw_notes = loaded
    dan_blob, _, _, det_blob = algorithm.calculate_notes(raw_notes, keys, rate=1.0, ln=False)
    osu_path = os.path.join(game_dir, "Songs", ".origins", cid[:2], f"{cid}.osu")
    dan_osu, _, _, det_osu = algorithm.calculate(osu_path, rate=1.0, ln=False)
    assert abs(dan_blob - dan_osu) < 0.02
    assert abs(det_blob["rating_raw"] - det_osu["rating_raw"]) < 0.02


def test_load_chart_notes_missing_db_and_missing_hash(tmp_path):
    assert interlude_db.load_chart_notes(str(tmp_path), "NONEXISTENT") is None

    songs_dir = tmp_path / "Songs"
    songs_dir.mkdir()
    db_path = songs_dir / "charts.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE charts (Id TEXT PRIMARY KEY NOT NULL, Keys INTEGER NOT NULL, Chart BLOB NOT NULL)")
    con.execute("INSERT INTO charts (Id, Keys, Chart) VALUES (?, ?, ?)", ("ABC", 4, _make_blob([(100.0, {0: 1})])))
    con.commit()
    con.close()

    assert interlude_db.load_chart_notes(str(tmp_path), "MISSING") is None
    loaded = interlude_db.load_chart_notes(str(tmp_path), "ABC")
    assert loaded == (4, [(0, 100, -1)])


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


def test_sub_ms_precision_prevents_high_rate_chord_collapse():
    # Sub-ms timestamps from Interlude BLOBs are preserved without 1ms rounding
    blob = _make_blob([(100.25, {0: 1}), (100.75, {1: 1})])
    assert interlude_db.decode_chart_blob(blob) == [(0, 100.25, -1), (1, 100.75, -1)]

    # At rate=3.0, a 0/1 trill spaced 1ms apart stays separated (0.333ms) rather than collapsing to a chord
    trill_1ms = [(i % 2, 100 + i, -1) for i in range(60)]
    dan_sub, _, _, det_sub = algorithm.calculate_notes(trill_1ms, keycount=4, rate=3.0, ln=True)
    chord_collapsed = [(i % 2, 100 + (i // 3), -1) for i in range(60)]
    dan_col, _, _, _ = algorithm.calculate_notes(chord_collapsed, keycount=4, rate=3.0, ln=True)
    assert det_sub["rating_raw"] > 0.0
    assert abs(dan_sub - dan_col) > 0.01


def test_per_section_xdc1_splits_breaks_and_rates_segments():
    # Easy 6s intro (200ms spacing = 5 NPS) + 3s break + hard 6s stream (40ms spacing = 25 NPS)
    easy = [(i % 4, 1000 + i * 200, -1) for i in range(30)]       # 1000..6800
    hard = [(i % 4, 10000 + i * 40, -1) for i in range(150)]     # 10000..15960
    overall_dan, _, _, details = algorithm.calculate_notes(easy + hard, keycount=4, rate=1.0, ln=True)
    sections = details["sections"]
    assert len(sections) == 2
    assert sections[0]["start"] == pytest.approx(1000.0, abs=1.0)
    assert sections[1]["start"] == pytest.approx(10000.0, abs=1.0)
    assert sections[1]["dan"] > sections[0]["dan"]
    assert sections[1]["dan"] >= overall_dan
    assert sections[1]["skillset"] != ""

    # Uniform 24s run splits into 2 equal <=12s sections with ratings matching overall
    uniform = [(i % 4, 500 + i * 50, -1) for i in range(480)]    # 500..24450
    u_dan, _, _, u_det = algorithm.calculate_notes(uniform, keycount=4, rate=1.0, ln=True)
    u_secs = u_det["sections"]
    assert len(u_secs) == 2
    assert all(abs(sec["dan"] - u_dan) < 0.35 for sec in u_secs)
