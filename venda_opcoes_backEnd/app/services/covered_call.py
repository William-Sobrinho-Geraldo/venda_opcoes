"""Covered Call financial calculator: P&L, buyback scenarios, and early exercise risk."""

from __future__ import annotations

import math

from app.schemas.common import DataQuality, DataSourceMeta, ExerciseStyle
from app.schemas.simulation import (
    BuybackScenario,
    CoveredCallRequest,
    CoveredCallResponse,
    EarlyExerciseAlert,
)
from app.services.black_scholes import TRADING_DAYS_YEAR, black_scholes_call

TAX_DISCLAIMER = (
    "Imposto estimado com alíquota configurável sobre o ganho líquido tributável. "
    "No Brasil (B3), operações de venda de opções seguem regras próprias (ganho líquido "
    "na recompra/vencimento, retenção de IRRF e compensação de prejuízos, além de regra "
    "de isenção de R$ 20 mil para vendas no mercado à vista, NÃO aplicável a opções). "
    "Valide sempre com contador ou nota de corretagem."
)


def evaluate_early_exercise_risk(
    spot_price: float,
    strike: float,
    premium_per_share: float,
    exercise_style: ExerciseStyle,
    expected_dividends_per_share: float = 0.0,
    days_to_ex_dividend: int | None = None,
    business_days_to_expiry: int = 21,
) -> EarlyExerciseAlert:
    """Assess early exercise risk, especially around ex-dividend dates for American calls."""
    intrinsic = max(spot_price - strike, 0.0)
    extrinsic = max(premium_per_share - intrinsic, 0.0)

    if exercise_style == ExerciseStyle.EUROPEAN:
        return EarlyExerciseAlert(
            applies=False,
            risk_level="NONE",
            exercise_style=exercise_style,
            intrinsic_value=round(intrinsic, 4),
            extrinsic_value=round(extrinsic, 4),
            expected_dividend=round(expected_dividends_per_share, 4),
            days_to_ex_dividend=days_to_ex_dividend,
            message=(
                "Opção de estilo EUROPEU: não permite exercício antecipado antes do vencimento "
                "(mesmo em datas ex-dividendo)."
            ),
        )

    if exercise_style == ExerciseStyle.UNKNOWN:
        return EarlyExerciseAlert(
            applies=True,
            risk_level="LOW",
            exercise_style=exercise_style,
            intrinsic_value=round(intrinsic, 4),
            extrinsic_value=round(extrinsic, 4),
            expected_dividend=round(expected_dividends_per_share, 4),
            days_to_ex_dividend=days_to_ex_dividend,
            message=(
                "Estilo de exercício não informado pela fonte de dados. Confirme na B3 se o "
                "contrato é AMERICANO antes de carregar posição próxima de data ex-dividendo."
            ),
        )

    # AMERICAN call exercise analysis
    div_before_expiry = (
        expected_dividends_per_share > 0
        and days_to_ex_dividend is not None
        and 0 <= days_to_ex_dividend <= business_days_to_expiry
    )

    if not div_before_expiry:
        if spot_price > strike and extrinsic < 0.05:
            return EarlyExerciseAlert(
                applies=True,
                risk_level="LOW",
                exercise_style=exercise_style,
                intrinsic_value=round(intrinsic, 4),
                extrinsic_value=round(extrinsic, 4),
                expected_dividend=round(expected_dividends_per_share, 4),
                days_to_ex_dividend=days_to_ex_dividend,
                message=(
                    "CALL Americana ITM com baixo valor extrínseco, porém sem provento previsto "
                    "antes do vencimento. Risco baixo de exercício antecipado."
                ),
            )
        return EarlyExerciseAlert(
            applies=True,
            risk_level="LOW",
            exercise_style=exercise_style,
            intrinsic_value=round(intrinsic, 4),
            extrinsic_value=round(extrinsic, 4),
            expected_dividend=round(expected_dividends_per_share, 4),
            days_to_ex_dividend=days_to_ex_dividend,
            message=(
                "CALL Americana: sem data ex-dividendo relevante identificada até o vencimento."
            ),
        )

    # Dividend occurs before expiry
    if spot_price > strike and extrinsic < expected_dividends_per_share:
        return EarlyExerciseAlert(
            applies=True,
            risk_level="HIGH",
            exercise_style=exercise_style,
            intrinsic_value=round(intrinsic, 4),
            extrinsic_value=round(extrinsic, 4),
            expected_dividend=round(expected_dividends_per_share, 4),
            days_to_ex_dividend=days_to_ex_dividend,
            message=(
                f"ALERTA ALTO: CALL Americana ITM com valor extrínseco (R$ {extrinsic:.2f}) "
                f"menor que o provento esperado (R$ {expected_dividends_per_share:.2f}) em "
                f"{days_to_ex_dividend} pregões. Risco elevado de exercício antecipado na véspera da data-ex!"
            ),
        )

    if extrinsic <= expected_dividends_per_share * 1.5:
        return EarlyExerciseAlert(
            applies=True,
            risk_level="MEDIUM",
            exercise_style=exercise_style,
            intrinsic_value=round(intrinsic, 4),
            extrinsic_value=round(extrinsic, 4),
            expected_dividend=round(expected_dividends_per_share, 4),
            days_to_ex_dividend=days_to_ex_dividend,
            message=(
                f"ATENÇÃO: CALL Americana com valor extrínseco (R$ {extrinsic:.2f}) próximo do "
                f"provento esperado (R$ {expected_dividends_per_share:.2f}) em {days_to_ex_dividend} pregões. "
                "Monitorar se a ação subir acima do strike."
            ),
        )

    return EarlyExerciseAlert(
        applies=True,
        risk_level="LOW",
        exercise_style=exercise_style,
        intrinsic_value=round(intrinsic, 4),
        extrinsic_value=round(extrinsic, 4),
        expected_dividend=round(expected_dividends_per_share, 4),
        days_to_ex_dividend=days_to_ex_dividend,
        message=(
            f"CALL Americana com provento previsto (R$ {expected_dividends_per_share:.2f}), "
            f"mas o valor extrínseco (R$ {extrinsic:.2f}) ainda oferece proteção razoável."
        ),
    )


