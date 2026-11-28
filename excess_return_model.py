from __future__ import annotations

from dataclasses import dataclass
import pandas as pd


@dataclass(frozen=True)
class ExcessReturnInputs:
    bv_0: float                 # Patrimonio contable inicial (ej. en millones USD)
    roe_initial: float          # ROE inicial en decimal (ej. 0.25 = 25%)
    roe_terminal: float         # ROE objetivo en madurez (ej. 0.14 = 14%)
    payout_initial: float       # Payout ratio inicial en decimal (ej. 0.0 = 0%)
    payout_terminal: float      # Payout ratio terminal en decimal (ej. 0.60 = 60%)
    rf: float                   # Tasa libre de riesgo (ej. 0.049 = 4.90%)
    beta: float                 # Beta del sector / compañía
    erp: float                  # Prima de riesgo de mercado (ej. 0.045 = 4.50%)
    crp: float = 0.0            # Prima de riesgo país adicional (ej. 0.02 = 2.00%)
    g_terminal: float = 0.03    # Crecimiento a perpetuidad (ej. 0.03 = 3.00%)
    years: int = 10             # Horizonte explícito en años (ej. 5 o 10)
    shares_outstanding: float | None = None  # Opcional para valor por acción


def _interpolate_linear(start: float, end: float, step_index: int, total_steps: int) -> float:
    """Interpola linealmente desde step_index=1 hasta step_index=total_steps."""
    if total_steps <= 1:
        return end
    progress = (step_index - 1) / (total_steps - 1)
    return start + (end - start) * progress


def calculate_excess_return_valuation(inputs: ExcessReturnInputs) -> dict:
    ke = inputs.rf + (inputs.beta * inputs.erp) + inputs.crp

    if ke <= inputs.g_terminal:
        raise ValueError(
            f"El Costo del Patrimonio (Ke={ke:.2%}) debe ser mayor que el "
            f"crecimiento terminal (g={inputs.g_terminal:.2%})."
        )

    rows: list[dict] = []
    current_bv = inputs.bv_0
    pv_excess_sum = 0.0

    for year in range(1, inputs.years + 1):
        roe_t = _interpolate_linear(inputs.roe_initial, inputs.roe_terminal, year, inputs.years)
        payout_t = _interpolate_linear(
            inputs.payout_initial, inputs.payout_terminal, year, inputs.years
        )
        retention_t = 1.0 - payout_t

        ni_t = current_bv * roe_t
        capital_charge_t = current_bv * ke
        excess_return_t = ni_t - capital_charge_t
        discount_factor_t = (1.0 + ke) ** (-year)
        pv_excess_t = excess_return_t * discount_factor_t

        pv_excess_sum += pv_excess_t
        next_bv = current_bv + (ni_t * retention_t)

        rows.append(
            {
                "Año": year,
                "BV_Inicial": current_bv,
                "ROE": roe_t,
                "Payout": payout_t,
                "Utilidad_Neta": ni_t,
                "Cargo_Capital": capital_charge_t,
                "Exceso_Retorno": excess_return_t,
                "Factor_Descuento": discount_factor_t,
                "VP_Exceso": pv_excess_t,
                "BV_Final": next_bv,
            }
        )
        current_bv = next_bv

    # Valor terminal en el año N usando el exceso de retorno del año N+1
    bv_n = current_bv
    ni_n_plus_1 = bv_n * inputs.roe_terminal
    excess_n_plus_1 = ni_n_plus_1 - (bv_n * ke)
    tv_at_n = excess_n_plus_1 / (ke - inputs.g_terminal)
    pv_tv = tv_at_n * ((1.0 + ke) ** (-inputs.years))

    equity_value = inputs.bv_0 + pv_excess_sum + pv_tv
    implied_pbv = equity_value / inputs.bv_0 if inputs.bv_0 else None
    value_per_share = (
        equity_value / inputs.shares_outstanding
        if inputs.shares_outstanding and inputs.shares_outstanding > 0
        else None
    )

    schedule_df = pd.DataFrame(rows)

    return {
        "ke": ke,
        "pv_excess_sum": pv_excess_sum,
        "tv_at_n": tv_at_n,
        "pv_tv": pv_tv,
        "equity_value": equity_value,
        "implied_pbv": implied_pbv,
        "value_per_share": value_per_share,
        "schedule": schedule_df,
    }