
import streamlit as st

# Page configuration
st.set_page_config(
    page_title="LCOS Model | SERTS Assignment",
    page_icon="⚡",
    layout="wide"
)

# Title
st.title("SERTS Assignment")

st.subheader(
    "A techno-economic comparison of lithium-ion batteries, "
    "pumped hydro and hydrogen storage based on the "
    "Levelized Cost of Storage."
)

st.divider()

# Sidebar navigation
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

# Page content
if page == "Overview":
    st.header("Overview")

elif page == "Input Parameters":
    st.header("Input Parameters")

elif page == "Storage Duration":
    st.header("Storage Duration")

elif page == "Utilization Rate":
    st.header("Utilization Rate")

elif page == "Sensitivity Analysis":
    st.header("Sensitivity Analysis")

elif page == "Grid Simulation":
    st.header("Grid Simulation")

elif page == "Methodology & Sources":
    st.header("Methodology & Sources")
