# dashboard_excess_return.py
# ----------------------------------------------------------
# Streamlit dashboard for Excess Return Model valuation (Damodaran)
# ----------------------------------------------------------

import json
from dataclasses import replace
from datetime import date
import pandas as pd
import streamlit as st
from excess_return_model import (
    ARCHETYPE_RULES,
    HARD_CAP_PAYOUT,
    ExcessReturnInputs,
    calculate_excess_return_valuation,
)

ARCHETYPE_OPTIONS: list[str] = [
    "Fintech / Neobanco",
    "Banco Tradicional (Comercial / Universal)",
    "División Financiera Cautiva (Captive Finance)",
    "Aseguradora (Vida / P&C)",
    "Banca de Inversión / Gestión de Activos",
]


def _build_spread_comparison_df(
    base_inputs: ExcessReturnInputs, ke: float, selected_spread: float
) -> pd.DataFrame:
    """Construye una tabla comparativa de valoración para distintos Spreads Terminales."""
    spreads = [0.0, 0.01, 0.015, 0.02, 0.025]
    if all(abs(selected_spread - s) >= 1e-6 for s in spreads):
        spreads.append(selected_spread)
        spreads.sort()

    rows: list[dict] = []
    for s in spreads:
        roe_s = ke + s
        if roe_s <= 0:
            payout_s = 0.0
        else:
            payout_s = max(0.0, min(1.0, 1.0 - (base_inputs.g_terminal / roe_s)))

        scenario_inputs = replace(
            base_inputs,
            roe_terminal=roe_s,
            payout_terminal=payout_s,
        )
        res = calculate_excess_return_valuation(scenario_inputs)

        label = f"{s:+.1%}" if s != 0 else "0.0% (Conservador)"
        if abs(s - selected_spread) < 1e-6:
            label += " ★"

        row = {
            "Spread Terminal": label,
            "ROE Terminal": f"{roe_s:.2%}",
            "Payout Terminal": f"{payout_s:.2%}",
            "Valor Patrimonio ($M)": f"${res['equity_value']:,.1f}",
            "P/BV Implícito": f"{res['implied_pbv']:.2f}x" if res["implied_pbv"] is not None else "N/A",
        }
        if res["value_per_share"] is not None:
            row["Valor por Acción ($)"] = f"${res['value_per_share']:,.2f}"
        rows.append(row)

    return pd.DataFrame(rows)


def _load_json_to_inputs(json_data: dict) -> ExcessReturnInputs:
    """Convert a JSON dict (previously exported) into an ExcessReturnInputs instance.
    Missing optional fields fall back to defaults used in the UI.
    """
    return ExcessReturnInputs(
        bv_0=json_data.get("bv_0"),
        roe_initial=json_data.get("roe_initial"),
        roe_terminal=json_data.get("roe_terminal"),
        payout_initial=json_data.get("payout_initial"),
        payout_terminal=json_data.get("payout_terminal"),
        rf=json_data.get("rf"),
        beta=json_data.get("beta"),
        erp=json_data.get("erp"),
        crp=json_data.get("crp"),
        g_terminal=json_data.get("g_terminal"),
        years=json_data.get("years"),
        shares_outstanding=json_data.get("shares_outstanding"),
        financial_archetype=json_data.get("financial_archetype", ARCHETYPE_OPTIONS[0]),
    )


SPREAD_OPTIONS: dict[str, float | None] = {
    "0.0% (Estándar / Conservador)": 0.0,
    "+0.5%": 0.005,
    "+1.0%": 0.01,
    "+1.5%": 0.015,
    "+2.0%": 0.02,
    "+2.5%": 0.025,
    "Personalizado": None,
}


def _apply_json_to_session_state(data: dict) -> None:
    """Populate st.session_state widget keys from an exported or flat JSON dict."""
    if not isinstance(data, dict):
        raise ValueError("El archivo JSON debe contener un objeto JSON válido.")

    payload = data["inputs"] if isinstance(data.get("inputs"), dict) else data
    if not isinstance(payload, dict) or not payload:
        raise ValueError("El archivo JSON no contiene parámetros de entrada válidos.")

    if payload.get("company_name") is not None:
        st.session_state["company_name"] = str(payload["company_name"])

    if payload.get("financial_archetype") in ARCHETYPE_RULES:
        st.session_state["financial_archetype"] = payload["financial_archetype"]
        st.session_state["_prev_financial_archetype"] = payload["financial_archetype"]

    float_keys = (
        "bv_0",
        "net_income_initial",
        "payout_initial",
        "rf",
        "beta",
        "erp",
        "crp",
        "g_terminal",
    )
    for key in float_keys:
        if key in payload and payload[key] is not None:
            st.session_state[key] = float(payload[key])

    # Fallback: if net_income_initial wasn't provided, derive it from roe_initial * bv_0
    if "net_income_initial" not in payload and payload.get("roe_initial") is not None and payload.get("bv_0") is not None:
        st.session_state["net_income_initial"] = float(payload["roe_initial"]) * float(payload["bv_0"])

    if "shares_outstanding" in payload:
        st.session_state["shares_outstanding"] = (
            float(payload["shares_outstanding"]) if payload["shares_outstanding"] is not None else 0.0
        )

    if "years" in payload and payload["years"] is not None:
        st.session_state["years"] = int(payload["years"])

    if payload.get("valuation_date"):
        raw_date = payload["valuation_date"]
        if isinstance(raw_date, str):
            st.session_state["valuation_date"] = date.fromisoformat(raw_date[:10])
        elif isinstance(raw_date, date):
            st.session_state["valuation_date"] = raw_date

    # Restore Spread Terminal selection (or infer it from roe_terminal for older JSONs)
    if payload.get("spread_terminal_choice") in SPREAD_OPTIONS:
        st.session_state["spread_terminal_choice"] = payload["spread_terminal_choice"]
        if payload.get("spread_terminal_custom") is not None:
            st.session_state["spread_terminal_custom"] = float(payload["spread_terminal_custom"])
    elif payload.get("roe_terminal") is not None:
        rf_val = float(payload.get("rf", st.session_state.get("rf", 4.9)))
        beta_val = float(payload.get("beta", st.session_state.get("beta", 1.1)))
        erp_val = float(payload.get("erp", st.session_state.get("erp", 4.5)))
        crp_val = float(payload.get("crp", st.session_state.get("crp", 0.0)))
        ke_val = (rf_val / 100.0) + (beta_val * (erp_val / 100.0)) + (crp_val / 100.0)
        inferred_spread = float(payload["roe_terminal"]) - ke_val

        matched_label = next(
            (lbl for lbl, val in SPREAD_OPTIONS.items() if val is not None and abs(inferred_spread - val) < 1e-4),
            None,
        )
        if matched_label is not None:
            st.session_state["spread_terminal_choice"] = matched_label
        else:
            st.session_state["spread_terminal_choice"] = "Personalizado"
            st.session_state["spread_terminal_custom"] = round(inferred_spread * 100.0, 2)


