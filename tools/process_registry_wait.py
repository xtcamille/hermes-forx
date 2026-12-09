"""Share process wait's bound with the generic tool deadline."""

import os


def max_wait_timeout() -> int:
    try:
        return int(os.getenv("TERMINAL_TIMEOUT", "180"))
    except (TypeError, ValueError):
        return 180


def process_deadline_floor(args: dict) -> float | None:
    if args.get("action") != "wait":
        return None
    max_timeout = float(max_wait_timeout())
    requested = args.get("timeout")
    if requested is None:
        return max_timeout
    try:
        requested = float(requested)
    except (TypeError, ValueError):
        return max_timeout
    return min(requested, max_timeout) if requested > 0 else None
