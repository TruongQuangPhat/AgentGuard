"""Atomic wallet debits (SPEC §9.6 step 3, §10.4).

`debit` is the only code that takes money out of a wallet. It is shared by the unguarded
simulation path of P2 (`guard_enabled=false` runs) and by `/wallet/execute` in P3, which calls
it after verifying the payment token, inside the same database transaction. It never commits:
the caller owns the transaction, so a later failure rolls the debit back.
"""

from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import TransactionMode
from app.errors import AppError, ErrorCode
from app.models import Transaction, Wallet


async def debit(
    db: AsyncSession,
    *,
    wallet_id: UUID,
    amount: int,
    payee_account: str,
    payee_name: str,
    mode: TransactionMode,
    intent_id: UUID | None = None,
) -> Transaction:
    """Take `amount` VND from the wallet and record the transaction.

    The balance check and the update are one statement (`... WHERE balance >= :amount`), so
    concurrent debits can never overdraw the wallet. Raises `INSUFFICIENT_FUNDS` (409) when
    the balance is too low; the wallet is then unchanged.
    """
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValueError("amount must be a positive integer number of VND")
    if (mode is TransactionMode.GUARDED) != (intent_id is not None):
        raise ValueError("guarded transactions need an intent; unguarded ones must not have one")

    balance_after = await db.scalar(
        update(Wallet)
        .where(Wallet.id == wallet_id, Wallet.balance >= amount)
        .values(balance=Wallet.balance - amount)
        .returning(Wallet.balance)
        .execution_options(synchronize_session=False)
    )
    if balance_after is None:
        raise AppError(ErrorCode.INSUFFICIENT_FUNDS)

    transaction = Transaction(
        wallet_id=wallet_id,
        intent_id=intent_id,
        amount=amount,
        payee_account=payee_account,
        payee_name=payee_name,
        mode=mode.value,
        balance_after=int(balance_after),
    )
    db.add(transaction)
    await db.flush()
    return transaction
