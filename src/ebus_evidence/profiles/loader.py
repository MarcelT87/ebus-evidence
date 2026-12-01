from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from ebus_evidence.structure import StructureLimitError, validate_structure_limits


class ProfileError(ValueError):
    pass


def _read_profile_text(path_or_name: str | Path) -> str:
    path = Path(path_or_name)
    if path.is_file():
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ProfileError(f"cannot read profile: {exc}") from exc

    value = str(path_or_name)
    if "/" in value or "\\" in value or path.suffix in {".yaml", ".yml"}:
        raise ProfileError(f"cannot read profile: file not found: {value}")

    return _read_bundled_profile_text(value)


def _read_bundled_profile_text(name: str) -> str:
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise ProfileError("invalid bundled profile name")
    bundled = resources.files("ebus_evidence").joinpath(
        "bundled_profiles", f"{name}.yaml"
    )
    try:
        if not bundled.is_file():
            raise ProfileError(f"unknown bundled profile: {name}")
        return bundled.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ProfileError(f"cannot read bundled profile {name}: {exc}") from exc


def validate_profile_data(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ProfileError("profile root must be a mapping")
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ProfileError("profile requires a non-empty name")
    version = data.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ProfileError("profile version must be a positive integer")
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        raise ProfileError("profile requires at least one check")

    seen: set[str] = set()
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            raise ProfileError(f"check {index} must be a mapping")
        check_id = check.get("id")
        if not isinstance(check_id, str) or not check_id:
            raise ProfileError(f"check {index} requires an id")
        if check_id in seen:
            raise ProfileError(f"duplicate check id: {check_id}")
        seen.add(check_id)
        if not isinstance(check.get("match"), dict):
            raise ProfileError(f"check {check_id} requires a match mapping")
        for key in ("request_length", "response_length"):
            if key in check["match"]:
                length = check["match"][key]
                if type(length) is not int or length < 0:
                    raise ProfileError(f"check {check_id} match {key} must be a non-negative integer")
        if "response_summary_bytes" in check:
            count = check["response_summary_bytes"]
            if type(count) is not int or count < 1:
                raise ProfileError(f"check {check_id} response_summary_bytes must be a positive integer")
            if "context" in check:
                raise ProfileError(f"check {check_id} cannot combine response summaries with context capture")
        value = check.get("value")
        if value is not None and not isinstance(value, dict):
            raise ProfileError(f"check {check_id} value must be a mapping")

        context = check.get("context")
        if context is not None:
            if not isinstance(context, dict):
                raise ProfileError(f"check {check_id} context must be a mapping")
            when = context.get("when")
            if not isinstance(when, dict) or not when:
                raise ProfileError(f"check {check_id} context requires a non-empty when mapping")
            allowed_when = {
                "value_nonzero",
                "value_equals",
                "value_not_equals",
                "response_equals",
                "response_not_equals",
            }
            unknown_when = set(when) - allowed_when
            if unknown_when:
                names = ", ".join(sorted(unknown_when))
                raise ProfileError(
                    f"check {check_id} context has unsupported when keys: {names}"
                )
            for key in ("before_seconds", "after_seconds"):
                value = context.get(key, 0)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                    raise ProfileError(
                        f"check {check_id} context {key} must be a non-negative number"
                    )

    return data


def load_bundled_profile(name: str) -> dict[str, Any]:
    """Load package resources only, never a same-named working-directory file."""
    return _parse_profile(_read_bundled_profile_text(name))


def load_profile(path_or_name: str | Path) -> dict[str, Any]:
    return _parse_profile(_read_profile_text(path_or_name))


def _parse_profile(text: str) -> dict[str, Any]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ProfileError(f"cannot parse profile: {exc}") from exc
    except RecursionError as exc:
        raise ProfileError("cannot parse profile: structure is too deeply nested") from exc
    try:
        validate_structure_limits(data, label="profile")
    except StructureLimitError as exc:
        raise ProfileError(str(exc)) from exc
    return validate_profile_data(data)