def main():
    """Entry point for the Streamlit app.
    All UI logic lives here so that ``app.py`` can simply call ``dashboard_excess_return.main()``.
    """
    # ---------------------------------------------------------------------------
    # Page configuration
    # ---------------------------------------------------------------------------
    st.set_page_config(page_title="Modelo de Exceso de Retorno", layout="wide")
    st.title("Valoración por Exceso de Retorno (Bancos / Financieras)")

    # ---------------------------------------------------------------------------
    # Sidebar – input parameters (with sensible defaults) and JSON I/O
    # ---------------------------------------------------------------------------
    st.sidebar.header("🗂️ Carga / Guarda JSON")
    uploaded_file = st.sidebar.file_uploader(
        "Cargar JSON de empresa valorada", type=["json"], help="Carga un archivo .json previamente exportado para rellenar los parámetros."
    )
    if uploaded_file is not None:
        file_id = getattr(uploaded_file, "file_id", f"{uploaded_file.name}:{uploaded_file.size}")
        try:
            if st.session_state.get("_loaded_json_id") != file_id:
                data = json.load(uploaded_file)
                _apply_json_to_session_state(data)
                st.session_state["_loaded_json_id"] = file_id
            st.sidebar.success("Archivo JSON cargado correctamente.")
        except Exception as exc:
            st.sidebar.error(f"Error al leer JSON: {exc}")
    else:
        st.session_state.pop("_loaded_json_id", None)

    # Helper to fetch a value from session_state if present, otherwise default
    def _state(key, default):
        return st.session_state.get(key, default)

    # Nombre de la compañía a valorar (texto libre)
    company_name = st.sidebar.text_input(
        "Nombre de la compañía",
        value=_state("company_name", ""),
        placeholder="Ej. Nu Holdings",
        key="company_name",
    )
    financial_archetype = st.sidebar.selectbox(
        "Tipo de Entidad Financiera",
        options=ARCHETYPE_OPTIONS,
        index=0,
        key="financial_archetype",
    )
    # Usamos el nombre como "preset" solo para cargar valores por defecto.
    # Si el usuario deja el campo vacío, tomamos el preset "Nu" por defecto.
    preset = company_name if company_name else "Nu Holdings (NU - 10 años)"


    # Default values for the chosen preset
    if preset.startswith("Nu"):
        default_bv = 8500.0
        default_pay_init = 0.0
        default_rf = 4.90
        default_beta = 1.10
        default_erp = 4.50
        default_crp = 2.00
        default_g_term = 3.00
        default_years = 10
    else:
        default_bv = 12000.0
        default_pay_init = 0.60
        default_rf = 4.90
        default_beta = 1.15
        default_erp = 4.50
        default_crp = 0.00
        default_g_term = 3.00
        default_years = 5

    bv_0 = st.sidebar.number_input(
        "Patrimonio Contable Inicial (BV₀, $M)",
        min_value=1.0,
        value=_state("bv_0", default_bv),
        step=100.0,
        key="bv_0",
    )

    # ---------------------------------------------------------------
    # Net Income inicial – user can type the amount directly
    # ---------------------------------------------------------------
    net_income_initial = st.sidebar.number_input(
        "Utilidad Neta Inicial (NI₀, $M)",
        min_value=0.0,
        value=_state("net_income_initial", 0.0),
        step=50.0,
        key="net_income_initial",
    )
    # Fecha de elaboración de la valoración
    valuation_date = st.sidebar.date_input(
        "Fecha de elaboración de la valoración",
        value=_state("valuation_date", date.today()),
        key="valuation_date",
    )

    # ROE inicial se calcula automáticamente a partir de NI₀ / BV₀
    roe_initial_calc = net_income_initial / bv_0 if bv_0 != 0 else 0.0
    st.sidebar.metric("ROE Inicial calculado", f"{roe_initial_calc:.2%}")
    st.session_state["roe_initial"] = roe_initial_calc

    pay_init = st.sidebar.slider(
        "Payout Inicial (decimal)",
        min_value=0.0,
        max_value=1.0,
        value=_state("payout_initial", default_pay_init),
        step=0.01,
        key="payout_initial",
    )
    years = st.sidebar.slider(
        "Horizonte Explícito (años)",
        min_value=3,
        max_value=15,
        value=_state("years", default_years),
        key="years",
    )

    st.sidebar.subheader("Costo de Capital (Kₑ) y Perpetuidad")
    rf = st.sidebar.number_input(
        "Risk Free Rate Rᶠ (%)", min_value=0.0, max_value=25.0, value=_state("rf", default_rf), step=0.1, key="rf",
    )
    beta = st.sidebar.number_input(
        "Beta", min_value=0.1, max_value=4.0, value=_state("beta", default_beta), step=0.05, key="beta",
    )
    erp = st.sidebar.number_input(
        "ERP (%)", min_value=0.0, max_value=15.0, value=_state("erp", default_erp), step=0.1, key="erp",
    )
    crp = st.sidebar.number_input(
        "Country Risk Premium CRP (%)", min_value=0.0, max_value=20.0, value=_state("crp", default_crp), step=0.1, key="crp",
    )
    ke_calc = (rf / 100.0) + (beta * (erp / 100.0)) + (crp / 100.0)
    st.sidebar.metric("Costo del Equity (Kₑ) calculado", f"{ke_calc:.2%}")

    g_term = st.sidebar.number_input(
        "Crecimiento Terminal g (%)", min_value=0.0, max_value=10.0, value=_state("g_terminal", default_g_term), step=0.1, key="g_terminal",
    )
    g_term_dec = g_term / 100.0

    # ---------------------------------------------------------------
    # Spread Terminal -> ROE Terminal = Ke + Spread Terminal
    # ---------------------------------------------------------------
    archetype_rule = ARCHETYPE_RULES[financial_archetype]
    if st.session_state.get("_prev_financial_archetype") != financial_archetype:
        if st.session_state.get("spread_terminal_choice") != "Personalizado":
            default_spread = archetype_rule["default_spread"]
            matched_spread_label = next(
                (lbl for lbl, val in SPREAD_OPTIONS.items() if val is not None and abs(val - default_spread) < 1e-6),
                None,
            )
            if matched_spread_label is not None:
                st.session_state["spread_terminal_choice"] = matched_spread_label
        st.session_state["_prev_financial_archetype"] = financial_archetype

    spread_choice = st.sidebar.selectbox(
        "Spread Terminal (ROE_term - Kₑ)",
        options=list(SPREAD_OPTIONS.keys()),
        index=0,
        key="spread_terminal_choice",
        help="Por defecto es 0.0% (conservador: ROE terminal = Kₑ). Seleccione un spread positivo si espera ventaja competitiva sostenible.",
    )
    if SPREAD_OPTIONS[spread_choice] is None:
        spread_pct = st.sidebar.number_input(
            "Spread Terminal personalizado (%)",
            min_value=-5.0,
            max_value=15.0,
            value=_state("spread_terminal_custom", 0.0),
            step=0.25,
            key="spread_terminal_custom",
        )
        spread_term = spread_pct / 100.0
    else:
        spread_term = SPREAD_OPTIONS[spread_choice]

    roe_term = ke_calc + spread_term
    st.sidebar.metric(
        "ROE Terminal calculado",
        f"{roe_term:.2%}",
        delta=f"{spread_term:+.2%} vs Kₑ",
    )
    st.session_state["roe_terminal"] = roe_term

    # Payout terminal calculado automáticamente: 1 - (g_terminal / roe_terminal)
    if roe_term <= 0.0:
        st.sidebar.error(
            f"⚠️ ROE Terminal ({roe_term:.2%}) ≤ 0%. No es posible calcular un Payout Terminal sostenible; se fija en 0.00%."
        )
        pay_term_calc = 0.0
    else:
        pay_term_raw = 1.0 - (g_term_dec / roe_term)
        if roe_term <= g_term_dec:
            st.sidebar.warning(
                f"⚠️ ROE Terminal ({roe_term:.2%}) ≤ g terminal ({g_term_dec:.2%}). "
                f"El Payout resultante ({pay_term_raw:.2%}) es ≤ 0%; se ajusta a 0.00%."
            )
            pay_term_calc = 0.0
        elif pay_term_raw < 0.0 or pay_term_raw > 1.0:
            st.sidebar.warning(
                f"⚠️ Payout Terminal calculado ({pay_term_raw:.2%}) fuera del rango razonable [0%, 100%]; "
                "se acota automáticamente."
            )
            pay_term_calc = max(0.0, min(1.0, pay_term_raw))
        else:
            pay_term_calc = pay_term_raw

    st.sidebar.metric(
        "Payout Terminal calculado",
        f"{pay_term_calc:.2%}",
        help="Calculado automáticamente como 1 - (g_terminal / ROE_terminal).",
    )
    st.session_state["payout_terminal"] = pay_term_calc

    shares = st.sidebar.number_input(
        "Acciones en Circulación (opcional, millones)", min_value=0.0, value=_state("shares_outstanding", 0.0), step=10.0, key="shares_outstanding",
    )

    # Advertencias prudenciales por arquetipo debajo de los inputs
    if spread_term > archetype_rule["max_spread"] + 1e-9:
        st.sidebar.warning(
            f"⚠️ El Spread Terminal efectivo ({spread_term:+.2%}) supera el máximo recomendado "
            f"({archetype_rule['max_spread']:+.2%}) para {financial_archetype}."
        )
    if pay_term_calc > archetype_rule["max_payout"] + 1e-9:
        st.sidebar.warning(
            f"⚠️ El Payout Terminal resultante ({pay_term_calc:.2%}) supera el techo prudencial "
            f"({archetype_rule['max_payout']:.0%}) para {financial_archetype} "
            f"(límite absoluto del sistema: {HARD_CAP_PAYOUT:.0%})."
        )

    # ---------------------------------------------------------------------------
    # Botón de ejecución
    # ---------------------------------------------------------------------------
    if st.sidebar.button("Run valuation"):
        try:
            inputs = ExcessReturnInputs(
                bv_0=bv_0,
                roe_initial=roe_initial_calc,
                roe_terminal=roe_term,
                payout_initial=pay_init,
                payout_terminal=pay_term_calc,
                rf=rf / 100.0,
                beta=beta,
                erp=erp / 100.0,
                crp=crp / 100.0,
                g_terminal=g_term_dec,
                years=years,
                shares_outstanding=shares if shares > 0 else None,
                financial_archetype=financial_archetype,
            )
            result = calculate_excess_return_valuation(inputs)
        except ValueError as exc:
            st.error(str(exc))
            return
        # ---------------------------------------------------
        # 1️⃣ Pestañas de visualización
        # ---------------------------------------------------
        tab_summary, tab_detail, tab_charts, tab_method, tab_terminal, tab_ke = st.tabs(
            ["Resumen", "FCFE", "Gráficos", "Cálculo detallado", "Valor Terminal", "Ke"]
        )

        # ---- Resumen ----
        with tab_summary:
            display_company = company_name.strip() if company_name.strip() else "Caso Base (Nu Holdings)"
            st.subheader(f"Resumen Ejecutivo · {display_company}")
            st.caption(
                f"Fecha de valoración: {valuation_date.strftime('%Y-%m-%d')} · "
                f"Horizonte explícito: {years} años · {result['regime']} · {financial_archetype}"
            )
            for warn_msg in result.get("warnings", []):
                st.warning(warn_msg)

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Valor Patrimonio ($M)", f"${result['equity_value']:,.1f}")
            c2.metric("P/BV Implícito", f"{result['implied_pbv']:.2f}x" if result["implied_pbv"] is not None else "N/A")
            c3.metric("Costo Patrimonio (Kₑ)", f"{result['ke']:.2%}")
            if result["value_per_share"] is not None:
                c4.metric("Valor por Acción ($)", f"${result['value_per_share']:.2f}")
            else:
                c4.metric("VP Exceso + VT ($M)", f"${result['pv_excess_sum'] + result['pv_tv']:,.1f}")

            st.markdown("---")
            col_bridge, col_assumptions = st.columns(2)

            eq_val = result["equity_value"]
            pct_bv0 = (inputs.bv_0 / eq_val) if eq_val else 0.0
            pct_pv_ex = (result["pv_excess_sum"] / eq_val) if eq_val else 0.0
            pct_pv_tv = (result["pv_tv"] / eq_val) if eq_val else 0.0

            with col_bridge:
                st.markdown("**Composición del Valor del Patrimonio**")
                bridge_md = f"""
| Componente | Monto ($M) | % del Total |
|------------|------------|-------------|
| Patrimonio Contable Inicial ($BV_0$) | ${inputs.bv_0:,.1f} | {pct_bv0:.1%} |
| VP Excesos de Retorno (Años 1–{inputs.years}) | ${result['pv_excess_sum']:,.1f} | {pct_pv_ex:.1%} |
| VP Valor Terminal ($PV_{{TV}}$) | ${result['pv_tv']:,.1f} | {pct_pv_tv:.1%} |
| **Valor Total del Patrimonio** | **${eq_val:,.1f}** | **100.0%** |
"""
                st.markdown(bridge_md)

            with col_assumptions:
                st.markdown("**Supuestos Clave del Modelo**")
                assumptions_md = f"""
| Parámetro | Valor |
|-----------|-------|
| Tipo de Entidad | {financial_archetype} |
| ROE (Inicial → Terminal) | {inputs.roe_initial:.2%} → {inputs.roe_terminal:.2%} |
| Payout (Inicial → Terminal) | {inputs.payout_initial:.2%} → {inputs.payout_terminal:.2%} |
| Costo del Patrimonio ($K_e$) | {result['ke']:.2%} |
| Crecimiento Terminal ($g$) | {inputs.g_terminal:.2%} |
| Spread Terminal ($ROE_{{\\text{{term}}}} - K_e$) | {inputs.roe_terminal - result['ke']:+.2%} |
"""
                st.markdown(assumptions_md)

            st.markdown("---")
            st.markdown("**Comparativa por Spread Terminal ($ROE_{\\text{term}} = K_e + \\text{Spread}$)**")
            st.caption(
                "Transparencia entre el escenario conservador (Spread = 0.0%, sin exceso de retorno a perpetuidad) "
                "y escenarios con ventaja competitiva sostenible (★ indica el escenario elegido)."
            )
            spread_comp_df = _build_spread_comparison_df(inputs, result["ke"], spread_term)
            st.dataframe(spread_comp_df, hide_index=True, width="stretch")

            # Botón para exportar resultados a JSON
            export_dict = {
                "inputs": {
                    "company_name": company_name,
                    "financial_archetype": financial_archetype,
                    "valuation_date": valuation_date.isoformat(),
                    "bv_0": bv_0,
                    "net_income_initial": net_income_initial,
                    "roe_initial": roe_initial_calc,
                    "roe_terminal": roe_term,
                    "payout_initial": pay_init,
                    "payout_terminal": pay_term_calc,
                    "rf": rf,
                    "beta": beta,
                    "erp": erp,
                    "crp": crp,
                    "g_terminal": g_term,
                    "spread_terminal_choice": spread_choice,
                    "spread_terminal_custom": spread_term * 100.0,
                    "years": years,
                    "shares_outstanding": shares if shares > 0 else None,
                },
                "result": {
                    **{k: v for k, v in result.items() if k != "schedule"},
                    "schedule": result["schedule"].to_dict(orient="records"),
                },
            }
            json_bytes = json.dumps(export_dict, indent=2, default=str).encode("utf-8")
            st.download_button(
                label="📥 Exportar a JSON",
                data=json_bytes,
                file_name="excess_return_valuation.json",
                mime="application/json",
            )

        # ---- FCFE ----
        with tab_detail:
            st.subheader("Proyección de FCFE y Exceso de Retorno (Año a Año)")
            st.caption(
                "En entidades financieras, el Flujo de Caja Libre al Accionista (FCFE) equivale a las "
                "utilidades distribuidas: **FCFE = Utilidad Neta × Payout**, mientras que el monto retenido "
                "incrementa el patrimonio contable (BV) del año siguiente."
            )

            df_fcfe = result["schedule"].copy()
            df_fcfe["FCFE"] = df_fcfe["Utilidad_Neta"] * df_fcfe["Payout"]

            # Métricas rápidas de la proyección
            f1, f2, f3 = st.columns(3)
            f1.metric("Utilidad Neta Acumulada ($M)", f"${df_fcfe['Utilidad_Neta'].sum():,.1f}")
            f2.metric("FCFE Acumulado ($M)", f"${df_fcfe['FCFE'].sum():,.1f}")
            f3.metric("VP Exceso de Retorno ($M)", f"${result['pv_excess_sum']:,.1f}")

            df_display = df_fcfe[
                [
                    "Año",
                    "BV_Inicial",
                    "ROE",
                    "Utilidad_Neta",
                    "Payout",
                    "FCFE",
                    "Cargo_Capital",
                    "Exceso_Retorno",
                    "Factor_Descuento",
                    "VP_Exceso",
                    "BV_Final",
                ]
            ].rename(
                columns={
                    "BV_Inicial": "BV Inicial ($M)",
                    "Utilidad_Neta": "Utilidad Neta ($M)",
                    "FCFE": "FCFE ($M)",
                    "Cargo_Capital": "Cargo Capital ($M)",
                    "Exceso_Retorno": "Exceso Retorno ($M)",
                    "Factor_Descuento": "Factor Desc.",
                    "VP_Exceso": "VP Exceso ($M)",
                    "BV_Final": "BV Final ($M)",
                }
            )

            styled = df_display.style.format(
                {
                    "Año": "{:.0f}",
                    "BV Inicial ($M)": "{:,.2f}",
                    "ROE": "{:.2%}",
                    "Utilidad Neta ($M)": "{:,.2f}",
                    "Payout": "{:.2%}",
                    "FCFE ($M)": "{:,.2f}",
                    "Cargo Capital ($M)": "{:,.2f}",
                    "Exceso Retorno ($M)": "{:,.2f}",
                    "Factor Desc.": "{:.4f}",
                    "VP Exceso ($M)": "{:,.2f}",
                    "BV Final ($M)": "{:,.2f}",
                }
            )
            st.dataframe(styled, hide_index=True, width="stretch")

            csv_bytes = df_display.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Descargar tabla FCFE (CSV)",
                data=csv_bytes,
                file_name="fcfe_excess_return_schedule.csv",
                mime="text/csv",
            )


        # ---- Gráficos ----
        with tab_charts:
            st.subheader("Trayectoria de ROE y Exceso de Retorno")
            chart_df = (
                result["schedule"]
                .set_index("Año")[["ROE", "Utilidad_Neta", "VP_Exceso"]]
                .rename(columns={"Utilidad_Neta": "NI", "VP_Exceso": "PV_Exceso"})
            )
            st.line_chart(chart_df[["ROE"]])
            st.bar_chart(chart_df[["NI", "PV_Exceso"]])

        # ---- Cálculo detallado ----
        with tab_method:
            st.subheader("Cálculo detallado del Modelo de Exceso de Retorno")
            st.caption(
                "El valor del patrimonio equivale al patrimonio contable inicial más el valor presente "
                "de los excesos de retorno futuros (la utilidad neta que supera el costo de oportunidad del capital)."
            )
            st.latex(
                r"\text{Equity Value} = BV_0 + \sum_{t=1}^{N} \frac{\text{Exceso}_t}{(1 + K_e)^t} + \frac{TV_N}{(1 + K_e)^N}"
            )

            first = result["schedule"].iloc[0]
            last = result["schedule"].iloc[-1]
            ni_0 = inputs.bv_0 * inputs.roe_initial
            bv_n = last["BV_Final"]
            ni_n_plus_1 = bv_n * inputs.roe_terminal
            capital_charge_n_plus_1 = bv_n * result["ke"]
            excess_n_plus_1 = ni_n_plus_1 - capital_charge_n_plus_1
            tv = result["tv_at_n"]
            pv_tv = result["pv_tv"]
            pv_excess_sum = result["pv_excess_sum"]
            equity_val = result["equity_value"]

            # Resumen visual de los 3 componentes
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("1. Patrimonio Inicial (BV₀)", f"${inputs.bv_0:,.2f}M")
            m2.metric(f"2. VP Excesos (1–{inputs.years})", f"${pv_excess_sum:,.2f}M")
            m3.metric("3. VP Valor Terminal", f"${pv_tv:,.2f}M")
            m4.metric("Valor del Patrimonio", f"${equity_val:,.2f}M")

            st.markdown("---")

            # Paso 1
            st.markdown("#### Paso 1 · Punto de partida ($t = 0$)")
            st.markdown(
                "Se parte del patrimonio contable actual ($BV_0$), la utilidad neta inicial ($NI_0$) "
                "y el costo del patrimonio ($K_e$) calculado en la pestaña **Ke**."
            )
            paso1_md = rf"""
| Concepto | Fórmula | Valor |
|----------|---------|-------|
| Patrimonio contable inicial ($BV_0$) | Dato de entrada | ${inputs.bv_0:,.2f}M |
| Utilidad neta inicial ($NI_0$) | Dato de entrada | ${ni_0:,.2f}M |
| ROE inicial ($ROE_0$) | $NI_0 / BV_0 = {ni_0:,.2f} / {inputs.bv_0:,.2f} = {inputs.roe_initial * 100:.2f}\%$ | {inputs.roe_initial:.2%} |
| Costo del Equity ($K_e$) | $R_f + (\beta \times ERP) + CRP$ | {result['ke']:.2%} |
"""
            st.markdown(paso1_md)

            # Paso 2
            st.markdown(f"#### Paso 2 · Convergencia de ROE y Payout (Año 1 a Año {inputs.years})")
            st.markdown(
                "Durante el horizonte explícito, el **ROE** y la tasa de reparto (**Payout**) "
                "convergen linealmente desde sus niveles iniciales hacia los valores de madurez (*terminales*). "
                "La fracción retenida ($1 - \\text{Payout}$) reinvierte utilidades y hace crecer el patrimonio ($BV_t$)."
            )
            paso2_md = f"""
| Variable | Año 1 | Año {inputs.years} (Terminal) |
|----------|-------|--------------------------|
| ROE proyectado | {first["ROE"]:.2%} | {last["ROE"]:.2%} |
| Tasa de reparto (Payout) | {first["Payout"]:.2%} | {last["Payout"]:.2%} |
| Tasa de retención ($1 - \\text{{Payout}}$) | {1.0 - first["Payout"]:.2%} | {1.0 - last["Payout"]:.2%} |
"""
            st.markdown(paso2_md)

            # Paso 3
            st.markdown("#### Paso 3 · Ejemplo del Exceso de Retorno (Año 1)")
            st.markdown(
                "Cada año se compara la utilidad neta generada con el **cargo de capital** mínimo exigido "
                "por los accionistas ($BV_{t-1} \\times K_e$). La diferencia es el exceso de retorno, que luego se descuenta a valor presente."
            )
            paso3_md = rf"""
| Paso | Concepto | Fórmula / Sustitución | Resultado |
|------|----------|------------------------|-----------|
| 1 | Utilidad neta Año 1 ($NI_1$) | $BV_0 \times ROE_1 = {inputs.bv_0:,.2f} \times {first['ROE'] * 100:.2f}\%$ | ${first['Utilidad_Neta']:,.2f}M |
| 2 | Cargo de capital Año 1 | $BV_0 \times K_e = {inputs.bv_0:,.2f} \times {result['ke'] * 100:.2f}\%$ | ${first['Cargo_Capital']:,.2f}M |
| 3 | **Exceso de retorno Año 1** | $NI_1 - \text{{Cargo de capital}}$ | **${first['Exceso_Retorno']:,.2f}M** |
| 4 | Factor de descuento ($t = 1$) | $(1 + {result['ke'] * 100:.2f}\%)^{{-1}}$ | {first['Factor_Descuento']:.4f} |
| 5 | **VP del exceso Año 1** | $\text{{Exceso}}_1 \times \text{{Factor}}$ | **${first['VP_Exceso']:,.2f}M** |
"""
            st.markdown(paso3_md)
            st.info(
                f"Al repetir este cálculo para los **{inputs.years} años** del horizonte explícito "
                f"(ver tabla completa en la pestaña **Detalle**), la suma de los valores presentes es **${pv_excess_sum:,.2f}M**."
            )

            # Paso 4
            st.markdown(f"#### Paso 4 · Valor Terminal (perpetuidad desde Año {inputs.years + 1})")
            st.markdown(
                "Al finalizar el horizonte explícito, se estima el valor de los excesos de retorno a perpetuidad "
                rf"suponiendo que la compañía mantiene $ROE_{{\text{{terminal}}}} = {inputs.roe_terminal * 100:.2f}\%$ y crece a tasa $g = {inputs.g_terminal * 100:.2f}\%$."
            )
            paso4_md = f"""
| Paso | Concepto | Fórmula / Sustitución | Resultado |
|------|----------|------------------------|-----------|
| 1 | Patrimonio final ($BV_{{{inputs.years}}}$) | Patrimonio al cierre del año {inputs.years} | ${bv_n:,.2f}M |
| 2 | Utilidad esperada ($NI_{{{inputs.years + 1}}}$) | $BV_{{{inputs.years}}} \\times ROE_{{\\text{{terminal}}}}$ | ${ni_n_plus_1:,.2f}M |
| 3 | Cargo de capital | $BV_{{{inputs.years}}} \\times K_e$ | ${capital_charge_n_plus_1:,.2f}M |
| 4 | Exceso terminal ($\\text{{Exceso}}_{{{inputs.years + 1}}}$) | $NI_{{{inputs.years + 1}}} - \\text{{Cargo de capital}}$ | ${excess_n_plus_1:,.2f}M |
| 5 | Valor Terminal ($TV_{{{inputs.years}}}$) | $\\text{{Exceso}}_{{{inputs.years + 1}}} / (K_e - g)$ | ${tv:,.2f}M |
| 6 | **VP del Valor Terminal ($PV_{{TV}}$)** | $TV_{{{inputs.years}}} \\times (1 + K_e)^{{-{inputs.years}}}$ | **${pv_tv:,.2f}M** |
"""
            st.markdown(paso4_md)

            # Paso 5
            st.markdown("#### Paso 5 · Consolidación del Valor del Patrimonio")
            pct_bv = (inputs.bv_0 / equity_val) if equity_val else 0.0
            pct_pv_ex = (pv_excess_sum / equity_val) if equity_val else 0.0
            pct_pv_tv = (pv_tv / equity_val) if equity_val else 0.0
            val_per_share_str = (
                f"${result['value_per_share']:,.2f}"
                if result["value_per_share"] is not None
                else "N/A (no se ingresaron acciones)"
            )
            pbv_str = f"{result['implied_pbv']:.2f}x" if result["implied_pbv"] is not None else "N/A"

            paso5_md = f"""
| Componente | Valor ($M) | Participación (%) |
|------------|------------|-------------------|
| Patrimonio contable inicial ($BV_0$) | ${inputs.bv_0:,.2f} | {pct_bv:.1%} |
| Suma VP excesos de retorno ($t = 1 \\dots {inputs.years}$) | ${pv_excess_sum:,.2f} | {pct_pv_ex:.1%} |
| VP del Valor Terminal ($PV_{{TV}}$) | ${pv_tv:,.2f} | {pct_pv_tv:.1%} |
| **Valor total del Patrimonio (Equity Value)** | **${equity_val:,.2f}** | **100.0%** |
"""
            st.markdown(paso5_md)
            st.markdown(
                f"- **Múltiplo P/BV implícito:** {pbv_str}\n"
                f"- **Valor por acción:** {val_per_share_str}\n\n"
                "**Referencia:** Aswath Damodaran, *Investment Valuation*, capítulo *\"Excess Return Model\"*."
            )

        # ---- Valor Terminal ----
        with tab_terminal:
            st.subheader("Cálculo del Valor Terminal (Perpetuidad)")
            st.caption(
                f"Al finalizar el horizonte explícito (Año {inputs.years}), se asume que la compañía alcanza su madurez "
                f"con un ROE estable ($ROE_{{\\text{{terminal}}}}$) y crece a perpetuidad a una tasa constante $g < K_e$."
            )
            st.latex(
                r"TV_N = \frac{\text{Exceso}_{N+1}}{K_e - g} = \frac{BV_N \times (ROE_{\text{terminal}} - K_e)}{K_e - g} \qquad;\qquad PV_{TV} = \frac{TV_N}{(1 + K_e)^N}"
            )

            spread_term = inputs.roe_terminal - result["ke"]
            cap_rate = result["ke"] - inputs.g_terminal
            discount_factor_n = (1.0 + result["ke"]) ** (-inputs.years)
            weight_tv = (pv_tv / equity_val) if equity_val else 0.0

            t1, t2, t3, t4 = st.columns(4)
            t1.metric(f"Exceso Año {inputs.years + 1}", f"${excess_n_plus_1:,.2f}M")
            t2.metric(f"Valor Terminal (Año {inputs.years})", f"${tv:,.2f}M")
            t3.metric("VP Valor Terminal (PV_TV)", f"${pv_tv:,.2f}M")
            t4.metric("Peso en Equity Value", f"{weight_tv:.1%}")

            st.markdown("---")

            term_params_md = f"""
**Parámetros de entrada del Valor Terminal**

| Parámetro | Símbolo | Valor (%) | Valor (decimal / $M) |
|-----------|---------|-----------|----------------------|
| Patrimonio al cierre del horizonte | $BV_{{{inputs.years}}}$ | — | ${bv_n:,.2f}M |
| ROE objetivo en madurez | $ROE_{{\\text{{terminal}}}}$ | {inputs.roe_terminal:.2%} | {inputs.roe_terminal:.4f} |
| Costo del Equity | $K_e$ | {result['ke']:.2%} | {result['ke']:.4f} |
| Crecimiento a perpetuidad | $g$ | {inputs.g_terminal:.2%} | {inputs.g_terminal:.4f} |
| **Spread de rentabilidad terminal** | $ROE_{{\\text{{terminal}}}} - K_e$ | **{spread_term:+.2%}** | **{spread_term:+.4f}** |
"""
            st.markdown(term_params_md)

            term_steps_md = f"""
**Detalle paso a paso**

| Paso | Concepto | Fórmula / Sustitución | Resultado |
|------|----------|------------------------|-----------|
| 1 | Patrimonio final del horizonte | $BV_{{{inputs.years}}}$ (último `BV_Final`) | ${bv_n:,.2f}M |
| 2 | Utilidad neta esperada (Año {inputs.years + 1}) | $BV_{{{inputs.years}}} \\times ROE_{{\\text{{terminal}}}} = {bv_n:,.2f} \\times {inputs.roe_terminal:.2%}$ | ${ni_n_plus_1:,.2f}M |
| 3 | Cargo de capital (Año {inputs.years + 1}) | $BV_{{{inputs.years}}} \\times K_e = {bv_n:,.2f} \\times {result['ke']:.2%}$ | ${capital_charge_n_plus_1:,.2f}M |
| 4 | **Exceso de retorno terminal** | $NI_{{{inputs.years + 1}}} - \\text{{Cargo}} = {ni_n_plus_1:,.2f} - {capital_charge_n_plus_1:,.2f}$ | **${excess_n_plus_1:,.2f}M** |
| 5 | Tasa de capitalización | $K_e - g = {result['ke']:.2%} - {inputs.g_terminal:.2%}$ | {cap_rate:.2%} ({cap_rate:.4f}) |
| 6 | **Valor Terminal en Año {inputs.years} ($TV_{{{inputs.years}}}$)** | $\\text{{Exceso}}_{{{inputs.years + 1}}} / (K_e - g) = {excess_n_plus_1:,.2f} / {cap_rate:.4f}$ | **${tv:,.2f}M** |
| 7 | Factor de descuento ($t = {inputs.years}$) | $(1 + {result['ke']:.2%})^{{-{inputs.years}}}$ | {discount_factor_n:.4f} |
| 8 | **VP del Valor Terminal ($PV_{{TV}}$)** | $TV_{{{inputs.years}}} \\times {discount_factor_n:.4f}$ | **${pv_tv:,.2f}M** |
"""
            st.markdown(term_steps_md)

            if spread_term > 0:
                st.info(
                    f"Como $ROE_{{\\text{{terminal}}}}$ ({inputs.roe_terminal:.2%}) > $K_e$ ({result['ke']:.2%}), "
                    f"la compañía sigue generando valor económico a perpetuidad ($TV_{{{inputs.years}}} > 0$), "
                    f"aportando el **{weight_tv:.1%}** del Valor Total del Patrimonio."
                )
            elif spread_term < 0:
                st.warning(
                    f"Como $ROE_{{\\text{{terminal}}}}$ ({inputs.roe_terminal:.2%}) < $K_e$ ({result['ke']:.2%}), "
                    f"el exceso de retorno terminal es negativo ($TV_{{{inputs.years}}} < 0$), lo que reduce el valor del patrimonio."
                )
            else:
                st.info(
                    f"Como $ROE_{{\\text{{terminal}}}}$ = $K_e$ ({result['ke']:.2%}), el exceso de retorno a perpetuidad es cero ($TV_{{{inputs.years}}} = 0$)."
                )

        # ---- Ke (Costo del Equity) ----
        with tab_ke:
            st.subheader("Cálculo del Costo del Equity (Kₑ)")
            st.latex(r"K_e = R_f + (\beta \times ERP) + CRP")

            beta_erp = inputs.beta * inputs.erp
            rf_plus_beta_erp = inputs.rf + beta_erp

            st.metric("Costo del Equity (Kₑ)", f"{result['ke']:.2%}")

            ke_params_md = f"""
**Parámetros de entrada**

| Parámetro | Símbolo | Valor (%) | Valor (decimal) |
|-----------|---------|-----------|-----------------|
| Tasa libre de riesgo | $R_f$ | {inputs.rf:.2%} | {inputs.rf:.4f} |
| Beta del sector / compañía | $\\beta$ | — | {inputs.beta:.2f} |
| Prima de riesgo de mercado | $ERP$ | {inputs.erp:.2%} | {inputs.erp:.4f} |
| Prima de riesgo país | $CRP$ | {inputs.crp:.2%} | {inputs.crp:.4f} |
"""
            st.markdown(ke_params_md)

            ke_steps_md = f"""
**Detalle paso a paso**

| Paso | Concepto | Fórmula / Sustitución | Resultado (%) | Resultado (decimal) |
|------|----------|------------------------|---------------|---------------------|
| 1 | Tasa libre de riesgo | $R_f$ | {inputs.rf:.2%} | {inputs.rf:.4f} |
| 2 | Prima de riesgo sistémico | $\\beta \\times ERP = {inputs.beta:.2f} \\times {inputs.erp:.2%}$ | {beta_erp:.2%} | {beta_erp:.4f} |
| 3 | CAPM base | $R_f + (\\beta \\times ERP) = {inputs.rf:.2%} + {beta_erp:.2%}$ | {rf_plus_beta_erp:.2%} | {rf_plus_beta_erp:.4f} |
| 4 | Prima de riesgo país | $CRP$ | {inputs.crp:.2%} | {inputs.crp:.4f} |
| 5 | **Costo del Equity ($K_e$)** | $R_f + (\\beta \\times ERP) + CRP = {rf_plus_beta_erp:.2%} + {inputs.crp:.2%}$ | **{result['ke']:.2%}** | **{result['ke']:.4f}** |
"""
            st.markdown(ke_steps_md)

    else:
        st.info("Configure los parámetros en la barra lateral y haga clic en **Run valuation** para ejecutar el modelo.")


if __name__ == "__main__":
    main()