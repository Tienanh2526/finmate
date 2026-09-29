import calendar
import re
from datetime import date

# Matches "từ ngày 1 đến ngày 15", "từ ngày 1 đến 15", "từ ngày 1 tới ngày 15",
# "từ ngày 1-15" — the common Vietnamese phrasings for a day range. Doesn't try to
# cover every possible phrasing — this is a best-effort backstop, not a general NLU
# date parser.
_DAY_RANGE_RE = re.compile(r"từ\s+ngày\s+(\d{1,2})\s*(?:đến|tới|-|–)\s*(?:ngày\s+)?(\d{1,2})", re.IGNORECASE)

# "từ ngày 15 đến hết tháng", "từ ngày 15 đến cuối tháng" — same day-range intent as
# _DAY_RANGE_RE but with the end named relatively ("hết"/"cuối tháng") instead of an
# explicit day number; end day resolves to the last day of the (possibly explicit-
# month-overridden) month once that's known.
_DAY_TO_END_OF_MONTH_RE = re.compile(r"từ\s+ngày\s+(\d{1,2})\s*(?:đến|tới|-|–)\s*(?:hết|cuối)\s*tháng", re.IGNORECASE)

# An explicit month the day range belongs to, if the user named one — "tháng 7",
# "tháng 7/2026", "tháng 07 năm 2026". Without this, the day range defaults to
# `today`'s month, which is wrong whenever the user actually meant a different month
# (e.g. "từ ngày 1 đến 15 trong tháng 7" while today is in August).
_EXPLICIT_MONTH_RE = re.compile(r"tháng\s+(\d{1,2})(?:\s*(?:/|-|năm)\s*(\d{4}))?", re.IGNORECASE)
_LAST_MONTH_RE = re.compile(r"tháng\s+trước", re.IGNORECASE)


