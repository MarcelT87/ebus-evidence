from datetime import datetime, timedelta

import pytest

from ebus_evidence.bundle import shared_state
from ebus_evidence.correlation import (
    CORRELATION_KEY, SelectorActorObserver, selector_actor_summary,
    validate_correlation,
)
from ebus_evidence.models import Frame
from ebus_evidence.profiles.loader import load_profile
from ebus_evidence.report import analyze_frames
from ebus_evidence.state import EvidenceStateStore
from ebus_evidence.watch import frame_events


def frame(seconds, target="26", pbsb="b523", request=None, response="0101", active=False):
    if request is None:
        payload = bytearray(16)
        payload[:2] = bytes.fromhex("0f05")
        payload[5] = 0x14
        request = payload.hex()
    ts = (datetime(2026, 1, 1) + timedelta(seconds=seconds)).isoformat()
    return Frame(ts, "<", active, "10", target, pbsb, request, response)


def selector(seconds, request="030f0201"):
    return frame(seconds, "76", "b512", request)


def test_prior_comparison_and_window():
    counts = selector_actor_summary([
        selector(0), frame(1), selector(2), selector(3, "030f0001"),
        selector(26), selector(27), selector(28, "030f0301"),
    ])
    assert counts == {"pairs": {"14000201": 2, "14000001": 1}, "missing": 3, "unsupported": 0, "overflow": 0}


def test_reset_and_active_actor_not_reference():
    observer = SelectorActorObserver()
    observer.observe(frame(0))
    observer.reset()
    observer.observe(frame(1, active=True))
    observer.observe(selector(2))
    assert observer.counts["missing"] == 1
    assert observer.counts["pairs"] == {}


def test_persistence_restart_and_shared_state(tmp_path):
    profile = load_profile("hw5103-open-evidence")
    path = tmp_path / "state.json"
    store = EvidenceStateStore.open(path, profile)
    observer = SelectorActorObserver()
    for f in (frame(0), selector(1)):
        store.observe_frame({"raw": f.timestamp, "utc": None, "display": None}, initiated_by_ebusd=False, save=False)
        store.observe_correlation(observer, f)
    store.save()
    store = EvidenceStateStore.open(path, profile)
    f = selector(2)
    store.observe_frame({"raw": f.timestamp, "utc": None, "display": None}, initiated_by_ebusd=False, save=False)
    store.observe_correlation(SelectorActorObserver(), f)
    shared = shared_state(store.state)
    assert shared[CORRELATION_KEY] == {"pairs": {"14000201": 1}, "missing": 1, "unsupported": 0, "overflow": 0}
    validate_correlation(shared)
    shared[CORRELATION_KEY]["pairs"]["14000201"] = 100
    with pytest.raises(ValueError, match="exceeds"):
        validate_correlation(shared)


def test_b516_header_only_in_events_state_and_report(tmp_path):
    profile = load_profile("hw5103-open-evidence")
    f = Frame("2026-01-01T00:00:00", "<", False, "f1", "76", "b516", "0000",
              "0b0000014903deadbeef1234")
    events = frame_events(f, profile)
    assert len(events) == 1
    assert events[0]["response"] == events[0]["value"] == "0b0000014903"
    store = EvidenceStateStore.open(tmp_path / "state.json", profile)
    store.add(events[0], save=False)
    assert "deadbeef" not in str(shared_state(store.state))
    result = analyze_frames([f], profile)
    check = next(c for c in result["checks"] if c["id"] == "vwzio_b516_statistics")
    assert check["top_responses"][0]["response"] == "0b0000014903"


def test_v2_trust_and_no_correlation(tmp_path):
    from ebus_evidence.submission import _trusted_profiles

    profile = load_profile("hw5103-open-evidence-v2")
    assert profile["version"] == 2
    assert len(profile["checks"]) == 4
    assert ("hw5103-open-evidence", 2) in _trusted_profiles().values()
    assert CORRELATION_KEY not in EvidenceStateStore.open(tmp_path / "state.json", profile).state
    assert CORRELATION_KEY not in analyze_frames([], profile)


def test_long_run_bounded_variants_and_bundle_roundtrip(tmp_path):
    import json
    import zipfile
    from ebus_evidence.bundle import create_bundle, verify_bundle
    from ebus_evidence.submission import verify_submission_bundle
    from ebus_evidence.variants import VARIANT_LIMIT, validate_variants

    profile = load_profile("hw5103-open-evidence")
    path = tmp_path / "state.json"
    store = EvidenceStateStore.open(path, profile)
    observer = SelectorActorObserver()
    for i in range(VARIANT_LIMIT + 2000):
        payload = "06130012" + i.to_bytes(2, "little").hex() + "00"
        f = Frame("2026-01-01T00:00:00", "<", False, "03", "76", "b512",
                  payload, "0200ff")
        store.observe_frame({"raw": f.timestamp, "utc": None, "display": None}, initiated_by_ebusd=False, save=False)
        store.observe_correlation(observer, f)
        for event in frame_events(f, profile):
            store.add(event, save=False)
    check = store.state["checks"]["vwzio_b512_0613_request"]
    assert len(check["values"]) == VARIANT_LIMIT
    assert check["variant_overflow"] == {"responses": 0, "values": 2000}
    assert check["matches"] == VARIANT_LIMIT + 2000
    store.save()
    reopened = EvidenceStateStore.open(path, profile)
    validate_variants(reopened.state)
    archive = tmp_path / "evidence.zip"
    create_bundle(archive, profile, state_path=path)
    assert verify_bundle(archive)["state_included"]
    assert verify_submission_bundle(archive)["state_included"]
    with zipfile.ZipFile(archive) as z:
        exported = json.loads(z.read("evidence/state.json"))
        assert exported["checks"]["vwzio_b512_0613_request"]["variant_overflow"]["values"] == 2000
        assert z.getinfo("evidence/state.json").file_size < 4_000_000
    exported["checks"]["vwzio_b512_0613_request"]["variant_overflow"]["values"] -= 1
    with pytest.raises(ValueError, match="reconcile"):
        validate_variants(exported)


def test_submission_trust_ignores_working_directory_shadow(tmp_path, monkeypatch):
    from ebus_evidence.submission import _trusted_profiles

    original = _trusted_profiles()
    monkeypatch.chdir(tmp_path)
    for name in ("hw5103-open-evidence", "hw5103-open-evidence-v2"):
        (tmp_path / name).write_text("name: fake\nversion: 9\nchecks:\n  - id: fake\n    match: {}\n")
    assert _trusted_profiles() == original
