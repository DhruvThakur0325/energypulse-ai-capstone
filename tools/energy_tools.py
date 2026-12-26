"""Custom tools for EnergyPulse AI (Problem Statement #16)."""
import pandas as pd
import numpy as np

# Indian commercial electricity tariff & CEA grid emission factor defaults
DEFAULT_TARIFF_INR_PER_KWH = 8.50
CO2_KG_PER_KWH = 0.71  # Approximate Indian grid emission factor (kg CO2/kWh)

EFFICIENCY_RULES = [
    "ASHRAE Guideline 36: Raise HVAC cooling setpoint by 2°C-3°C during low occupancy (<20%).",
    "Lighting Policy: Dim or turn off lighting circuits when zone occupancy drops below 15%.",
    "Equipment Policy: Schedule non-essential plug loads off between 21:00 and 07:00.",
    "Human Oversight Rule: Any HVAC change >3°C or Lab-zone shutdown requires Facility Manager approval.",
]


def load_energy_data(csv_path: str = "data/building_energy_logs.csv") -> pd.DataFrame:
    """Load and validate building energy log CSV."""
    df = pd.read_csv(csv_path)
    required_cols = {
        "timestamp", "zone", "occupancy_pct", "outside_temp_c",
        "hvac_setpoint_c", "hvac_kwh", "lighting_kwh", "equipment_kwh", "total_kwh"
    }
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def detect_energy_anomalies(df: pd.DataFrame, occ_threshold: int = 20, z_threshold: float = 1.8) -> pd.DataFrame:
    """Detect high energy consumption anomalies, especially during low occupancy."""
    data = df.copy()
    mean_kwh = data["total_kwh"].mean()
    std_kwh = data["total_kwh"].std() or 1.0
    data["z_score"] = ((data["total_kwh"] - mean_kwh) / std_kwh).round(2)
    data["kwh_per_occ"] = (data["total_kwh"] / data["occupancy_pct"].replace(0, 1)).round(2)

    low_occupancy_high_load = (
        (data["occupancy_pct"] <= occ_threshold)
        & (data["total_kwh"] > mean_kwh * 1.15)
    )
    high_z_score = data["z_score"] >= z_threshold
    data["low_occupancy_threshold_pct"] = occ_threshold
    data["low_occupancy_load_threshold_kwh"] = mean_kwh * 1.15
    data["z_score_threshold"] = z_threshold
    data["is_anomaly"] = low_occupancy_high_load | high_z_score
    data["trigger_reason"] = np.select(
        [
            low_occupancy_high_load & high_z_score,
            low_occupancy_high_load,
            high_z_score,
        ],
        [
            "Low occupancy with high energy use; high z-score",
            "Low occupancy with high energy use",
            "High z-score",
        ],
        default="",
    )
    anomalies = data[data["is_anomaly"]].sort_values("total_kwh", ascending=False).copy()
    anomalies["severity"] = np.where(
        anomalies["total_kwh"] > mean_kwh * 1.8, "HIGH",
        np.where(anomalies["total_kwh"] > mean_kwh * 1.35, "MEDIUM", "LOW")
    )
    return anomalies


def simulate_savings(
    anomalies_df: pd.DataFrame,
    hvac_reduction_pct: float = 0.25,
    lighting_reduction_pct: float = 0.40,
    tariff_inr: float = DEFAULT_TARIFF_INR_PER_KWH,
) -> dict:
    """Estimate kWh, INR cost, and kg CO2 savings from applying optimizations to anomalies."""
    if anomalies_df.empty:
        return {
            "kwh_saved": 0.0,
            "inr_saved": 0.0,
            "co2_kg_saved": 0.0,
            "monthly_projected_inr": 0.0,
        }
    hvac_saved = (anomalies_df["hvac_kwh"] * hvac_reduction_pct).sum()
    lighting_saved = (anomalies_df["lighting_kwh"] * lighting_reduction_pct).sum()
    total_saved_kwh = round(float(hvac_saved + lighting_saved), 2)
    inr_saved = round(total_saved_kwh * tariff_inr, 2)
    co2_kg_saved = round(total_saved_kwh * CO2_KG_PER_KWH, 2)
    # Extrapolate 7-day sample to 30-day month
    monthly_projected_inr = round(inr_saved * (30 / 7), 2)

    return {
        "kwh_saved": total_saved_kwh,
        "inr_saved": inr_saved,
        "co2_kg_saved": co2_kg_saved,
        "monthly_projected_inr": monthly_projected_inr,
    }


def retrieve_efficiency_guidelines(zone: str) -> list[str]:
    """Simple grounded knowledge retrieval for building energy efficiency rules."""
    rules = [EFFICIENCY_RULES[0], EFFICIENCY_RULES[1], EFFICIENCY_RULES[2]]
    if "Lab" in zone:
        rules.append(EFFICIENCY_RULES[3])
    return rules
