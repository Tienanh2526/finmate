import time
from typing import Any
from uuid import UUID

import pydantic
import sqlalchemy.exc
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.tools import ToolException

# Coarse, actionable buckets for a failed tool call — grounded in the exception types
# that can actually reach on_tool_error in this codebase (checked directly, not
# guessed): a malformed/missing argument from the LLM (schema_mismatch), the database
# itself being unreachable (db_unavailable — the closest thing to a "full outage" for
# a tool), some other database error (db_error, e.g. a constraint violation), or a
# tool explicitly raising ToolException. Order matters: OperationalError/
# InterfaceError (connection-level) are checked before the broader SQLAlchemyError.
_TOOL_ERROR_CATEGORIES: tuple[tuple[type[BaseException], str], ...] = (
    (pydantic.ValidationError, "schema_mismatch"),
    (sqlalchemy.exc.OperationalError, "db_unavailable"),
    (sqlalchemy.exc.InterfaceError, "db_unavailable"),
    (sqlalchemy.exc.SQLAlchemyError, "db_error"),
    (ToolException, "tool_error"),
)


def classify_tool_error(error: BaseException) -> str | None:
    """Category name for a failed tool call, or None when it isn't one of the
    recognized types above (e.g. a bug in the tool's own Python code) — never guessed."""
    for exc_type, category in _TOOL_ERROR_CATEGORIES:
        if isinstance(error, exc_type):
            return category
    return None


class ToolCallTracker(AsyncCallbackHandler):
    """Records real per-tool-call latency and success/failure for one agent turn, via
    LangChain's callback hooks — not guessed from ToolMessage content, which can't tell
    a genuine error apart from a tool that legitimately returns the word 'error' in its
    text. Attach one fresh instance per request via config={"callbacks": [tracker]}."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._starts: dict[UUID, tuple[str, float]] = {}

    async def on_tool_start(
        self, serialized: dict[str, Any], input_str: str, *, run_id: UUID, **kwargs: Any
    ) -> None:
        name = serialized.get("name", "unknown_tool")
        self._starts[run_id] = (name, time.perf_counter())

    async def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, success=True, error=None, error_category=None)

    async def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, success=False, error=str(error), error_category=classify_tool_error(error))

    def _finish(self, run_id: UUID, success: bool, error: str | None, error_category: str | None) -> None:
        started = self._starts.pop(run_id, None)
        if started is None:
            return
        name, start_time = started
        duration_ms = int((time.perf_counter() - start_time) * 1000)
        self.calls.append(
            {
                "name": name,
                "duration_ms": duration_ms,
                "success": success,
                "error": error,
                "error_category": error_category,
            }
        )
