"""Bounded descriptive pairing of passive raw observations."""
from datetime import datetime

from ebus_evidence.models import Frame


CORRELATION_KEY = "selector_actor_prior_25s"
PAIR_LIMIT = 1024
OUTCOMES = ("missing", "unsupported", "overflow")


def correlation_enabled(profile):
    return profile.get("name") == "hw5103-open-evidence" and profile.get("version") == 3


def new_correlation():
    return {"pairs": {}, **dict.fromkeys(OUTCOMES, 0)}


def validate_correlation(container):
    if CORRELATION_KEY not in container:
        return
    counts = container[CORRELATION_KEY]
    if container.get("profile") != "hw5103-open-evidence" or container.get("profile_version") != 3:
        raise ValueError("correlation aggregate has incompatible profile")
    if not isinstance(counts, dict) or set(counts) != {"pairs", *OUTCOMES}:
        raise ValueError("invalid correlation outcomes")
    if any(type(counts[k]) is not int or counts[k] < 0 for k in OUTCOMES):
        raise ValueError("correlation counts must be non-negative integers")
    pairs = counts["pairs"]
    if not isinstance(pairs, dict) or len(pairs) > PAIR_LIMIT:
        raise ValueError("invalid correlation pairs")
    for key, count in pairs.items():
        if (not isinstance(key, str) or len(key) != 8
                or any(c not in "0123456789abcdef" for c in key)
                or type(count) is not int or count <= 0):
            raise ValueError("invalid correlation pair")
    if counts["overflow"] and len(pairs) != PAIR_LIMIT:
        raise ValueError("correlation overflow without full distribution")
    observation = container.get("observation")
    if not isinstance(observation, dict) or type(observation.get("passive_frames")) is not int:
        raise ValueError("correlation requires passive observation count")
    if sum(pairs.values()) + sum(counts[k] for k in OUTCOMES) > observation["passive_frames"]:
        raise ValueError("correlation count exceeds passive observation count")


class SelectorActorObserver:
    """Pair raw bytes only; no expected mapping or semantic inference."""

    def __init__(self):
        self.counts = new_correlation()
        self.previous = None
        self.actor = None

    def reset(self):
        self.previous = self.actor = None

    def observe(self, frame: Frame, *, aggregate=None):
        counts = self.counts if aggregate is None else aggregate
        try:
            now = datetime.fromisoformat(frame.timestamp)
        except (ValueError, TypeError):
            self.reset()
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
                self.actor = (now, request[10:12] + request[14:16])
        elif identity == ("10", "76", "b512") and request.startswith("030f"):
            if len(request) != 8:
                counts["unsupported"] += 1
                return
            if self.actor is None or not 0 < (now - self.actor[0]).total_seconds() <= 25:
                counts["missing"] += 1
                return
            key = self.actor[1] + request[4:]
            pairs = counts["pairs"]
            if key not in pairs and len(pairs) >= PAIR_LIMIT:
                counts["overflow"] += 1
            else:
                pairs[key] = pairs.get(key, 0) + 1


def selector_actor_summary(frames):
    observer = SelectorActorObserver()
    for frame in frames:
        observer.observe(frame)
    return observer.counts
