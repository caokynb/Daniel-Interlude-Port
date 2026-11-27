import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import algorithm


def test_upstream_xdc1_runs_on_4k_osu():
    osu_file = r"D:\Games\Interlude-win64\Songs\.origins\90\90390EA67F7FADA812F034F3ACB926194DFA4593705A5F4ABB16345E630C0537.osu"
    dan, grid, strain, details = algorithm.calculate(osu_file, rate=1.0, ln=True)
    assert dan > 0.0
    assert len(grid) > 0 and len(grid) == len(strain)
    assert "skillsets" in details and "rating_raw" in details
