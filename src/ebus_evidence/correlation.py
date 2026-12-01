"""Descriptive passive correlation; no physical actuator inference."""
from datetime import datetime
from collections import Counter

from ebus_evidence.models import Frame


def selector_actor_summary(frames):
    """Compare selectors to strictly prior actor requests within 25 seconds.

    Input must already be transport-validated. No timestamps or raw payloads
    are returned. This is a prior-sample comparison, not stable bracketing.
    """
    counts = Counter({"matched": 0, "different": 0, "missing": 0, "unsupported": 0})
    previous = None
    actor = None
    for frame in frames:
        try:
            now = datetime.fromisoformat(frame.timestamp)
        except (ValueError, TypeError):
            previous = actor = None
            continue
        if previous is not None and (now.tzinfo != previous.tzinfo or now <= previous):
            actor = None
        previous = now
        if frame.initiated_by_ebusd:
            continue
        identity = (frame.source, frame.target, frame.pbsb)
        request = frame.request
        if identity == ("10", "26", "b523"):
            if not request.startswith("0f05"):
                continue
            actor = None
            if len(request) == 32 and frame.response == "0101":
                actor = (now, request[10:12], request[14:16])
        elif identity == ("10", "76", "b512") and request.startswith("030f"):
            if len(request) != 8 or request[4:] not in {"0001", "0002", "0201", "0202"}:
                counts["unsupported"] += 1
                continue
            if actor is None or not 0 < (now - actor[0]).total_seconds() <= 25:
                counts["missing"] += 1
                continue
            _, r4, r6 = actor
            if r4 not in {"00", "14"} or r6 not in {"00", "14"}:
                counts["unsupported"] += 1
                continue
            expected = ("02" if r4 == "14" else "00") + ("02" if r6 == "14" else "01")
            counts["matched" if request[4:] == expected else "different"] += 1
    return dict(counts)
