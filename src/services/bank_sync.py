"""Turns one incoming SePay webhook transaction into a real Transaction row.

Owns the three pieces that make bank sync safe to run unattended (no HITL — see
src/api/sepay.py for why): matching the webhook to the right Finmate user without
ever guessing, refusing to insert the same provider transaction twice, and keeping
`BankAccount.current_balance` truthful (real when SePay/the bank actually reports
one, explicitly `estimated` otherwise — never a bare 0 passed off as real).
"""

import hashlib
import hmac
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.models import (
    BalanceSource,
    BankAccount,
    BankConnectionStatus,
    Category,
    ClassificationStatus,
    Transaction,
    TxSource,
    TxType,
)
from src.services.categorization import suggest_category_for_transaction
from src.services.notifications import evaluate_budget_notification, evaluate_overall_budget_notification

logger = logging.getLogger(__name__)


def hash_account_number(account_number: str) -> str:
    """HMAC (not a bare hash) so a leaked DB dump alone can't be brute-forced back
    into real account numbers — the secret lives only in SEPAY_ACCOUNT_HASH_SECRET."""
    secret = get_settings().sepay_account_hash_secret.encode()
    return hmac.new(secret, account_number.strip().encode(), hashlib.sha256).hexdigest()


def mask_account_number(account_number: str) -> str:
    digits = account_number.strip()
    if len(digits) <= 4:
        return "•" * len(digits)
    return "•" * (len(digits) - 4) + digits[-4:]


@dataclass
class NormalizedSepayTransaction:
    external_id: str
    tx_date: date
    tx_time: time | None
    account_number: str
    bank_account_xid: str | None
    description: str
    tx_type: TxType
    signed_amount: int  # positive = thu, negative = chi (matches Transaction.amount convention)
    accumulated: int | None
    reference_code: str | None
    gateway: str | None


def _first(payload: dict, *keys: str):
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return payload[key]
    return None


def normalize_sepay_payload(payload: dict) -> NormalizedSepayTransaction:
    """SePay's real webhook uses camelCase field names (id, transferType,
    transferAmount, transactionDate, accountNumber, referenceCode — see
    developer.sepay.vn/vi/sepay-webhooks). A few snake_case aliases are also
    accepted so the project's own test fixture (transaction_id, transfer_type,
    amount, ...) keeps working without special-casing it separately."""
    external_id = _first(payload, "id", "transaction_id")
    account_number = _first(payload, "accountNumber", "account_number")
    amount_raw = _first(payload, "transferAmount", "amount")
    transfer_type_raw = str(_first(payload, "transferType", "transfer_type") or "").lower()
    tx_date_raw = _first(payload, "transactionDate", "transaction_date")
    accumulated_raw = _first(payload, "accumulated")

    if external_id is None or account_number is None or amount_raw is None or not transfer_type_raw:
        raise ValueError("Missing required SePay webhook field (id/accountNumber/transferAmount/transferType)")

    if transfer_type_raw in ("in", "credit"):
        tx_type = TxType.thu
        signed_amount = abs(int(amount_raw))
    elif transfer_type_raw in ("out", "debit"):
        tx_type = TxType.chi
        signed_amount = -abs(int(amount_raw))
    else:
        raise ValueError(f"Unknown transferType: {transfer_type_raw!r}")

    if tx_date_raw:
        tx_datetime = datetime.strptime(str(tx_date_raw)[:19], "%Y-%m-%d %H:%M:%S")
        tx_date = tx_datetime.date()
        tx_time = tx_datetime.time()
    else:
        tx_date = date.today()
        tx_time = None

    accumulated = None
    if accumulated_raw is not None:
        try:
            accumulated = int(accumulated_raw)
        except (TypeError, ValueError):
            accumulated = None

    return NormalizedSepayTransaction(
        external_id=str(external_id),
        tx_date=tx_date,
        tx_time=tx_time,
        account_number=str(account_number),
        bank_account_xid=_first(payload, "bank_account_xid"),
        description=str(_first(payload, "content", "description") or ""),
        tx_type=tx_type,
        signed_amount=signed_amount,
        accumulated=accumulated,
        reference_code=_first(payload, "referenceCode", "reference_code"),
        gateway=_first(payload, "gateway"),
    )


