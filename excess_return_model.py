from __future__ import annotations

from dataclasses import dataclass
import math
import pandas as pd


ARCHETYPE_RULES = {
    "Banco Tradicional (Comercial / Universal)": {
        "default_spread": 0.005,   # +0.5%
        "max_spread": 0.015,       # +1.5%
        "max_payout": 0.70,        # 70% techo prudencial
        "min_g": 0.030,            # 3.0% piso recomendado en USD
    },
    "Fintech / Neobanco": {
        "default_spread": 0.020,   # +2.0%
        "max_spread": 0.025,       # +2.5%
        "max_payout": 0.75,        # 75% techo prudencial
        "min_g": 0.035,            # 3.5% piso recomendado en USD
    },
    "División Financiera Cautiva (Captive Finance)": {
        "default_spread": 0.015,   # +1.5%
        "max_spread": 0.020,       # +2.0%
        "max_payout": 0.78,        # 78% techo prudencial
        "min_g": 0.028,            # 2.8% piso recomendado en USD
    },
    "Aseguradora (Vida / P&C)": {
        "default_spread": 0.005,   # +0.5%
        "max_spread": 0.015,       # +1.5%
        "max_payout": 0.68,        # 68% techo prudencial
        "min_g": 0.030,            # 3.0% piso recomendado en USD
    },
    "Banca de Inversión / Gestión de Activos": {
        "default_spread": 0.020,   # +2.0%
        "max_spread": 0.030,       # +3.0%
        "max_payout": 0.82,        # 82% techo prudencial
        "min_g": 0.035,            # 3.5% piso recomendado en USD
    },
}
HARD_CAP_PAYOUT = 0.85  # Límite absoluto del sistema para cualquier entidad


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
    financial_archetype: str = "Fintech / Neobanco"


def _classify_regime(roe_initial: float, roe_terminal: float) -> str:
    """Clasifica el régimen de convergencia según roe_initial y roe_terminal."""
    if roe_initial <= 0.0:
        return "Régimen 4: Pérdidas Iniciales"
    if roe_initial > roe_terminal + 0.05:
        return "Régimen 1: Alto Retorno / Ventaja Competitiva Temporal"
    if abs(roe_initial - roe_terminal) <= 0.05:
        return "Régimen 2: Madurez Cercana al Equilibrio"
    return "Régimen 3: Recuperación / Turnaround"


def _ramp_nonlinear(start_val: float, end_val: float, year: int, start_year: int, end_year: int) -> float:
    """Rampa coseno suavizada desde start_val (en start_year - 1) hasta end_val (en end_year)."""
    if year < start_year:
        return start_val
    if end_year <= start_year - 1:
        return end_val
    progress = (year - (start_year - 1)) / (end_year - (start_year - 1))
    progress = max(0.0, min(1.0, progress))
    smooth = 0.5 * (1.0 - math.cos(math.pi * progress))
    return start_val + (end_val - start_val) * smooth


