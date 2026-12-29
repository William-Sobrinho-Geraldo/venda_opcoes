"""Abstract interface for interchangeable B3 market data providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime

from app.schemas.common import DataQuality


@dataclass
class QuoteRecord:
    ticker: str
    name: str = ""
    sector: str = ""
    current_price: float | None = None
    previous_close: float | None = None
    change_pct: float | None = None
    volume: float | None = None
    quote_timestamp: datetime | None = None
    quality: DataQuality = DataQuality.DELAYED
    source: str = "unknown"


@dataclass
class PriceBarRecord:
    ticker: str
    trade_date: date
    open: float | None
    high: float | None
    low: float | None
    close: float
    adjusted_close: float | None = None
    volume: float | None = None
    trades_count: int | None = None
    quality: DataQuality = DataQuality.HISTORICAL
    source: str = "unknown"


@dataclass
class CorporateEventRecord:
    ticker: str
    event_type: str  # DIVIDEND | JCP | SPLIT | REVERSE_SPLIT | BONUS
    ex_date: date
    amount: float
    payment_date: date | None = None
    description: str = ""
    source: str = "unknown"


@dataclass
class OptionContractRecord:
    symbol: str
    underlying: str
    option_type: str  # CALL | PUT
    exercise_style: str  # AMERICAN | EUROPEAN | UNKNOWN
    strike: float
    expiration_date: date
    contract_size: int = 100
    multiplier: float = 1.0
    bid: float | None = None
    ask: float | None = None
    last_price: float | None = None
    volume: float | None = None
    trades_count: int | None = None
    open_interest: int | None = None
    implied_volatility: float | None = None
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    quote_date: date | None = None
    quality: DataQuality = DataQuality.HISTORICAL
    source: str = "unknown"


@dataclass
class OptionHistoryRecord:
    symbol: str
    underlying: str
    trade_date: date
    option_type: str
    exercise_style: str
    strike: float
    expiration_date: date
    open: float | None
    high: float | None
    low: float | None
    close: float
    bid: float | None = None
    ask: float | None = None
    volume: float | None = None
    trades_count: int | None = None
    open_interest: int | None = None
    underlying_close: float | None = None
    quality: DataQuality = DataQuality.HISTORICAL
    source: str = "unknown"


@dataclass
class ProviderFetchResult:
    quote: QuoteRecord | None = None
    history: list[PriceBarRecord] = field(default_factory=list)
    events: list[CorporateEventRecord] = field(default_factory=list)
    options: list[OptionContractRecord] = field(default_factory=list)
    expirations: list[date] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class MarketDataProvider(ABC):
    """Base contract for any external or local market data provider."""

    name: str = "base"

    @abstractmethod
    def fetch_quote_and_history(
        self,
        ticker: str,
        range_period: str = "2y",
        include_dividends: bool = True,
    ) -> ProviderFetchResult:
        """Fetch latest quote, daily OHLCV history, and corporate events for a ticker."""

    @abstractmethod
    def fetch_options_chain(
        self,
        ticker: str,
        expiration_date: date | None = None,
        side: str | None = "call",
    ) -> ProviderFetchResult:
        """Fetch options expirations and chain contracts for a ticker."""
