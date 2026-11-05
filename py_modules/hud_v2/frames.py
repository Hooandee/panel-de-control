"""Frame statistics for the overlay, from per-frame times in milliseconds."""

EMPTY = {"fps": None, "low1": None, "frametime_ms": None}


def frame_stats(frametimes_ms: list[float]) -> dict:
    times = [t for t in frametimes_ms if t > 0]
    if not times:
        return dict(EMPTY)
    slowest = sorted(times, reverse=True)[: max(1, len(times) // 100)]
    return {
        "fps": len(times) * 1000.0 / sum(times),
        "low1": len(slowest) * 1000.0 / sum(slowest),
        "frametime_ms": times[-1],
    }


def downsample(values: list[float], limit: int) -> list[float]:
    """Max per bucket, so a stutter survives the shrink."""
    if len(values) <= limit:
        return list(values)
    size = len(values) / limit
    return [max(values[int(i * size): max(int((i + 1) * size), int(i * size) + 1)]) for i in range(limit)]