def _project_roe_and_payout(
    inputs: ExcessReturnInputs,
    ke: float,
    regime: str,
    payout_delay: int = 0,
    roe_soften: float = 0.0,
    effective_payout_terminal: float | None = None,
) -> tuple[list[float], list[float]]:
    """Genera las trayectorias no lineales de ROE_t y Payout_t para t = 1..N según régimen y arquetipo."""
    n = inputs.years
    roe_0 = inputs.roe_initial
    roe_term = inputs.roe_terminal
    pay_0 = inputs.payout_initial
    pay_term = inputs.payout_terminal if effective_payout_terminal is None else effective_payout_terminal
    high_moat_archetype = inputs.financial_archetype in (
        "Fintech / Neobanco",
        "Banca de Inversión / Gestión de Activos",
    )

    if n <= 1:
        # Incluso con N=1, evita identidad forzada si la brecha es > 3%
        if abs(roe_0 - roe_term) > 0.03:
            roe_1 = roe_term + 0.125 * (roe_0 - roe_term)
        else:
            roe_1 = roe_0
        return [roe_1], [pay_term]

    roes: list[float] = []
    payouts: list[float] = []

    if regime.startswith("Régimen 1"):
        gap = roe_0 - roe_term
        t_split = min(4, max(2, n // 2))
        # Conserva brecha residual en Año N (no fuerza ROE_N == ROE_terminal)
        base_residual = 0.14 if high_moat_archetype else 0.115
        residual_frac = min(0.25, base_residual + 0.03 * roe_soften)
        drop_phase1 = 0.20 if high_moat_archetype else 0.24
        roe_split = roe_0 - drop_phase1 * gap
        roe_n = roe_term + residual_frac * gap

        for t in range(1, n + 1):
            if t <= t_split:
                u = (t - 1) / (t_split - 1)
                roes.append(roe_0 - drop_phase1 * gap * (u ** 1.35))
            else:
                v = (t - t_split) / (n - t_split)
                # Transición coseno suavizada (pendiente cercana a cero en los extremos)
                s = 0.5 * (1.0 - math.cos(math.pi * v))
                roes.append(roe_split + (roe_n - roe_split) * s)

        t_hold = min(5, max(2, n // 2)) if high_moat_archetype else min(4, max(1, n // 2 - 1))
        first_below_threshold = next(
            (t for t, r in enumerate(roes, start=1) if t > t_hold and r <= ke + 0.08),
            None,
        )
        base_start = first_below_threshold if first_below_threshold is not None else max(t_hold + 1, n - 2)
        ramp_start = min(n, base_start + payout_delay)

        for t in range(1, n + 1):
            payouts.append(_ramp_nonlinear(pay_0, pay_term, t, ramp_start, n))

    elif regime.startswith("Régimen 2"):
        gap = roe_0 - roe_term
        if abs(gap) < 1e-9:
            roes = [roe_term] * n
        else:
            # Exponencial amortiguada; preserva brecha residual no nula cuando |gap| > 3%
            target_n_gap = max(0.002, min(0.005, abs(gap) * 0.25))
            r_needed = (target_n_gap / abs(gap)) ** (1.0 / (n - 1)) if abs(gap) > 0.005 else 0.725
            decay = min(0.75 if high_moat_archetype else 0.725, r_needed)
            if roe_soften > 0:
                decay = min(0.88, decay + 0.03 * roe_soften)
            for t in range(1, n + 1):
                roes.append(roe_term + gap * (decay ** (t - 1)))

        ramp_start = min(n, (3 if high_moat_archetype else 2) + payout_delay)
        for t in range(1, n + 1):
            payouts.append(_ramp_nonlinear(pay_0, pay_term, t, ramp_start, n))

    elif regime.startswith("Régimen 3"):
        gap = roe_term - roe_0
        residual = min(0.005, 0.15 * gap)
        roe_n = roe_term - residual

        # Curva sigmoide en "S" normalizada en [0, 1]
        k = 7.0
        x0 = 0.45
        sig_0 = 1.0 / (1.0 + math.exp(k * x0))
        sig_1 = 1.0 / (1.0 + math.exp(-k * (1.0 - x0)))

        for t in range(1, n + 1):
            x = (t - 1) / (n - 1)
            sig_x = 1.0 / (1.0 + math.exp(-k * (x - x0)))
            s = (sig_x - sig_0) / (sig_1 - sig_0)
            roes.append(roe_0 + (roe_n - roe_0) * s)

        first_ge_ke = next((t for t, r in enumerate(roes, start=1) if r >= ke), None)
        if first_ge_ke is None:
            payouts = [0.0] * n
        else:
            ramp_start = min(n, first_ge_ke + payout_delay)
            start_pay = pay_0 if first_ge_ke == 1 else 0.0
            for t in range(1, n + 1):
                if roes[t - 1] < ke or t < ramp_start:
                    payouts.append(0.0)
                else:
                    payouts.append(_ramp_nonlinear(start_pay, pay_term, t, ramp_start, n))

    else:
        # Régimen 4: Pérdidas Iniciales (roe_initial <= 0)
        # Punto de equilibrio (ROE = 0%) entre Año 2 y Año 4 según severidad
        t_be = min(max(2, int(round(2.0 + min(abs(roe_0) / 0.10, 2.0)))), max(2, n - 1))
        roe_n = roe_term - min(0.005, abs(roe_term) * 0.10) if roe_term > 0 else roe_term

        for t in range(1, n + 1):
            if t <= t_be:
                roes.append(roe_0 * (1.0 - (t - 1) / (t_be - 1)))
            else:
                v = (t - t_be) / (n - t_be)
                # Expansión cóncava tras el punto de equilibrio
                s = math.sin(0.5 * math.pi * v)
                roes.append(roe_n * s)

        ramp_start = min(n, max(8, n - 2) + payout_delay)
        for t in range(1, n + 1):
            if t < ramp_start:
                payouts.append(0.0)
            else:
                payouts.append(_ramp_nonlinear(0.0, pay_term, t, ramp_start, n))

    return roes, payouts


def _simulate_schedule(
    inputs: ExcessReturnInputs,
    ke: float,
    roes: list[float],
    payouts: list[float],
) -> tuple[list[dict], float, float]:
    """Ejecuta la proyección año a año dado un perfil de ROE y Payout."""
    rows: list[dict] = []
    current_bv = inputs.bv_0
    pv_excess_sum = 0.0

    for year, (roe_t, payout_t) in enumerate(zip(roes, payouts), start=1):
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

    return rows, pv_excess_sum, current_bv


def calculate_excess_return_valuation(inputs: ExcessReturnInputs) -> dict:
    ke = inputs.rf + (inputs.beta * inputs.erp) + inputs.crp

    if ke <= inputs.g_terminal:
        raise ValueError(
            f"El Costo del Patrimonio (Ke={ke:.2%}) debe ser mayor que el "
            f"crecimiento terminal (g={inputs.g_terminal:.2%})."
        )

    regime = _classify_regime(inputs.roe_initial, inputs.roe_terminal)
    warnings: list[str] = []

    archetype_rules = ARCHETYPE_RULES.get(inputs.financial_archetype)
    archetype_max_payout = archetype_rules["max_payout"] if archetype_rules is not None else HARD_CAP_PAYOUT
    effective_max_payout = min(archetype_max_payout, HARD_CAP_PAYOUT)
    effective_payout_terminal = min(max(0.0, inputs.payout_terminal), effective_max_payout)

    if inputs.payout_terminal > effective_max_payout + 1e-9:
        warnings.append(
            f"Payout Terminal ({inputs.payout_terminal:.2%}) supera el techo prudencial de "
            f"'{inputs.financial_archetype}' ({effective_max_payout:.0%}); "
            f"se acota a {effective_max_payout:.0%} en la proyección explícita."
        )

    spread_terminal = inputs.roe_terminal - ke
    if archetype_rules is not None and spread_terminal > archetype_rules["max_spread"] + 1e-9:
        warnings.append(
            f"Spread Terminal ({spread_terminal:+.2%}) supera el máximo recomendado "
            f"({archetype_rules['max_spread']:+.2%}) para '{inputs.financial_archetype}'."
        )

    payout_delay = 0
    roe_soften = 0.0
    rows: list[dict] = []
    pv_excess_sum = 0.0
    bv_n = inputs.bv_0

    # Guardrail 2: Monotonía de Utilidad Neta en los últimos 3 años explícitos (N-2, N-1, N)
    for attempt in range(6):
        roes, payouts = _project_roe_and_payout(
            inputs,
            ke,
            regime,
            payout_delay=payout_delay,
            roe_soften=roe_soften,
            effective_payout_terminal=effective_payout_terminal,
        )
        rows, pv_excess_sum, bv_n = _simulate_schedule(inputs, ke, roes, payouts)

        if len(rows) >= 3:
            ni_tail = [r["Utilidad_Neta"] for r in rows[-3:]]
            has_contraction = ni_tail[1] < ni_tail[0] or ni_tail[2] < ni_tail[1]
        else:
            has_contraction = False

        if not has_contraction:
            break

        if attempt < 3:
            payout_delay += 1
        else:
            roe_soften += 1.0
    else:
        warnings.append(
            "La Utilidad Neta presenta una leve contracción en los últimos años explícitos "
            "pese al suavizado automático de Payout y ROE."
        )

    if payout_delay > 0 or roe_soften > 0:
        warnings.append(
            f"Guardrail aplicado: se ajustó la rampa de Payout (+{payout_delay} año(s)) "
            f"y/o pendiente de ROE (nivel {roe_soften:.0f}) para preservar la monotonía de la Utilidad Neta."
        )

    # Guardrail 1: No identidad forzada en Año N cuando |ROE_initial - ROE_terminal| > 3%
    if abs(inputs.roe_initial - inputs.roe_terminal) > 0.03:
        if abs(rows[-1]["ROE"] - inputs.roe_terminal) <= 1e-6:
            raise AssertionError(
                "Violación de Guardrail: ROE_N no debe forzarse a ser idéntico a ROE_terminal."
            )

    # Guardrail 3: Coherencia Terminal en Año N+1
    excess_n_plus_1 = bv_n * (inputs.roe_terminal - ke)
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
        "regime": regime,
        "financial_archetype": inputs.financial_archetype,
        "effective_payout_terminal": effective_payout_terminal,
        "warnings": warnings,
        "pv_excess_sum": pv_excess_sum,
        "tv_at_n": tv_at_n,
        "pv_tv": pv_tv,
        "equity_value": equity_value,
        "implied_pbv": implied_pbv,
        "value_per_share": value_per_share,
        "schedule": schedule_df,
    }