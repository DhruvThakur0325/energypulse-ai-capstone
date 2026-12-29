"""EnergyPulse AI - Streamlit UI for Problem Statement #16."""
import logging
import os
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from tools.energy_tools import is_energy_chat_question, load_energy_data
from tools.forecasting import forecast_next_24_hours
from tools.savings_tracker import (
    DEFAULT_DB_PATH,
    compare_savings_periods,
    load_savings_history,
    save_savings_comparison,
)
from tools.voice_agent import transcribe_audio
from agents.coordinator import EnergyCoordinator

load_dotenv()

st.set_page_config(
    page_title="EnergyPulse AI | Building Energy Optimization",
    page_icon="⚡",
    layout="wide",
)

DEFAULT_TARIFF_INR = 8.50
INDIA_CO2_KG_PER_KWH = 0.82
GROQ_MODEL = "openai/gpt-oss-20b"
VOICE_LANGUAGES = {
    "English": ("en", "en-IN"),
    "हिन्दी (Hindi)": ("hi", "hi-IN"),
    "ಕನ್ನಡ (Kannada)": ("kn", "kn-IN"),
    "ગુજરાતી (Gujarati)": ("gu", "gu-IN"),
    "தமிழ் (Tamil)": ("ta", "ta-IN"),
}

VOICE_PLAYER = st.components.v2.component(
    "energypulse_voice_player",
    html='<button type="button"></button>',
    css="""
        button {
            color: var(--st-text-color);
            background: var(--st-secondary-background-color);
            border: 1px solid var(--st-border-color);
            border-radius: 0.5rem;
            padding: 0.35rem 0.7rem;
            font: inherit;
            cursor: pointer;
        }
        button:hover {
            border-color: var(--st-primary-color);
        }
        button:focus-visible {
            outline: 2px solid var(--st-primary-color);
            outline-offset: 2px;
        }
    """,
    js="""\
export default function(component) {
    const { data, parentElement } = component;
    const button = parentElement.querySelector("button");
    if (!button) return;

    const listenLabel = data.listen_label;
    const setLabel = (label) => {
        button.textContent = label;
        button.setAttribute("aria-label", label);
    };
    setLabel(listenLabel);

    let utterance = null;
    button.onclick = () => {
        if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
            setLabel(data.unsupported_label);
            return;
        }

        if (window.speechSynthesis.speaking) {
            window.speechSynthesis.cancel();
            setLabel(listenLabel);
            return;
        }

        utterance = new SpeechSynthesisUtterance(
            String(data.text || "").replace(/[*_`#]/g, "")
        );
        utterance.lang = data.speech_language;
        utterance.onend = () => setLabel(listenLabel);
        utterance.onerror = () => setLabel(listenLabel);
        setLabel(data.stop_label);
        window.speechSynthesis.speak(utterance);
    };

    return () => {
        button.onclick = null;
        if (utterance && window.speechSynthesis && window.speechSynthesis.speaking) {
            window.speechSynthesis.cancel();
        }
    };
}
""",
)

