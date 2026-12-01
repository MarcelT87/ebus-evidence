from pathlib import Path

import pytest

from ebus_evidence.profiles.loader import ProfileError, load_profile


ROOT = Path(__file__).parents[1]


def test_load_profile_from_explicit_path():
    profile = load_profile(ROOT / "profiles" / "hw5103-open-evidence.yaml")
    assert profile["name"] == "hw5103-open-evidence"


def test_load_bundled_profile_by_name():
    profile = load_profile("hw5103-open-evidence")
    assert profile["name"] == "hw5103-open-evidence"
    assert profile["version"] == 3


def test_repository_profile_matches_bundled_profile():
    explicit = load_profile(ROOT / "profiles" / "hw5103-open-evidence.yaml")
    bundled = load_profile("hw5103-open-evidence")
    assert explicit == bundled


def test_unknown_bundled_profile_is_rejected():
    with pytest.raises(ProfileError):
        load_profile("does-not-exist")


def test_bundled_profile_has_nonzero_context_triggers():
    profile = load_profile("hw5103-open-evidence")
    checks = {check["id"]: check for check in profile["checks"]}

    for check_id in ("hmu_a80e_nonzero", "hmu_ba08_variants"):
        context = checks[check_id]["context"]
        assert context["when"] == {"value_nonzero": True}
        assert context["before_seconds"] == 120
        assert context["after_seconds"] == 180

    assert "context" not in checks["vwzio_3538_variants"]
    assert "context" not in checks["vwzio_b512_states"]


def test_profile_rejects_invalid_context_condition(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(
        """
name: bad
version: 1
checks:
  - id: bad_check
    match: {}
    context:
      when:
        guessed_semantics: true
      before_seconds: 1
      after_seconds: 1
""".strip()
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ProfileError, match="unsupported when keys"):
        load_profile(path)


def test_profile_rejects_non_integer_version(tmp_path):
    path = tmp_path / "bad-version.yaml"
    path.write_text(
        """
name: bad-version
version: three
checks:
  - id: check
    match: {}
""".strip()
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ProfileError, match="positive integer"):
        load_profile(path)


def test_profile_rejects_zero_version(tmp_path):
    path = tmp_path / "zero-version.yaml"
    path.write_text(
        """
name: zero-version
version: 0
checks:
  - id: check
    match: {}
""".strip()
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ProfileError, match="positive integer"):
        load_profile(path)


def test_profile_rejects_excessively_nested_local_structure(tmp_path):
    path = tmp_path / "deep.yaml"
    nested = '{"x":' * 80 + '0' + '}' * 80
    path.write_text(
        '{"name":"deep","version":1,"checks":[{"id":"check","match":{}}],'
        '"deep":' + nested + '}',
        encoding="utf-8",
    )

    with pytest.raises(ProfileError, match="maximum nesting depth"):
        load_profile(path)


def test_profile_rejects_cyclic_yaml_alias_structure(tmp_path):
    path = tmp_path / "cyclic.yaml"
    path.write_text(
        "name: cyclic\n"
        "version: 1\n"
        "checks:\n"
        "  - id: check\n"
        "    match: {}\n"
        "cycle: &cycle\n"
        "  self: *cycle\n",
        encoding="utf-8",
    )

    with pytest.raises(ProfileError, match="repeated or cyclic container references"):
        load_profile(path)


def test_v3_joint_request_decoders():
    from ebus_evidence.decoders import decode_value
    from ebus_evidence.models import Frame

    checks = {c["id"]: c for c in load_profile("hw5103-open-evidence")["checks"]}
    frame = Frame("synthetic", "<", False, "03", "76", "b512", "06130012345606", "0200ff")
    assert decode_value(frame, checks["vwzio_b512_0613_request"]["value"]) == "06130012345606"
    assert decode_value(frame, checks["vwzio_b512_0613_u16le_4"]["value"]) == 0x5634
    assert decode_value(frame, checks["vwzio_b512_0613_byte3"]["value"]) == 0x12
    for check_id, target, pbsb, request in (
        ("vwzio_b512_030f_request", "76", "b512", "030f0201"),
        ("ctl_b523_0f05_request", "26", "b523", "0f05" + "00" * 14),
    ):
        frame = Frame("synthetic", "<", False, "10", target, pbsb, request, "0101")
        assert decode_value(frame, checks[check_id]["value"]) == request
