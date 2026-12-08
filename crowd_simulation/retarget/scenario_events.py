"""Validated local-day scenario events consumed by both planners and the FIFO executor."""

from math import isfinite


def preset():
    return [
        {"type": "class_release", "region": name, "start_s": 43200, "duration_s": 300, "value": 1}
        for name in ("04 Engineering", "02 School of Languages")
    ] + [
        {
            "type": "service_slowdown",
            "region": "10 University Centre",
            "start_s": 43200,
            "duration_s": 1200,
            "value": 4,
        }
    ]


def validate_events(events, regions):
    if not isinstance(events, list) or len(events) > 32:
        raise ValueError("Expected up to 32 events")
    by_region = {}
    for e in events:
        if not isinstance(e, dict) or set(e) != {"type", "region", "start_s", "duration_s", "value"}:
            raise ValueError("Unexpected scenario event fields")
        kind = e["type"]
        if (
            kind not in {"class_release", "service_slowdown", "entrance_closure"}
            or e["region"] not in regions
        ):
            raise ValueError("Unknown event or region")
        start, duration, value = (e[k] for k in ("start_s", "duration_s", "value"))
        if (
            any(type(x) is not int for x in (start, duration))
            or start < 0
            or duration <= 0
            or start + duration > 86400
            or type(value) not in (int, float)
            or not isfinite(value)
        ):
            raise ValueError("Invalid event clock or value")
        if not (1 <= value <= 20 if kind == "service_slowdown" else value == 1):
            raise ValueError("Invalid event strength")
        key = (e["region"], "release" if kind == "class_release" else "entrance")
        spans = by_region.setdefault(key, [])
        if any(start < b and a < start + duration for a, b in spans):
            raise ValueError("Conflicting events at the same entrance or class")
        spans.append((start, start + duration))
    return sorted(events, key=lambda e: (e["start_s"], e["region"], e["type"]))


def from_instruction(instruction, regions, client):
    """Compile one user instruction using the same bounded, cached transport as the library."""
    if not isinstance(instruction, str) or not 0 < len(instruction.strip()) <= 1500:
        raise ValueError("Expected a short scenario instruction")
    fields = {
        "type": {"type": "string", "enum": ["class_release", "service_slowdown", "entrance_closure"]},
        "region": {"type": "string", "enum": sorted(regions)},
        "start_s": {"type": "integer"},
        "duration_s": {"type": "integer"},
        "value": {"type": "number"},
    }
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["events"],
        "properties": {
            "events": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": fields,
                    "required": list(fields),
                    "additionalProperties": False,
                },
            }
        },
    }
    instructions = (
        "Translate the requested campus scenario into local seconds after midnight. "
        "Use only listed regions. A class_release releases a class at the window start. "
        "A service_slowdown multiplies seconds per admission by value (1 through 20). "
        "An entrance_closure pauses service. For other event types value is 1. "
        "Return an empty event list if the instruction cannot be expressed."
    )

    def check(result):
        if not isinstance(result, dict) or set(result) != {"events"}:
            raise ValueError("Expected an event log")
        validate_events(result["events"], regions)

    result = client.structured("campus_events", instructions, instruction, schema, check)
    return validate_events(result["result"]["events"], regions)


def service_interval(arrival, available, work_s, events):
    """Serve one FIFO customer. Integrate base service seconds across rate changes."""
    if work_s == 0 and not events:
        return arrival, arrival
    t = max(arrival, available)
    remaining = work_s
    started = None
    for e in sorted(events, key=lambda event: event["start_s"]):
        a = e["start_s"]
        b = a + e["duration_s"]
        if t >= b:
            continue
        if t < a:
            started = t if started is None else started
            if remaining <= a - t:
                return started, t + remaining
            remaining -= a - t
            t = a
        if e["type"] == "entrance_closure":
            t = b
            continue
        started = t if started is None else started
        headway = e["value"]
        work = (b - t) / headway
        if remaining <= work:
            return started, t + remaining * headway
        remaining -= work
        t = b
    return t if started is None else started, t + remaining
