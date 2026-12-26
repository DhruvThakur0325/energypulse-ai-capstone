"""Occupancy Analysis & HVAC/Lighting Optimization Agent."""
import os
from tools.energy_tools import retrieve_efficiency_guidelines


class HVACOptimizationAgent:
    role = "Occupancy & HVAC Optimization Agent"

    def _call_llm_optional(self, prompt: str) -> str | None:
        """Calls Groq if GROQ_API_KEY is set; otherwise returns None for deterministic fallback."""
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        if not api_key:
            return None
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            resp = client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a concise commercial building energy engineer. "
                            "Give 2-3 bullet recommendations grounded in the provided data only."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=1024,
            )
            content = (resp.choices[0].message.content or "").strip()
            return content or None
        except Exception as exc:
            print(f"[HVACOptimizationAgent] Groq fallback: {type(exc).__name__}: {exc}")
            return None

    def run(self, monitoring_output: dict, force_fallback: bool = False) -> dict:
        anomalies = monitoring_output["anomalies_df"]
        recommendations = []

        for zone, group in anomalies.groupby("zone"):
            guidelines = retrieve_efficiency_guidelines(zone)
            avg_occ = round(float(group["occupancy_pct"].mean()), 1)
            avg_kwh = round(float(group["total_kwh"].mean()), 2)
            requires_approval = ("Lab" in zone) or (group["severity"] == "HIGH").any()

            action = (
                f"Raise HVAC setpoint by +2.5°C and dim lighting by 40% during "
                f"{len(group)} detected low-occupancy/high-load hours."
            )
            recommendations.append({
                "zone": zone,
                "anomaly_hours": len(group),
                "avg_occupancy_pct": avg_occ,
                "avg_total_kwh": avg_kwh,
                "recommended_action": action,
                "guidelines_applied": guidelines,
                "requires_human_approval": bool(requires_approval),
            })

        llm_summary = None
        if recommendations:
            summary_prompt = (
                f"Building total kWh: {monitoring_output['total_kwh']}, "
                f"Anomalies: {monitoring_output['anomaly_count']}, "
                f"Worst zone: {monitoring_output['worst_zone']}. "
                f"Zone issues: {[(r['zone'], r['anomaly_hours'], r['avg_occupancy_pct']) for r in recommendations]}"
            )
            llm_summary = None if force_fallback else self._call_llm_optional(summary_prompt)

        return {
            "agent": self.role,
            "recommendations": recommendations,
            "llm_executive_note": llm_summary,
            "mode": "Groq LLM + Grounded Rules" if llm_summary else "Deterministic Rule Engine (Set GROQ_API_KEY for LLM)",
        }
