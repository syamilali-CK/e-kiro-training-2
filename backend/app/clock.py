"""Clock dependency. Tests override `get_clock` with a FakeClock to move time."""

from datetime import datetime, timezone


class Clock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


_clock = Clock()


def get_clock() -> Clock:
    return _clock
