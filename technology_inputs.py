import streamlit as st
from copy import deepcopy


# ==========================================
# 1. SCIENTIFIC REFERENCE
# ==========================================

SOURCE = "https://doi.org/10.1016/j.est.2026.122230"


# ==========================================
# 2. LITERATURE BASELINE
# Aduama et al. (2026), Tables 12 and 13
# ==========================================

BASELINE = {

    "Lithium-ion": {
        "capex_power": 245.0,
        "capex_energy": 179.0,
        "opex_fixed": 8.0,
        "opex_variable": 0.3,
        "efficiency": 86.0,
        "dod": 80.0,
        "lifetime": 15.0
    },

    "Pumped Hydro": {
        "capex_power": 1706.0,
        "capex_energy": 169.0,
        "opex_fixed": 15.9,
        "opex_variable": 0.0,
        "efficiency": 80.0,
        "dod": 90.0,
        "lifetime": 40.0
    },

    "Hydrogen": {
        "capex_power": 1883.0,
        "capex_energy": 294.0,
        "opex_fixed": 20.0,
        "opex_variable": 2.0,
        "efficiency": 35.0,
        "dod": 95.0,
        "lifetime": 20.0
    }
}


# ==========================================
# 3. PARAMETER DEFINITIONS AND UNITS
# ==========================================

PARAMETERS = {
    "capex_power": "Power CAPEX ($/kW)",
    "capex_energy": "Energy CAPEX ($/kWh)",
    "opex_fixed": "Fixed OPEX ($/kW/year)",
    "opex_variable": "Variable OPEX ($/MWh)",
    "efficiency": "Round-trip efficiency (%)",
    "dod": "Depth of discharge (%)",
    "lifetime": "Calendar lifetime (years)"
}


# ==========================================
# 4. SESSION STATE
# ==========================================

def initialize_parameters():

    if "technology_parameters" not in st.session_state:

        st.session_state["technology_parameters"] = deepcopy(
            BASELINE
        )


def update_parameter(technology, parameter, widget_key):

    st.session_state["technology_parameters"][technology][
        parameter
    ] = st.session_state[widget_key]


def reset_parameters():

    st.session_state["technology_parameters"] = deepcopy(
        BASELINE
    )

    for technology, parameters in BASELINE.items():

        for parameter, value in parameters.items():

            widget_key = f"input_{technology}_{parameter}"

            st.session_state[widget_key] = value


# ==========================================
# 5. STREAMLIT USER INTERFACE
# ==========================================

def show_technology_inputs():

    initialize_parameters()

    st.header("Input Parameters")

    st.subheader("Technology-specific parameters")

    st.info(
        "The preliminary default parameters are based on "
        "Aduama et al. (2026), Tables 12 and 13. "
        "All parameters can be modified for scenario "
        "and sensitivity analysis."
    )

    st.caption(
        "Reference: "
        f"[Aduama et al. (2026) – Original publication]({SOURCE}) "
        "| Tables 12 and 13"
    )

    st.button(
        "Reset to literature values",
        on_click=reset_parameters
    )

    st.divider()


    # ======================================
    # TABLE HEADERS
    # ======================================

    columns = st.columns([2.4, 1.5, 1.5, 1.5])

    columns[0].markdown("**Parameter**")
    columns[1].markdown("**Lithium-ion**")
    columns[2].markdown("**Pumped Hydro**")
    columns[3].markdown("**Hydrogen**")


    # ======================================
    # EDITABLE PARAMETER ROWS
    # ======================================

    for parameter, label in PARAMETERS.items():

        columns = st.columns([2.4, 1.5, 1.5, 1.5])

        columns[0].write(label)

        for index, technology in enumerate(BASELINE):

            widget_key = f"input_{technology}_{parameter}"

            if widget_key not in st.session_state:

                st.session_state[widget_key] = (
                    st.session_state["technology_parameters"]
                    [technology][parameter]
                )

            min_value = 0.0
            max_value = None

            if parameter in ["efficiency", "dod"]:

                min_value = 0.01
                max_value = 100.0

            if parameter == "lifetime":

                min_value = 1.0

            with columns[index + 1]:

                st.number_input(
                    label=f"{technology}: {label}",
                    min_value=min_value,
                    max_value=max_value,
                    step=1.0 if parameter == "lifetime" else 0.1,
                    format="%.2f",
                    key=widget_key,
                    label_visibility="collapsed",
                    help=(
                        f"Literature baseline: "
                        f"{BASELINE[technology][parameter]}"
                    ),
                    on_change=update_parameter,
                    args=(technology, parameter, widget_key)
                )

    st.divider()


    # ======================================
    # DATA QUALITY AND LIMITATIONS
    # ======================================

    with st.expander("Data quality and limitations"):

        st.markdown("""
        - The reference dataset is preliminary.
        - Energy CAPEX estimates refer to projected 2025 costs.
        - Monetary values retain their original USD units.
        - Pumped hydro variable O&M costs are neglected.
        - Hydrogen storage configuration requires
          further validation.
        - Costs are not yet harmonized to a common
          real-euro price year.
        - Modified parameters represent user-defined scenarios,
          not original literature values.
        """)


    # ======================================
    # MODIFIED PARAMETERS
    # ======================================

    modified = sum(
        st.session_state["technology_parameters"][tech][param]
        != BASELINE[tech][param]
        for tech in BASELINE
        for param in PARAMETERS
    )

    st.caption(
        f"{modified} parameters modified from literature baseline."
    )
