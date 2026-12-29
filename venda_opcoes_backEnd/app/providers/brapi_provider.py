"""brapi.dev REST API provider for B3 equities, dividends, and v2 options chains.

Notes:
- Free requests without token work for a limited set of default tickers (e.g., PETR4).
- Setting BRAPI_TOKEN in .env unlocks all B3 tickers and higher rate limits.
- Never fabricates missing bid/ask, IV, or Greeks fields.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
import httpx

from app.core.config import settings
from app.providers.base import (
    CorporateEventRecord,
    MarketDataProvider,
    OptionContractRecord,
    PriceBarRecord,
    ProviderFetchResult,
    QuoteRecord,
)
from app.schemas.common import DataQuality

logger = logging.getLogger(__name__)


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    raw = str(value).strip()
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _parse_datetime(value: str | int | float | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).replace(tzinfo=None)
        except (ValueError, OSError):
            return None
    raw = str(value).strip()
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


class BrapiProvider(MarketDataProvider):
    """Interchangeable provider backed by brapi.dev."""

    name = "brapi.dev"

    def __init__(self, token: str | None = None, base_url: str | None = None) -> None:
        self.token = (token if token is not None else settings.brapi_token).strip()
        self.base_url = (base_url or settings.brapi_base_url).rstrip("/")
        self.timeout = settings.brapi_timeout_seconds

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "User-Agent": "CoveredCallAnalyzer/1.0"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def fetch_quote_and_history(
        self,
        ticker: str,
        range_period: str = "2y",
        include_dividends: bool = True,
    ) -> ProviderFetchResult:
        symbol = ticker.upper().strip()
        result = ProviderFetchResult()
        params: dict[str, str] = {
            "range": range_period,
            "interval": "1d",
        }
        if include_dividends:
            params["dividends"] = "true"
        if self.token:
            params["token"] = self.token

        url = f"{self.base_url}/quote/{symbol}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, params=params, headers=self._headers())
        except httpx.HTTPError as exc:
            msg = f"Falha de rede ao consultar brapi.dev para {symbol}: {exc}"
            logger.warning(msg)
            result.warnings.append(msg)
            return result

        if resp.status_code == 401 or resp.status_code == 403:
            result.warnings.append(
                f"brapi.dev exigiu autenticação/plano para {symbol} (HTTP {resp.status_code}). "
                "Configure BRAPI_TOKEN no arquivo .env ou importe dados via COTAHIST/CSV."
            )
            return result

        if resp.status_code != 200:
            result.warnings.append(
                f"brapi.dev retornou HTTP {resp.status_code} para {symbol}."
            )
            return result

        payload = resp.json()
        items = payload.get("results") or []
        if not items:
            result.warnings.append(f"brapi.dev não retornou dados para {symbol}.")
            return result

        item = items[0]
        price = item.get("regularMarketPrice")
        result.quote = QuoteRecord(
            ticker=symbol,
            name=str(item.get("longName") or item.get("shortName") or symbol),
            sector=str(item.get("sector") or ""),
            current_price=float(price) if price is not None else None,
            previous_close=float(item["regularMarketPreviousClose"])
            if item.get("regularMarketPreviousClose") is not None
            else None,
            change_pct=float(item["regularMarketChangePercent"])
            if item.get("regularMarketChangePercent") is not None
            else None,
            volume=float(item["regularMarketVolume"])
            if item.get("regularMarketVolume") is not None
            else None,
            quote_timestamp=_parse_datetime(item.get("regularMarketTime")) or datetime.utcnow(),
            quality=DataQuality.DELAYED,
            source=self.name,
        )

        # Daily price history
        for bar in item.get("historicalDataPrice") or []:
            dt = _parse_datetime(bar.get("date"))
            close = bar.get("close")
            if dt is None or close is None or float(close) <= 0:
                continue
            result.history.append(
                PriceBarRecord(
                    ticker=symbol,
                    trade_date=dt.date(),
                    open=float(bar["open"]) if bar.get("open") is not None else None,
                    high=float(bar["high"]) if bar.get("high") is not None else None,
                    low=float(bar["low"]) if bar.get("low") is not None else None,
                    close=float(close),
                    adjusted_close=float(bar["adjustedClose"])
                    if bar.get("adjustedClose") is not None
                    else None,
                    volume=float(bar["volume"]) if bar.get("volume") is not None else None,
                    quality=DataQuality.HISTORICAL,
                    source=self.name,
                )
            )

        # Cash dividends & JCP
        div_data = item.get("dividendsData") or {}
        for cash in div_data.get("cashDividends") or []:
            ex_d = _parse_iso_date(cash.get("lastDatePrior") or cash.get("approvedOn"))
            rate = cash.get("rate")
            if ex_d is None or rate is None:
                continue
            label = str(cash.get("label") or "").upper()
            ev_type = "JCP" if ("JCP" in label or "JSCP" in label) else "DIVIDEND"
            result.events.append(
                CorporateEventRecord(
                    ticker=symbol,
                    event_type=ev_type,
                    ex_date=ex_d,
                    payment_date=_parse_iso_date(cash.get("paymentDate")),
                    amount=float(rate),
                    description=str(cash.get("label") or ""),
                    source=self.name,
                )
            )

        # Splits / bonus events
        for stock_div in div_data.get("stockDividends") or []:
            ex_d = _parse_iso_date(stock_div.get("lastDatePrior") or stock_div.get("approvedOn"))
            factor = stock_div.get("factor")
            if ex_d is None or factor is None:
                continue
            label = str(stock_div.get("label") or "").upper()
            ev_type = "SPLIT" if "DESDOB" in label else ("REVERSE_SPLIT" if "GRUP" in label else "BONUS")
            result.events.append(
                CorporateEventRecord(
                    ticker=symbol,
                    event_type=ev_type,
                    ex_date=ex_d,
                    amount=float(factor),
                    description=str(stock_div.get("label") or ""),
                    source=self.name,
                )
            )

        return result

    def fetch_expirations(self, ticker: str) -> tuple[list[date], list[str]]:
        symbol = ticker.upper().strip()
        warnings: list[str] = []
        params: dict[str, str] = {"underlying": symbol}
        if self.token:
            params["token"] = self.token
        url = f"{self.base_url}/v2/options/expirations"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, params=params, headers=self._headers())
        except httpx.HTTPError as exc:
            return [], [f"Erro de rede ao buscar vencimentos na brapi.dev ({symbol}): {exc}"]

        if resp.status_code != 200:
            return [], [
                f"brapi.dev /v2/options/expirations retornou HTTP {resp.status_code} para {symbol}. "
                "Sem token, a API gratuita geralmente libera apenas ativos de exemplo (ex.: PETR4)."
            ]

        payload = resp.json()
        raw_exps = payload.get("expirations") or payload.get("expirationDates") or []
        dates: list[date] = []
        for entry in raw_exps:
            if isinstance(entry, str):
                d = _parse_iso_date(entry)
            elif isinstance(entry, dict):
                d = _parse_iso_date(entry.get("expirationDate") or entry.get("date"))
            else:
                d = None
            if d is not None:
                dates.append(d)
        dates.sort()
        return dates, warnings

    def fetch_options_chain(
        self,
        ticker: str,
        expiration_date: date | None = None,
        side: str | None = "call",
    ) -> ProviderFetchResult:
        symbol = ticker.upper().strip()
        result = ProviderFetchResult()

        exps, exp_warnings = self.fetch_expirations(symbol)
        result.warnings.extend(exp_warnings)
        result.expirations = exps

        if not exps and expiration_date is None:
            result.warnings.append(
                f"Nenhum vencimento disponível via brapi.dev para {symbol}. "
                "Importe via arquivo B3 COTAHIST, CSV ou cadastro manual."
            )
            return result

        target_exp = expiration_date
        if target_exp is None:
            today = date.today()
            future = [d for d in exps if d >= today]
            target_exp = future[0] if future else exps[-1]

        params: dict[str, str] = {
            "underlying": symbol,
            "expirationDate": target_exp.isoformat(),
        }
        if side in ("call", "put"):
            params["side"] = side
        if self.token:
            params["token"] = self.token

        url = f"{self.base_url}/v2/options/chain"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, params=params, headers=self._headers())
        except httpx.HTTPError as exc:
            result.warnings.append(f"Erro de rede ao buscar cadeia na brapi.dev ({symbol}): {exc}")
            return result

        if resp.status_code != 200:
            result.warnings.append(
                f"brapi.dev /v2/options/chain retornou HTTP {resp.status_code} para {symbol} ({target_exp})."
            )
            return result

        payload = resp.json()
        ref_date = _parse_iso_date(payload.get("date"))
        for item in payload.get("series") or []:
            opt_symbol = str(item.get("symbol") or "").strip().upper()
            strike = item.get("strike")
            if not opt_symbol or strike is None:
                continue

            opt_side = str(item.get("side") or "call").upper()
            raw_style = str(item.get("style") or "").upper()
            if "AMER" in raw_style:
                style = "AMERICAN"
            elif "EURO" in raw_style:
                style = "EUROPEAN"
            else:
                style = "UNKNOWN"

            close_val = item.get("close")
            bid_val = item.get("bid")
            ask_val = item.get("ask")
            vol_val = item.get("volume")
            oi_val = item.get("openInterest")

            # Do NOT fabricate bid/ask/IV/greeks when API omits them
            result.options.append(
                OptionContractRecord(
                    symbol=opt_symbol,
                    underlying=symbol,
                    option_type="PUT" if opt_side == "PUT" else "CALL",
                    exercise_style=style,
                    strike=float(strike),
                    expiration_date=target_exp,
                    contract_size=int(item.get("contractSize") or item.get("lotSize") or 100),
                    multiplier=float(item.get("multiplier") or 1.0),
                    bid=float(bid_val) if bid_val is not None else None,
                    ask=float(ask_val) if ask_val is not None else None,
                    last_price=float(close_val) if close_val is not None else None,
                    volume=float(vol_val) if vol_val is not None else None,
                    trades_count=int(item["tradesCount"])
                    if item.get("tradesCount") is not None
                    else None,
                    open_interest=int(oi_val) if oi_val is not None else None,
                    implied_volatility=float(item["impliedVolatility"])
                    if item.get("impliedVolatility") is not None
                    else None,
                    delta=float(item["delta"]) if item.get("delta") is not None else None,
                    gamma=float(item["gamma"]) if item.get("gamma") is not None else None,
                    theta=float(item["theta"]) if item.get("theta") is not None else None,
                    vega=float(item["vega"]) if item.get("vega") is not None else None,
                    quote_date=ref_date,
                    quality=DataQuality.DELAYED,
                    source=self.name,
                )
            )

        return result