def calculate_covered_call(req: CoveredCallRequest) -> CoveredCallResponse:
    """Compute complete Covered Call economics, buyback scenarios, and payoff curve."""
    covered_shares = req.contracts_quantity * req.contract_size
    if covered_shares > req.shares_quantity:
        raise ValueError(
            f"Cobertura insuficiente: {req.contracts_quantity} contratos exigem "
            f"{covered_shares} ações, mas você informou {req.shares_quantity}."
        )

    uncovered_shares = req.shares_quantity - covered_shares
    position_market_value = req.shares_quantity * req.spot_price
    covered_market_value = covered_shares * req.spot_price
    covered_acquisition_cost = covered_shares * req.avg_acquisition_price

    gross_premium = req.premium_per_share * covered_shares
    open_fees = req.brokerage_per_order + gross_premium * req.b3_emoluments_rate
    net_premium = gross_premium - open_fees

    # Return metrics (clearly separated from total operation profit)
    premium_return_on_spot_pct = (gross_premium / covered_market_value) * 100.0
    premium_return_on_capital_pct = (net_premium / covered_market_value) * 100.0
    annualized_premium_return_pct = (
        (math.pow(1.0 + (net_premium / covered_market_value), TRADING_DAYS_YEAR / req.business_days) - 1.0)
        * 100.0
        if (net_premium / covered_market_value) > -0.99
        else -100.0
    )

    dividends_total = req.expected_dividends_per_share * covered_shares
    otm_distance_pct = ((req.strike / req.spot_price) - 1.0) * 100.0
    net_premium_per_share = net_premium / covered_shares

    breakeven_vs_spot = req.spot_price - net_premium_per_share
    breakeven_vs_avg = req.avg_acquisition_price - net_premium_per_share - (
        req.accumulated_prior_premiums / covered_shares
    )

    # Estimated tax on option premium (if expiring OTM, net option gain = net_premium)
    tax_option_otm = max(net_premium, 0.0) * req.income_tax_rate

    # Outcome OTM (S_T <= K): investor keeps shares + keeps net premium + dividends
    outcome_otm = {
        "gross_premium": round(gross_premium, 2),
        "open_fees": round(open_fees, 2),
        "net_premium": round(net_premium, 2),
        "dividends_received": round(dividends_total, 2),
        "accumulated_prior_premiums": round(req.accumulated_prior_premiums, 2),
        "estimated_tax_on_premium": round(tax_option_otm, 2),
        "net_cash_gain_vs_spot": round(net_premium + dividends_total - tax_option_otm, 2),
        "net_cash_return_vs_spot_pct": round(
            ((net_premium + dividends_total - tax_option_otm) / covered_market_value) * 100.0, 4
        ),
        "total_economic_vs_avg_at_spot": round(
            (req.spot_price - req.avg_acquisition_price) * covered_shares
            + net_premium
            + dividends_total
            + req.accumulated_prior_premiums
            - tax_option_otm,
            2,
        ),
    }

    # Outcome ITM (S_T > K): shares delivered at strike
    sale_value = req.strike * covered_shares
    exercise_fees = (
        (req.brokerage_per_order + sale_value * req.b3_emoluments_rate)
        if req.include_exercise_fees
        else 0.0
    )
    stock_pnl_vs_spot = (req.strike - req.spot_price) * covered_shares
    stock_pnl_vs_avg = (req.strike - req.avg_acquisition_price) * covered_shares

    # Combined economic result BEFORE tax
    combined_vs_spot_pretax = stock_pnl_vs_spot + net_premium + dividends_total - exercise_fees
    combined_vs_avg_pretax = (
        stock_pnl_vs_avg
        + net_premium
        + dividends_total
        + req.accumulated_prior_premiums
        - exercise_fees
    )

    # Estimated tax (simplified: option premium integrated into strike sale proceeds -> tax on positive equity gain)
    taxable_gain_itm = max(
        (req.strike - req.avg_acquisition_price) * covered_shares + net_premium - exercise_fees,
        0.0,
    )
    estimated_tax_itm = taxable_gain_itm * req.income_tax_rate

    outcome_itm = {
        "strike_sale_proceeds": round(sale_value, 2),
        "gross_premium": round(gross_premium, 2),
        "open_fees": round(open_fees, 2),
        "exercise_fees": round(exercise_fees, 2),
        "net_premium": round(net_premium, 2),
        "dividends_received": round(dividends_total, 2),
        "accumulated_prior_premiums": round(req.accumulated_prior_premiums, 2),
        "stock_pnl_vs_spot": round(stock_pnl_vs_spot, 2),
        "stock_pnl_vs_avg": round(stock_pnl_vs_avg, 2),
        "combined_vs_spot_pretax": round(combined_vs_spot_pretax, 2),
        "combined_vs_spot_pct": round((combined_vs_spot_pretax / covered_market_value) * 100.0, 4),
        "combined_vs_avg_pretax": round(combined_vs_avg_pretax, 2),
        "combined_vs_avg_pct": round(
            (combined_vs_avg_pretax / covered_acquisition_cost) * 100.0, 4
        )
        if covered_acquisition_cost > 0
        else 0.0,
        "estimated_tax": round(estimated_tax_itm, 2),
        "combined_vs_avg_after_tax": round(combined_vs_avg_pretax - estimated_tax_itm, 2),
    }

    # Buyback scenarios (recompra antecipada) using BSM with varying spot shocks, time decay, and IV
    iv_base = req.implied_volatility if req.implied_volatility is not None else req.volatility
    half_days = max(req.business_days // 2, 1)
    scenario_specs = [
        ("Queda leve (-3%) · metade do prazo", -3.0, half_days, iv_base),
        ("Lateral (0%) · metade do prazo", 0.0, half_days, iv_base),
        ("Lateral (0%) · 25% do prazo restante", 0.0, max(req.business_days // 4, 1), iv_base),
        ("Alta moderada (+3%) · metade do prazo", 3.0, half_days, iv_base * 1.05),
        ("Próximo do strike · metade do prazo", otm_distance_pct, half_days, iv_base * 1.10),
        ("Alta forte (+10%) · metade do prazo", 10.0, half_days, iv_base * 1.15),
        ("Alta forte (+15%) · IV elevada", 15.0, max(req.business_days - 3, 1), iv_base * 1.25),
    ]

    buyback_scenarios: list[BuybackScenario] = []
    for label, shock_pct, days_rem, iv_sc in scenario_specs:
        hyp_spot = req.spot_price * (1.0 + shock_pct / 100.0)
        bs_sc = black_scholes_call(
            spot=hyp_spot,
            strike=req.strike,
            time_years=days_rem / TRADING_DAYS_YEAR,
            risk_free_rate=req.risk_free_rate,
            sigma=max(iv_sc, 0.01),
        )
        est_price = bs_sc.price
        close_cost = est_price * covered_shares
        close_fees = req.brokerage_per_order + close_cost * req.b3_emoluments_rate
        total_buyback = close_cost + close_fees
        pnl = net_premium - total_buyback
        pnl_pct = (pnl / gross_premium) * 100.0 if gross_premium > 0 else 0.0

        if pnl > max(gross_premium * 0.03, 1.0):
            s_type = "PROFIT"
        elif pnl < -max(gross_premium * 0.03, 1.0):
            s_type = "LOSS"
        else:
            s_type = "BREAKEVEN"

        buyback_scenarios.append(
            BuybackScenario(
                label=label,
                scenario_type=s_type,
                spot_shock_pct=round(shock_pct, 2),
                hypothetical_spot=round(hyp_spot, 2),
                days_remaining=days_rem,
                iv_used=round(iv_sc, 4),
                estimated_buyback_per_share=round(est_price, 4),
                total_buyback_cost=round(total_buyback, 2),
                net_pnl=round(pnl, 2),
                net_pnl_pct_of_premium=round(pnl_pct, 2),
            )
        )

    early_alert = evaluate_early_exercise_risk(
        spot_price=req.spot_price,
        strike=req.strike,
        premium_per_share=req.premium_per_share,
        exercise_style=req.exercise_style,
        expected_dividends_per_share=req.expected_dividends_per_share,
        days_to_ex_dividend=req.days_to_ex_dividend,
        business_days_to_expiry=req.business_days,
    )

    # Payoff curve at expiration comparing Covered Call vs Buy & Hold (per covered position)
    payoff_curve: list[dict[str, float]] = []
    min_p = req.spot_price * 0.78
    max_p = max(req.spot_price * 1.25, req.strike * 1.15)
    steps = 32
    for i in range(steps + 1):
        px = min_p + (max_p - min_p) * (i / steps)
        stock_only = (px - req.spot_price) * covered_shares + dividends_total
        short_call_payoff = net_premium - max(px - req.strike, 0.0) * covered_shares
        cc_pnl = stock_only + short_call_payoff - net_premium + net_premium
        payoff_curve.append(
            {
                "price": round(px, 2),
                "covered_call_pnl": round(cc_pnl, 2),
                "buy_and_hold_pnl": round(stock_only, 2),
                "option_only_pnl": round(short_call_payoff, 2),
            }
        )

    return CoveredCallResponse(
        ticker=req.ticker.upper(),
        covered_shares=covered_shares,
        uncovered_shares=uncovered_shares,
        position_market_value=round(position_market_value, 2),
        covered_market_value=round(covered_market_value, 2),
        covered_acquisition_cost=round(covered_acquisition_cost, 2),
        gross_premium=round(gross_premium, 2),
        open_fees=round(open_fees, 2),
        net_premium=round(net_premium, 2),
        premium_return_on_spot_pct=round(premium_return_on_spot_pct, 4),
        premium_return_on_capital_pct=round(premium_return_on_capital_pct, 4),
        annualized_premium_return_pct=round(annualized_premium_return_pct, 2),
        breakeven_vs_spot=round(breakeven_vs_spot, 4),
        breakeven_vs_avg_price=round(breakeven_vs_avg, 4),
        otm_distance_pct=round(otm_distance_pct, 4),
        outcome_otm=outcome_otm,
        outcome_itm=outcome_itm,
        buyback_scenarios=buyback_scenarios,
        early_exercise_alert=early_alert,
        tax_disclaimer=TAX_DISCLAIMER,
        payoff_curve=payoff_curve,
        meta=DataSourceMeta(
            source="covered_call_calculator",
            quality=DataQuality.MANUAL,
            is_simulated=True,
            disclaimer="Cálculos baseados nos parâmetros informados pelo usuário.",
        ),
    )
