"""Energy Monitoring & Anomaly Detection Agent."""
from tools.energy_tools import detect_energy_anomalies


class MonitoringAgent:
    role = "Energy Monitoring & Anomaly Detection Agent"

    def run(self, df, occ_threshold: int = 20) -> dict:
        anomalies = detect_energy_anomalies(df, occ_threshold=occ_threshold)
        total_kwh = round(float(df["total_kwh"].sum()), 2)
        avg_occ = round(float(df["occupancy_pct"].mean()), 1)
        worst_zone = (
            anomalies["zone"].value_counts().idxmax()
            if not anomalies.empty else "None"
        )
        return {
            "agent": self.role,
            "total_records": len(df),
            "total_kwh": total_kwh,
            "avg_occupancy_pct": avg_occ,
            "anomaly_count": len(anomalies),
            "high_severity_count": int((anomalies["severity"] == "HIGH").sum()) if not anomalies.empty else 0,
            "worst_zone": worst_zone,
            "anomalies_df": anomalies,
        }
