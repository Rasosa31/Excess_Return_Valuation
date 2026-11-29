# dashboard_excess_return.py
# ----------------------------------------------------------
# Streamlit dashboard for Excess Return Model valuation (Damodaran)
# ----------------------------------------------------------

import json
import streamlit as st
from datetime import date
from excess_return_model import ExcessReturnInputs, calculate_excess_return_valuation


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
    )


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
        try:
            data = json.load(uploaded_file)
            # Store loaded values in session_state so UI widgets can read them
            for key, value in data.items():
                st.session_state[key] = value
            st.sidebar.success("Archivo JSON cargado correctamente.")
        except Exception as exc:
            st.sidebar.error(f"Error al leer JSON: {exc}")

    # Nombre de la compañía a valorar (texto libre)
    company_name = st.sidebar.text_input(
        "Nombre de la compañía",
        value="",
        placeholder="Ej. Nu Holdings",
    )
    # Usamos el nombre como "preset" solo para cargar valores por defecto.
    # Si el usuario deja el campo vacío, tomamos el preset "Nu" por defecto.
    preset = company_name if company_name else "Nu Holdings (NU - 10 años)"


    # Default values for the chosen preset
    if preset.startswith("Nu"):
        default_bv = 8500.0
        default_roe_term = 0.16
        default_pay_init = 0.0
        default_pay_term = 0.50
        default_rf = 4.90
        default_beta = 1.10
        default_erp = 4.50
        default_crp = 2.00
        default_g_term = 3.00
        default_years = 10
    else:
        default_bv = 12000.0
        default_roe_term = 0.11
        default_pay_init = 0.60
        default_pay_term = 0.72
        default_rf = 4.90
        default_beta = 1.15
        default_erp = 4.50
        default_crp = 0.00
        default_g_term = 3.00
        default_years = 5

    # Helper to fetch a value from session_state if present, otherwise default
    def _state(key, default):
        return st.session_state.get(key, default)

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
    valuation_date = st.sidebar.date_input("Fecha de elaboración de la valoración", value=date.today())
    st.session_state["valuation_date"] = valuation_date

    # ROE inicial se calcula automáticamente a partir de NI₀ / BV₀
    roe_initial_calc = net_income_initial / bv_0 if bv_0 != 0 else 0.0
    st.sidebar.metric("ROE Inicial calculado", f"{roe_initial_calc:.2%}")
    # Guardar el valor calculado en session_state para que sea usado por el modelo
    st.session_state["roe_initial"] = roe_initial_calc

    roe_term = st.sidebar.slider(
        "ROE Terminal (decimal)",
        min_value=0.0,
        max_value=1.0,
        value=_state("roe_terminal", default_roe_term),
        step=0.01,
        key="roe_terminal",
    )

    pay_init = st.sidebar.slider(
        "Payout Inicial (decimal)",
        min_value=0.0,
        max_value=1.0,
        value=_state("payout_initial", default_pay_init),
        step=0.01,
        key="payout_initial",
    )
    pay_term = st.sidebar.slider(
        "Payout Terminal (decimal)",
        min_value=0.0,
        max_value=1.0,
        value=_state("payout_terminal", default_pay_term),
        step=0.01,
        key="payout_terminal",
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
    g_term = st.sidebar.number_input(
        "Crecimiento Terminal g (%)", min_value=0.0, max_value=10.0, value=_state("g_terminal", default_g_term), step=0.1, key="g_terminal",
    )
    shares = st.sidebar.number_input(
        "Acciones en Circulación (opcional, millones)", min_value=0.0, value=_state("shares_outstanding", 0.0), step=10.0, key="shares_outstanding",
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
                payout_terminal=pay_term,
                rf=rf / 100.0,
                beta=beta,
                erp=erp / 100.0,
                crp=crp / 100.0,
                g_terminal=g_term / 100.0,
                years=years,
                shares_outstanding=shares if shares > 0 else None,
            )
            result = calculate_excess_return_valuation(inputs)
        except ValueError as exc:
            st.error(str(exc))
            return
        # ---------------------------------------------------
        # 1️⃣ Pestañas de visualización
        # ---------------------------------------------------
        tab_summary, tab_detail, tab_charts, tab_method, tab_terminal = st.tabs(["Resumen", "Detalle", "Gráficos", "Metodología Numérica", "Valor Terminal"])

        # ---- Resumen ----
        with tab_summary:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Valor Patrimonio ($M)", f"${result['equity_value']:,.1f}")
            c2.metric("P/BV Implícito", f"{result['implied_pbv']:.2f}x")
            c3.metric("Costo Patrimonio (Kₑ)", f"{result['ke']:.2%}")
            if result["value_per_share"] is not None:
                c4.metric("Valor por Acción ($)", f"${result['value_per_share']:.2f}")
            else:
                c4.metric("VP Exceso + VT ($M)", f"${result['pv_excess_sum'] + result['pv_tv']:,.1f}")

            # Botón para exportar resultados a JSON
            export_dict = {
                "inputs": {
                    "bv_0": bv_0,
                    "net_income_initial": net_income_initial,
                    "roe_initial": roe_initial_calc,
                    "roe_terminal": roe_term,
                    "payout_initial": pay_init,
                    "payout_terminal": pay_term,
                    "rf": rf,
                    "beta": beta,
                    "erp": erp,
                    "crp": crp,
                    "g_terminal": g_term,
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

        # ---- Detalle ----
        with tab_detail:
            st.subheader("Proyección Año a Año")
            # Formatear todas las columnas numéricas con separador de miles y 2 decimales
            df_display = result["schedule"].copy()
            # Utilizamos Styler para que Streamlit renderice la tabla ya formateada en HTML
            styled = df_display.style.format("{:,.2f}")
            st.markdown(styled.to_html(), unsafe_allow_html=True)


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

        # ---- Metodología ----
        with tab_method:
            st.subheader("Metodología Numérica")
            # ---------- Cálculos numéricos para mostrar ----------
            # Primer año (t=1) y último año (t=N) de la tabla
            first = result["schedule"].iloc[0]
            last = result["schedule"].iloc[-1]
            # Cálculo del año N+1 (exceso y valor terminal)
            bv_n = last["BV_Final"]
            ni_n_plus_1 = bv_n * inputs.roe_terminal
            excess_n_plus_1 = ni_n_plus_1 - (bv_n * result["ke"])
            tv = excess_n_plus_1 / (result["ke"] - inputs.g_terminal)
            pv_tv = tv * ((1 + result["ke"]) ** (-inputs.years))

            method_md = f"""
**Paso 1 – Datos iniciales**
- BV₀ = {inputs.bv_0:,.2f}
- NI₀ = {inputs.bv_0 * inputs.roe_initial:,.2f}
- ROE₀ = NI₀ / BV₀ = {inputs.roe_initial:.2%}

**Paso 2 – Proyección de ROE y Payout** (año 1 y año N)
- ROE₁ = {first["ROE"]:.2%}, Payout₁ = {first["Payout"]:.2%}
- ROE_N = {last["ROE"]:.2%}, Payout_N = {last["Payout"]:.2%}

**Paso 3 – Cálculo del exceso de retorno** (año 1)
- Exceso₁ = NI₁ - (BV₀ × Kₑ) = {first["Exceso_Retorno"]:,.2f}
- PV(Exceso₁) = {first["VP_Exceso"]:,.2f}

**Paso 4 – Valor terminal**
- NI_{{N+1}} = BV_N × ROE_terminal = {ni_n_plus_1:,.2f}
- Exceso_{{N+1}} = NI_{{N+1}} - (BV_N × Kₑ) = {excess_n_plus_1:,.2f}
- TV = Exceso_{{N+1}} / (Kₑ - g) = {tv:,.2f}
- PV_TV = {pv_tv:,.2f}

**Paso 5 – Valor del capital propio**
- Equity Value = BV₀ + Σ PV(Exceso_t) + PV_TV = {result["equity_value"]:,.2f}
- Valor por acción (si se indica) = {result["value_per_share"] if result["value_per_share"] is not None else "N/A":,.2f}

**Referencias**: Aswath Damodaran, *Investment Valuation*, capítulo "Excess Return Model".
"""
            st.markdown(method_md)
            # ---- Valor Terminal ----
            with tab_terminal:
                st.subheader("Cálculo del Valor Terminal")
                # Parámetros usados (dinámicos)
                param_md = f"""
| Parámetro | Valor |
|-----------|-------|
| **ROE_terminal** | {inputs.roe_terminal:.2%} |
| **K_e** | {result['ke']:.4f} |
| **g_terminal** | {inputs.g_terminal:.2%} |
"""
                st.markdown(param_md)
                # Paso a paso
                step_md = f"""
| Paso | Cálculo | Resultado |
|------|---------|-----------|
| 1 | **BV_N** (último BV_Final) | {last['BV_Final']:.2f} |
| 2 | **NI_(N+1)** = BV_N × ROE_terminal | {ni_n_plus_1:,.2f} |
| 3 | **Cargo de capital** = BV_N × K_e | {last['BV_Final'] * result['ke']:.2f} |
| 4 | **Exceso_(N+1)** = NI_(N+1) - Cargo de capital | {excess_n_plus_1:,.2f} |
| 5 | **TV** = Exceso_(N+1) / (K_e - g) | {tv:,.2f} |
| 6 | **PV_TV** = TV × (1+K_e)^(-years) | {pv_tv:,.2f} |
"""
                st.markdown(step_md)


    else:
        st.info("Configure los parámetros en la barra lateral y haga clic en **Run valuation** para ejecutar el modelo.")


if __name__ == "__main__":
    main()