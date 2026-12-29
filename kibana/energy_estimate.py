"""Estimate energy from timestamped power readings without filling gaps."""
from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite


def estimate_kwh(readings, independent_meters, max_gap):
    """Return kWh and coverage per meter, respecting optional session_id changes."""
    if max_gap <= timedelta(0):
        raise ValueError("max_gap must be positive")
    by_meter = {meter: defaultdict(set) for meter in independent_meters}
    for reading in readings:
        meter = reading["meter_id"]
        if meter not in by_meter:
            continue
        timestamp = datetime.fromisoformat(reading["@timestamp"])
        power = reading["power_w"]
        if timestamp.utcoffset() is None or not isfinite(power) or power <= 0:
            raise ValueError("Expected a timezone-aware timestamp and positive finite power")
        by_meter[meter][timestamp].add((power, reading.get("session_id")))

    result = {}
    for meter, timestamps in by_meter.items():
        energy = 0.0
        covered = timedelta()
        ordered = sorted(timestamps.items())
        for (first, powers1), (second, powers2) in zip(ordered, ordered[1:]):
            duration = second - first
            if duration > max_gap or len(powers1) != 1 or len(powers2) != 1:
                continue
            power1, session1 = next(iter(powers1))
            power2, session2 = next(iter(powers2))
            if session1 != session2:
                continue
            average_w = (power1 + power2) / 2
            energy += average_w * duration.total_seconds() / 3_600_000
            covered += duration
        result[meter] = {"kwh": energy if covered else None, "covered_seconds": covered.total_seconds()}
    return result
