# Manual de la Aplicación **Excess Return Valuation**

---

## 1️⃣ Descripción y objetivo de la App

**Nombre:** *Excess Return Valuation* (Valoración por exceso de retorno). 

**Objetivo:**
- Proveer una herramienta interactiva basada en Streamlit para valorar empresas financieras (bancos, aseguradoras, fintechs) usando el **Modelo de Exceso de Retorno** de Aswath Damodaran.
- Permitir al usuario introducir los parámetros clave (patrimonio contable, utilidad neta, costos de capital, etc.) y obtener de forma automática:
  1. Valor presente del exceso de retorno año a año.
  2. Valor terminal (Gordon‑Shapiro adaptado).
  3. **Equity Value** total y, opcionalmente, **valor por acción**.
- Exportar los resultados a JSON y volver a cargarlos para reproducir la valoración.

---

## 2️⃣ Procedimiento del modelo (Excess Return Model)

El modelo sigue los pasos descritos en el libro *Investment Valuation* de Damodaran (capítulo “Excess Return Model”).  La lógica se resume en cinco pasos:

1. **Datos iniciales**
   - `BV₀` (Patrimonio contable inicial). 
   - `NI₀` (Utilidad neta inicial, ingresada por el usuario). 
   - `ROE₀ = NI₀ / BV₀` (calculado automáticamente).

2. **Proyección de ROE y Payout**
   - El **ROE** y el **Payout ratio** se interpolan linealmente desde los valores iniciales (`ROE₀`, `Payout₀`) hasta los valores terminales (`ROE_terminal`, `Payout_terminal`) durante **N** años.

3. **Cálculo del exceso de retorno**
   - Cada año se calcula la utilidad neta proyectada: `NI_t = BV_{t‑1} × ROE_t`.
   - El cargo de capital es `BV_{t‑1} × Ke` donde `Ke = Rf + β·ERP + CRP`.
   - **Exceso_t = NI_t – BV_{t‑1}·Ke**.
   - Se descuenta al presente: `PV_Exceso_t = Exceso_t / (1+Ke)^t`.

4. **Valor terminal**
   - Para el año **N+1** se estima la utilidad usando el ROE terminal: `NI_{N+1} = BV_N × ROE_terminal`.
   - `Exceso_{N+1} = NI_{N+1} – BV_N·Ke`.
   - Valor terminal: `TV = Exceso_{N+1} / (Ke – g_terminal)`.
   - Valor presente del terminal: `PV_TV = TV / (1+Ke)^N`.

5. **Valor del equity**
   - `Equity Value = BV₀ + Σ_{t=1}^{N} PV_Exceso_t + PV_TV`.
   - Si se proporciona el número de acciones, el **valor por acción** es `Equity Value / shares_outstanding`.

Todos los cálculos están implementados en la función `calculate_excess_return_valuation` del módulo `excess_return_model.py`.

---

## 3️⃣ Descripción de cada caja (widget) en la barra lateral

| Widget | Qué se ingresa | Fuente / lógica para el valor | Comentario práctico |
|--------|----------------|------------------------------|--------------------|
| **Nombre de la compañía** (texto libre) | Nombre descriptivo de la empresa a valorar. | Información externa (ej. nombre legal de la compañía). | No afecta el cálculo; sirve solo para identificación. |
| **Patrimonio Contable Inicial (BV₀, $M)** | Valor contable del patrimonio al inicio del horizonte. | Balance general (activo‑pasivo) de la empresa. | Debe expresarse en **millones de dólares** (o la moneda que elijas). |
| **Utilidad Neta Inicial (NI₀, $M)** | Utilidad neta del último año reportado. | Estado de resultados. | Se usa para calcular `ROE₀` automáticamente (`NI₀ / BV₀`). |
| **Spread Terminal / ROE Terminal** | Diferencial sobre $K_e$ (`0.0%` conservador por defecto, `+1.0%`, `+1.5%`, `+2.0%`, `+2.5%` o personalizado). | Calcula automáticamente `ROE_terminal = Kₑ + Spread`. | Evita inconsistencias entre `ROE_terminal`, `Kₑ` y `g`. |
| **Payout Inicial (decimal)** | Proporción de dividendos del primer año (0‑1). | Declaraciones de dividendos actuales. | 0 % si la empresa no paga dividendos. |
| **Payout Terminal (calculado)** | Proporción de dividendos esperada en madurez. | Calculado automáticamente: `1 - (g_terminal / ROE_terminal)`. | Refleja la tasa de reparto sostenible en perpetuidad. |
| **Tasa libre de riesgo (Rf, %)** | Rendimiento de un activo sin riesgo (ej. bonos del tesoro). | Fuente: Bloomberg, Treasury.gov, página del banco central. | Introducir como **porcentaje decimal** (4.90 % → `0.049`). |
| **Beta (β)** | Sensibilidad del stock al mercado. | Calculado por regresión contra un índice (S&P 500, MSCI World). | Si no hay betas locales, usar betas sectoriales. |
| **Prima de riesgo de mercado (ERP, %)** | Diferencial esperado entre el mercado y la tasa libre. | Estudios de mercado (Damodaran, Reuters). | 4.50 % → `0.045`. |
| **Prima de riesgo país (CRP, %)** | Riesgo adicional por operar en un país emergente. | Rating del país, spreads de bonos soberanos. | 0 % para EE. UU., 2 %‑3 % para América Latina típica. |
| **Crecimiento terminal (g, %)** | Crecimiento esperado a perpetuidad después de N años. | PIB de largo plazo, crecimiento del sector. | Debe ser **menor que Ke**; 3 % (`0.03`) es una práctica frecuente. |
| **Horizonte (años, N)** | Número de años de proyección explícita. | Decisión del analista (5‑10 años típico). | Cada año se mostrará en la tabla de la pestaña **FCFE**. |
| **Número de acciones (opcional)** | Cantidad total de acciones en circulación. | Reporte de capitalización (10‑M, 100‑M, …). | Si se deja vacío, solo se mostrará el equity total. |
| **Fecha de elaboración de la valoración** | Fecha en la que se realiza la valoración. | Manual (fecha de hoy). | Se guarda en `session_state` y aparece en el informe. |

