from datetime import datetime


def now() -> str:
    """Local time with UTC offset, to the second, for registry records."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def mmss(seconds: float) -> str:
    """A length or a time into a video as the doc shows it: 245.4 -> "4:05"."""
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"
