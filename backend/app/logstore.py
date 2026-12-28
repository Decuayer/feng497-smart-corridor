"""In-memory log store and command history. Swap for TimescaleDB later if needed."""

from collections import deque

from . import config
from .messages import Message


class LogStore:
    def __init__(self) -> None:
        self.events: deque[dict] = deque(maxlen=config.LOG_HISTORY)
        self.commands: deque[dict] = deque(maxlen=config.COMMAND_HISTORY)
        self.briefings: deque[dict] = deque(maxlen=config.BRIEFING_HISTORY)

    def add_event(self, msg: Message) -> dict:
        env = msg.env
        row = {
            "event_id": str(env.message_id),
            "ts": env.timestamp.isoformat(),
            "source": env.source,
            "correlation_id": str(env.correlation_id),
            "sim_time_s": env.sim_time_s,
            "synthetic": bool(env.synthetic),
            **msg.body.model_dump(mode="json", exclude_none=True),
        }
        self.events.append(row)
        return row

    @staticmethod
    def query(rows: deque[dict], limit: int, **filters: str | None) -> list[dict]:
        """Newest first. A filter that is None matches everything."""
        wanted = {k: v for k, v in filters.items() if v is not None}
        hits = (r for r in reversed(rows) if all(r.get(k) == v for k, v in wanted.items()))
        return [r for r, _ in zip(hits, range(limit), strict=False)]
