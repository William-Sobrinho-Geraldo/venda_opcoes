"""ORM models for market data, options, portfolio, trades, and sync logs."""

from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Asset(Base):
    """Underlying B3 equity or ETF."""

    __tablename__ = "assets"

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    sector: Mapped[str] = mapped_column(String(80), default="")
    currency: Mapped[str] = mapped_column(String(8), default="BRL")
    lot_size: Mapped[int] = mapped_column(Integer, default=100)

    # Latest known spot quote (nullable so we never fabricate prices)
    current_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    previous_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    quote_timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    data_quality: Mapped[str] = mapped_column(String(24), default="UNAVAILABLE")
    data_source: Mapped[str] = mapped_column(String(64), default="none")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )

    prices: Mapped[list["PriceHistory"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    events: Mapped[list["CorporateEvent"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    options: Mapped[list["OptionContract"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    position: Mapped["PortfolioPosition | None"] = relationship(
        back_populates="asset", uselist=False, cascade="all, delete-orphan"
    )


class PriceHistory(Base):
    """Daily OHLCV history for an underlying asset."""

    __tablename__ = "price_history"
    __table_args__ = (
        UniqueConstraint("ticker", "trade_date", name="uq_price_ticker_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(
        String(16), ForeignKey("assets.ticker", ondelete="CASCADE"), index=True
    )
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    close: Mapped[float] = mapped_column(Float)
    adjusted_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    trades_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_quality: Mapped[str] = mapped_column(String(24), default="HISTORICAL")
    data_source: Mapped[str] = mapped_column(String(64), default="unknown")

    asset: Mapped["Asset"] = relationship(back_populates="prices")


class CorporateEvent(Base):
    """Dividends, JCP, splits, and reverse splits."""

    __tablename__ = "corporate_events"
    __table_args__ = (
        UniqueConstraint(
            "ticker", "event_type", "ex_date", "amount", name="uq_corp_event"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(
        String(16), ForeignKey("assets.ticker", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(
        String(24)
    )  # DIVIDEND | JCP | SPLIT | REVERSE_SPLIT | BONUS
    ex_date: Mapped[date] = mapped_column(Date, index=True)
    payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[float] = mapped_column(Float)  # BRL per share or split factor
    description: Mapped[str] = mapped_column(String(200), default="")
    data_source: Mapped[str] = mapped_column(String(64), default="unknown")

    asset: Mapped["Asset"] = relationship(back_populates="events")


class OptionContract(Base):
    """Current snapshot of a B3 option contract."""

    __tablename__ = "option_contracts"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    underlying: Mapped[str] = mapped_column(
        String(16), ForeignKey("assets.ticker", ondelete="CASCADE"), index=True
    )
    option_type: Mapped[str] = mapped_column(String(8), index=True)  # CALL | PUT
    exercise_style: Mapped[str] = mapped_column(
        String(16), default="EUROPEAN"
    )  # AMERICAN | EUROPEAN | UNKNOWN
    strike: Mapped[float] = mapped_column(Float, index=True)
    expiration_date: Mapped[date] = mapped_column(Date, index=True)
    contract_size: Mapped[int] = mapped_column(Integer, default=100)
    multiplier: Mapped[float] = mapped_column(Float, default=1.0)

    # Market quote fields (nullable: never fabricate)
    bid: Mapped[float | None] = mapped_column(Float, nullable=True)
    ask: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    trades_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_interest: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Provider-supplied analytics (nullable if unavailable)
    implied_volatility: Mapped[float | None] = mapped_column(Float, nullable=True)
    delta: Mapped[float | None] = mapped_column(Float, nullable=True)
    gamma: Mapped[float | None] = mapped_column(Float, nullable=True)
    theta: Mapped[float | None] = mapped_column(Float, nullable=True)
    vega: Mapped[float | None] = mapped_column(Float, nullable=True)

    quote_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_quality: Mapped[str] = mapped_column(String(24), default="UNAVAILABLE")
    data_source: Mapped[str] = mapped_column(String(64), default="unknown")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )

    asset: Mapped["Asset"] = relationship(back_populates="options")


class OptionQuoteHistory(Base):
    """Historical EOD option quotes (from COTAHIST, CSV, or brapi) for realistic backtesting."""

    __tablename__ = "option_quote_history"
    __table_args__ = (
        UniqueConstraint("symbol", "trade_date", name="uq_opt_hist_symbol_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(24), index=True)
    underlying: Mapped[str] = mapped_column(String(16), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    option_type: Mapped[str] = mapped_column(String(8))  # CALL | PUT
    exercise_style: Mapped[str] = mapped_column(String(16), default="UNKNOWN")
    strike: Mapped[float] = mapped_column(Float)
    expiration_date: Mapped[date] = mapped_column(Date, index=True)
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    close: Mapped[float] = mapped_column(Float)
    bid: Mapped[float | None] = mapped_column(Float, nullable=True)
    ask: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    trades_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_interest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    underlying_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_quality: Mapped[str] = mapped_column(String(24), default="HISTORICAL")
    data_source: Mapped[str] = mapped_column(String(64), default="cotahist")


class PortfolioPosition(Base):
    """Investor's stock position available for Covered Call writing."""

    __tablename__ = "portfolio_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("assets.ticker", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    avg_price: Mapped[float] = mapped_column(Float, default=0.0)
    available_for_coverage: Mapped[int] = mapped_column(Integer, default=0)
    preservation_preference: Mapped[str] = mapped_column(
        String(24), default="HIGH"
    )  # HIGH | MEDIUM | LOW
    min_otm_probability: Mapped[float] = mapped_column(Float, default=0.90)
    min_premium_yield: Mapped[float] = mapped_column(Float, default=0.005)
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )

    asset: Mapped["Asset"] = relationship(back_populates="position")


class CoveredCallTrade(Base):
    """User-tracked Covered Call operations (open or closed) for dashboard metrics."""

    __tablename__ = "covered_call_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    underlying: Mapped[str] = mapped_column(String(16), index=True)
    option_symbol: Mapped[str] = mapped_column(String(24), index=True)
    strike: Mapped[float] = mapped_column(Float)
    expiration_date: Mapped[date] = mapped_column(Date, index=True)
    open_date: Mapped[date] = mapped_column(Date, default=date.today)
    contracts: Mapped[int] = mapped_column(Integer)
    contract_size: Mapped[int] = mapped_column(Integer, default=100)
    premium_per_share: Mapped[float] = mapped_column(Float)
    fees: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(
        String(24), default="OPEN"
    )  # OPEN | CLOSED_OTM | EXERCISED_ITM | BOUGHT_BACK
    close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    buyback_price_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    exercise_style: Mapped[str] = mapped_column(String(16), default="EUROPEAN")
    is_paper: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class DataSyncLog(Base):
    """Audit log of data synchronizations and file imports."""

    __tablename__ = "data_sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))  # SUCCESS | PARTIAL | ERROR
    records_affected: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