> **Tip:** Los valores decimales (ROE, Payout, ERP, CRP, g) deben ingresarse como **0.xx** (por ejemplo, 14 % → `0.14`).  Los valores monetarios se ingresan en **millones**.

---

## 4️⃣ Procedimiento para clonar la App y ejecutarla en una PC

### Requisitos previos
1. **Python 3.12 +** (el proyecto se probó con 3.14, pero 3.12‑3.13 funciona). 
2. **Git** instalado. 
3. Acceso a internet para clonar el repositorio y para instalar dependencias con `pip`.

### Pasos de instalación
```bash
# 1️⃣  Clonar el repositorio
git clone https://github.com/Rasosa31/Excess_Return_Valuation.git
cd Excess_Return_Valuation

# 2️⃣  Crear y activar un entorno virtual (recomendado)
python -m venv .venv
source .venv/bin/activate   # macOS / Linux
# .venv\Scripts\activate   # Windows

# 3️⃣  Instalar dependencias
pip install -r requirements.txt
# Opcional: instalar dependencias de desarrollo (tests, lint, etc.)
# pip install -r requirements-dev.txt

# 4️⃣  Lanzar la aplicación Streamlit
streamlit run app.py
```

### Qué esperar
- Se abrirá una pestaña del navegador en `http://localhost:8501`.
- En la barra lateral tendrás todas las cajas descritas en la sección 3.
- Tras rellenar los parámetros y pulsar **Run valuation**, la app mostrará 6 pestañas:
  - **Resumen:** KPIs principales (`Valor Patrimonio`, `P/BV Implícito`, `Kₑ`, `Valor por Acción`), composición porcentual del valor ($BV_0$, $\text{VP Excesos}$, $PV_{TV}$), supuestos clave, tabla comparativa por **Spread Terminal** (`0.0%` vs `+1.0%`…`+2.5%`) y botón para **exportar a JSON**.
  - **FCFE:** Proyección año a año del Flujo de Caja Libre al Accionista (`FCFE = Utilidad Neta × Payout`), exceso de retorno y valor presente, con métricas acumuladas y descarga a **CSV**.
  - **Gráficos:** Evolución del ROE, utilidad neta y valor presente del exceso de retorno.
  - **Cálculo detallado:** Desarrollo didáctico en 5 pasos con fórmula general en LaTeX, métricas resumen y consolidación del patrimonio.
  - **Valor Terminal:** Desglose de la perpetuidad ($TV_N$ y $PV_{TV}$), spread terminal ($ROE_{\text{terminal}} - K_e$) e interpretación automática.
  - **Ke:** Cálculo paso a paso del Costo del Equity ($K_e = R_f + \beta \cdot ERP + CRP$).

### Actualizar el código
Si deseas incorporar cambios futuros:
```bash
git pull origin main
pip install -r requirements.txt   # solo si agregó dependencias
```

---

## 📌 Conclusión
Este manual cubre el **qué**, **cómo** y **por qué** de la aplicación *Excess Return Valuation*.  Con él podrás:
- Entender la teoría financiera detrás de los cálculos.
- Utilizar la UI de forma correcta, ingresando los parámetros adecuados.
- Replicar la aplicación en cualquier máquina con unos pocos comandos.

¡Éxitos en tus valoraciones! 🚀
