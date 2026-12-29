# ⚡ EnergyPulse AI — Commercial Building Energy Optimization System

**Domain:** Sustainability / Energy Management  
**Problem Statement:** #16 — AI-Based Commercial Building Energy Optimization System

## Overview
EnergyPulse AI is a multi-agent capstone prototype built with **Python** and **Streamlit**. It monitors commercial building energy logs, detects low-occupancy waste anomalies, recommends grounded HVAC and lighting optimizations, simulates kWh / INR / CO₂ savings, and enforces human-in-the-loop approval for critical zones.

## Agent Architecture
![EnergyPulse AI Architecture](assets/architecture.png)
`User -> EnergyCoordinator -> MonitoringAgent -> HVACOptimizationAgent -> SimulationValidationAgent -> Streamlit UI`

- **MonitoringAgent (`agents/monitoring_agent.py`):** Scans energy data, calculates z-scores, and flags low-occupancy/high-load anomalies.
- **HVACOptimizationAgent (`agents/hvac_agent.py`):** Maps anomalies to grounded efficiency rules and optionally calls Groq (`openai/gpt-oss-20b`) for an executive summary.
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

## Live Demo
Try the deployed app on Streamlit Community Cloud: https://energypulse-ai-capstone-7vavwrss9qsqck2fyqypyy.streamlit.app/

## Architecture & Optimization Modes
- **Multi-Agent Workflow:** Monitoring & anomaly detection, `HVACOptimizationAgent`, validation guardrails, and workflow trace/memory in Streamlit.
- **LLM + Grounded Rules:** Uses Groq (`openai/gpt-oss-20b`) with `max_tokens=1024` for executive recommendations, paired with ASHRAE/operational guidelines.
- **Deterministic Fallback:** Automatically falls back to the rule engine if `GROQ_API_KEY` is unset or a request/response fails, logging the exception to stdout.
- **Voice chat:** In the Ask EnergyPulse AI tab, use the microphone in the chat box to record a question. Groq Whisper transcribes it in the selected app language, and the grounded response includes a browser-native listen/stop control. Voice transcription requires `GROQ_API_KEY`; recorded audio is sent to Groq, while spoken playback uses the browser's available speech voices.

## Setup & Deployment
1. Copy `.env.example` to `.env` and set `GROQ_API_KEY`.
2. Install dependencies: `pip install -r requirements.txt`
3. Run locally: `streamlit run app.py`
4. On Streamlit Community Cloud, add `GROQ_API_KEY` under **App settings → Secrets** (never commit `.env`).
5. Allow microphone access when prompted. Recording requires HTTPS or localhost; spoken playback uses the browser/device's available voices.

## Human-in-the-Loop Review
- Flags lab zones and `HIGH` severity anomalies for Facility Manager approval before execution, with Approve and Reject/Defer controls persisting in session state.

## Architecture & Guardrails

```mermaid
flowchart LR
    A[CSV / Stress Preset] --> B[Monitoring Agent]
    B --> C[Optimization Agent: Groq + ASHRAE Rules]
    C --> D[Validation & HITL Gate]
    D --> E[Audit Trail, CSV & Markdown Brief]
    C -. fallback .-> F[Deterministic Rule Engine]
```

## Predicted vs. measured savings
- The Validation & Human Review tab accepts separate baseline and post-action CSVs using the same required schema as the main upload.
- Results compare average daily kWh overall and by zone; positive observed change means lower post-action use. This is a before/after comparison, not proof of causality.
- Saving a comparison stores aggregate results, zone breakdowns, reviewer, and note in `data/savings_history.sqlite3`; raw meter readings are not copied to the database.
- The SQLite history is local to this app instance. Use a hosted database for durable shared history when deploying to an environment with ephemeral local storage.
