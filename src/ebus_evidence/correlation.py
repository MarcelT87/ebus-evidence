"""Descriptive passive correlation; no physical actuator inference."""
from datetime import datetime
from collections import Counter

from ebus_evidence.models import Frame


CORRELATION_KEY = "selector_actor_prior_25s"
OUTCOMES = ("matched", "different", "missing", "unsupported")


def correlation_enabled(profile):
    return profile.get("name") == "hw5103-open-evidence" and profile.get("version") == 3


def validate_correlation(container):
    """Validate the optional aggregate against its passive observation count."""
    if CORRELATION_KEY not in container:
        return
    counts = container[CORRELATION_KEY]
    if container.get("profile") != "hw5103-open-evidence" or container.get("profile_version") != 3:
        raise ValueError("correlation aggregate has incompatible profile")
    if not isinstance(counts, dict) or set(counts) != set(OUTCOMES):
        raise ValueError("invalid correlation outcomes")
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("correlation counts must be non-negative integers")
    observation = container.get("observation")
    if not isinstance(observation, dict) or type(observation.get("passive_frames")) is not int:
        raise ValueError("correlation requires passive observation count")
    if sum(counts.values()) > observation["passive_frames"]:
        raise ValueError("correlation count exceeds passive observation count")


class SelectorActorObserver:
    """Bounded prior-sample comparison of transport-validated frames."""

    def __init__(self):
        self.counts = Counter(dict.fromkeys(OUTCOMES, 0))
        self.previous = None
        self.actor = None

    def reset(self):
        self.previous = self.actor = None

    def observe(self, frame: Frame):
        try:
            now = datetime.fromisoformat(frame.timestamp)
        except (ValueError, TypeError):
            self.previous = self.actor = None
            return
        if self.previous is not None and (now.tzinfo != self.previous.tzinfo or now <= self.previous):
            self.actor = None
        self.previous = now
        if frame.initiated_by_ebusd:
            return
        identity = (frame.source, frame.target, frame.pbsb)
        request = frame.request
        if identity == ("10", "26", "b523"):
            if not request.startswith("0f05"):
                return
            self.actor = None
            if len(request) == 32 and frame.response == "0101":
                self.actor = (now, request[10:12], request[14:16])
        elif identity == ("10", "76", "b512") and request.startswith("030f"):
            if len(request) != 8 or request[4:] not in {"0001", "0002", "0201", "0202"}:
                self.counts["unsupported"] += 1
                return
            if self.actor is None or not 0 < (now - self.actor[0]).total_seconds() <= 25:
                self.counts["missing"] += 1
                return
            _, r4, r6 = self.actor
            if r4 not in {"00", "14"} or r6 not in {"00", "14"}:
                self.counts["unsupported"] += 1
                return
            expected = ("02" if r4 == "14" else "00") + ("02" if r6 == "14" else "01")
            self.counts["matched" if request[4:] == expected else "different"] += 1



def selector_actor_summary(frames):
    observer = SelectorActorObserver()
    for frame in frames:
        observer.observe(frame)
    return dict(observer.counts)
