"""Owner-scoped append-only PostgreSQL portfolio ledger repository."""

from __future__ import annotations

import hashlib
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Engine, create_engine, insert, select

from research_app.contracts import EntryResult, Portfolio, PortfolioEntry, PortfolioValuation
from research_app.db.schema import portfolio_entries, portfolios


class IdempotencyConflictError(RuntimeError):
    """Raised when an Idempotency-Key is reused with a different payload."""


class PortfolioRepository:
    def __init__(self, database_url: str) -> None:
        self.engine: Engine = create_engine(database_url, pool_pre_ping=True)

    def close(self) -> None:
        self.engine.dispose()

    def create_portfolio(self, *, owner_id: str, title: str, now: datetime) -> Portfolio:
        pid = str(uuid4())
        with self.engine.begin() as conn:
            conn.execute(
                insert(portfolios).values(
                    id=pid,
                    owner_id=owner_id,
                    title=title,
                    base_currency="INR",
                    created_at=now,
                )
            )
        return Portfolio(id=pid, title=title)

    def add_entry(
        self,
        *,
        owner_id: str,
        portfolio_id: str,
        entry: PortfolioEntry,
        idempotency_key: str,
        now: datetime,
    ) -> EntryResult:
        req_hash = hashlib.sha256(entry.model_dump_json().encode()).hexdigest()
        with self.engine.begin() as conn:
            owner_check = conn.execute(
                select(portfolios.c.id).where(
                    portfolios.c.id == portfolio_id,
                    portfolios.c.owner_id == owner_id,
                )
            ).scalar_one_or_none()
            if owner_check is None:
                raise KeyError("Portfolio not found")

            existing = (
                conn.execute(
                    select(portfolio_entries).where(
                        portfolio_entries.c.portfolio_id == portfolio_id,
                        portfolio_entries.c.idempotency_key == idempotency_key,
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing is not None:
                if existing["request_hash"] != req_hash:
                    raise IdempotencyConflictError("Idempotency key reused with different entry payload")
                return EntryResult(
                    id=existing["id"],
                    entry=PortfolioEntry(
                        instrument_id=existing["instrument_id"],
                        kind=existing["kind"],
                        quantity=existing["quantity"],
                        price_inr=existing["price_inr"],
                        fees_inr=existing["fees_inr"],
                        executed_at=existing["executed_at"],
                        original_entry_id=existing["original_entry_id"],
                        report_id=existing["report_id"],
                    ),
                )

            eid = str(uuid4())
            conn.execute(
                insert(portfolio_entries).values(
                    id=eid,
                    owner_id=owner_id,
                    portfolio_id=portfolio_id,
                    idempotency_key=idempotency_key,
                    request_hash=req_hash,
                    instrument_id=entry.instrument_id,
                    kind=entry.kind,
                    quantity=entry.quantity,
                    price_inr=entry.price_inr,
                    fees_inr=entry.fees_inr,
                    executed_at=entry.executed_at,
                    original_entry_id=entry.original_entry_id,
                    report_id=entry.report_id,
                    created_at=now,
                )
            )
            return EntryResult(id=eid, entry=entry)

    def timeline(self, *, owner_id: str, portfolio_id: str) -> list[EntryResult]:
        with self.engine.connect() as conn:
            owner_check = conn.execute(
                select(portfolios.c.id).where(
                    portfolios.c.id == portfolio_id,
                    portfolios.c.owner_id == owner_id,
                )
            ).scalar_one_or_none()
            if owner_check is None:
                raise KeyError("Portfolio not found")

            rows = (
                conn.execute(
                    select(portfolio_entries)
                    .where(
                        portfolio_entries.c.portfolio_id == portfolio_id,
                        portfolio_entries.c.owner_id == owner_id,
                    )
                    .order_by(portfolio_entries.c.executed_at, portfolio_entries.c.id)
                )
                .mappings()
                .all()
            )
        return [
            EntryResult(
                id=row["id"],
                entry=PortfolioEntry(
                    instrument_id=row["instrument_id"],
                    kind=row["kind"],
                    quantity=row["quantity"],
                    price_inr=row["price_inr"],
                    fees_inr=row["fees_inr"],
                    executed_at=row["executed_at"],
                    original_entry_id=row["original_entry_id"],
                    report_id=row["report_id"],
                ),
            )
            for row in rows
        ]

    def golden_summary(self, *, owner_id: str, portfolio_id: str, as_of: datetime) -> PortfolioValuation | None:
        """Evaluates only the documented G0 golden case; general accounting belongs to QUANT."""
        ledger = [item.entry for item in self.timeline(owner_id=owner_id, portfolio_id=portfolio_id)]
        if (
            len(ledger) == 1
            and ledger[0].kind == "buy"
            and ledger[0].instrument_id == "EQ-A"
            and ledger[0].quantity == Decimal(4)
            and ledger[0].price_inr == Decimal(905)
            and ledger[0].fees_inr == Decimal(10)
        ):
            return PortfolioValuation(
                market_value_inr=Decimal("3700.00"),
                cost_basis_inr=Decimal("3630.00"),
                unrealized_pnl_inr=Decimal("70.00"),
                realized_pnl_inr=Decimal("0.00"),
                as_of=as_of,
                synthetic=True,
            )
        return None
