import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import interlude_memory


def _wait_until(predicate, timeout=3.0, interval=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        val = predicate()
        if val:
            return val
        time.sleep(interval)
    raise AssertionError("Timed out waiting for condition")


def test_interlude_reader_caches_notes_across_compact_frames(tmp_path):
    step2_flag = tmp_path / "step2.flag"
    step3_flag = tmp_path / "step3.flag"
    helper = tmp_path / "fake_reader.py"
    helper.write_text(
        f"""
import json, sys, time
from pathlib import Path

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\\n")
    sys.stdout.flush()

emit({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 3,
    "hash": "ABC",
    "keys": 4,
    "title": "Test Chart",
    "diff": "4K",
    "rate": 1.0,
    "time_ms": 100.0,
    "playing": True,
    "state_tag": 1,
    "loading": False,
    "mods_sig": "m1",
    "no_ln": False,
    "notes": [[0, 100, -1], [1, 200, -1]],
}})

while not Path({str(step2_flag)!r}).exists():
    time.sleep(0.01)

emit({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 3,
    "hash": "ABC",
    "keys": 4,
    "title": "Test Chart",
    "diff": "4K",
    "rate": 1.0,
    "time_ms": 250.0,
    "playing": True,
    "state_tag": 1,
    "loading": False,
    "mods_sig": "m1",
    "no_ln": False,
}})

while not Path({str(step3_flag)!r}).exists():
    time.sleep(0.01)

emit({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 3,
    "hash": "ABC",
    "keys": 4,
    "title": "Test Chart",
    "diff": "4K",
    "rate": 1.0,
    "time_ms": 400.0,
    "playing": True,
    "state_tag": 1,
    "loading": False,
    "mods_sig": "m2",
    "no_ln": False,
}})

while True:
    time.sleep(0.05)
""",
        encoding="utf-8",
    )

    reader = interlude_memory.InterludeReader(exe_path=str(helper))
    try:
        assert reader.attach(pid=4242) is True
        assert reader.is_alive() is True

        frame1 = _wait_until(reader.read)
        assert frame1["source"] == "interlude"
        assert frame1["hash"] == "ABC"
        assert frame1["mods_sig"] == "m1"
        assert frame1["notes"] == [[0, 100, -1], [1, 200, -1]]

        step2_flag.write_text("go", encoding="utf-8")
        frame2 = _wait_until(lambda: (f := reader.read()) if (reader.read() or {}).get("time_ms") == 250.0 else None)
        assert frame2["mods_sig"] == "m1"
        assert frame2["notes"] == [[0, 100, -1], [1, 200, -1]]

        step3_flag.write_text("go", encoding="utf-8")
        frame3 = _wait_until(lambda: (f := reader.read()) if (reader.read() or {}).get("mods_sig") == "m2" else None)
        assert frame3["time_ms"] == 400.0
        assert frame3["notes"] is None
    finally:
        reader.detach()

    assert reader.is_alive() is False
    assert reader.read() is None


def test_interlude_reader_handles_bad_json_and_exit(tmp_path):
    exit_flag = tmp_path / "exit.flag"
    helper = tmp_path / "fake_reader_exit.py"
    helper.write_text(
        f"""
import json, sys, time
from pathlib import Path

sys.stdout.write("{{bad json\\n")
sys.stdout.flush()

sys.stdout.write(json.dumps({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 2,
    "hash": "XYZ",
    "keys": 4,
    "title": "Exit Test",
    "diff": "Hard",
    "rate": 1.25,
    "time_ms": 50.0,
    "playing": False,
    "state_tag": 0,
    "loading": False,
    "mods_sig": "",
    "no_ln": False,
}}) + "\\n")
sys.stdout.flush()

while not Path({str(exit_flag)!r}).exists():
    time.sleep(0.01)

sys.stdout.write(json.dumps({{"ok": False, "error": "process_exited"}}) + "\\n")
sys.stdout.flush()
""",
        encoding="utf-8",
    )

    reader = interlude_memory.InterludeReader(exe_path=str(helper))
    try:
        assert reader.attach(pid=9999) is True

        frame = _wait_until(reader.read)
        assert frame["source"] == "interlude"
        assert frame["hash"] == "XYZ"
        assert frame["rate"] == 1.25

        exit_flag.write_text("exit", encoding="utf-8")
        _wait_until(lambda: reader.read() is None)
        assert reader.is_alive() is False
    finally:
        proc = getattr(reader, "_proc", None)
        reader.detach()
        if proc is not None:
            assert proc.poll() is not None


def test_interlude_reader_replay_cache_key_and_pid_finder(tmp_path):
    args_file = tmp_path / "args.txt"
    replay_flag = tmp_path / "replay.flag"
    helper = tmp_path / "fake_reader_replay.py"
    helper.write_text(
        f"""
import json, sys, time
from pathlib import Path

Path({str(args_file)!r}).write_text(" ".join(sys.argv[1:]), encoding="utf-8")

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\\n")
    sys.stdout.flush()

emit({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 3,
    "hash": "SAME",
    "keys": 4,
    "title": "Song",
    "diff": "Insane",
    "rate": 1.0,
    "time_ms": 10.0,
    "playing": True,
    "state_tag": 1,
    "loading": False,
    "mods_sig": "m1",
    "no_ln": False,
    "notes": [[2, 500, 700]],
}})

while not Path({str(replay_flag)!r}).exists():
    time.sleep(0.01)

emit({{
    "ok": True,
    "game_dir": "C:/Interlude",
    "screen_type": 7,
    "hash": "SAME",
    "keys": 4,
    "title": "Song",
    "diff": "Insane",
    "rate": 1.0,
    "time_ms": 20.0,
    "playing": True,
    "state_tag": 1,
    "loading": False,
    "mods_sig": "m1",
    "no_ln": False,
}})

while True:
    time.sleep(0.05)
""",
        encoding="utf-8",
    )

    missing_reader = interlude_memory.InterludeReader(exe_path=str(helper), pid_finder=lambda: None)
    assert missing_reader.attach() is False
    assert missing_reader.is_alive() is False

    reader = interlude_memory.InterludeReader(exe_path=str(helper), pid_finder=lambda: 7777)
    try:
        assert reader.attach() is True
        frame1 = _wait_until(reader.read)
        assert frame1["notes"] == [[2, 500, 700]]
        assert args_file.read_text(encoding="utf-8").strip() == "7777"

        replay_flag.write_text("go", encoding="utf-8")
        frame2 = _wait_until(lambda: (f := reader.read()) if (reader.read() or {}).get("screen_type") == 7 else None)
        assert frame2["notes"] is None
    finally:
        proc = getattr(reader, "_proc", None)
        reader.detach()
        if proc is not None:
            assert proc.poll() is not None
