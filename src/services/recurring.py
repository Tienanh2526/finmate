"""Recurring-transaction detection — runs after a CSV/Excel import (see
src/api/csv_import.py) over the user's full transaction history. Groups transactions by
(type, normalized description), keeps the subset with a consistent amount, and checks
whether the gaps between occurrences match a monthly/quarterly/yearly cadence. Detection
is entirely code-computed (grouping + date-gap math), never an LLM guess — consistent
with the app's zero-hallucination principle. Results are proposed for the user to
confirm or dismiss (src/api/recurring.py), never silently created as real transactions.
"""

import calendar
import re
import statistics
from collections import defaultdict
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.models import Category, RecurringFrequency, RecurringTransaction, Transaction, TxType
from src.services.categorization import suggest_category_for_transaction

_MIXED_ALNUM_REF_RE = re.compile(r"\b(?=[a-z0-9]*[a-z])(?=[a-z0-9]*\d)[a-z0-9]{6,}\b", re.IGNORECASE)
_DATE_LIKE_RE = re.compile(r"\b\d{6}\b")
_WHITESPACE_RE = re.compile(r"\s+")

MIN_OCCURRENCES = 2
AMOUNT_TOLERANCE_PCT = 0.15  # ±15% around the group's median amount

# (min_days, max_days, max_allowed_deviation_from_median_gap)
_FREQUENCY_GAP_RANGES: dict[RecurringFrequency, tuple[int, int, int]] = {
    RecurringFrequency.monthly: (25, 35, 7),
    RecurringFrequency.quarterly: (80, 100, 10),
    RecurringFrequency.yearly: (350, 380, 20),
}

_FREQUENCY_MONTHS = {
    RecurringFrequency.monthly: 1,
    RecurringFrequency.quarterly: 3,
    RecurringFrequency.yearly: 12,
}


def normalize_description(description: str) -> str:
    """Strip variable reference codes and normalize whitespace/case so the same
    recurring payment groups together even when the bank statement embeds a unique id
    in every line (e.g. 'FT23011234567 Thanh toan Internet FPT').

    Deliberately does NOT strip standalone digit runs of 7+ (e.g. '0374839201') — for
    bank statements with little or no merchant name (common with MB Bank exports), the
    counterparty's account number is often the ONLY stable identifier available, and is
    exactly what should drive grouping (same account paid every ~30 days -> likely rent,
    a fixed transfer, etc). Only two things get stripped as noise: mixed alphanumeric
    reference/transaction codes (FT23011234567, MBVCB3592134, IBFT220110 — always unique
    per transaction), and bare 6-digit runs, which are almost always an embedded
    transaction date (YYMMDD/DDMMYY) that differs every occurrence and would otherwise
    stop an identical recurring payment from ever matching itself.
    """
    text = _MIXED_ALNUM_REF_RE.sub("", description)
    text = _DATE_LIKE_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip().lower()
    return text


def _add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _classify_frequency(dates: list[date]) -> RecurringFrequency | None:
    """dates must be sorted ascending, len >= 2. None if the gaps between consecutive
    occurrences aren't consistent with any supported cadence."""
    gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
    median_gap = statistics.median(gaps)
    for frequency, (lo, hi, max_dev) in _FREQUENCY_GAP_RANGES.items():
        if lo <= median_gap <= hi and all(abs(g - median_gap) <= max_dev for g in gaps):
            return frequency
    return None


def _cluster_by_amount(transactions: list[Transaction]) -> list[Transaction]:
    """Keeps only the transactions whose amount is within AMOUNT_TOLERANCE_PCT of the
    group's median — drops one-off outliers without requiring an exact-amount match,
    since many recurring bills vary slightly (utilities, variable-rate loans)."""
    amounts = sorted(abs(t.amount) for t in transactions)
    median_amount = statistics.median(amounts)
    tolerance = max(median_amount * AMOUNT_TOLERANCE_PCT, 5_000)
    return [t for t in transactions if abs(abs(t.amount) - median_amount) <= tolerance]


