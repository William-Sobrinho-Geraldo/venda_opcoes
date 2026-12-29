"""Unit tests for B3 COTAHIST fixed-width parser and CSV importers."""

import io
import zipfile

from app.providers.cotahist_parser import parse_cotahist_bytes
from app.providers.csv_importer import parse_options_chain_csv, parse_price_history_csv


def _make_cotahist_line(
    trade_date: str,
    codneg: str,
    tpmerc: str,
    preult_cents: int,
    bid_cents: int = 0,
    ask_cents: int = 0,
    strike_cents: int = 0,
    datven: str = "99991231",
    fatcot: int = 1,
) -> str:
    line = list(" " * 245)
    line[0:2] = list("01")
    line[2:10] = list(trade_date)
    line[10:12] = list("02")
    line[12:24] = list(codneg.ljust(12))
    line[24:27] = list(tpmerc.zfill(3))
    line[56:69] = list(str(preult_cents).zfill(13))
    line[69:82] = list(str(preult_cents + 50).zfill(13))
    line[82:95] = list(str(max(preult_cents - 50, 1)).zfill(13))
    line[108:121] = list(str(preult_cents).zfill(13))
    line[121:134] = list(str(bid_cents).zfill(13))
    line[134:147] = list(str(ask_cents).zfill(13))
    line[147:152] = list("01234")
    line[152:170] = list("000000000000010000")
    line[170:188] = list("000000000010000000")
    line[188:201] = list(str(strike_cents).zfill(13))
    line[202:210] = list(datven)
    line[210:217] = list(str(fatcot).zfill(7))
    return "".join(line)


def test_parse_cotahist_txt_and_zip():
    stock_line = _make_cotahist_line("20260515", "PETR4", "010", 3850, 3849, 3851)
    call_line = _make_cotahist_line(
        "20260515", "PETRF400", "070", 85, bid_cents=82, ask_cents=88, strike_cents=4000, datven="20260619"
    )
    txt = f"00COTAHIST.2026\n{stock_line}\n{call_line}\n99TRAILER\n".encode("latin-1")

    res_txt = parse_cotahist_bytes(txt, target_tickers=["PETR4"], filename="COTAHIST.TXT")
    assert len(res_txt.stock_bars) == 1
    assert res_txt.stock_bars[0].close == 38.50
    assert len(res_txt.option_bars) == 1
    assert res_txt.option_bars[0].symbol == "PETRF400"
    assert res_txt.option_bars[0].strike == 40.00
    assert res_txt.option_bars[0].bid == 0.82
    assert res_txt.option_bars[0].ask == 0.88

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("COTAHIST_A2026.TXT", txt)
    res_zip = parse_cotahist_bytes(buf.getvalue(), target_tickers=["PETR4"], filename="COTAHIST_A2026.ZIP")
    assert len(res_zip.stock_bars) == 1
    assert len(res_zip.option_bars) == 1


def test_parse_brazilian_csv_formats():
    prices_csv = (
        "Data;Abertura;Maxima;Minima;Fechamento;Volume\n"
        "15/05/2026;38,10;38,90;37,95;38,50;1500000\n"
        "16/05/2026;38,50;39,20;38,40;39,00;1800000\n"
    ).encode("utf-8")
    bars = parse_price_history_csv(prices_csv, ticker="PETR4")
    assert len(bars) == 2
    assert bars[0].close == 38.50
    assert bars[1].close == 39.00

    opts_csv = (
        "ticker,tipo,estilo,strike,vencimento,bid,ask,ultimo,volume,data\n"
        "PETRF410,CALL,EUROPEIA,41.00,2026-06-19,0.55,0.60,0.58,50000,2026-05-16\n"
    ).encode("utf-8")
    contracts, hist = parse_options_chain_csv(opts_csv, underlying="PETR4")
    assert len(contracts) == 1
    assert contracts[0].exercise_style == "EUROPEAN"
    assert contracts[0].bid == 0.55
    assert len(hist) == 1
