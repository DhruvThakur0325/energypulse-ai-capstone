# Test Scenarios — EnergyPulse AI (Problem Statement #16)

1. **Normal Use Case (Default Building Dataset)**
   - **Input:** `data/building_energy_logs.csv`, Occupancy threshold `20%`, HVAC cut `25%`, Lighting cut `40%`.
   - **Expected:** Coordinator runs all 3 agents, detects injected low-occupancy waste in Floor 2, Floor 3, and Floor 4, outputs kWh / ₹ / kg CO₂ savings, and passes all 3 validation checks.

2. **Alternative Scenario (Stricter Occupancy Threshold)**
   - **Input:** Occupancy threshold increased to `35%`, HVAC cut `15%`.
   - **Expected:** Higher anomaly count flagged; lower HVAC savings ratio reflected accurately in KPIs and charts.

3. **Missing / Invalid CSV Columns**
   - **Input:** Upload a CSV missing `occupancy_pct` or `hvac_kwh`.
   - **Expected:** `load_energy_data()` raises a clear `ValueError` caught by the Streamlit UI without crashing.

4. **Zero-Anomaly Scenario**
   - **Input:** Dataset with balanced load and low occupancy threshold (`5%`).
   - **Expected:** `simulate_savings()` safely returns `0.0` for all metrics; UI displays a clean success banner.

5. **High-Risk / Human-in-the-Loop Escalation (Lab Zone)**
   - **Input:** Anomaly detected in `Floor 3 - Labs` or any `HIGH` severity event.
   - **Expected:** Validation agent flags `requires_human_approval = True` and prompts the Facility Manager to Approve or Defer before execution.
