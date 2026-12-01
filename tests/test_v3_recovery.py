"""Synthetic recovery fixtures; no real installation data."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from ebus_evidence.importer import import_sources
from ebus_evidence.input.raw_file import calculate_ebus_crc, parse_record
from ebus_evidence.profiles.loader import load_profile
from ebus_evidence.state import EvidenceStateStore
from ebus_evidence.watch import run_watch


def wire(data):
    return data.replace(b"\xa9", b"\xa9\x00").replace(b"\xaa", b"\xa9\x01")


def record(second, source, target, pbsb, request, response):
    command = bytes.fromhex(source + target + pbsb + request)
    answer = bytes.fromhex(response)
    transaction = (command + bytes([calculate_ebus_crc(command)]) + b"\x00"
                   + answer + bytes([calculate_ebus_crc(answer)]) + b"\x00")
    line = f"2026-01-01 10:00:{second:02d}.000 <{wire(transaction).hex()}\n".encode()
    parse_record(line)
    return line


def actor(second):
    return record(second, "10", "26", "b523", "0f05" + "00" * 3 + "14" + "00" * 10, "0101")


def selector(second):
    return record(second, "10", "76", "b512", "030f0201", "0101")


def state_record(second):
    return record(second, "03", "76", "b512", "06130012345600", "0200ff")


@pytest.mark.parametrize("after_commit", [False, True])
def test_abrupt_exit_replays_only_uncommitted_frames(tmp_path, monkeypatch, after_commit):
    raw = tmp_path / "live.raw"
    state_path = tmp_path / "state.json"
    initial = state_record(0)
    added = actor(1) + selector(2) + state_record(3)
    raw.write_bytes(initial)
    # A separate process exits without finally blocks. Crash either before the
    # staged state is saved or directly after the atomic state replacement.
    child = """
import os, sys
from pathlib import Path
from ebus_evidence.profiles.loader import load_profile
from ebus_evidence.state import EvidenceStateStore
import ebus_evidence.watch as watch
raw, state = map(Path, sys.argv[1:3])
data = bytes.fromhex(sys.argv[3])
after_commit = sys.argv[4] == '1'
profile = load_profile('hw5103-open-evidence')
store = EvidenceStateStore.open(state, profile)
calls = 0
saves = 0
original = EvidenceStateStore.save
def save(self):
    global saves
    original(self)
    saves += 1
    if after_commit and saves == 2:
        os._exit(73)
EvidenceStateStore.save = save
def sleep(_):
    global calls
    calls += 1
    if calls == 1:
        with raw.open('ab') as handle:
            handle.write(data)
    elif calls == 2:
        os._exit(73)
watch.time.sleep = sleep
watch.run_watch(raw, profile, state_store=store,
                state_flush_interval=1e-12 if after_commit else 3600)
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    process = subprocess.run([sys.executable, "-B", "-c", child, str(raw),
                              str(state_path), added.hex(), str(int(after_commit))],
                             env=env, capture_output=True, timeout=30)
    assert process.returncode == 73, process.stderr.decode()
    profile = load_profile("hw5103-open-evidence")
    resumed = EvidenceStateStore.open(state_path, profile)
    assert resumed.state["observation"]["frames_seen"] == (2 if after_commit else 0)
    def stop(_):
        raise KeyboardInterrupt
    monkeypatch.setattr("ebus_evidence.watch.time.sleep", stop)
    run_watch(raw, profile, state_store=resumed)
    replay_raw = tmp_path / "replay.raw"
    replay_raw.write_bytes(added)
    replay = EvidenceStateStore.open(tmp_path / "replay.json", profile)
    import_sources([replay_raw], profile, replay, context_dir=tmp_path / "contexts")
    final = EvidenceStateStore.open(state_path, profile)
    for key in ("observation", "checks", "total_events", "selector_actor_prior_25s"):
        assert final.state[key] == replay.state[key], key
    assert final.checkpoint["offset"] == raw.stat().st_size


def test_v3_rotation_never_pairs_across_files(tmp_path, monkeypatch):
    raw = tmp_path / "live.raw"
    raw.write_bytes(state_record(0))
    profile = load_profile("hw5103-open-evidence")
    store = EvidenceStateStore.open(tmp_path / "state.json", profile)
    calls = 0
    def advance(_):
        nonlocal calls
        calls += 1
        if calls == 1:
            with raw.open("ab") as handle:
                handle.write(actor(1))
        elif calls == 2:
            raw.rename(tmp_path / "live.raw.old")
            raw.write_bytes(selector(2) + state_record(3))
        elif calls == 3:
            with raw.open("ab") as handle:
                handle.write(actor(4) + selector(5) + state_record(6))
        else:
            raise KeyboardInterrupt
    monkeypatch.setattr("ebus_evidence.watch.time.sleep", advance)
    stats = run_watch(raw, profile, state_store=store)
    assert stats.rotations == 1
    assert store.state["observation"]["frames_seen"] == 6
    assert store.state["selector_actor_prior_25s"] == {
        "pairs": {"14000201": 1}, "missing": 1, "unsupported": 0, "overflow": 0,
    }
    assert store.checkpoint["offset"] == raw.stat().st_size