def detect_recurring_candidates(transactions: list[Transaction]) -> list[dict]:
    """Pure function over an in-memory transaction list — no DB access, so it's cheap to
    unit test with synthetic data."""
    groups: dict[tuple[TxType, str], list[Transaction]] = defaultdict(list)
    for t in transactions:
        groups[(t.type, normalize_description(t.description))].append(t)

    candidates = []
    for (tx_type, normalized), group in groups.items():
        if not normalized or len(group) < MIN_OCCURRENCES:
            continue
        clustered = _cluster_by_amount(group)
        if len(clustered) < MIN_OCCURRENCES:
            continue
        clustered.sort(key=lambda t: t.tx_date)
        frequency = _classify_frequency([t.tx_date for t in clustered])
        if frequency is None:
            continue

        category_counts: dict[int | None, int] = defaultdict(int)
        for t in clustered:
            category_counts[t.category_id] += 1
        category_id = max(category_counts, key=lambda k: category_counts[k])

        last_tx = clustered[-1]
        candidates.append(
            {
                "normalized_key": f"{tx_type.value}:{normalized}",
                "description": last_tx.description,
                "category_id": category_id,
                "type": tx_type,
                "amount": int(statistics.median(abs(t.amount) for t in clustered)),
                "frequency": frequency,
                "occurrence_count": len(clustered),
                "last_transaction_date": last_tx.tx_date,
                "next_expected_date": _add_months(last_tx.tx_date, _FREQUENCY_MONTHS[frequency]),
            }
        )
    return candidates


async def _fill_missing_categories(db: AsyncSession, user_id: int, candidates: list[dict]) -> None:
    """Mutates candidates in place: any pattern whose majority-vote category_id came
    back None (its source transactions were themselves uncategorized — common for
    bank-synced imports) gets an AI-suggested category instead, same classifier as CSV
    import/bank sync (src/services/categorization.py). A recurring bill proposed with
    no category at all is a worse default than a confidently-guessed one — the user
    still reviews and can correct it before confirming, same HITL principle as
    everywhere else this classifier is used."""
    if not any(c["category_id"] is None for c in candidates):
        return

    categories = (
        await db.scalars(select(Category).where(or_(Category.user_id.is_(None), Category.user_id == user_id)))
    ).all()
    threshold = get_settings().classification_confidence_threshold
    for candidate in candidates:
        if candidate["category_id"] is not None:
            continue
        suggestion = await suggest_category_for_transaction(
            candidate["description"], candidate["type"], list(categories)
        )
        if suggestion.category_id is not None and suggestion.confidence >= threshold:
            candidate["category_id"] = suggestion.category_id


async def detect_and_upsert_recurring_transactions(db: AsyncSession, user_id: int) -> list[RecurringTransaction]:
    """Runs detection over the user's full transaction history and upserts results:
    - a pattern never seen before -> new row, status=pending_confirmation
    - a pattern already confirmed or dismissed -> refresh occurrence/date fields only,
      status left untouched (never re-prompt something the user already decided on)
    - a pattern still pending -> refresh occurrence/date fields

    Returns the rows newly created as pending_confirmation by this run, so the caller
    can surface "N giao dịch định kỳ mới được phát hiện".
    """
    transactions = (await db.scalars(select(Transaction).where(Transaction.user_id == user_id))).all()
    candidates = detect_recurring_candidates(transactions)
    await _fill_missing_categories(db, user_id, candidates)

    existing_rows = (
        await db.scalars(select(RecurringTransaction).where(RecurringTransaction.user_id == user_id))
    ).all()
    existing_by_key = {r.normalized_key: r for r in existing_rows}

    newly_detected = []
    for candidate in candidates:
        existing = existing_by_key.get(candidate["normalized_key"])
        if existing is None:
            row = RecurringTransaction(user_id=user_id, **candidate)
            db.add(row)
            newly_detected.append(row)
        else:
            existing.description = candidate["description"]
            existing.category_id = candidate["category_id"]
            existing.amount = candidate["amount"]
            existing.frequency = candidate["frequency"]
            existing.occurrence_count = candidate["occurrence_count"]
            existing.last_transaction_date = candidate["last_transaction_date"]
            existing.next_expected_date = candidate["next_expected_date"]

    await db.flush()
    return newly_detected
