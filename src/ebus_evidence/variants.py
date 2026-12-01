"""V3 bounded aggregate storage. Overflow counts events, not distinct keys."""

VARIANT_LIMIT = 1024


def bounded_profile(container):
    return (container.get("profile", container.get("name")) == "hw5103-open-evidence"
            and container.get("profile_version", container.get("version")) == 3)


def validate_variants(container):
    if not bounded_profile(container):
        return
    checks = container.get("checks")
    if not isinstance(checks, dict):
        raise ValueError("invalid checks mapping")
    for check_id, check in checks.items():
        if not isinstance(check, dict):
            raise ValueError(f"{check_id}: invalid check")
        overflow = check.get("variant_overflow")
        if not isinstance(overflow, dict) or set(overflow) != {"responses", "values"}:
            raise ValueError(f"{check_id}: missing or invalid variant_overflow")
        for field in ("responses", "values"):
            skipped = overflow[field]
            variants = check.get(field)
            if type(skipped) is not int or skipped < 0:
                raise ValueError(f"{check_id}: invalid overflow count")
            if not isinstance(variants, dict) or len(variants) > VARIANT_LIMIT:
                raise ValueError(f"{check_id}: variant limit exceeded")
            if skipped and len(variants) != VARIANT_LIMIT:
                raise ValueError(f"{check_id}: overflow without a full distribution")
            counts = [item.get("count") if isinstance(item, dict) else None
                      for item in variants.values()]
            if any(type(n) is not int or n <= 0 for n in counts):
                raise ValueError(f"{check_id}: invalid variant count")
            status = check.get("value_status")
            expected = (check.get("matches") if field == "responses"
                        else status.get("decoded") if isinstance(status, dict) else None)
            if type(expected) is not int or sum(counts) + skipped != expected:
                raise ValueError(f"{check_id}: variant counts do not reconcile")