def period_bounds(period: str) -> tuple[date, date]:
    """'YYYY-MM' -> (first day, last day) of that month."""
    year, month = (int(p) for p in period.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def shift_period(period: str, delta_months: int) -> str:
    """'2025-08' shifted by -2 -> '2025-06'."""
    year, month = (int(p) for p in period.split("-"))
    index = year * 12 + (month - 1) + delta_months
    year, month = index // 12, index % 12 + 1
    return f"{year:04d}-{month:02d}"


def infer_day_range_from_text(text: str, today: date) -> tuple[date, date] | None:
    """Best-effort extraction of a day range from a Vietnamese phrase like 'từ ngày 1
    đến ngày 15' or 'từ ngày 15 đến hết tháng' — the month is `today`'s by default, but
    an explicit month mentioned anywhere in the same message ("trong tháng 7", "tháng
    7/2026", "tháng trước") overrides that default instead of being silently ignored.

    Used as a deterministic backstop: a model can drift on translating a relative day
    range into the right tool-call arguments (or skip start_date/end_date entirely),
    but this regex always agrees with itself — so a transaction-list widget can be
    corrected to the range the user actually asked for regardless of what the model's
    tool call actually did. Returns None when the text doesn't contain either day-range
    phrasing, or the day(s) don't form a valid day-of-month pair for the resolved
    month."""
    match = _DAY_RANGE_RE.search(text)
    day_end: int | None
    if match:
        day_start, day_end = sorted((int(match.group(1)), int(match.group(2))))
    else:
        end_of_month_match = _DAY_TO_END_OF_MONTH_RE.search(text)
        if not end_of_month_match:
            return None
        day_start, day_end = int(end_of_month_match.group(1)), None

    year, month = today.year, today.month
    if _LAST_MONTH_RE.search(text):
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    else:
        month_match = _EXPLICIT_MONTH_RE.search(text)
        if month_match:
            explicit_month = int(month_match.group(1))
            if not (1 <= explicit_month <= 12):
                return None
            month = explicit_month
            if month_match.group(2):
                year = int(month_match.group(2))

    last_day = calendar.monthrange(year, month)[1]
    if day_end is None:
        day_end = last_day
    if not (1 <= day_start <= last_day and 1 <= day_end <= last_day):
        return None
    return date(year, month, day_start), date(year, month, day_end)


# Deliberately loose substring checks rather than one rigid regex — Vietnamese word
# order for this varies a lot ("so sánh chi tiêu tháng này với tháng trước", "so sánh
# tháng trước và tháng này cho tôi", "tháng này so với tháng trước thế nào") and a
# fixed word order would miss most of them.
_COMPARE_WORDS = ("so sánh", "so với")


def is_this_vs_last_month_comparison(text: str) -> bool:
    """Whether the text is comparing 'tháng này' against 'tháng trước' — the one
    relative-month comparison common enough (and explicitly called out in product
    spec) to warrant a deterministic backstop, same reasoning as
    `infer_day_range_from_text`: a model can describe the comparison correctly in
    prose while still not reliably calling the chart tool for it."""
    lowered = text.lower()
    return any(w in lowered for w in _COMPARE_WORDS) and "tháng này" in lowered and "tháng trước" in lowered


def has_comparison_wording(text: str) -> bool:
    """Whether the text uses 'so sánh'/'so với' at all — looser than
    `is_this_vs_last_month_comparison` (doesn't require both months named), used to
    decide whether a single-transaction question ("khoản nào lớn nhất") also wants a
    previous-period reference shown alongside the answer."""
    lowered = text.lower()
    return any(w in lowered for w in _COMPARE_WORDS)


# "khoản/giao dịch/chi tiêu nào lớn nhất"/"nhỏ nhất" — a single top-or-bottom
# TRANSACTION, not a category breakdown (which mentions "danh mục" instead).
_TOP_SINGLE_RE = re.compile(r"lớn nhất|nhiều nhất|cao nhất", re.IGNORECASE)
# Deliberately excludes "ít nhất" — that phrase is just as commonly "at least N" ("ít
# nhất 5 giao dịch") as "smallest amount", too ambiguous to treat as a reliable signal
# either way.
_BOTTOM_SINGLE_RE = re.compile(r"nhỏ nhất|thấp nhất", re.IGNORECASE)
_TRANSACTION_WORDS = ("khoản", "giao dịch", "chi tiêu")


def is_top_single_expense_query(text: str) -> bool:
    """Whether the text is asking for a single extreme transaction/expense — biggest
    ("lớn nhất"/"nhiều nhất"/"cao nhất") OR smallest ("nhỏ nhất"/"thấp nhất") — e.g.
    "chi tiêu nào lớn nhất", "khoản chi nào nhỏ nhất tháng này" — as opposed to a
    per-category breakdown ("danh mục nào chi nhiều nhất", excluded) or a multi-item
    top-N list. Deliberately loose substring checks, same reasoning as
    `is_this_vs_last_month_comparison` above."""
    lowered = text.lower()
    return (
        bool(_TOP_SINGLE_RE.search(lowered) or _BOTTOM_SINGLE_RE.search(lowered))
        and any(w in lowered for w in _TRANSACTION_WORDS)
        and "danh mục" not in lowered
    )


def has_extremum_wording(text: str) -> bool:
    """Whether the text states EITHER direction explicitly ("lớn nhất" or "nhỏ nhất"
    etc, without requiring the "khoản"/"giao dịch"/"chi tiêu" word `is_top_single_expense_query`
    also needs) — used to tell a follow-up that restates the direction ("thế còn nhỏ
    nhất tháng 7 với tháng 9") apart from one that doesn't ("thế còn tháng 7 với tháng
    9", which must inherit whichever direction the previous turn answered with)."""
    lowered = text.lower()
    return bool(_TOP_SINGLE_RE.search(lowered) or _BOTTOM_SINGLE_RE.search(lowered))


def wants_smallest_expense(text: str) -> bool:
    """Whether an `is_top_single_expense_query`/`has_extremum_wording` match asked for
    the SMALLEST transaction ("nhỏ nhất"/"thấp nhất") rather than the biggest. Checked
    before falling back to "biggest" so a message naming both directions (unlikely) is
    treated as smallest rather than silently defaulting to biggest."""
    return bool(_BOTTOM_SINGLE_RE.search(text.lower()))


# "nên làm gì", "làm sao để tối ưu", "cách nào để cải thiện" — the user wants
# ACTIONABLE ADVICE, not a chart, even when the same message also names "tháng
# này"/"tháng trước" as context for the advice (e.g. "chi tiêu tháng này tăng 35% so
# với tháng trước, tôi nên làm gì để tối ưu hơn?").
_ADVICE_RE = re.compile(
    r"nên làm gì|nên làm sao|làm sao để|làm thế nào để|cách nào để|cần làm gì|làm gì để",
    re.IGNORECASE,
)


def is_advice_seeking_query(text: str) -> bool:
    """Whether the text is asking what the user should DO (advice/next steps) rather
    than asking to see a chart — same reasoning as `is_top_single_expense_query`: a
    message can contain "so với"/"tháng này"/"tháng trước" purely as context for an
    advice question, and must not get hijacked into `is_this_vs_last_month_comparison`
    territory just because those words are present."""
    return bool(_ADVICE_RE.search(text.lower()))


def has_two_named_months(text: str) -> bool:
    """Whether the text names at least two distinct calendar months explicitly
    ("tháng 7 ... tháng 9") — used to detect an implicit follow-up to a previous
    top-expense-compare question ("thế tháng 7 với tháng 9 đi") that doesn't repeat the
    original "lớn nhất"/"giao dịch" wording `is_top_single_expense_query` requires, so
    it wouldn't otherwise re-trigger the deterministic override on its own. Deliberately
    loose (raw month-digit dedup, not full year-aware period dedup — `_EXPLICIT_MONTH_RE`
    only ever appears in this kind of short phrasing, where two mentions of the same
    month number are never actually meant as the same and a different year)."""
    months = {match.group(1) for match in _EXPLICIT_MONTH_RE.finditer(text.lower())}
    return len(months) >= 2


def infer_comparison_month_period(text: str, today: date, primary_period: str) -> str | None:
    """Find a second, explicitly-named "tháng N[/năm]" in the text that differs from
    `primary_period` — e.g. "tháng 8 so với ... tháng 10" names both months directly,
    which `infer_top_expense_period`'s single `.search()` never sees since it stops at
    the first match. Used to prefer an explicitly-named comparison month over the
    "tháng trước" (previous calendar month) default whenever the user actually named a
    different one. Returns None when no second, distinct month is named — callers
    should fall back to `shift_period(primary_period, -1)` in that case."""
    for match in _EXPLICIT_MONTH_RE.finditer(text.lower()):
        month = int(match.group(1))
        if not (1 <= month <= 12):
            continue
        year = int(match.group(2)) if match.group(2) else today.year
        candidate = f"{year:04d}-{month:02d}"
        if candidate != primary_period:
            return candidate
    return None


def infer_top_expense_period(text: str, today: date) -> str:
    """Resolve which month a `is_top_single_expense_query` question refers to.
    'tháng này' takes priority even when 'tháng trước' also appears in the same
    sentence as a comparison reference (e.g. "so với tháng trước thì tháng này chi
    tiêu nào lớn nhất" is asking about *tháng này*, not tháng trước) — only when
    'tháng này' is absent does an explicit 'tháng trước' or 'tháng N[/năm]' apply.
    Defaults to today's month when nothing more specific is mentioned."""
    current = f"{today.year:04d}-{today.month:02d}"
    lowered = text.lower()
    if "tháng này" in lowered:
        return current
    if _LAST_MONTH_RE.search(lowered):
        return shift_period(current, -1)
    month_match = _EXPLICIT_MONTH_RE.search(lowered)
    if month_match:
        month = int(month_match.group(1))
        if 1 <= month <= 12:
            year = int(month_match.group(2)) if month_match.group(2) else today.year
            return f"{year:04d}-{month:02d}"
    return current
