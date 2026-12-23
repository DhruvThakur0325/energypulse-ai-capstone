# ⚡ EnergyPulse AI — Commercial Building Energy Optimization System

**Domain:** Sustainability / Energy Management  
**Problem Statement:** #16 — AI-Based Commercial Building Energy Optimization System

## Overview
EnergyPulse AI is a multi-agent capstone prototype built with **Python** and **Streamlit**. It monitors commercial building energy logs, detects low-occupancy waste anomalies, recommends grounded HVAC and lighting optimizations, simulates kWh / INR / CO₂ savings, and enforces human-in-the-loop approval for critical zones.

## Agent Architecture
![EnergyPulse AI Architecture](assets/architecture.png)
`User -> EnergyCoordinator -> MonitoringAgent -> HVACOptimizationAgent -> SimulationValidationAgent -> Streamlit UI`

- **MonitoringAgent (`agents/monitoring_agent.py`):** Scans energy data, calculates z-scores, and flags low-occupancy/high-load anomalies.
- **HVACOptimizationAgent (`agents/hvac_agent.py`):** Maps anomalies to grounded efficiency rules and optionally calls Groq (`llama-3.1-8b-instant`) for an executive summary.
- **SimulationValidationAgent (`agents/simulation_agent.py`):** Calculates energy, cost (₹), and CO₂ savings, then runs safety/guardrail validation checks.

## Quick Start
```bash
pip install -r requirements.txt
cp .env.example .env   # Optional: add your GROQ_API_KEY for live LLM summaries
streamlit run app.py
```

## Test Scenarios
See `tests/test_cases.md` for 5 realistic test scenarios covering normal usage, alternative thresholds, invalid inputs, zero-anomaly states, and human-in-the-loop escalation.

## Known Limitations & Future Enhancements
- Uses a synthetic 7-day dataset by default (custom CSV upload is supported).
- Future scope: Live IoT/BMS sensor ingestion via MQTT, weather API integration, and automated forecasting models.

## Repository
https://github.com/DhruvThakur0325/energypulse-ai-capstone