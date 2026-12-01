"""Descriptive passive correlation; no physical actuator inference."""
from datetime import datetime
from collections import Counter

from ebus_evidence.models import Frame


class SelectorActorObserver:
    """Bounded prior-sample comparison of transport-validated frames."""

    def __init__(self):
        self.counts = Counter({"matched": 0, "different": 0, "missing": 0, "unsupported": 0})
        self.previous = None
        self.actor = None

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
