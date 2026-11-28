# app.py
# ----------------------------------------------------------
# Single entry point for the Streamlit Excess Return Model application.
# ----------------------------------------------------------

import streamlit as st

# Import the dashboard's `main` function. The dashboard module already
# contains all UI logic (sidebar, tabs, JSON I/O, methodology, etc.).
from dashboard_excess_return import main as dashboard_main


def main() -> None:
    """Run the Streamlit app.

    All heavy‑lifting is delegated to ``dashboard_excess_return.main`` which
    builds the full interface. Keeping a thin wrapper makes it easy to add
    additional pages or future extensions.
    """
    # Optional: you could set a different page config here, but the dashboard
    # already calls ``st.set_page_config``. We keep this call for completeness.
    st.set_page_config(page_title="Excess Return Valuation", layout="wide")
    dashboard_main()


if __name__ == "__main__":
    # When executed via ``python -m streamlit run app.py`` Streamlit will call
    # this file directly, which in turn runs the dashboard.
    main()
