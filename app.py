"""EnergyPulse AI - Streamlit UI for Problem Statement #16."""
import streamlit as st
import pandas as pd
from dotenv import load_dotenv
from tools.energy_tools import load_energy_data
from agents.coordinator import EnergyCoordinator

load_dotenv()

st.set_page_config(
    page_title="EnergyPulse AI | Building Energy Optimization",
    page_icon="⚡",
    layout="wide",
)

# Initialize session state memory
if "approval_history" not in st.session_state:
    st.session_state.approval_history = []

st.title("⚡ EnergyPulse AI")
st.caption("Agentic AI Commercial Building Energy Optimization System (Problem Statement #16)")

with st.sidebar:
    st.header("Simulation Controls")
    uploaded_file = st.file_uploader("Upload Energy CSV (Optional)", type=["csv"])
    occ_threshold = st.slider("Low-Occupancy Threshold (%)", 5, 40, 20, step=5)
    hvac_cut = st.slider("HVAC Reduction Target (%)", 10, 45, 25, step=5) / 100.0
    light_cut = st.slider("Lighting Reduction Target (%)", 15, 60, 40, step=5) / 100.0
    run_btn = st.button("🚀 Run Multi-Agent Workflow", type="primary", use_container_width=True)

# Load Data
try:
    if uploaded_file is not None:
        df = load_energy_data(uploaded_file)
    else:
        df = load_energy_data("data/building_energy_logs.csv")
except Exception as e:
    st.error(f"Data Validation Error: {e}")
    st.stop()

coordinator = EnergyCoordinator()

if run_btn or "last_result" not in st.session_state:
    st.session_state.last_result = coordinator.run_workflow(
        df,
        occ_threshold=occ_threshold,
        hvac_reduction_pct=hvac_cut,
        lighting_reduction_pct=light_cut,
    )

res = st.session_state.last_result
mon = res["monitoring"]
opt = res["optimization"]
sim = res["simulation"]
sav = sim["savings"]

# KPI Metrics Row
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Energy (7 Days)", f"{mon['total_kwh']:,.1f} kWh")
col2.metric("Detected Anomalies", f"{mon['anomaly_count']} hrs", f"{mon['high_severity_count']} HIGH")
col3.metric("Estimated Savings", f"₹{sav['inr_saved']:,.0f}", f"{sav['kwh_saved']} kWh")
col4.metric("Carbon Reduction", f"{sav['co2_kg_saved']:,.1f} kg CO₂", f"~₹{sav['monthly_projected_inr']:,.0f}/mo")

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Energy & Anomalies",
    "🤖 Agent Recommendations",
    "✅ Validation & Human Review",
    "🧠 Workflow Trace & Memory"
])

with tab1:
    st.subheader("Hourly Energy Consumption vs. Occupancy")
    hourly = df.groupby("timestamp")[["total_kwh", "hvac_kwh", "lighting_kwh"]].sum()
    st.line_chart(hourly)

    st.subheader("Detected Waste Anomalies")
    anomalies_df = mon["anomalies_df"]
    if anomalies_df.empty:
        st.success("No energy anomalies detected with the current threshold.")
    else:
        st.dataframe(
            anomalies_df[["timestamp", "zone", "occupancy_pct", "total_kwh", "z_score", "severity"]].head(25),
            use_container_width=True,
        )

with tab2:
    st.info(f"**Optimization Mode:** {opt['mode']}")
    if opt["llm_executive_note"]:
        st.markdown("**LLM Executive Summary:**")
        st.write(opt["llm_executive_note"])

    st.subheader("Zone-Level Optimization Plans")
    for idx, rec in enumerate(opt["recommendations"]):
        with st.expander(f"🏢 {rec['zone']} — {rec['anomaly_hours']} anomaly hrs (Avg Occ: {rec['avg_occupancy_pct']}%)", expanded=True):
            st.write(f"**Action:** {rec['recommended_action']}")
            st.write(f"**Avg Load During Anomaly:** {rec['avg_total_kwh']} kWh")
            st.write("**Grounded Guidelines Applied:**")
            for g in rec["guidelines_applied"]:
                st.markdown(f"- {g}")
            if rec["requires_human_approval"]:
                st.warning("Human-in-the-Loop Required: Critical zone or HIGH severity anomaly.")

with tab3:
    st.subheader("Automated Guardrail & Validation Checks")
    for chk in sim["validation_checks"]:
        icon = "✅" if chk["passed"] else "⚠️"
        st.markdown(f"{icon} **{chk['check']}** — {chk['detail']}")

    st.divider()
    st.subheader("Facility Manager Approval Checkpoint")
    if sim["human_approval_required"]:
        st.warning("One or more recommendations require manual sign-off before execution.")
        c1, c2 = st.columns(2)
        if c1.button("Approve Recommended Changes", use_container_width=True):
            st.session_state.approval_history.append({
                "status": "APPROVED",
                "kwh_saved": sav["kwh_saved"],
                "inr_saved": sav["inr_saved"],
                "anomalies": mon["anomaly_count"],
            })
            st.success("Action plan approved and logged to session memory.")
        if c2.button("Reject / Defer to Engineering Team", use_container_width=True):
            st.session_state.approval_history.append({
                "status": "DEFERRED",
                "kwh_saved": 0.0,
                "inr_saved": 0.0,
                "anomalies": mon["anomaly_count"],
            })
            st.error("Plan deferred for manual engineering inspection.")
    else:
        st.success("All recommended actions are low-risk and ready for deployment.")

with tab4:
    st.subheader("Multi-Agent Execution Trace")
    for step in res["execution_trace"]:
        st.code(step)

    st.subheader("Session Approval Memory")
    if st.session_state.approval_history:
        st.dataframe(pd.DataFrame(st.session_state.approval_history), use_container_width=True)
    else:
        st.caption("No approval decisions recorded yet in this session.")
