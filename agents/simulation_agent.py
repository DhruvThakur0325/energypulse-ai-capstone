"""Energy Savings Simulation & Validation Agent."""
from tools.energy_tools import simulate_savings


class SimulationValidationAgent:
    role = "Savings Simulation & Validation Agent"

    def run(
        self,
        monitoring_output: dict,
        optimization_output: dict,
        hvac_reduction_pct: float = 0.25,
        lighting_reduction_pct: float = 0.40,
    ) -> dict:
        anomalies = monitoring_output["anomalies_df"]
        savings = simulate_savings(
            anomalies,
            hvac_reduction_pct=hvac_reduction_pct,
            lighting_reduction_pct=lighting_reduction_pct,
        )

        # Guardrail & Validation Checks
        checks = []
        checks.append({
            "check": "Positive Savings Sanity Check",
            "passed": savings["kwh_saved"] >= 0,
            "detail": f"Estimated {savings['kwh_saved']} kWh saved.",
        })
        checks.append({
            "check": "No Unapproved Critical Zone Shutdown",
            "passed": all(
                r["requires_human_approval"]
                for r in optimization_output["recommendations"]
                if "Lab" in r["zone"]
            ),
            "detail": "Lab zones flagged for Facility Manager sign-off.",
        })
        checks.append({
            "check": "Grounded Guideline Reference Present",
            "passed": all(
                len(r["guidelines_applied"]) > 0
                for r in optimization_output["recommendations"]
            ),
            "detail": "Every recommendation cites ASHRAE/operational policy.",
        })

        all_passed = all(c["passed"] for c in checks)
        return {
            "agent": self.role,
            "savings": savings,
            "validation_checks": checks,
            "validation_status": "PASSED" if all_passed else "REVIEW_REQUIRED",
            "human_approval_required": any(
                r["requires_human_approval"] for r in optimization_output["recommendations"]
            ),
        }
