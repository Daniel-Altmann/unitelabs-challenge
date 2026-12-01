"""Schedule operations at their earliest free time, honoring dependencies and deadlines."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Job:
    name: str
    seconds: float
    resources: tuple[str, ...]
    after: tuple[str, ...] = ()
    # Earliest and latest start, measured from the named operation's start.
    window: tuple[str, float, float] | None = None


def schedule(jobs):
    remaining = {job.name: job for job in jobs}
    if len(remaining) != len(jobs):
        raise ValueError("Duplicate operation name")
    spans, calendars = {}, {}
    while remaining:
        choices = []
        for job in remaining.values():
            if not job.resources or not isfinite(job.seconds) or job.seconds <= 0:
                raise ValueError(f"Invalid operation {job.name}")
            if any(parent not in spans for parent in job.after):
                continue
            start = max((spans[p][1] for p in job.after), default=0.0)
            deadline = float("inf")
            if job.window:
                anchor, minimum, maximum = job.window
                if anchor not in spans:
                    continue
                start = max(start, spans[anchor][0] + minimum)
                deadline = spans[anchor][0] + maximum
            occupied = sorted(span for device in job.resources for span in calendars.get(device, []))
            for begin, end in occupied:
                if start + job.seconds <= begin:
                    break
                if start < end:
                    start = end
            if start > deadline:
                raise ValueError(f"Read window missed for {job.name}: earliest {start:g}, latest {deadline:g}")
            choices.append((start, deadline, job.name))
        if not choices:
            raise ValueError("Circular or missing operation dependency")
        start, _, name = min(choices)
        job = remaining.pop(name)
        spans[name] = (start, start + job.seconds)
        for device in job.resources:
            calendars.setdefault(device, []).append(spans[name])
    return spans
