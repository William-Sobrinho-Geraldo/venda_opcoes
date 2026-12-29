"""Flexible CSV importers for price history, options chains, and dividends."""

from __future__ import annotations

import io
from datetime import date
import pandas as pd

from app.providers.base import (
    CorporateEventRecord,
    OptionContractRecord,
    OptionHistoryRecord,
    PriceBarRecord,
)
from app.schemas.common import DataQuality


def _read_csv_flexible(content: bytes) -> pd.DataFrame:
    text = content.decode("utf-8-sig", errors="ignore")
    first_line = text.splitlines()[0] if text.splitlines() else ""
    sep = ";" if first_line.count(";") > first_line.count(",") else ","
    df = pd.read_csv(io.StringIO(text), sep=sep)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _to_float(val) -> float | None:
    if pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("R$", "").replace(" ", "")
    if not s or s == "-":
        return None
    # Handle Brazilian decimal comma
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _to_date(val) -> date | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y%m%d", "%d-%m-%Y"):
        try:
            return pd.to_datetime(s, format=fmt).date()
        except ValueError:
            continue
    parsed = pd.to_datetime(s, errors="coerce")
    return None if pd.isna(parsed) else parsed.date()


def _pick_col(df: pd.DataFrame, aliases: tuple[str, ...]) -> str | None:
    for a in aliases:
        if a in df.columns:
            return a
    return None


def parse_price_history_csv(content: bytes, ticker: str, source: str = "csv_upload") -> list[PriceBarRecord]:
    """Parse stock OHLCV CSV (supports English or Portuguese column names)."""
    symbol = ticker.upper().strip()
    df = _read_csv_flexible(content)
    date_col = _pick_col(df, ("date", "data", "trade_date", "data_pregao", "pregao"))
    close_col = _pick_col(df, ("close", "fechamento", "ultimo", "pre_ult", "preco"))
    if date_col is None or close_col is None:
        raise ValueError(
            "CSV inválido: colunas obrigatórias 'date'/'data' e 'close'/'fechamento' não encontradas."
        )

    open_col = _pick_col(df, ("open", "abertura", "pre_abe"))
    high_col = _pick_col(df, ("high", "maxima", "maximo", "pre_max"))
    low_col = _pick_col(df, ("low", "minima", "minimo", "pre_min"))
    adj_col = _pick_col(df, ("adj_close", "adjusted_close", "fechamento_ajustado"))
    vol_col = _pick_col(df, ("volume", "vol", "vol_tot"))

    bars: list[PriceBarRecord] = []
    for _, row in df.iterrows():
        d = _to_date(row[date_col])
        c = _to_float(row[close_col])
        if d is None or c is None or c <= 0:
            continue
        bars.append(
            PriceBarRecord(
                ticker=symbol,
                trade_date=d,
                open=_to_float(row[open_col]) if open_col else None,
                high=_to_float(row[high_col]) if high_col else None,
                low=_to_float(row[low_col]) if low_col else None,
                close=c,
                adjusted_close=_to_float(row[adj_col]) if adj_col else None,
                volume=_to_float(row[vol_col]) if vol_col else None,
                quality=DataQuality.MANUAL,
                source=source,
            )
        )
    return bars