TRANSLATIONS = {
    "English": {
        "subtitle": "Multi-Agent Commercial Building Energy Optimization • Problem Statement #16",
        "pill": "3 Agents Ready • HITL Guardrails Active",
        "sidebar_header": "Simulation Controls",
        "preset_label": "Demo Stress-Test Preset",
        "upload_label": "Upload Energy CSV (Optional)",
        "occ_label": "Low-Occupancy Threshold (%)",
        "hvac_label": "HVAC Reduction Target (%)",
        "light_label": "Lighting Reduction Target (%)",
        "tariff_label": "Electricity Tariff (₹/kWh)",
        "tod_label": "Peak-Hour ToD Multiplier",
        "run_btn": "🚀 Run Multi-Agent Workflow",
        "pipeline_title": "Running Multi-Agent Collaboration Pipeline...",
        "pipeline_done": "Multi-Agent Workflow Complete",
        "mode_label": "Optimization Mode",
        "kpi_energy": "Total Energy (7 Days)",
        "kpi_anomalies": "Detected Anomalies",
        "kpi_savings": "Estimated Savings",
        "kpi_carbon": "Carbon Reduction",
        "recoverable": "recoverable",
        "projected_mo": "projected",
        "tab1": "📊 Energy & Anomalies",
        "tab2": "🤖 Agent Recommendations",
        "tab3": "✅ Validation & Human Review",
        "tab4": "🧠 Workflow Trace & Memory",
        "tab5": "💬 Ask EnergyPulse AI",
        "tab6": "🔮 Forecast & Alerts",
        "live_clock": "Local time",
        "emergency_button": "Emergency help · 112",
        "emergency_help": "India's general emergency number. This is not an electricity-board hotline; clicking opens your device's dialer.",
        "forecast_title": "Next 24 Hours: Energy Forecast & Alerts",
        "forecast_caption": "Projection from this dataset's average usage by hour of day. It is an estimate, not live sensor data.",
        "forecast_energy": "Forecast energy (24h)",
        "forecast_cost": "Forecast cost (24h)",
        "forecast_carbon": "Forecast CO₂ (24h)",
        "forecast_peak": "Peak forecast hour",
        "forecast_chart": "Projected hourly load and historical 90th-percentile benchmark",
        "forecast_hourly_series": "Projected load (kWh/hour)",
        "forecast_alerts": "High-use alerts",
        "forecast_no_alerts": "No forecast hour exceeds the dataset's historical 90th-percentile hourly load.",
        "forecast_benchmark": "Historical 90th-percentile alert threshold",
        "forecast_alert_count": "{count} projected hour(s) exceed the historical 90th-percentile load benchmark.",
        "hourly_title": "Hourly Energy Consumption vs. Occupancy",
        "heatmap_title": "Hour × Zone Anomaly Heatmap",
        "waste_title": "Detected Waste Anomalies",
        "no_anomalies": "No energy anomalies detected with the current preset/threshold.",
        "exec_summary": "LLM Executive Summary:",
        "whatif_title": "Counterfactual 'What-If' Scenario Comparison",
        "zone_plans": "Zone-Level Optimization Plans",
        "guardrail_title": "Automated Guardrail & Validation Checks",
        "approval_title": "Facility Manager Approval Checkpoint",
        "approve_warn": "One or more recommendations require manual sign-off before execution.",
        "approve_btn": "Approve Recommended Changes",
        "defer_btn": "Reject / Defer to Engineering Team",
        "approved_msg": "Action plan approved and logged to audit trail.",
        "deferred_msg": "Plan deferred for manual engineering inspection.",
        "low_risk_msg": "All recommended actions are low-risk and ready for deployment.",
        "download_csv": "⬇️ Download Approved Action Report (CSV)",
        "download_md": "📄 Download Shift Handoff Brief (Markdown)",
        "trace_title": "Multi-Agent Execution Trace",
        "memory_title": "Audit-Grade Approval Trail",
        "no_memory": "No approval decisions recorded yet in this session.",
        "chat_title": "Ask EnergyPulse AI (Telemetry-Grounded Copilot)",
        "chat_caption": "Answers are grounded in your latest multi-agent run, ToD tariff, and HITL guardrails.",
        "voice_caption": "Use the microphone in the message box to ask by voice. Audio is sent to Groq for transcription; microphone access requires localhost or HTTPS.",
        "voice_missing_api": "Voice input needs GROQ_API_KEY. Add it to your environment or Streamlit secrets, then try again.",
        "voice_transcribing": "Transcribing audio...",
        "voice_error": "Voice transcription failed.",
        "voice_listen": "Listen to response",
        "voice_stop": "Stop speaking",
        "voice_unsupported": "Speech playback is unavailable in this browser.",
        "chat_placeholder": "Ask about anomalies, HVAC setpoints, CO₂ impact, or approvals...",
        "welcome": (
            "Hi! I'm **EnergyPulse AI**. Ask me which zone needs urgent HVAC/lighting "
            "action, how ToD tariff surges affect ₹ savings, or draft a sign-off note."
        ),
        "llm_lang": "English",
    },
    "हिन्दी (Hindi)": {
        "subtitle": "मल्टी-एजेंट कमर्शियल बिल्डिंग एनर्जी ऑप्टिमाइज़ेशन • प्रॉब्लम स्टेटमेंट #16",
        "pill": "3 एजेंट सक्रिय • HITL गार्डरेल्स चालू",
        "sidebar_header": "सिमुलेशन कंट्रोल",
        "preset_label": "डेमो स्ट्रेस-टेस्ट प्रीसेट",
        "upload_label": "एनर्जी CSV अपलोड करें (वैकल्पिक)",
        "occ_label": "कम ऑक्यूपेंसी सीमा (%)",
        "hvac_label": "HVAC कटौती लक्ष्य (%)",
        "light_label": "लाइटिंग कटौती लक्ष्य (%)",
        "tariff_label": "बिजली टैरिफ (₹/kWh)",
        "tod_label": "पीक-आवर ToD गुणक",
        "run_btn": "🚀 मल्टी-एजेंट वर्कफ़्लो चलाएँ",
        "pipeline_title": "मल्टी-एजेंट पाइपलाइन चल रही है...",
        "pipeline_done": "मल्टी-एजेंट वर्कफ़्लो पूरा हुआ",
        "mode_label": "ऑप्टिमाइज़ेशन मोड",
        "kpi_energy": "कुल ऊर्जा (7 दिन)",
        "kpi_anomalies": "पाई गई गड़बड़ियाँ",
        "kpi_savings": "अनुमानित बचत",
        "kpi_carbon": "कार्बन कमी",
        "recoverable": "बचाने योग्य",
        "projected_mo": "अनुमानित/माह",
        "tab1": "📊 ऊर्जा और गड़बड़ियाँ",
        "tab2": "🤖 एजेंट सुझाव",
        "tab3": "✅ जाँच और मानव समीक्षा",
        "tab4": "🧠 वर्कफ़्लो ट्रेस और मेमोरी",
        "tab5": "💬 EnergyPulse AI से पूछें",
        "tab6": "🔮 पूर्वानुमान और अलर्ट",
        "live_clock": "स्थानीय समय",
        "emergency_button": "आपातकालीन सहायता · 112",
        "emergency_help": "भारत का सामान्य आपातकालीन नंबर। यह बिजली बोर्ड की हेल्पलाइन नहीं है; क्लिक करने पर आपके डिवाइस का डायलर खुलेगा।",
        "forecast_title": "अगले 24 घंटे: ऊर्जा पूर्वानुमान और अलर्ट",
        "forecast_caption": "इस डेटासेट के घंटे के औसत उपयोग से अनुमान। यह लाइव सेंसर डेटा नहीं, केवल एक अनुमान है।",
        "forecast_energy": "अनुमानित ऊर्जा (24 घंटे)",
        "forecast_cost": "अनुमानित लागत (24 घंटे)",
        "forecast_carbon": "अनुमानित CO₂ (24 घंटे)",
        "forecast_peak": "सबसे अधिक अनुमानित घंटा",
        "forecast_chart": "अनुमानित प्रति-घंटा लोड और ऐतिहासिक 90वाँ प्रतिशतक सीमा",
        "forecast_hourly_series": "अनुमानित लोड (kWh/घंटा)",
        "forecast_alerts": "अधिक उपयोग अलर्ट",
        "forecast_no_alerts": "किसी अनुमानित घंटे का लोड ऐतिहासिक 90वें प्रतिशतक से अधिक नहीं है।",
        "forecast_benchmark": "ऐतिहासिक 90वाँ प्रतिशतक अलर्ट सीमा",
        "forecast_alert_count": "{count} अनुमानित घंटे ऐतिहासिक 90वें प्रतिशतक की सीमा से अधिक हैं।",
        "hourly_title": "प्रति घंटे ऊर्जा खपत बनाम ऑक्यूपेंसी",
        "heatmap_title": "घंटा × ज़ोन एनोमली हीटमैप",
        "waste_title": "ऊर्जा बर्बादी की गड़बड़ियाँ",
        "no_anomalies": "मौजूदा प्रीसेट या सीमा पर कोई गड़बड़ी नहीं मिली।",
        "exec_summary": "LLM कार्यकारी सारांश:",
        "whatif_title": "काउंटरफ़ैक्चुअल 'What-If' तुलना",
        "zone_plans": "ज़ोन-स्तरीय ऑप्टिमाइज़ेशन योजनाएँ",
        "guardrail_title": "स्वचालित गार्डरेल और सत्यापन जाँच",
        "approval_title": "फ़ैसिलिटी मैनेजर स्वीकृति",
        "approve_warn": "लागू करने से पहले एक या अधिक सुझावों पर मैनुअल मंज़ूरी ज़रूरी है।",
        "approve_btn": "सुझाए गए बदलाव मंज़ूर करें",
        "defer_btn": "अस्वीकार / इंजीनियरिंग टीम को भेजें",
        "approved_msg": "एक्शन प्लान मंज़ूर होकर ऑडिट ट्रेल में सेव हो गया।",
        "deferred_msg": "प्लान को इंजीनियरिंग जाँच के लिए रोक दिया गया है।",
        "low_risk_msg": "सभी सुझाव कम जोखिम वाले हैं और लागू करने के लिए तैयार हैं।",
        "download_csv": "⬇️ मंज़ूर एक्शन रिपोर्ट डाउनलोड करें (CSV)",
        "download_md": "📄 शिफ्ट हैंडऑफ़ ब्रीफ़ डाउनलोड करें (Markdown)",
        "trace_title": "मल्टी-एजेंट एक्सीक्यूशन ट्रेस",
        "memory_title": "ऑडिट स्वीकृति ट्रेल",
        "no_memory": "इस सेशन में अभी तक कोई स्वीकृति दर्ज नहीं हुई है।",
        "chat_title": "EnergyPulse AI से पूछें (टेलीमेट्री आधारित कॉपिलॉट)",
        "chat_caption": "जवाब आपके ताज़ा रन, ToD टैरिफ और HITL गार्डरेल्स पर आधारित हैं।",
        "voice_caption": "आवाज़ में पूछने के लिए संदेश बॉक्स का माइक्रोफ़ोन दबाएँ। ट्रांसक्रिप्शन के लिए ऑडियो Groq को भेजा जाएगा; माइक्रोफ़ोन हेतु localhost या HTTPS ज़रूरी है।",
        "voice_missing_api": "आवाज़ इनपुट के लिए GROQ_API_KEY चाहिए। इसे environment या Streamlit secrets में जोड़ें।",
        "voice_transcribing": "ऑडियो को टेक्स्ट में बदला जा रहा है...",
        "voice_error": "आवाज़ ट्रांसक्रिप्शन विफल हुआ।",
        "voice_listen": "जवाब सुनें",
        "voice_stop": "बोलना रोकें",
        "voice_unsupported": "इस ब्राउज़र में आवाज़ प्लेबैक उपलब्ध नहीं है।",
        "chat_placeholder": "गड़बड़ियों, HVAC सेटपॉइंट, CO₂ या स्वीकृति के बारे में पूछें...",
        "welcome": "नमस्ते! मैं **EnergyPulse AI** हूँ। ज़ोन प्राथमिकता, ToD बचत या हैंडऑफ़ नोट पूछें।",
        "llm_lang": "Hindi (Devanagari script, natural everyday tone)",
    },
    "ಕನ್ನಡ (Kannada)": {
        "subtitle": "ಮಲ್ಟಿ-ಏಜೆಂಟ್ ಕಮರ್ಷಿಯಲ್ ಬಿಲ್ಡಿಂಗ್ ಎನರ್ಜಿ ಆಪ್ಟಿಮೈಸೇಶನ್ • ಸಮಸ್ಯೆ #16",
        "pill": "3 ಏಜೆಂಟ್‌ಗಳು ಸಿದ್ಧ • HITL ಸುರಕ್ಷತೆ ಸಕ್ರಿಯ",
        "sidebar_header": "ಸಿಮ್ಯುಲೇಶನ್ ನಿಯಂತ್ರಣಗಳು",
        "preset_label": "ಡೆಮೊ ಸ್ಟ್ರೆಸ್-ಟೆಸ್ಟ್ ಪ್ರೀಸೆಟ್",
        "upload_label": "ಎನರ್ಜಿ CSV ಅಪ್‌ಲೋಡ್ ಮಾಡಿ (ಐಚ್ಛಿಕ)",
        "occ_label": "ಕಡಿಮೆ ಆಕ್ಯುಪೆನ್ಸಿ ಮಿತಿ (%)",
        "hvac_label": "HVAC ಕಡಿತ ಗುರಿ (%)",
        "light_label": "ಲೈಟಿಂಗ್ ಕಡಿತ ಗುರಿ (%)",
        "tariff_label": "ವಿದ್ಯುತ್ ದರ (₹/kWh)",
        "tod_label": "ಪೀಕ್-ಅವರ್ ToD ಗುಣಕ",
        "run_btn": "🚀 ಮಲ್ಟಿ-ಏಜೆಂಟ್ ವರ್ಕ್‌ಫ್ಲೋ ನಡೆಸಿ",
        "pipeline_title": "ಮಲ್ಟಿ-ಏಜೆಂಟ್ ಪೈಪ್‌ಲೈನ್ ನಡೆಯುತ್ತಿದೆ...",
        "pipeline_done": "ಮಲ್ಟಿ-ಏಜೆಂಟ್ ವರ್ಕ್‌ಫ್ಲೋ ಪೂರ್ಣಗೊಂಡಿದೆ",
        "mode_label": "ಆಪ್ಟಿಮೈಸೇಶನ್ ಮೋಡ್",
        "kpi_energy": "ಒಟ್ಟು ಶಕ್ತಿ (7 ದಿನಗಳು)",
        "kpi_anomalies": "ಪತ್ತೆಯಾದ ದೋಷಗಳು",
        "kpi_savings": "ಅಂದಾಜು ಉಳಿತಾಯ",
        "kpi_carbon": "ಕಾರ್ಬನ್ ಕಡಿತ",
        "recoverable": "ಉಳಿಸಬಹುದು",
        "projected_mo": "ಅಂದಾಜು/ತಿಂಗಳು",
        "tab1": "📊 ಶಕ್ತಿ ಮತ್ತು ದೋಷಗಳು",
        "tab2": "🤖 ಏಜೆಂಟ್ ಶಿಫಾರಸುಗಳು",
        "tab3": "✅ ಪರಿಶೀಲನೆ ಮತ್ತು ಮಾನವ ಅನುಮೋದನೆ",
        "tab4": "🧠 ವರ್ಕ್‌ಫ್ಲೋ ಟ್ರೇಸ್ ಮತ್ತು ಮೆಮೊರಿ",
        "tab5": "💬 EnergyPulse AI ಕೇಳಿ",
        "tab6": "🔮 ಮುನ್ಸೂಚನೆ ಮತ್ತು ಎಚ್ಚರಿಕೆಗಳು",
        "live_clock": "ಸ್ಥಳೀಯ ಸಮಯ",
        "emergency_button": "ತುರ್ತು ಸಹಾಯ · 112",
        "emergency_help": "ಭಾರತದ ಸಾಮಾನ್ಯ ತುರ್ತು ಸಂಖ್ಯೆ. ಇದು ವಿದ್ಯುತ್ ಮಂಡಳಿಯ ಸಹಾಯವಾಣಿ ಅಲ್ಲ; ಕ್ಲಿಕ್ ಮಾಡಿದರೆ ನಿಮ್ಮ ಸಾಧನದ ಡಯಲರ್ ತೆರೆಯುತ್ತದೆ.",
        "forecast_title": "ಮುಂದಿನ 24 ಗಂಟೆಗಳು: ಶಕ್ತಿ ಮುನ್ಸೂಚನೆ ಮತ್ತು ಎಚ್ಚರಿಕೆಗಳು",
        "forecast_caption": "ಈ ಡೇಟಾಸೆಟ್‌ನ ಗಂಟೆ-ಆಧಾರಿತ ಸರಾಸರಿ ಬಳಕೆಯಿಂದ ಅಂದಾಜು. ಇದು ಲೈವ್ ಸೆನ್ಸರ್ ಡೇಟಾ ಅಲ್ಲ.",
        "forecast_energy": "ಅಂದಾಜು ಶಕ್ತಿ (24 ಗಂಟೆ)",
        "forecast_cost": "ಅಂದಾಜು ವೆಚ್ಚ (24 ಗಂಟೆ)",
        "forecast_carbon": "ಅಂದಾಜು CO₂ (24 ಗಂಟೆ)",
        "forecast_peak": "ಅತಿ ಹೆಚ್ಚು ಬಳಕೆಯ ಮುನ್ಸೂಚಿತ ಗಂಟೆ",
        "forecast_chart": "ಗಂಟೆಯ ಮುನ್ಸೂಚಿತ ಬಳಕೆ ಮತ್ತು ಐತಿಹಾಸಿಕ 90ನೇ ಪರ್ಸೆಂಟೈಲ್ ಮಿತಿ",
        "forecast_hourly_series": "ಮುನ್ಸೂಚಿತ ಬಳಕೆ (kWh/ಗಂಟೆ)",
        "forecast_alerts": "ಹೆಚ್ಚಿನ ಬಳಕೆಯ ಎಚ್ಚರಿಕೆಗಳು",
        "forecast_no_alerts": "ಯಾವುದೇ ಮುನ್ಸೂಚಿತ ಗಂಟೆಯ ಬಳಕೆ ಐತಿಹಾಸಿಕ 90ನೇ ಪರ್ಸೆಂಟೈಲ್ ಮಿತಿಯನ್ನು ಮೀರಿಲ್ಲ.",
        "forecast_benchmark": "ಐತಿಹಾಸಿಕ 90ನೇ ಪರ್ಸೆಂಟೈಲ್ ಎಚ್ಚರಿಕೆ ಮಿತಿ",
        "forecast_alert_count": "{count} ಮುನ್ಸೂಚಿತ ಗಂಟೆಗಳು ಐತಿಹಾಸಿಕ 90ನೇ ಪರ್ಸೆಂಟೈಲ್ ಬಳಕೆಯ ಮಿತಿಯನ್ನು ಮೀರಿವೆ.",
        "hourly_title": "ಗಂಟೆಯ ಶಕ್ತಿ ಬಳಕೆ ಮತ್ತು ಆಕ್ಯುಪೆನ್ಸಿ",
        "heatmap_title": "ಗಂಟೆ × ಜೋನ್ ದೋಷ ಹೀಟ್‌ಮ್ಯಾಪ್",
        "waste_title": "ಪತ್ತೆಯಾದ ಶಕ್ತಿ ವ್ಯರ್ಥ ದೋಷಗಳು",
        "no_anomalies": "ಪ್ರಸ್ತುತ ಮಿತಿಯಲ್ಲಿ ಯಾವುದೇ ಶಕ್ತಿ ದೋಷಗಳು ಕಂಡುಬಂದಿಲ್ಲ.",
        "exec_summary": "LLM ಕಾರ್ಯಕಾರಿ ಸಾರಾಂಶ:",
        "whatif_title": "ಕೌಂಟರ್‌ಫ್ಯಾಕ್ಚುವಲ್ 'What-If' ಹೋಲಿಕೆ",
        "zone_plans": "ಜೋನ್-ಮಟ್ಟದ ಆಪ್ಟಿಮೈಸೇಶನ್ ಯೋಜನೆಗಳು",
        "guardrail_title": "ಸ್ವಯಂಚಾಲಿತ ಸುರಕ್ಷತೆ ಮತ್ತು ಪರಿಶೀಲನೆಗಳು",
        "approval_title": "ಫೆಸಿಲಿಟಿ ಮ್ಯಾನೇಜರ್ ಅನುಮೋದನೆ",
        "approve_warn": "ಜಾರಿಗೆ ತರುವ ಮೊದಲು ಅನುಮೋದನೆ ಅಗತ್ಯವಿದೆ.",
        "approve_btn": "ಶಿಫಾರಸು ಮಾಡಿದ ಬದಲಾವಣೆಗಳನ್ನು ಅನುಮೋದಿಸಿ",
        "defer_btn": "ತಿರಸ್ಕರಿಸಿ / ಎಂಜಿನಿಯರಿಂಗ್ ತಂಡಕ್ಕೆ ಕಳುಹಿಸಿ",
        "approved_msg": "ಯೋಜನೆ ಅನುಮೋದನೆಗೊಂಡು ಆಡಿಟ್ ಟ್ರೇಲ್‌ನಲ್ಲಿ ದಾಖಲಾಗಿದೆ.",
        "deferred_msg": "ಎಂಜಿನಿಯರಿಂಗ್ ಪರಿಶೀಲನೆಗಾಗಿ ಯೋಜನೆಯನ್ನು ಮುಂದೂಡಲಾಗಿದೆ.",
        "low_risk_msg": "ಎಲ್ಲಾ ಶಿಫಾರಸುಗಳು ಕಡಿಮೆ ಅಪಾಯಕಾರಿಯಾಗಿದ್ದು ಜಾರಿಗೆ ಸಿದ್ಧವಾಗಿವೆ.",
        "download_csv": "⬇️ ಅನುಮೋದಿತ ವರದಿ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ (CSV)",
        "download_md": "📄 ಶಿಫ್ಟ್ ಹ್ಯಾಂಡ್‌ಆಫ್ ಬ್ರೀಫ್ (Markdown)",
        "trace_title": "ಮಲ್ಟಿ-ಏಜೆಂಟ್ ಎಕ್ಸಿಕ್ಯೂಷನ್ ಟ್ರೇಸ್",
        "memory_title": "ಆಡಿಟ್ ಅನುಮೋದನೆ ಟ್ರೇಲ್",
        "no_memory": "ಈ ಸೆಷನ್‌ನಲ್ಲಿ ಇನ್ನೂ ಯಾವುದೇ ಅನುಮೋದನೆ ನಿರ್ಧಾರಗಳು ದಾಖಲಾಗಿಲ್ಲ.",
        "chat_title": "EnergyPulse AI ಕೇಳಿ",
        "chat_caption": "ಉತ್ತರಗಳು ನಿಮ್ಮ ಇತ್ತೀಚಿನ ರನ್ ಮತ್ತು HITL ನಿಯಮಗಳನ್ನು ಆಧರಿಸಿವೆ.",
        "voice_caption": "ಧ್ವನಿಯಲ್ಲಿ ಕೇಳಲು ಸಂದೇಶ ಬಾಕ್ಸ್‌ನ ಮೈಕ್ರೊಫೋನ್ ಒತ್ತಿರಿ. ಲಿಪ್ಯಂತರಕ್ಕಾಗಿ ಆಡಿಯೊವನ್ನು Groq ಗೆ ಕಳುಹಿಸಲಾಗುತ್ತದೆ; ಮೈಕ್ರೊಫೋನ್‌ಗೆ localhost ಅಥವಾ HTTPS ಅಗತ್ಯ.",
        "voice_missing_api": "ಧ್ವನಿ ಇನ್‌ಪುಟ್‌ಗೆ GROQ_API_KEY ಅಗತ್ಯ. ಅದನ್ನು environment ಅಥವಾ Streamlit secrets ನಲ್ಲಿ ಸೇರಿಸಿ.",
        "voice_transcribing": "ಆಡಿಯೊವನ್ನು ಲಿಪ್ಯಂತರಿಸಲಾಗುತ್ತಿದೆ...",
        "voice_error": "ಧ್ವನಿ ಲಿಪ್ಯಂತರ ವಿಫಲವಾಗಿದೆ.",
        "voice_listen": "ಉತ್ತರವನ್ನು ಆಲಿಸಿ",
        "voice_stop": "ಮಾತು ನಿಲ್ಲಿಸಿ",
        "voice_unsupported": "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಧ್ವನಿ ಪ್ಲೇಬ್ಯಾಕ್ ಲಭ್ಯವಿಲ್ಲ.",
        "chat_placeholder": "ದೋಷಗಳು, HVAC, CO₂ ಅಥವಾ ಅನುಮೋದನೆ ಬಗ್ಗೆ ಕೇಳಿ...",
        "welcome": "ನಮಸ್ಕಾರ! ನಾನು **EnergyPulse AI**. ಜೋನ್ ಆದ್ಯತೆ ಅಥವಾ ₹ ಉಳಿತಾಯ ಕೇಳಿ.",
        "llm_lang": "Kannada (Kannada script, natural everyday tone)",
    },
    "ગુજરાતી (Gujarati)": {
        "subtitle": "મલ્ટી-એજન્ટ કોમર્શિયલ બિલ્ડિંગ એનર્જી ઓપ્ટિમાઇઝેશન • સમસ્યા #16",
        "pill": "3 એજન્ટ સક્રિય • HITL ગાર્ડરેલ્સ ચાલુ",
        "sidebar_header": "સિમ્યુલેશન કંટ્રોલ",
        "preset_label": "ડેમો સ્ટ્રેસ-ટેસ્ટ પ્રીસેટ",
        "upload_label": "એનર્જી CSV અપલોડ કરો (વૈકલ્પિક)",
        "occ_label": "ઓછી ઓક્યુપન્સી મર્યાદા (%)",
        "hvac_label": "HVAC ઘટાડાનો લક્ષ્યાંક (%)",
        "light_label": "લાઇટિંગ ઘટાડાનો લક્ષ્યાંક (%)",
        "tariff_label": "વીજળી દર (₹/kWh)",
        "tod_label": "પીક-અવર ToD ગુણક",
        "run_btn": "🚀 મલ્ટી-એજન્ટ વર્કફ્લો ચલાવો",
        "pipeline_title": "મલ્ટી-એજન્ટ પાઇપલાઇન ચાલી રહી છે...",
        "pipeline_done": "મલ્ટી-એજન્ટ વર્કફ્લો પૂર્ણ થયો",
        "mode_label": "ઓપ્ટિમાઇઝેશન મોડ",
        "kpi_energy": "કુલ ઊર્જા (7 દિવસ)",
        "kpi_anomalies": "મળેલી ખામીઓ",
        "kpi_savings": "અંદાજિત બચત",
        "kpi_carbon": "કાર્બન ઘટાડો",
        "recoverable": "બચાવી શકાય",
        "projected_mo": "અંદાજિત/મહિનો",
        "tab1": "📊 ઊર્જા અને ખામીઓ",
        "tab2": "🤖 એજન્ટ ભલામણો",
        "tab3": "✅ ચકાસણી અને માનવ સમીક્ષા",
        "tab4": "🧠 વર્કફ્લો ટ્રેસ અને મેમરી",
        "tab5": "💬 EnergyPulse AI ને પૂછો",
        "tab6": "🔮 આગાહી અને ચેતવણીઓ",
        "live_clock": "સ્થાનિક સમય",
        "emergency_button": "કટોકટી સહાય · 112",
        "emergency_help": "ભારતનો સામાન્ય ઇમરજન્સી નંબર. આ વીજળી બોર્ડની હેલ્પલાઇન નથી; ક્લિક કરવાથી તમારા ડિવાઇસનું ડાયલર ખુલશે.",
        "forecast_title": "આગામી 24 કલાક: ઊર્જા આગાહી અને ચેતવણીઓ",
        "forecast_caption": "આ ડેટાસેટના કલાકવાર સરેરાશ વપરાશ પરથી અંદાજ. આ લાઇવ સેન્સર ડેટા નથી.",
        "forecast_energy": "અંદાજિત ઊર્જા (24 કલાક)",
        "forecast_cost": "અંદાજિત ખર્ચ (24 કલાક)",
        "forecast_carbon": "અંદાજિત CO₂ (24 કલાક)",
        "forecast_peak": "વપરાશનો સૌથી ઊંચો અંદાજિત કલાક",
        "forecast_chart": "કલાકવાર અંદાજિત લોડ અને ઐતિહાસિક 90મો પર્સેન્ટાઇલ માપદંડ",
        "forecast_hourly_series": "અંદાજિત લોડ (kWh/કલાક)",
        "forecast_alerts": "વધુ વપરાશની ચેતવણીઓ",
        "forecast_no_alerts": "કોઈ અંદાજિત કલાકનો લોડ ઐતિહાસિક 90મા પર્સેન્ટાઇલથી વધારે નથી.",
        "forecast_benchmark": "ઐતિહાસિક 90મો પર્સેન્ટાઇલ ચેતવણી થ્રેશોલ્ડ",
        "forecast_alert_count": "{count} અંદાજિત કલાકો ઐતિહાસિક 90મા પર્સેન્ટાઇલ લોડ માપદંડથી વધારે છે.",
        "hourly_title": "કલાકદીઠ ઊર્જા વપરાશ અને ઓક્યુપન્સી",
        "heatmap_title": "કલાક × ઝોન ખામી હીટમેપ",
        "waste_title": "ઊર્જા વ્યયની ખામીઓ",
        "no_anomalies": "હાલની મર્યાદા પર કોઈ ઊર્જા ખામી મળી નથી.",
        "exec_summary": "LLM એક્ઝિક્યુટિવ સારાંશ:",
        "whatif_title": "કાઉન્ટરફેક્ચ્યુઅલ 'What-If' સરખામણી",
        "zone_plans": "ઝોન-સ્તરની ઓપ્ટિમાઇઝેશન યોજનાઓ",
        "guardrail_title": "ઓટોમેટેડ ગાર્ડરેલ અને ચકાસણી",
        "approval_title": "ફેસિલિટી મેનેજર મંજૂરી",
        "approve_warn": "અમલ પહેલાં મેન્યુઅલ મંજૂરી જરૂરી છે.",
        "approve_btn": "ભલામણ કરેલા ફેરફારો મંજૂર કરો",
        "defer_btn": "નકારો / એન્જિનિયરિંગ ટીમને મોકલો",
        "approved_msg": "એક્શન પ્લાન મંજૂર થઈને ઓડિટ ટ્રેલમાં સેવ થયો.",
        "deferred_msg": "એન્જિનિયરિંગ તપાસ માટે પ્લાન મુલતવી રખાયો છે.",
        "low_risk_msg": "બધી ભલામણો ઓછા જોખમવાળી છે અને અમલ માટે તૈયાર છે.",
        "download_csv": "⬇️ મંજૂર રિપોર્ટ ડાઉનલોડ કરો (CSV)",
        "download_md": "📄 શિફ્ટ હેન્ડઓફ બ્રીફ (Markdown)",
        "trace_title": "મલ્ટી-એજન્ટ એક્ઝિક્યુશન ટ્રેસ",
        "memory_title": "ઓડિટ મંજૂરી ટ્રેલ",
        "no_memory": "આ સેશનમાં હજુ સુધી કોઈ મંજૂરી નોંધાઈ નથી.",
        "chat_title": "EnergyPulse AI ને પૂછો",
        "chat_caption": "જવાબો તમારા તાજેતરના રન અને HITL નિયમો પર આધારિત છે.",
        "voice_caption": "અવાજથી પૂછવા માટે સંદેશ બોક્સમાં માઇક્રોફોન દબાવો. ટ્રાન્સક્રિપ્શન માટે ઑડિયો Groq પર મોકલાશે; માઇક્રોફોન માટે localhost અથવા HTTPS જરૂરી છે.",
        "voice_missing_api": "અવાજ ઇનપુટ માટે GROQ_API_KEY જરૂરી છે. તેને environment અથવા Streamlit secrets માં ઉમેરો.",
        "voice_transcribing": "ઑડિયોનું લખાણ બનાવાઈ રહ્યું છે...",
        "voice_error": "અવાજ ટ્રાન્સક્રિપ્શન નિષ્ફળ થયું.",
        "voice_listen": "જવાબ સાંભળો",
        "voice_stop": "બોલવાનું બંધ કરો",
        "voice_unsupported": "આ બ્રાઉઝરમાં અવાજ પ્લેબેક ઉપલબ્ધ નથી.",
        "chat_placeholder": "ખામીઓ, HVAC, CO₂ અથવા મંજૂરી વિશે પૂછો...",
        "welcome": "નમસ્તે! હું **EnergyPulse AI** છું. ઝોન પ્રાથમિકતા અથવા ₹ બચત પૂછો.",
        "llm_lang": "Gujarati (Gujarati script, natural everyday tone)",
    },
    "தமிழ் (Tamil)": {
        "subtitle": "மல்டி-ஏஜென்ட் வணிக கட்டிட ஆற்றல் மேம்பாடு • சிக்கல் எண் #16",
        "pill": "3 ஏஜென்ட்கள் தயார் • HITL பாதுகாப்பு செயல்பாட்டில்",
        "sidebar_header": "சிமுலேஷன் கட்டுப்பாடுகள்",
        "preset_label": "டெமோ ஸ்ட்ரெஸ்-டெஸ்ட் ப்ரீசெட்",
        "upload_label": "ஆற்றல் CSV பதிவேற்றவும் (விருப்பம்)",
        "occ_label": "குறைந்த பயன்பாட்டு வரம்பு (%)",
        "hvac_label": "HVAC குறைப்பு இலக்கு (%)",
        "light_label": "விளக்கு குறைப்பு இலக்கு (%)",
        "tariff_label": "மின்சார கட்டணம் (₹/kWh)",
        "tod_label": "பீக்-அவர் ToD காரணி",
        "run_btn": "🚀 மல்டி-ஏஜென்ட் பணிப்பாய்வை இயக்கு",
        "pipeline_title": "மல்டி-ஏஜென்ட் செயல்முறை நடைபெறுகிறது...",
        "pipeline_done": "மல்டி-ஏஜென்ட் பணிப்பாய்வு முடிந்தது",
        "mode_label": "மேம்பாட்டு முறை",
        "kpi_energy": "மொத்த ஆற்றல் (7 நாட்கள்)",
        "kpi_anomalies": "கண்டறியப்பட்ட முரண்பாடுகள்",
        "kpi_savings": "மதிப்பிடப்பட்ட சேமிப்பு",
        "kpi_carbon": "கார்பன் குறைப்பு",
        "recoverable": "சேமிக்கக்கூடியது",
        "projected_mo": "மாத மதிப்பீடு",
        "tab1": "📊 ஆற்றல் & முரண்பாடுகள்",
        "tab2": "🤖 ஏஜென்ட் பரிந்துரைகள்",
        "tab3": "✅ சரிபார்ப்பு & மனித ஒப்புதல்",
        "tab4": "🧠 பணிப்பாய்வு & நினைவகம்",
        "tab5": "💬 EnergyPulse AI-ஐ கேளுங்கள்",
        "tab6": "🔮 கணிப்பு & எச்சரிக்கைகள்",
        "live_clock": "உள்ளூர் நேரம்",
        "emergency_button": "அவசர உதவி · 112",
        "emergency_help": "இந்தியாவின் பொதுவான அவசர எண். இது மின்சார வாரிய உதவி எண் அல்ல; கிளிக் செய்தால் உங்கள் சாதனத்தின் டயலர் திறக்கும்.",
        "forecast_title": "அடுத்த 24 மணிநேரம்: ஆற்றல் கணிப்பு & எச்சரிக்கைகள்",
        "forecast_caption": "இந்த தரவுத்தொகுப்பின் மணிநேர சராசரி பயன்பாட்டை அடிப்படையாகக் கொண்ட கணிப்பு. இது நேரடி சென்சார் தரவு அல்ல.",
        "forecast_energy": "கணிக்கப்பட்ட ஆற்றல் (24 மணி)",
        "forecast_cost": "கணிக்கப்பட்ட செலவு (24 மணி)",
        "forecast_carbon": "கணிக்கப்பட்ட CO₂ (24 மணி)",
        "forecast_peak": "அதிகபட்ச கணிக்கப்பட்ட மணிநேரம்",
        "forecast_chart": "மணிநேர கணிக்கப்பட்ட பயன்பாடு மற்றும் வரலாற்று 90வது சதவீத வரம்பு",
        "forecast_hourly_series": "கணிக்கப்பட்ட பயன்பாடு (kWh/மணி)",
        "forecast_alerts": "அதிக பயன்பாட்டு எச்சரிக்கைகள்",
        "forecast_no_alerts": "எந்த கணிக்கப்பட்ட மணிநேரமும் வரலாற்று 90வது சதவீத பயன்பாட்டு வரம்பை மீறவில்லை.",
        "forecast_benchmark": "வரலாற்று 90வது சதவீத எச்சரிக்கை வரம்பு",
        "forecast_alert_count": "{count} கணிக்கப்பட்ட மணிநேரங்கள் வரலாற்று 90வது சதவீத பயன்பாட்டு வரம்பை மீறுகின்றன.",
        "hourly_title": "மணிநேர ஆற்றல் நுகர்வு மற்றும் பயன்பாடு",
        "heatmap_title": "மணி × மண்டல முரண்பாடு ஹீட்மேப்",
        "waste_title": "கண்டறியப்பட்ட ஆற்றல் விரயங்கள்",
        "no_anomalies": "தற்போதைய வரம்பில் எந்த ஆற்றல் முரண்பாடும் இல்லை.",
        "exec_summary": "LLM நிர்வாகச் சுருக்கம்:",
        "whatif_title": "கவுண்டர்ஃபேக்சுவல் 'What-If' ஒப்பீடு",
        "zone_plans": "மண்டல அளவிலான மேம்பாட்டுத் திட்டங்கள்",
        "guardrail_title": "தானியங்கி பாதுகாப்பு மற்றும் சரிபார்ப்புகள்",
        "approval_title": "வசதி மேலாளர் ஒப்புதல்",
        "approve_warn": "செயல்படுத்துவதற்கு முன் ஒப்புதல் தேவை.",
        "approve_btn": "பரிந்துரைக்கப்பட்ட மாற்றங்களை அங்கீகரி",
        "defer_btn": "நிராகரி / பொறியியல் குழுவிற்கு அனுப்பு",
        "approved_msg": "செயல் திட்டம் அங்கீகரிக்கப்பட்டு தணிக்கைப் பதிவில் சேமிக்கப்பட்டது.",
        "deferred_msg": "பொறியியல் ஆய்வுக்குத் திட்டம் ஒத்திவைக்கப்பட்டுள்ளது.",
        "low_risk_msg": "அனைத்து பரிந்துரைகளும் குறைந்த ஆபத்துடையவை.",
        "download_csv": "⬇️ அங்கீகரிக்கப்பட்ட அறிக்கை (CSV)",
        "download_md": "📄 ஷிஃப்ட் ஹேண்ட்ஆஃப் சுருக்கம் (Markdown)",
        "trace_title": "மல்டி-ஏஜென்ட் செயல்பாட்டுப் பதிவு",
        "memory_title": "தணிக்கை ஒப்புதல் பதிவு",
        "no_memory": "இந்த அமர்வில் இன்னும் ஒப்புதல் முடிவுகள் எதுவும் இல்லை.",
        "chat_title": "EnergyPulse AI-ஐ கேளுங்கள்",
        "chat_caption": "பதில்கள் உங்கள் சமீபத்திய ஓட்டம் மற்றும் HITL விதிகளை அடிப்படையாகக் கொண்டவை.",
        "voice_caption": "குரலில் கேட்க செய்தி பெட்டியில் உள்ள மைக்ரோஃபோனை அழுத்தவும். உரையாக்கத்திற்கு ஆடியோ Groq-க்கு அனுப்பப்படும்; மைக்ரோஃபோனுக்கு localhost அல்லது HTTPS தேவை.",
        "voice_missing_api": "குரல் உள்ளீட்டிற்கு GROQ_API_KEY தேவை. அதை environment அல்லது Streamlit secrets-இல் சேர்க்கவும்.",
        "voice_transcribing": "ஆடியோ உரையாக்கப்படுகிறது...",
        "voice_error": "குரல் உரையாக்கம் தோல்வியடைந்தது.",
        "voice_listen": "பதிலைக் கேளுங்கள்",
        "voice_stop": "பேச்சை நிறுத்து",
        "voice_unsupported": "இந்த உலாவியில் குரல் ஒலிபரப்பு கிடைக்கவில்லை.",
        "chat_placeholder": "முரண்பாடுகள், HVAC, CO₂ அல்லது ஒப்புதல் குறித்து கேளுங்கள்...",
        "welcome": "வணக்கம்! நான் **EnergyPulse AI**. மண்டல முன்னுரிமை அல்லது ₹ சேமிப்பு கேளுங்கள்.",
        "llm_lang": "Tamil (Tamil script, natural everyday tone)",
    },
}

