from datetime import datetime


def now() -> str:
    """Local time with UTC offset, to the second, for registry records."""
    return datetime.now().astimezone().isoformat(timespec="seconds")
