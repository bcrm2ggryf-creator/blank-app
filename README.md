# SERTS Assignment — LCOS Model v0.2

Copy all four Python files and requirements.txt to the root of your existing Streamlit GitHub repository. The entrypoint is streamlit_app.py. Commit/push the files together. For local testing: `pip install -r requirements.txt` then `streamlit run streamlit_app.py`.

## Data and reproducibility

Technology defaults: Aduama et al. (2026), DOI 10.1016/j.est.2026.122230, Tables 12–13. Preliminary original USD cost data, not a validated Germany-specific dataset. Grid historical data: Energy-Charts API (Fraunhofer ISE), explicit fetch button and CSV export; data can be revised by provider. If unavailable, upload a complete hourly CSV with timestamp (UTC or offset-aware), demand_mw, renewables_mw. Synthetic demo is not real data. Save the input CSV and scenario JSON with paper results. Default general assumptions are user-defined. See Methodology & Sources for formulas and limitations. No external API key needed for public Energy-Charts endpoints.

## Testing

`python -m unittest test_model.py` runs deterministic model and data tests (no live requests). The live Streamlit deployment and live Energy-Charts request require an external environment.