def normalize_bankhub_payload(payload: dict) -> NormalizedSepayTransaction:
    """Bank Hub's Balance Change IPN — see developer.sepay.vn/en/bankhub/thong-bao-bien-dong-so-du.
    Same shape as the classic webhook conceptually, but snake_case field names and
    transfer_type is always "credit"/"debit" (no "in"/"out" alias, unlike normalize_sepay_payload)."""
    external_id = payload.get("transaction_id")
    account_number = payload.get("account_number")
    amount_raw = payload.get("amount")
    transfer_type_raw = str(payload.get("transfer_type") or "").lower()
    tx_date_raw = payload.get("transaction_date")
    accumulated_raw = payload.get("accumulated")

    if external_id is None or account_number is None or amount_raw is None or not transfer_type_raw:
        raise ValueError("Missing required Bank Hub IPN field (transaction_id/account_number/amount/transfer_type)")

    if transfer_type_raw == "credit":
        tx_type = TxType.thu
        signed_amount = abs(int(amount_raw))
    elif transfer_type_raw == "debit":
        tx_type = TxType.chi
        signed_amount = -abs(int(amount_raw))
    else:
        raise ValueError(f"Unknown transfer_type: {transfer_type_raw!r}")

    if tx_date_raw:
        tx_datetime = datetime.strptime(str(tx_date_raw)[:19], "%Y-%m-%d %H:%M:%S")
        tx_date = tx_datetime.date()
        tx_time = tx_datetime.time()
    else:
        tx_date = date.today()
        tx_time = None

    accumulated = None
    if accumulated_raw is not None:
        try:
            accumulated = int(accumulated_raw)
        except (TypeError, ValueError):
            accumulated = None

    return NormalizedSepayTransaction(
        external_id=str(external_id),
        tx_date=tx_date,
        tx_time=tx_time,
        account_number=str(account_number),
        bank_account_xid=payload.get("bank_account_xid"),
        description=str(payload.get("content") or ""),
        tx_type=tx_type,
        signed_amount=signed_amount,
        accumulated=accumulated,
        reference_code=payload.get("reference_code"),
        gateway=payload.get("gateway"),
    )


async def find_bank_account(db: AsyncSession, tx: NormalizedSepayTransaction) -> BankAccount | None:
    """sepay_bank_account_id (SePay's own id for the linked account, captured when the
    user linked it — see src/api/bank_accounts.py) is the primary match; the hashed
    account number is a fallback for payloads that only carry accountNumber."""
    if tx.bank_account_xid:
        by_xid = await db.scalar(
            select(BankAccount).where(BankAccount.sepay_bank_account_id == tx.bank_account_xid)
        )
        if by_xid is not None:
            return by_xid

    return await db.scalar(
        select(BankAccount).where(BankAccount.account_number_hash == hash_account_number(tx.account_number))
    )


def _apply_balance_update(bank_account: BankAccount, tx: NormalizedSepayTransaction) -> None:
    """SePay returns 0 for accumulated on banks that don't support balance reporting
    (confirmed against real accounts during integration — see BankAccount docstring),
    so 0 is treated the same as "not provided", never as a real zero balance."""
    if tx.accumulated is not None and tx.accumulated != 0:
        bank_account.current_balance = tx.accumulated
        bank_account.balance_source = BalanceSource.real
    else:
        baseline = bank_account.current_balance or 0
        bank_account.current_balance = baseline + tx.signed_amount
        bank_account.balance_source = BalanceSource.estimated
    bank_account.last_synced_at = datetime.utcnow()


@dataclass
class SepaySyncOutcome:
    status: str  # "created" | "duplicate" | "unmatched_account" | "account_disconnected"
    transaction: Transaction | None = None


async def process_sepay_transaction(db: AsyncSession, raw_payload: dict) -> SepaySyncOutcome:
    """The classic single-merchant webhook (src/api/sepay.py)."""
    return await _process_normalized_transaction(db, normalize_sepay_payload(raw_payload), raw_payload)


