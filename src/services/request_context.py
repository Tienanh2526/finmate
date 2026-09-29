"""Per-request correlation id — set by main.py's middleware for every HTTP request,
read here by logging (via the filter below) and by routes.py (to stamp AgentLog rows)
so a single request's log lines and its DB trace row can be matched up after the fact."""

import logging
import uuid
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdLogFilter(logging.Filter):
    """Injects the current request's correlation id into every log record emitted
    while handling that request, so log lines from concurrent requests (or from
    background loops, which get '-') can be told apart in a shared server log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]