def parse_options_chain_csv(
    content: bytes,
    underlying: str,
    source: str = "csv_upload",
) -> tuple[list[OptionContractRecord], list[OptionHistoryRecord]]:
    """Parse options chain or option history CSV."""
    und = underlying.upper().strip()
    df = _read_csv_flexible(content)

    sym_col = _pick_col(df, ("symbol", "ticker", "codigo", "opcao", "option_symbol"))
    strike_col = _pick_col(df, ("strike", "preco_exercicio", "exercicio", "preexe"))
    exp_col = _pick_col(df, ("expiration_date", "expiration", "vencimento", "datven", "expiry"))
    if sym_col is None or strike_col is None or exp_col is None:
        raise ValueError(
            "CSV de opções inválido: exige colunas 'symbol'/'ticker', 'strike' e 'expiration_date'/'vencimento'."
        )

    type_col = _pick_col(df, ("option_type", "type", "tipo", "side"))
    style_col = _pick_col(df, ("exercise_style", "style", "estilo"))
    bid_col = _pick_col(df, ("bid", "compra", "pre_ofc"))
    ask_col = _pick_col(df, ("ask", "venda", "pre_ofv"))
    last_col = _pick_col(df, ("last_price", "last", "close", "ultimo", "premio", "fechamento"))
    vol_col = _pick_col(df, ("volume", "vol"))
    oi_col = _pick_col(df, ("open_interest", "oi", "contratos_abertos"))
    iv_col = _pick_col(df, ("implied_volatility", "iv", "vol_implicita"))
    delta_col = _pick_col(df, ("delta",))
    gamma_col = _pick_col(df, ("gamma",))
    theta_col = _pick_col(df, ("theta",))
    vega_col = _pick_col(df, ("vega",))
    tdate_col = _pick_col(df, ("quote_date", "trade_date", "data", "data_pregao"))
    size_col = _pick_col(df, ("contract_size", "lote", "lot_size"))

    contracts: list[OptionContractRecord] = []
    history_rows: list[OptionHistoryRecord] = []

    for _, row in df.iterrows():
        sym = str(row[sym_col]).strip().upper()
        strike = _to_float(row[strike_col])
        exp = _to_date(row[exp_col])
        if not sym or strike is None or strike <= 0 or exp is None:
            continue

        raw_type = str(row[type_col]).strip().upper() if type_col and not pd.isna(row[type_col]) else "CALL"
        opt_type = "PUT" if raw_type in ("PUT", "VENDA", "P") else "CALL"

        raw_style = str(row[style_col]).strip().upper() if style_col and not pd.isna(row[style_col]) else "UNKNOWN"
        if "AMER" in raw_style or raw_style == "A":
            style = "AMERICAN"
        elif "EURO" in raw_style or raw_style == "E":
            style = "EUROPEAN"
        else:
            style = "UNKNOWN"

        bid = _to_float(row[bid_col]) if bid_col else None
        ask = _to_float(row[ask_col]) if ask_col else None
        last = _to_float(row[last_col]) if last_col else None
        vol = _to_float(row[vol_col]) if vol_col else None
        oi_f = _to_float(row[oi_col]) if oi_col else None
        iv = _to_float(row[iv_col]) if iv_col else None
        if iv is not None and iv > 3.0:
            # Convert percentage input (e.g., 32.5 -> 0.325)
            iv = iv / 100.0
        q_date = _to_date(row[tdate_col]) if tdate_col else date.today()
        c_size = int(_to_float(row[size_col]) or 100) if size_col else 100

        contracts.append(
            OptionContractRecord(
                symbol=sym,
                underlying=und,
                option_type=opt_type,
                exercise_style=style,
                strike=strike,
                expiration_date=exp,
                contract_size=c_size,
                bid=bid,
                ask=ask,
                last_price=last,
                volume=vol,
                open_interest=int(oi_f) if oi_f is not None else None,
                implied_volatility=iv,
                delta=_to_float(row[delta_col]) if delta_col else None,
                gamma=_to_float(row[gamma_col]) if gamma_col else None,
                theta=_to_float(row[theta_col]) if theta_col else None,
                vega=_to_float(row[vega_col]) if vega_col else None,
                quote_date=q_date,
                quality=DataQuality.MANUAL,
                source=source,
            )
        )

        close_ref = last if last is not None else (bid if bid is not None else ask)
        if tdate_col and q_date is not None and close_ref is not None and close_ref > 0:
            history_rows.append(
                OptionHistoryRecord(
                    symbol=sym,
                    underlying=und,
                    trade_date=q_date,
                    option_type=opt_type,
                    exercise_style=style,
                    strike=strike,
                    expiration_date=exp,
                    open=None,
                    high=None,
                    low=None,
                    close=close_ref,
                    bid=bid,
                    ask=ask,
                    volume=vol,
                    open_interest=int(oi_f) if oi_f is not None else None,
                    quality=DataQuality.MANUAL,
                    source=source,
                )
            )

    return contracts, history_rows


def parse_dividends_csv(content: bytes, ticker: str, source: str = "csv_upload") -> list[CorporateEventRecord]:
    """Parse dividends/JCP CSV."""
    symbol = ticker.upper().strip()
    df = _read_csv_flexible(content)
    ex_col = _pick_col(df, ("ex_date", "data_ex", "data_com", "date", "data"))
    amt_col = _pick_col(df, ("amount", "valor", "rate", "provento"))
    if ex_col is None or amt_col is None:
        raise ValueError("CSV de proventos inválido: exige 'ex_date'/'data_ex' e 'amount'/'valor'.")
    type_col = _pick_col(df, ("event_type", "type", "tipo"))
    pay_col = _pick_col(df, ("payment_date", "data_pagamento"))

    events: list[CorporateEventRecord] = []
    for _, row in df.iterrows():
        ex_d = _to_date(row[ex_col])
        amt = _to_float(row[amt_col])
        if ex_d is None or amt is None or amt <= 0:
            continue
        raw_t = str(row[type_col]).strip().upper() if type_col and not pd.isna(row[type_col]) else "DIVIDEND"
        ev_type = "JCP" if "JCP" in raw_t or "JSCP" in raw_t else "DIVIDEND"
        events.append(
            CorporateEventRecord(
                ticker=symbol,
                event_type=ev_type,
                ex_date=ex_d,
                payment_date=_to_date(row[pay_col]) if pay_col else None,
                amount=amt,
                description=raw_t,
                source=source,
            )
        )
    return events
