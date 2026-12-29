"""Yahoo Finance HTTP chart API provider for B3 historical OHLCV, quotes, and dividends.

Uses the public v8 chart endpoint with `.SA` suffix (no extra library required).
Important: Yahoo Finance does NOT provide B3 options chains — `fetch_options_chain`
returns an empty list with an explicit warning rather than fabricating data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
import httpx

from app.providers.base import (
    CorporateEventRecord,
    MarketDataProvider,
    PriceBarRecord,
    ProviderFetchResult,
    QuoteRecord,
)
from app.schemas.common import DataQuality

logger = logging.getLogger(__name__)

_RANGE_MAP = {
    "6mo": "6mo",
    "1y": "1y",
    "2y": "2y",
    "5y": "5y",
    "10y": "10y",
    "max": "max",
}


class YahooFinanceProvider(MarketDataProvider):
    """Secondary interchangeable provider for B3 stock history and dividends."""

    name = "yahoo_finance"

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def _yahoo_symbol(self, ticker: str) -> str:
        sym = ticker.upper().strip()
        if sym.endswith(".SA") or sym.startswith("^"):
            return sym
        return f"{sym}.SA"

    def fetch_quote_and_history(
        self,
        ticker: str,
        range_period: str = "2y",
        include_dividends: bool = True,
    ) -> ProviderFetchResult:
        sym = ticker.upper().strip()
        yf_sym = self._yahoo_symbol(sym)
        yf_range = _RANGE_MAP.get(range_period, "2y")
        result = ProviderFetchResult()

        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_sym}"
        params: dict[str, str] = {
            "range": yf_range,
            "interval": "1d",
            "events": "div,splits" if include_dividends else "",
        }
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        }

        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                resp = client.get(url, params=params, headers=headers)
        except httpx.HTTPError as exc:
            msg = f"Falha de rede ao consultar Yahoo Finance para {yf_sym}: {exc}"
            logger.warning(msg)
            result.warnings.append(msg)
            return result

        if resp.status_code != 200:
            result.warnings.append(
                f"Yahoo Finance retornou HTTP {resp.status_code} para {yf_sym}."
            )
            return result

        try:
            payload = resp.json()
        except ValueError:
            result.warnings.append(f"Yahoo Finance retornou resposta inválida para {yf_sym}.")
            return result

        chart = payload.get("chart") or {}
        if chart.get("error"):
            result.warnings.append(
                f"Yahoo Finance erro para {yf_sym}: {chart['error']}"
            )
            return result

        results = chart.get("result") or []
        if not results:
            result.warnings.append(f"Yahoo Finance não retornou séries para {yf_sym}.")
            return result

        data = results[0]
        meta = data.get("meta") or {}

        reg_price = meta.get("regularMarketPrice")
        prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
        change_pct = None
        if reg_price is not None and prev_close and float(prev_close) > 0:
            change_pct = ((float(reg_price) / float(prev_close)) - 1.0) * 100.0
        ts = meta.get("regularMarketTime")
        quote_dt = (
            datetime.fromtimestamp(float(ts), tz=timezone.utc).replace(tzinfo=None)
            if ts
            else datetime.utcnow()
        )

        if reg_price is not None:
            result.quote = QuoteRecord(
                ticker=sym,
                name=str(meta.get("longName") or meta.get("shortName") or sym),
                current_price=float(reg_price),
                previous_close=float(prev_close) if prev_close is not None else None,
                change_pct=round(change_pct, 4) if change_pct is not None else None,
                volume=float(meta["regularMarketVolume"])
                if meta.get("regularMarketVolume") is not None
                else None,
                quote_timestamp=quote_dt,
                quality=DataQuality.DELAYED,
                source=self.name,
            )

        # Daily OHLCV bars
        timestamps = data.get("timestamp") or []
        indicators = data.get("indicators") or {}
        quote_arr = (indicators.get("quote") or [{}])[0]
        adj_arr = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []

        opens = quote_arr.get("open") or []
        highs = quote_arr.get("high") or []
        lows = quote_arr.get("low") or []
        closes = quote_arr.get("close") or []
        volumes = quote_arr.get("volume") or []

        for idx, raw_ts in enumerate(timestamps):
            if idx >= len(closes) or closes[idx] is None or float(closes[idx]) <= 0:
                continue
            dt = datetime.fromtimestamp(float(raw_ts), tz=timezone.utc).date()
            result.history.append(
                PriceBarRecord(
                    ticker=sym,
                    trade_date=dt,
                    open=float(opens[idx]) if idx < len(opens) and opens[idx] is not None else None,
                    high=float(highs[idx]) if idx < len(highs) and highs[idx] is not None else None,
                    low=float(lows[idx]) if idx < len(lows) and lows[idx] is not None else None,
                    close=float(closes[idx]),
                    adjusted_close=float(adj_arr[idx])
                    if idx < len(adj_arr) and adj_arr[idx] is not None
                    else None,
                    volume=float(volumes[idx])
                    if idx < len(volumes) and volumes[idx] is not None
                    else None,
                    quality=DataQuality.HISTORICAL,
                    source=self.name,
                )
            )

        # Dividends & splits
        events_obj = data.get("events") or {}
        for div in (events_obj.get("dividends") or {}).values():
            amt = div.get("amount")
            d_ts = div.get("date")
            if amt is None or d_ts is None or float(amt) <= 0:
                continue
            ex_d = datetime.fromtimestamp(float(d_ts), tz=timezone.utc).date()
            result.events.append(
                CorporateEventRecord(
                    ticker=sym,
                    event_type="DIVIDEND",
                    ex_date=ex_d,
                    amount=float(amt),
                    description="Provento (Yahoo Finance)",
                    source=self.name,
                )
            )

        for spl in (events_obj.get("splits") or {}).values():
            num = spl.get("numerator")
            den = spl.get("denominator")
            s_ts = spl.get("date")
            if not num or not den or not s_ts:
                continue
            factor = float(num) / float(den)
            ex_d = datetime.fromtimestamp(float(s_ts), tz=timezone.utc).date()
            result.events.append(
                CorporateEventRecord(
                    ticker=sym,
                    event_type="SPLIT" if factor >= 1.0 else "REVERSE_SPLIT",
                    ex_date=ex_d,
                    amount=factor,
                    description=str(spl.get("splitRatio") or ""),
                    source=self.name,
                )
            )

        return result

    def fetch_options_chain(
        self,
        ticker: str,
        expiration_date=None,
        side: str | None = "call",
    ) -> ProviderFetchResult:
        res = ProviderFetchResult()
        res.warnings.append(
            f"Yahoo Finance não disponibiliza cadeia de opções da B3 para {ticker.upper()}. "
            "Use brapi.dev, importação B3 COTAHIST/CSV ou cadastro manual."
        )
        return res