async def process_bankhub_transaction(db: AsyncSession, raw_payload: dict) -> SepaySyncOutcome:
    """Bank Hub's self-service, per-user Balance Change IPN (src/api/bankhub.py). Shares
    every downstream step with process_sepay_transaction — dedup, ownership/connection
    checks, classification, balance update — only the payload shape differs, which
    normalize_bankhub_payload already reconciles into the same NormalizedSepayTransaction."""
    return await _process_normalized_transaction(db, normalize_bankhub_payload(raw_payload), raw_payload)


async def _process_normalized_transaction(
    db: AsyncSession, tx: NormalizedSepayTransaction, raw_payload: dict
) -> SepaySyncOutcome:
    existing = await db.scalar(
        select(Transaction).where(
            Transaction.source == TxSource.sepay, Transaction.external_transaction_id == tx.external_id
        )
    )
    if existing is not None:
        return SepaySyncOutcome(status="duplicate", transaction=existing)

    bank_account = await find_bank_account(db, tx)
    if bank_account is None:
        # No linked user owns this account — never guess a user. Logged, not raised,
        # so the webhook still returns success and SePay doesn't retry forever.
        logger.warning(
            "SePay webhook: no linked bank_account for account ending in %s (external_id=%s) — needs reconciliation",
            tx.account_number[-4:] if len(tx.account_number) >= 4 else tx.account_number,
            tx.external_id,
        )
        return SepaySyncOutcome(status="unmatched_account")

    if bank_account.connection_status != BankConnectionStatus.connected:
        # The user unlinked this account in FinMate, but the real bank connection
        # at the SePay merchant level is still live and keeps sending webhooks —
        # stop syncing without reassigning the account to anyone else.
        logger.info(
            "SePay webhook: ignoring transaction for disconnected bank_account_id=%s (external_id=%s)",
            bank_account.id,
            tx.external_id,
        )
        return SepaySyncOutcome(status="account_disconnected")

    categories = (
        await db.scalars(
            select(Category).where(
                or_(Category.user_id.is_(None), Category.user_id == bank_account.user_id)
            )
        )
    ).all()
    settings = get_settings()
    category_id: int | None = None
    classification_confidence: float | None = None
    merchant: str | None = None
    try:
        suggestion = await suggest_category_for_transaction(tx.description, tx.tx_type, list(categories))
        category_id, classification_confidence, merchant = suggestion.category_id, suggestion.confidence, suggestion.merchant
        if category_id is None:
            classification_status = ClassificationStatus.needs_review
        elif classification_confidence < settings.classification_confidence_threshold:
            classification_status = ClassificationStatus.needs_review
        else:
            classification_status = ClassificationStatus.classified
    except Exception:
        # A classification failure must never lose the transaction itself.
        logger.warning("SePay auto-classification failed for external_id=%s", tx.external_id, exc_info=True)
        classification_status = ClassificationStatus.failed

    transaction = Transaction(
        user_id=bank_account.user_id,
        category_id=category_id,
        bank_account_id=bank_account.id,
        tx_date=tx.tx_date,
        tx_time=tx.tx_time,
        description=tx.description or (tx.gateway or "Giao dịch SePay"),
        type=tx.tx_type,
        amount=tx.signed_amount,
        source=TxSource.sepay,
        external_transaction_id=tx.external_id,
        reference_code=tx.reference_code,
        classification_confidence=classification_confidence,
        classification_status=classification_status,
        merchant=merchant,
        raw_payload=json.dumps(raw_payload, ensure_ascii=False),
    )
    db.add(transaction)

    _apply_balance_update(bank_account, tx)

    await db.commit()
    await db.refresh(transaction)

    if tx.tx_type == TxType.chi:
        period = tx.tx_date.strftime("%Y-%m")
        if category_id is not None:
            await evaluate_budget_notification(db, bank_account.user_id, category_id, period)
        await evaluate_overall_budget_notification(db, bank_account.user_id, period)

    return SepaySyncOutcome(status="created", transaction=transaction)
