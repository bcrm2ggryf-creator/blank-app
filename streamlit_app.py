
import streamlit as st
from technology_inputs import show_technology_inputs


# ==========================================
# 1. PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="LCOS Model | SERTS Assignment",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# 2. TITLE AND SUBTITLE
# ==========================================

st.title("SERTS Assignment")

st.subheader(
    "A techno-economic comparison of lithium-ion batteries, "
    "pumped hydro and hydrogen storage based on the "
    "Levelized Cost of Storage."
)

st.divider()


# ==========================================
# 3. SIDEBAR AND NAVIGATION
# ==========================================

st.sidebar.title("LCOS Model")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Input Parameters",
        "Storage Duration",
        "Utilization Rate",
        "Sensitivity Analysis",
        "Grid Simulation",
        "Methodology & Sources"
    ]
)

st.sidebar.divider()


# ==========================================
# 4. OVERVIEW
# ==========================================

if page == "Overview":

    st.header("Overview")


# ==========================================
# 5. INPUT PARAMETERS
# ==========================================

elif page == "Input Parameters":

    show_technology_inputs()


# ==========================================
# 6. STORAGE DURATION
# ==========================================

elif page == "Storage Duration":

    st.header("Storage Duration")


# ==========================================
# 7. UTILIZATION RATE
# ==========================================

elif page == "Utilization Rate":

    st.header("Utilization Rate")


# ==========================================
# 8. SENSITIVITY ANALYSIS
# ==========================================

elif page == "Sensitivity Analysis":

    st.header("Sensitivity Analysis")


# ==========================================
# 9. GRID SIMULATION
# ==========================================

elif page == "Grid Simulation":

    st.header("Grid Simulation")


# ==========================================
# 10. METHODOLOGY AND SOURCES
# ==========================================

elif page == "Methodology & Sources":

    st.header("Methodology & Sources")