PRESETS = [
    "Normal Week",
    "Heatwave Spike",
    "Zero-Anomaly Calm",
    "Simulated API Fallback",
]

if "approval_history" not in st.session_state:
    st.session_state.approval_history = []
if "latest_approval" not in st.session_state:
    st.session_state.latest_approval = None
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

st.markdown(
    """
    <style>
        .ep-hero {
            background: linear-gradient(120deg, #0f172a 0%, #0d9488 52%, #2563eb 100%);
            padding: 1.4rem 1.7rem;
            border-radius: 16px;
            color: #ffffff;
            margin-bottom: 1rem;
            border: 1px solid rgba(255, 255, 255, 0.14);
            box-shadow: 0 10px 28px rgba(15, 23, 42, 0.25);
        }
        .ep-hero-top {
            display: flex; align-items: center; justify-content: space-between;
            flex-wrap: wrap; gap: 0.75rem;
        }
        .ep-title { font-size: 2rem; font-weight: 800; margin: 0; letter-spacing: -0.02em; }
        .ep-subtitle { margin: 0.35rem 0 0 0; color: rgba(255, 255, 255, 0.9); font-size: 0.98rem; }
        .ep-pill {
            display: inline-flex; align-items: center; gap: 0.45rem;
            background: rgba(15, 23, 42, 0.45); border: 1px solid rgba(255, 255, 255, 0.28);
            padding: 0.35rem 0.8rem; border-radius: 999px; font-size: 0.84rem; font-weight: 600;
        }
        .ep-dot {
            width: 9px; height: 9px; border-radius: 50%;
            background: #34d399; box-shadow: 0 0 10px #34d399;
        }
        .ep-kpi-grid {
            display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.85rem; margin-bottom: 1rem;
        }
        @media (max-width: 900px) {
            .ep-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        .ep-kpi {
            background: #111827; border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 14px; padding: 1rem 1.15rem; box-shadow: 0 6px 18px rgba(0, 0, 0, 0.18);
        }
        .ep-kpi.cyan { border-top: 4px solid #22d3ee; }
        .ep-kpi.coral { border-top: 4px solid #fb7185; }
        .ep-kpi.emerald { border-top: 4px solid #34d399; }
        .ep-kpi.violet { border-top: 4px solid #a78bfa; }
        .ep-kpi-label { font-size: 0.82rem; color: #9ca3af; font-weight: 600; text-transform: uppercase; }
        .ep-kpi-value { font-size: 1.65rem; font-weight: 800; color: #f9fafb; margin: 0.25rem 0; }
        .ep-kpi-delta { font-size: 0.84rem; color: #cbd5e1; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _get_groq_api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if key:
        return key
    try:
        return str(st.secrets.get("GROQ_API_KEY", "")).strip()
    except Exception:
        return ""


def _apply_preset(base_df: pd.DataFrame, preset: str) -> pd.DataFrame:
    df_p = base_df.copy()
    if preset == "Heatwave Spike":
        if "hvac_kwh" in df_p.columns:
            df_p["hvac_kwh"] = df_p["hvac_kwh"] * 1.35
        if "total_kwh" in df_p.columns:
            df_p["total_kwh"] = df_p["total_kwh"] * 1.25
    elif preset == "Zero-Anomaly Calm":
        if "total_kwh" in df_p.columns:
            df_p["total_kwh"] = df_p["total_kwh"].median()
        if "hvac_kwh" in df_p.columns:
            df_p["hvac_kwh"] = df_p["hvac_kwh"].median()
        if "lighting_kwh" in df_p.columns:
            df_p["lighting_kwh"] = df_p["lighting_kwh"].median()
        if "occupancy_pct" in df_p.columns:
            df_p["occupancy_pct"] = 85.0
    return df_p

def _ask_energy_agent(question: str, context_summary: str, llm_lang: str, force_fallback: bool) -> str:
    scope_messages = {
        "English": "I can only help with EnergyPulse building-energy topics, such as anomalies, occupancy, HVAC, lighting, savings, CO2 impact, tariffs, and approval decisions.",
        "Hindi": "मैं केवल EnergyPulse के भवन-ऊर्जा विषयों में मदद कर सकता हूँ, जैसे एनोमली, ऑक्यूपेंसी, HVAC, लाइटिंग, बचत, CO₂ प्रभाव, टैरिफ और स्वीकृति निर्णय।",
        "Kannada": "ಅನಾಮಲಿ, ಆಕ್ಯುಪೆನ್ಸಿ, HVAC, ಲೈಟಿಂಗ್, ಉಳಿತಾಯ, CO₂ ಪರಿಣಾಮ, ಟ್ಯಾರಿಫ್ ಮತ್ತು ಅನುಮೋದನೆ ನಿರ್ಧಾರಗಳಂತಹ EnergyPulse ಕಟ್ಟಡ-ಶಕ್ತಿ ವಿಷಯಗಳಲ್ಲಿ ಮಾತ್ರ ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
        "Gujarati": "હું માત્ર EnergyPulseના બિલ્ડિંગ-ઊર્જા વિષયો વિશે મદદ કરી શકું છું, જેમ કે ખામીઓ, ઓક્યુપન્સી, HVAC, લાઇટિંગ, બચત, CO₂ અસર, ટैरિફ અને મંજૂરી.",
        "Tamil": "அனாமலி, பயன்பாடு, HVAC, ஒளி அமைப்பு, சேமிப்பு, CO₂ தாக்கம், கட்டண விவரம் மற்றும் ஒப்புதல் முடிவுகள் போன்ற EnergyPulse கட்டிட ஆற்றல் தலைப்புகளில் மட்டும் நான் உதவ முடியும்.",
    }
    if not is_energy_chat_question(question):
        for language_name, message in scope_messages.items():
            if language_name in llm_lang:
                return f"**Scope limit:** {message}"
        return f"**Scope limit:** {scope_messages['English']}"

    api_key = "" if force_fallback else _get_groq_api_key()
    if not api_key:
        return f"*(Deterministic Rule Engine Fallback — no API key)*\n\n{context_summary}"

    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        messages = [
            {
                "role": "system",
                "content": (
                    "You are EnergyPulse AI, a concise commercial building energy "
                    "optimization agent for India. Ground every answer in the "
                    "provided telemetry, use ₹ and kg CO₂, and flag Lab/HIGH-severity "
                    "actions for Facility Manager sign-off. Answer only questions about "
                    "building energy anomalies, occupancy, HVAC, lighting, equipment "
                    "loads, savings, tariffs, CO2, optimization actions, reports, or "
                    "approval decisions using the provided context. Do not answer "
                    "unrelated general knowledge, coding, medical, legal, financial, "
                    "weather, news, or personal questions. If a question is outside "
                    f"this scope, politely refuse it. Reply ONLY in {llm_lang}. "
                ),
            },
            {
                "role": "user",
                "content": f"Current Telemetry:\n{context_summary}\n\nQuestion: {question}",
            },
        ]
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            max_tokens=1024,
            temperature=0.3,
            messages=messages,
        )
        choice = resp.choices[0]
        content = (choice.message.content or "").strip()
        if content:
            return content
        return (
            f"*(Groq returned empty content — finish_reason: `{choice.finish_reason}`)*\n\n"
            f"{context_summary}"
        )
    except Exception as exc:
        return f"*(Groq error: {type(exc).__name__}: {exc})*\n\n{context_summary}"


configured_api_key = _get_groq_api_key()
if configured_api_key:
    os.environ.setdefault("GROQ_API_KEY", configured_api_key)


def _style_severity(val: str) -> str:
    v = str(val).upper()
    if v == "HIGH":
        return "background-color: rgba(244, 63, 94, 0.22); color: #fecdd3; font-weight: 700;"
    if v == "MEDIUM":
        return "background-color: rgba(245, 158, 11, 0.22); color: #fde68a; font-weight: 700;"
    return "background-color: rgba(16, 185, 129, 0.18); color: #a7f3d0; font-weight: 600;"


def _browser_local_now() -> datetime:
    timezone_name = st.context.timezone
    if timezone_name:
        try:
            return datetime.now(ZoneInfo(timezone_name))
        except ZoneInfoNotFoundError as exc:
            logging.warning(
                "Browser timezone %r is unavailable; using server local time: %s",
                timezone_name,
                exc,
            )
    return datetime.now().astimezone()


@st.fragment(run_every="1s")
def _live_clock_banner() -> None:
    now = _browser_local_now()
    with st.container(horizontal=True, vertical_alignment="center", border=True):
        st.caption(f"{t['live_clock']}: {now.strftime('%A, %d %B %Y · %H:%M:%S')}")
        st.link_button(
            t["emergency_button"],
            url="tel:112",
            type="primary",
            icon=":material/emergency:",
            help=t["emergency_help"],
            key="emergency_call_112",
        )


with st.sidebar:
    selected_lang = st.selectbox("Language / भाषा", list(TRANSLATIONS.keys()), index=0)
    t = TRANSLATIONS[selected_lang]
    preset = st.selectbox(t["preset_label"], PRESETS, index=0)
    st.divider()
    st.header(t["sidebar_header"])
    uploaded_file = st.file_uploader(t["upload_label"], type=["csv"])
    occ_threshold = st.slider(t["occ_label"], 5, 40, 20, step=5)
    hvac_cut = st.slider(t["hvac_label"], 10, 45, 25, step=5) / 100.0
    light_cut = st.slider(t["light_label"], 15, 60, 40, step=5) / 100.0
    tariff_inr = st.number_input(t["tariff_label"], min_value=1.0, max_value=30.0, value=DEFAULT_TARIFF_INR, step=0.25)
    tod_multiplier = st.slider(t["tod_label"], 1.0, 1.45, 1.0, step=0.05)
    reviewer_name = st.text_input("Reviewer / Role", value="Facility Manager (Demo)")
    approval_note = st.text_input("Audit Note / Reason", value="Verified ASHRAE setpoint & Lab HITL gate")
    run_btn = st.button(t["run_btn"], type="primary", width="stretch")

st.markdown(
    f"""
    <div class="ep-hero">
        <div class="ep-hero-top">
            <div>
                <h1 class="ep-title">⚡ EnergyPulse AI</h1>
                <p class="ep-subtitle">{t["subtitle"]}</p>
            </div>
            <div class="ep-pill">
                <span class="ep-dot"></span>
                <span>{t["pill"]}</span>
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

_live_clock_banner()

try:
    raw_df = load_energy_data(uploaded_file) if uploaded_file is not None else load_energy_data("data/building_energy_logs.csv")
    df = _apply_preset(raw_df, preset)
except Exception as e:
    st.error(f"Data Validation Error: {e}")
    st.stop()

coordinator = EnergyCoordinator()
force_fallback = preset == "Simulated API Fallback"
uploaded_signature = (
    f"{uploaded_file.name}:{len(uploaded_file.getvalue())}"
    if uploaded_file is not None
    else "default"
)
run_signature = (
    preset,
    occ_threshold,
    round(hvac_cut, 2),
    round(light_cut, 2),
    round(tariff_inr, 2),
    round(tod_multiplier, 2),
    uploaded_signature,
)

if run_btn or st.session_state.get("last_signature") != run_signature:
    with st.status(t["pipeline_title"], expanded=run_btn) as status:
        st.write("🔍 **Monitoring Agent:** Scanning telemetry logs & computing anomaly z-scores...")
        st.write("🤖 **Optimization Agent:** Grounding zone actions with ASHRAE rules & Groq LLM...")
        st.write("🛡️ **Validation Agent:** Verifying savings guardrails, ToD tariff & CO₂ impact...")
        st.session_state.last_result = coordinator.run_workflow(
            df,
            occ_threshold=occ_threshold,
            hvac_reduction_pct=hvac_cut,
            lighting_reduction_pct=light_cut,
            force_fallback=force_fallback,
        )
        st.session_state.last_signature = run_signature
        status.update(label=t["pipeline_done"], state="complete", expanded=False)

res = st.session_state.last_result
mon = res["monitoring"]
opt = dict(res["optimization"])
sim = res["simulation"]
sav = sim["savings"]

effective_mode = "Deterministic Rule Engine (Simulated Fallback)" if force_fallback else opt.get("mode", "Rule Engine")

effective_tariff = tariff_inr * tod_multiplier
kwh_saved = float(sav.get("kwh_saved", 0.0))
base_inr = float(sav.get("inr_saved", 0.0))
base_monthly_inr = float(sav.get("monthly_projected_inr", 0.0))
tariff_ratio = effective_tariff / DEFAULT_TARIFF_INR if DEFAULT_TARIFF_INR else 1.0
inr_saved = base_inr * tariff_ratio
monthly_projected_inr = base_monthly_inr * tariff_ratio
co2_kg_saved = float(sav.get("co2_kg_saved", kwh_saved * INDIA_CO2_KG_PER_KWH))

worst_zone = mon.get("worst_zone") or (
    max(opt["recommendations"], key=lambda r: r.get("anomaly_hours", 0)).get("zone", "N/A")
    if opt.get("recommendations") else "N/A"
)

if force_fallback:
    st.warning(f"**{t['mode_label']}:** Deterministic Rule Engine (Simulated Fallback)  |  **Effective Tariff:** ₹{effective_tariff:.2f}/kWh ({tod_multiplier:.2f}x ToD)")
elif "Groq LLM" in effective_mode:
    st.success(f"**{t['mode_label']}:** {effective_mode}  |  **Effective Tariff:** ₹{effective_tariff:.2f}/kWh ({tod_multiplier:.2f}x ToD)")
else:
    st.info(f"**{t['mode_label']}:** {effective_mode} (No anomalies / rule-grounded)  |  **Effective Tariff:** ₹{effective_tariff:.2f}/kWh ({tod_multiplier:.2f}x ToD)")


st.markdown(
    f"""
    <div class="ep-kpi-grid">
        <div class="ep-kpi cyan">
            <div class="ep-kpi-label">{t["kpi_energy"]}</div>
            <div class="ep-kpi-value">{mon['total_kwh']:,.1f} kWh</div>
            <div class="ep-kpi-delta">{preset} • {df['zone'].nunique() if 'zone' in df.columns else 'active'} zones</div>
        </div>
        <div class="ep-kpi coral">
            <div class="ep-kpi-label">{t["kpi_anomalies"]}</div>
            <div class="ep-kpi-value">{mon['anomaly_count']} hrs</div>
            <div class="ep-kpi-delta">{worst_zone} ({mon['high_severity_count']} HIGH)</div>
        </div>
        <div class="ep-kpi emerald">
            <div class="ep-kpi-label">{t["kpi_savings"]}</div>
            <div class="ep-kpi-value">₹{inr_saved:,.0f}</div>
            <div class="ep-kpi-delta">{kwh_saved:,.1f} kWh {t["recoverable"]}</div>
        </div>
        <div class="ep-kpi violet">
            <div class="ep-kpi-label">{t["kpi_carbon"]}</div>
            <div class="ep-kpi-value">{co2_kg_saved:,.1f} kg CO₂</div>
            <div class="ep-kpi-delta">~₹{monthly_projected_inr:,.0f}/mo {t["projected_mo"]}</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    t["tab1"], t["tab2"], t["tab3"], t["tab4"], t["tab5"], t["tab6"],
])
anomalies_df = mon["anomalies_df"]
recs = opt.get("recommendations", [])

with tab1:
    st.subheader(t["hourly_title"])
    hourly = df.groupby("timestamp")[["total_kwh", "hvac_kwh", "lighting_kwh"]].sum()
    st.line_chart(
        hourly,
        alt="Hourly total, HVAC, and lighting energy consumption",
    )

    st.subheader(t["heatmap_title"])
    if anomalies_df.empty:
        st.info(t["no_anomalies"])
    else:
        hm_df = anomalies_df.copy()
        hm_df["hour"] = pd.to_datetime(hm_df["timestamp"], errors="coerce").dt.hour
        pivot = hm_df.pivot_table(
            index="zone", columns="hour", values="total_kwh", aggfunc="count", fill_value=0
        )
        max_val = max(int(pivot.to_numpy().max()), 1)

        def _heat_cell(val: int) -> str:
            ratio = min(max(float(val) / max_val, 0.0), 1.0)
            if ratio == 0:
                return "background-color: rgba(15, 23, 42, 0.35); color: #64748b;"
            if ratio < 0.4:
                return "background-color: rgba(245, 158, 11, 0.32); color: #fef3c7; font-weight: 600;"
            if ratio < 0.75:
                return "background-color: rgba(249, 115, 22, 0.48); color: #fff7ed; font-weight: 700;"
            return "background-color: rgba(244, 63, 94, 0.65); color: #ffffff; font-weight: 700;"

        st.dataframe(
            pivot.style.map(_heat_cell),
            width="stretch",
            alt="Heatmap counts of anomaly records by zone and hour",
        )

    st.subheader(t["waste_title"])
    if anomalies_df.empty:
        st.success(t["no_anomalies"])
    else:
        view_df = anomalies_df[
            [
                "timestamp",
                "zone",
                "occupancy_pct",
                "low_occupancy_threshold_pct",
                "total_kwh",
                "low_occupancy_load_threshold_kwh",
                "z_score",
                "z_score_threshold",
                "trigger_reason",
                "severity",
            ]
        ].head(25).rename(columns={
            "occupancy_pct": "Occupancy (%)",
            "low_occupancy_threshold_pct": "Low-occupancy limit (%)",
            "total_kwh": "Measured load (kWh)",
            "low_occupancy_load_threshold_kwh": "Low-occupancy load threshold (kWh)",
            "z_score": "Z-score",
            "z_score_threshold": "Z-score threshold",
            "trigger_reason": "Why flagged",
            "severity": "Severity",
        })
        st.dataframe(
            view_df.style.map(_style_severity, subset=["Severity"]),
            width="stretch",
            hide_index=True,
            alt="Top 25 anomalies with readings, detection thresholds, reasons, and severity",
        )

with tab2:
    if not force_fallback and opt.get("llm_executive_note"):
        st.markdown(f"**{t['exec_summary']}**")
        st.write(opt["llm_executive_note"])

    st.subheader(t["whatif_title"])
    scenarios = []
    for label, mult in [("Conservative (0.75x)", 0.75), ("Proposed (1.0x)", 1.0), ("Aggressive (1.25x)", 1.25)]:
        risk = "Low" if mult <= 0.75 else ("Moderate (HITL)" if mult == 1.0 else "High (Comfort Check)")
        scenarios.append({
            "Scenario": label,
            "Est. kWh Saved": round(kwh_saved * mult, 1),
            "Est. ₹ Saved": round(inr_saved * mult, 0),
            "CO₂ Avoided (kg)": round(co2_kg_saved * mult, 1),
            "Comfort / Risk": risk,
        })
    st.dataframe(pd.DataFrame(scenarios), width="stretch", hide_index=True)

    st.subheader(t["zone_plans"])
    if recs:
        zone_chart_df = pd.DataFrame([
            {"zone": r["zone"], "anomaly_hours": r["anomaly_hours"], "avg_load_kwh": r["avg_total_kwh"]}
            for r in recs
        ]).set_index("zone")
        st.bar_chart(zone_chart_df[["anomaly_hours", "avg_load_kwh"]])

    for rec in recs:
        with st.expander(
            f"🏢 {rec['zone']} — {rec['anomaly_hours']} anomaly hrs (Avg Occ: {rec['avg_occupancy_pct']}%)",
            expanded=True,
        ):
            c_rule, c_llm = st.columns(2)
            with c_rule:
                st.markdown("**Deterministic Rule / Grounding**")
                st.write(f"**Action:** {rec['recommended_action']}")
                for g in rec.get("guidelines_applied", []):
                    st.markdown(f"- {g}")
            with c_llm:
                st.markdown("**LLM Narrative vs. Fallback**")
                if force_fallback:
                    st.caption("Fallback active: deterministic setpoint rule enforced without LLM phrasing.")
                else:
                    st.caption(f"Avg Load During Anomaly: {rec['avg_total_kwh']} kWh • Model: `{GROQ_MODEL}`")
            if rec.get("requires_human_approval"):
                st.warning("Human-in-the-Loop Required: Critical zone or HIGH severity anomaly.")

with tab3:
    st.subheader(t["guardrail_title"])
    for chk in sim["validation_checks"]:
        icon = "✅" if chk["passed"] else "⚠️"
        st.markdown(f"{icon} **{chk['check']}** — {chk['detail']}")
    st.divider()
    st.subheader(t["approval_title"])
    if sim["human_approval_required"] and not anomalies_df.empty:
        st.warning(t["approve_warn"])
        c1, c2 = st.columns(2)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if c1.button(t["approve_btn"], width="stretch"):
            record = {
                "timestamp": ts,
                "reviewer": reviewer_name,
                "status": "APPROVED",
                "preset": preset,
                "kwh_saved": round(kwh_saved, 2),
                "inr_saved": round(inr_saved, 2),
                "effective_tariff": round(effective_tariff, 2),
                "anomalies": mon["anomaly_count"],
                "note": approval_note,
            }
            st.session_state.approval_history.append(record)
            st.session_state.latest_approval = record
            st.success(t["approved_msg"])
        if c2.button(t["defer_btn"], width="stretch"):
            record = {
                "timestamp": ts,
                "reviewer": reviewer_name,
                "status": "DEFERRED",
                "preset": preset,
                "kwh_saved": 0.0,
                "inr_saved": 0.0,
                "effective_tariff": round(effective_tariff, 2),
                "anomalies": mon["anomaly_count"],
                "note": approval_note,
            }
            st.session_state.approval_history.append(record)
            st.session_state.latest_approval = record
            st.error(t["deferred_msg"])
    else:
        st.success(t["low_risk_msg"])

    latest = st.session_state.latest_approval
    approved = latest is not None and latest["status"] == "APPROVED"

    if approved:
        report_rows = [
            {
                "zone": r["zone"],
                "status": "APPROVED",
                "reviewer": latest["reviewer"],
                "timestamp": latest["timestamp"],
                "preset": latest["preset"],
                "anomaly_hours": r["anomaly_hours"],
                "avg_occupancy_pct": r["avg_occupancy_pct"],
                "effective_tariff_inr": latest["effective_tariff"],
                "estimated_total_kwh_saved": latest["kwh_saved"],
                "estimated_total_inr_saved": latest["inr_saved"],
                "note": latest["note"],
                "recommended_action": r["recommended_action"],
            }
            for r in recs
        ] or [{
            "zone": "ALL_ZONES",
            "status": "APPROVED",
            "reviewer": latest["reviewer"],
            "timestamp": latest["timestamp"],
            "preset": latest["preset"],
            "anomaly_hours": 0,
            "avg_occupancy_pct": 0.0,
            "effective_tariff_inr": latest["effective_tariff"],
            "estimated_total_kwh_saved": latest["kwh_saved"],
            "estimated_total_inr_saved": latest["inr_saved"],
            "note": latest["note"],
            "recommended_action": "No zone anomalies detected; maintain baseline setpoints.",
        }]
    else:
        report_rows = [{
            "zone": r["zone"] if recs else "ALL_ZONES",
            "status": "NOT_APPROVED",
            "reviewer": reviewer_name,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "preset": preset,
            "anomaly_hours": r["anomaly_hours"] if recs else 0,
            "avg_occupancy_pct": r["avg_occupancy_pct"] if recs else 0.0,
            "effective_tariff_inr": round(effective_tariff, 2),
            "estimated_total_kwh_saved": round(kwh_saved, 2),
            "estimated_total_inr_saved": round(inr_saved, 2),
            "note": approval_note,
            "recommended_action": r["recommended_action"] if recs else "No zone anomalies detected; maintain baseline setpoints.",
        } for r in recs] or [{
            "zone": "ALL_ZONES",
            "status": "NOT_APPROVED",
            "reviewer": reviewer_name,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "preset": preset,
            "anomaly_hours": 0,
            "avg_occupancy_pct": 0.0,
            "effective_tariff_inr": round(effective_tariff, 2),
            "estimated_total_kwh_saved": round(kwh_saved, 2),
            "estimated_total_inr_saved": round(inr_saved, 2),
            "note": approval_note,
            "recommended_action": "No zone anomalies detected; maintain baseline setpoints.",
        }]

    report_csv = pd.DataFrame(report_rows).to_csv(index=False).encode("utf-8")
    handoff_lines = [
        "# EnergyPulse AI Shift Handoff Brief",
        "",
        f"- Preset: {preset}",
        f"- Detected anomalies: {mon['anomaly_count']}",
        f"- Estimated savings: {kwh_saved:.1f} kWh / ₹{inr_saved:,.2f}",
        f"- Effective tariff: ₹{effective_tariff:.2f}/kWh",
        f"- Review status: {'APPROVED' if approved else 'NOT APPROVED'}",
        f"- Reviewer: {reviewer_name}",
        f"- Note: {approval_note}",
        "",
        "## Zone Actions",
    ]
    handoff_lines.extend([
        f"- **{r['zone']}:** {r['recommended_action']} "
        f"(approval required: {'yes' if r['requires_human_approval'] else 'no'})"
        for r in recs
    ] or ["- No anomaly actions were generated."])
    handoff_md = "\n".join(handoff_lines).encode("utf-8")

    c_csv, c_md = st.columns(2)
    c_csv.download_button(
        t["download_csv"],
        data=report_csv,
        file_name="energypulse_action_report.csv",
        mime="text/csv",
        width="stretch",
    )
    c_md.download_button(
        t["download_md"],
        data=handoff_md,
        file_name="energypulse_shift_handoff.md",
        mime="text/markdown",
        width="stretch",
    )

    st.divider()
    st.subheader("Predicted vs. measured savings")
    st.caption(
        "Compare two CSV periods with the same zones. Energy is normalized to average "
        "kWh per observed day; this is an observed change, not proof the recommended "
        "action caused it. Weather, occupancy, and operating hours can affect usage."
    )
    baseline_file = st.file_uploader(
        "Baseline period CSV (before action)",
        type=["csv"],
        key="savings_baseline_upload",
    )
    post_file = st.file_uploader(
        "Post-action period CSV (after action)",
        type=["csv"],
        key="savings_post_upload",
    )

    comparison = None
    if baseline_file is not None and post_file is not None:
        try:
            baseline_df = load_energy_data(baseline_file)
            post_df = load_energy_data(post_file)
            comparison = compare_savings_periods(
                baseline_df,
                post_df,
                occ_threshold=occ_threshold,
                hvac_reduction_pct=hvac_cut,
                lighting_reduction_pct=light_cut,
            )
        except (ValueError, pd.errors.ParserError) as exc:
            st.error(f"Comparison data error: {exc}")
        else:
            st.caption(
                f"Baseline: {comparison['baseline_start']} to {comparison['baseline_end']} "
                f"({comparison['baseline_days']} observed days) · "
                f"Post-action: {comparison['post_start']} to {comparison['post_end']} "
                f"({comparison['post_days']} observed days)"
            )
            metric_cols = st.columns(4)
            metric_cols[0].metric(
                "Baseline average",
                f"{comparison['baseline_daily_kwh']:,.2f} kWh/day",
            )
            metric_cols[1].metric(
                "Post-action average",
                f"{comparison['post_daily_kwh']:,.2f} kWh/day",
            )
            metric_cols[2].metric(
                "Predicted savings",
                f"{comparison['predicted_savings_daily_kwh']:,.2f} kWh/day",
            )
            metric_cols[3].metric(
                "Observed change",
                f"{comparison['measured_savings_daily_kwh']:+,.2f} kWh/day",
                help="Positive means lower average daily use after the action; negative means usage increased.",
            )
            st.dataframe(
                pd.DataFrame(comparison["zone_breakdown"]),
                width="stretch",
                hide_index=True,
                alt="Predicted and observed daily energy changes for each zone",
            )
            if st.button(
                "Save comparison to SQLite history",
                disabled=not reviewer_name.strip(),
                key="save_savings_comparison",
            ):
                try:
                    comparison_id = save_savings_comparison(
                        comparison,
                        reviewer=reviewer_name,
                        note=approval_note,
                    )
                except (OSError, ValueError, sqlite3.Error) as exc:
                    st.error(f"Could not save comparison: {exc}")
                else:
                    st.success(f"Comparison {comparison_id} saved to {DEFAULT_DB_PATH}.")

    st.subheader("Saved comparison history")
    try:
        history = load_savings_history()
    except (sqlite3.Error, ValueError) as exc:
        st.error(f"Could not read saved comparisons: {exc}")
        history = []
    if history:
        history_table = pd.DataFrame(history).drop(columns=["zone_breakdown"])
        st.dataframe(
            history_table.head(20),
            width="stretch",
            hide_index=True,
            alt="Saved predicted and measured energy-savings comparisons",
        )
        for record in history[:5]:
            with st.expander(
                f"Comparison {record['id']} · {record['baseline_start']} to "
                f"{record['post_end']} · {record['reviewer']}"
            ):
                st.dataframe(
                    pd.DataFrame(record["zone_breakdown"]),
                    width="stretch",
                    hide_index=True,
                    alt=f"Zone-level savings details for comparison {record['id']}",
                )
    else:
        st.info("No saved comparisons yet.")

with tab4:
    st.subheader(t["trace_title"])
    for step in res["execution_trace"]:
        st.code(step)

    st.subheader(t["memory_title"])
    if st.session_state.approval_history:
        st.dataframe(
            pd.DataFrame(st.session_state.approval_history),
            width="stretch",
            hide_index=True,
            alt="Audit trail of facility manager approval decisions",
        )
    else:
        st.caption(t["no_memory"])

with tab5:
    st.subheader(t["chat_title"])
    st.caption(t["chat_caption"])
    st.caption(t["voice_caption"])

    if not st.session_state.chat_history:
        st.chat_message("assistant").markdown(t["welcome"])

    for message_index, message in enumerate(st.session_state.chat_history):
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                VOICE_PLAYER(
                    data={
                        "text": message["content"],
                        "speech_language": VOICE_LANGUAGES[selected_lang][1],
                        "listen_label": t["voice_listen"],
                        "stop_label": t["voice_stop"],
                        "unsupported_label": t["voice_unsupported"],
                    },
                    key=f"voice_player_{message_index}",
                )

    question = st.chat_input(
        placeholder=t["chat_placeholder"],
        accept_audio=True,
        audio_sample_rate=16000,
        max_upload_size=25,
        key="energy_chat_input",
    )
    if question:
        user_question = question.text.strip()
        if question.audio is not None:
            api_key = _get_groq_api_key()
            if not api_key:
                st.error(t["voice_missing_api"])
                user_question = ""
            else:
                try:
                    with st.spinner(t["voice_transcribing"]):
                        transcript = transcribe_audio(
                            question.audio.getvalue(),
                            VOICE_LANGUAGES[selected_lang][0],
                            api_key,
                        )
                    user_question = "\n".join(
                        part for part in (user_question, transcript) if part
                    )
                except Exception as exc:
                    st.error(f"{t['voice_error']} ({type(exc).__name__}: {exc})")
                    user_question = ""

        if user_question:
            st.session_state.chat_history.append({"role": "user", "content": user_question})
            with st.chat_message("user"):
                st.markdown(user_question)

            top_zones = ", ".join(r["zone"] for r in recs[:5]) or "None"
            context_summary = (
                f"Preset: {preset}; anomaly count: {mon['anomaly_count']}; "
                f"worst zone: {worst_zone}; affected zones: {top_zones}; "
                f"kWh saved: {kwh_saved:.1f}; ₹ saved: {inr_saved:.2f}; "
                f"monthly ₹ savings: {monthly_projected_inr:.2f}; "
                f"CO₂ avoided: {co2_kg_saved:.1f} kg; effective tariff: "
                f"₹{effective_tariff:.2f}/kWh; HITL approval required: "
                f"{sim['human_approval_required']}"
            )
            answer = _ask_energy_agent(
                user_question,
                context_summary,
                t["llm_lang"],
                force_fallback,
            )
            st.session_state.chat_history.append({"role": "assistant", "content": answer})
            with st.chat_message("assistant"):
                st.markdown(answer)
                VOICE_PLAYER(
                    data={
                        "text": answer,
                        "speech_language": VOICE_LANGUAGES[selected_lang][1],
                        "listen_label": t["voice_listen"],
                        "stop_label": t["voice_stop"],
                        "unsupported_label": t["voice_unsupported"],
                    },
                    key=f"voice_player_{len(st.session_state.chat_history) - 1}",
                )

with tab6:
    st.subheader(t["forecast_title"])
    st.caption(t["forecast_caption"])

    try:
        forecast, historical_p90_kwh = forecast_next_24_hours(
            df,
            tariff_inr=effective_tariff,
            co2_kg_per_kwh=INDIA_CO2_KG_PER_KWH,
            now=_browser_local_now(),
        )
    except ValueError as exc:
        st.error(f"Could not generate the energy forecast: {exc}")
    else:
        peak_hour = forecast.loc[forecast["predicted_kwh"].idxmax()]
        energy_col, cost_col, carbon_col, peak_col = st.columns(4)
        energy_col.metric(t["forecast_energy"], f"{forecast['predicted_kwh'].sum():,.1f} kWh")
        cost_col.metric(t["forecast_cost"], f"₹{forecast['predicted_cost_inr'].sum():,.0f}")
        carbon_col.metric(t["forecast_carbon"], f"{forecast['predicted_co2_kg'].sum():,.1f} kg")
        peak_col.metric(
            t["forecast_peak"],
            f"{peak_hour['predicted_kwh']:,.1f} kWh",
            delta=pd.Timestamp(peak_hour["timestamp"]).strftime("%a %d %b %H:%M"),
            delta_color="off",
        )
        st.caption(
            f"{t['forecast_benchmark']}: {historical_p90_kwh:,.1f} kWh/hour. "
            "Alerts flag forecast hours above this dataset-derived benchmark."
        )

        chart_data = forecast[["timestamp", "predicted_kwh"]].copy()
        chart_data["hour"] = chart_data["timestamp"].dt.strftime("%a %d %b %H:%M")
        chart_data["historical_p90_kwh"] = historical_p90_kwh
        st.echarts_chart(
            {
                "legend": {},
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": chart_data[["hour", "predicted_kwh", "historical_p90_kwh"]]},
                "xAxis": {"type": "category", "axisLabel": {"rotate": 35}},
                "yAxis": {"type": "value", "name": "kWh/hour"},
                "series": [
                    {
                        "type": "line",
                        "name": t["forecast_hourly_series"],
                        "showSymbol": False,
                        "encode": {"x": "hour", "y": "predicted_kwh"},
                    },
                    {
                        "type": "line",
                        "name": t["forecast_benchmark"],
                        "showSymbol": False,
                        "lineStyle": {"type": "dashed"},
                        "encode": {"x": "hour", "y": "historical_p90_kwh"},
                    },
                ],
            },
            alt=t["forecast_chart"],
        )

        st.subheader(t["forecast_alerts"])
        alerts = forecast.loc[forecast["alert"]].copy()
        if alerts.empty:
            st.success(t["forecast_no_alerts"])
        else:
            st.warning(t["forecast_alert_count"].format(count=len(alerts)))
            alerts["Time"] = alerts["timestamp"].dt.strftime("%a %d %b %H:%M")
            st.dataframe(
                alerts[["Time", "predicted_kwh", "predicted_cost_inr", "predicted_co2_kg", "top_zone"]]
                .rename(columns={
                    "predicted_kwh": "Projected kWh",
                    "predicted_cost_inr": "Projected cost (₹)",
                    "predicted_co2_kg": "Projected CO₂ (kg)",
                    "top_zone": "Highest-load zone",
                }),
                width="stretch",
                hide_index=True,
                alt="Projected hours exceeding the historical load benchmark, with the highest-load zone",
            )
            st.info(
                "Review occupancy and equipment schedules in the flagged zone before taking action. "
                "This forecast does not control building equipment."
            )
