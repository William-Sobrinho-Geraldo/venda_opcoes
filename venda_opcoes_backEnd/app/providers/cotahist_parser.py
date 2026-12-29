"""Official B3 COTAHIST fixed-width file parser (TXT or ZIP).

Supports official B3 245-byte Record Type '01' layout:
- Stock spot quotes (TPMERC = 010)
- Call options (TPMERC = 070)
- Put options (TPMERC = 080)

References exact byte offsets (1-indexed -> Python 0-indexed slices):
- TIPREG: 1..2      -> [0:2]
- DATA:   3..10     -> [2:10]   (YYYYMMDD)
- CODNEG: 13..24    -> [12:24]  (ticker)
- TPMERC: 25..27    -> [24:27]
- NOMRES: 28..39    -> [27:39]
- PREABE: 57..69    -> [56:69]  (/ 100 / FATCOT)
- PREMAX: 70..82    -> [69:82]
- PREMIN: 83..95    -> [82:95]
- PREULT: 109..121  -> [108:121]
- PREOFC: 122..134  -> [121:134] (best bid)
- PREOFV: 135..147  -> [134:147] (best ask)
- TOTNEG: 148..152  -> [147:152]
- QUATOT: 153..170  -> [152:170]
- VOLTOT: 171..188  -> [170:188] (/ 100)
- PREEXE: 189..201  -> [188:201] (/ 100)
- DATVEN: 203..210  -> [202:210] (YYYYMMDD)
- FATCOT: 211..217  -> [210:217]
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from datetime import date

from app.providers.base import OptionHistoryRecord, PriceBarRecord
from app.schemas.common import DataQuality

# B3 standard option ticker month letters (Call: A-L, Put: M-X)
CALL_LETTERS = set("ABCDEFGHIJKL")
PUT_LETTERS = set("MNOPQRSTUVWX")


@dataclass
class CotahistParseResult:
    stock_bars: list[PriceBarRecord] = field(default_factory=list)
    option_bars: list[OptionHistoryRecord] = field(default_factory=list)
    lines_scanned: int = 0
    errors: list[str] = field(default_factory=list)


def _parse_yyyymmdd(raw: str) -> date | None:
    s = raw.strip()
    if len(s) != 8 or not s.isdigit() or s == "99991231" or s == "00000000":
        return None
    try:
        return date(int(s[0:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def _parse_price(raw: str, fatcot: int = 1) -> float | None:
    s = raw.strip()
    if not s or not s.isdigit():
        return None
    val = int(s)
    if val <= 0:
        return None
    return val / (100.0 * max(fatcot, 1))


def _infer_underlying(option_symbol: str, known_prefixes: dict[str, str]) -> str | None:
    """Match a B3 option symbol (e.g., PETRA380) to a target underlying (e.g., PETR4)."""
    prefix = option_symbol[:4]
    if prefix in known_prefixes:
        return known_prefixes[prefix]
    return None


def parse_cotahist_bytes(
    content: bytes,
    target_tickers: list[str] | None = None,
    filename: str = "COTAHIST.TXT",
    include_puts: bool = False,
) -> CotahistParseResult:
    """Parse raw bytes of a B3 COTAHIST .TXT or .ZIP file."""
    result = CotahistParseResult()

    tickers_upper = {t.upper().strip() for t in (target_tickers or []) if t.strip()}
    # Map 4-letter root (e.g., 'PETR' -> 'PETR4') for matching option contracts
    prefix_map: dict[str, str] = {}
    for t in tickers_upper:
        if len(t) >= 4:
            prefix_map[t[:4]] = t

    def _process_stream(text_stream: io.TextIOBase) -> None:
        for line in text_stream:
            if len(line) < 217 or line[:2] != "01":
                continue
            result.lines_scanned += 1

            tp_merc = line[24:27].strip()
            if tp_merc not in ("010", "070", "080"):
                continue

            codneg = line[12:24].strip().upper()
            trade_date = _parse_yyyymmdd(line[2:10])
            if trade_date is None or not codneg:
                continue

            fatcot_raw = line[210:217].strip()
            fatcot = int(fatcot_raw) if fatcot_raw.isdigit() and int(fatcot_raw) > 0 else 1

            pre_abe = _parse_price(line[56:69], fatcot)
            pre_max = _parse_price(line[69:82], fatcot)
            pre_min = _parse_price(line[82:95], fatcot)
            pre_ult = _parse_price(line[108:121], fatcot)
            pre_ofc = _parse_price(line[121:134], fatcot)  # best bid
            pre_ofv = _parse_price(line[134:147], fatcot)  # best ask
            totneg_raw = line[147:152].strip()
            totneg = int(totneg_raw) if totneg_raw.isdigit() else None
            voltot_raw = line[170:188].strip()
            voltot = int(voltot_raw) / 100.0 if voltot_raw.isdigit() else None

            if pre_ult is None:
                continue

            if tp_merc == "010":
                if tickers_upper and codneg not in tickers_upper:
                    continue
                result.stock_bars.append(
                    PriceBarRecord(
                        ticker=codneg,
                        trade_date=trade_date,
                        open=pre_abe,
                        high=pre_max,
                        low=pre_min,
                        close=pre_ult,
                        volume=voltot,
                        trades_count=totneg,
                        quality=DataQuality.HISTORICAL,
                        source=f"b3_cotahist:{filename}",
                    )
                )
            else:
                if tp_merc == "080" and not include_puts:
                    continue
                opt_type = "CALL" if tp_merc == "070" else "PUT"
                strike = _parse_price(line[188:201], fatcot)
                exp_date = _parse_yyyymmdd(line[202:210])
                if strike is None or exp_date is None:
                    continue

                underlying = _infer_underlying(codneg, prefix_map) if prefix_map else f"{codneg[:4]}4"
                if prefix_map and underlying is None:
                    continue

                result.option_bars.append(
                    OptionHistoryRecord(
                        symbol=codneg,
                        underlying=underlying,
                        trade_date=trade_date,
                        option_type=opt_type,
                        exercise_style="UNKNOWN",
                        strike=strike,
                        expiration_date=exp_date,
                        open=pre_abe,
                        high=pre_max,
                        low=pre_min,
                        close=pre_ult,
                        bid=pre_ofc,
                        ask=pre_ofv,
                        volume=voltot,
                        trades_count=totneg,
                        quality=DataQuality.HISTORICAL,
                        source=f"b3_cotahist:{filename}",
                    )
                )

    lower_name = filename.lower()
    if lower_name.endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                txt_members = [m for m in zf.namelist() if m.lower().endswith(".txt")]
                if not txt_members:
                    result.errors.append("Arquivo ZIP não contém nenhum arquivo .TXT do COTAHIST.")
                    return result
                for member in txt_members:
                    with zf.open(member, "r") as raw_bin:
                        text_stream = io.TextIOWrapper(raw_bin, encoding="latin-1", errors="ignore")
                        _process_stream(text_stream)
        except zipfile.BadZipFile as exc:
            result.errors.append(f"Arquivo ZIP inválido: {exc}")
    else:
        text_stream = io.TextIOWrapper(io.BytesIO(content), encoding="latin-1", errors="ignore")
        _process_stream(text_stream)

    return result
