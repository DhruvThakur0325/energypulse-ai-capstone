"""Supervisor / Coordinator Agent orchestrating the multi-agent workflow."""
from agents.monitoring_agent import MonitoringAgent
from agents.hvac_agent import HVACOptimizationAgent
from agents.simulation_agent import SimulationValidationAgent


class EnergyCoordinator:
    def __init__(self):
        self.monitoring = MonitoringAgent()
        self.hvac = HVACOptimizationAgent()
        self.simulation = SimulationValidationAgent()

    def run_workflow(
        self,
        df,
        occ_threshold: int = 20,
        hvac_reduction_pct: float = 0.25,
        lighting_reduction_pct: float = 0.40,
        force_fallback: bool = False,
    ) -> dict:
        trace = []

        # Step 1: Monitor & Detect Anomalies
        mon_out = self.monitoring.run(df, occ_threshold=occ_threshold)
        trace.append(f"1. {self.monitoring.role}: Scanned {mon_out['total_records']} records; found {mon_out['anomaly_count']} anomalies.")

        # Step 2: Optimize HVAC & Lighting
        opt_out = self.hvac.run(mon_out, force_fallback=force_fallback)
        trace.append(f"2. {self.hvac.role}: Generated {len(opt_out['recommendations'])} zone action plans ({opt_out['mode']}).")

        # Step 3: Simulate Savings & Validate Guardrails
        sim_out = self.simulation.run(
            mon_out,
            opt_out,
            hvac_reduction_pct=hvac_reduction_pct,
            lighting_reduction_pct=lighting_reduction_pct,
        )
        trace.append(f"3. {self.simulation.role}: Simulated ₹{sim_out['savings']['inr_saved']} savings; validation {sim_out['validation_status']}.")

        return {
            "monitoring": mon_out,
            "optimization": opt_out,
            "simulation": sim_out,
            "execution_trace": trace,
        }
