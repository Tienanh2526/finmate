"""Circuit breaker for the LLM provider — separate from the cost circuit breaker in
alerts.py (that one is deliberately one-directional: a budget overrun needs a human to
review before chat resumes, see its own docstring). This one protects against hammering
a provider that's actively failing (rate-limited, timing out, unreachable): after
enough consecutive failures it "opens" and short-circuits new chat requests immediately
— no LLM call attempted, no cost, no waiting out a timeout — then automatically probes
with a single request after a cooldown to see if the provider has recovered.

In-process, module-level state only (single backend process; same pattern as
alerts.py's _active_alerts set) — resets on restart, which is fine: a fresh process
should give the provider the benefit of the doubt rather than remembering a stale
outage from before it started.
"""

import logging
import time
from enum import StrEnum

from src.config import get_settings

logger = logging.getLogger(__name__)


class CircuitState(StrEnum):
    closed = "closed"
    open = "open"
    half_open = "half_open"


_consecutive_failures = 0
_state = CircuitState.closed
_opened_at: float | None = None
_half_open_probe_in_flight = False


def _maybe_recover_to_half_open() -> None:
    global _state
    if _state != CircuitState.open or _opened_at is None:
        return
    settings = get_settings()
    if time.monotonic() - _opened_at >= settings.circuit_breaker_cooldown_seconds:
        _state = CircuitState.half_open


def circuit_state() -> CircuitState:
    """Current state, resolving an elapsed cooldown into half_open first — call this
    (not the raw module state) anywhere the state needs to be read or acted on."""
    _maybe_recover_to_half_open()
    return _state


def should_allow_request() -> bool:
    """Gate checked before every chat LLM call. False means: don't even attempt the
    call — skip straight to a fast, cheap failure response instead. In half_open, lets
    exactly one probe request through at a time so concurrent requests during recovery
    don't all hit the still-maybe-broken provider at once."""
    global _half_open_probe_in_flight
    state = circuit_state()
    if state == CircuitState.closed:
        return True
    if state == CircuitState.open:
        return False
    if _half_open_probe_in_flight:
        return False
    _half_open_probe_in_flight = True
    return True


def record_success() -> None:
    """Call after a chat LLM call succeeds — resets the failure count and, if a
    half-open probe just succeeded, closes the circuit (provider has recovered)."""
    global _consecutive_failures, _state, _opened_at, _half_open_probe_in_flight
    if _state != CircuitState.closed:
        logger.info("Circuit breaker: provider recovered, closing circuit")
    _consecutive_failures = 0
    _state = CircuitState.closed
    _opened_at = None
    _half_open_probe_in_flight = False


def record_failure(error_category: str | None) -> None:
    """Call after a chat LLM call fails, passing classify_llm_error()'s result.
    error_category=None (not a recognized provider-SDK exception — e.g. a bug in our
    own code, or an orchestration loop) does NOT count toward the breaker: this circuit
    exists to protect against a failing *provider*, not to trip on unrelated errors."""
    global _consecutive_failures, _state, _opened_at, _half_open_probe_in_flight
    if error_category is None:
        return
    settings = get_settings()
    _half_open_probe_in_flight = False
    if _state == CircuitState.half_open:
        _state = CircuitState.open
        _opened_at = time.monotonic()
        logger.warning("Circuit breaker: half-open probe failed (%s), re-opening circuit", error_category)
        return
    _consecutive_failures += 1
    if _consecutive_failures >= settings.circuit_breaker_failure_threshold:
        _state = CircuitState.open
        _opened_at = time.monotonic()
        logger.warning(
            "Circuit breaker: %d consecutive provider failures (last: %s), opening circuit",
            _consecutive_failures,
            error_category,
        )


def reset() -> None:
    """Test-only: force back to a fresh closed state. Also useful for an admin 'force
    close' action if one is ever added."""
    global _consecutive_failures, _state, _opened_at, _half_open_probe_in_flight
    _consecutive_failures = 0
    _state = CircuitState.closed
    _opened_at = None
    _half_open_probe_in_flight = False
