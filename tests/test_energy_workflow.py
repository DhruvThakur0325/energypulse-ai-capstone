import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from tools.energy_tools import detect_energy_anomalies, is_energy_chat_question
from tools.forecasting import forecast_next_24_hours
from tools.voice_agent import transcribe_audio
from tools.savings_tracker import (
    compare_savings_periods,
    load_savings_history,
    save_savings_comparison,
)


def _period(rows):
    return pd.DataFrame(
        rows,
        columns=[
            "timestamp",
            "zone",
            "occupancy_pct",
            "outside_temp_c",
            "hvac_setpoint_c",
            "hvac_kwh",
            "lighting_kwh",
            "equipment_kwh",
            "total_kwh",
        ],
    )


class ChatScopeTests(unittest.TestCase):
    def test_energy_question_is_in_scope(self):
        self.assertTrue(is_energy_chat_question("Which zone has the highest HVAC anomaly?"))
        self.assertTrue(is_energy_chat_question("Explain the monthly savings and CO2 impact"))

    def test_off_topic_question_is_rejected(self):
        self.assertFalse(is_energy_chat_question("Write Python code for a sorting algorithm"))
        self.assertFalse(is_energy_chat_question("What will the weather be tomorrow?"))
        self.assertFalse(is_energy_chat_question("Tell me a joke"))


class VoiceTranscriptionTests(unittest.TestCase):
    @patch("tools.voice_agent.Groq")
    def test_transcribes_recorded_wav_in_selected_language(self, groq_client):
        groq_client.return_value.audio.transcriptions.create.return_value.text = (
            "Which zone has the highest energy use?"
        )

        transcript = transcribe_audio(b"wav-data", "en", "test-api-key")

        self.assertEqual(transcript, "Which zone has the highest energy use?")
        groq_client.assert_called_once_with(api_key="test-api-key")
        groq_client.return_value.audio.transcriptions.create.assert_called_once_with(
            model="whisper-large-v3-turbo",
            file=("voice-message.wav", b"wav-data", "audio/wav"),
            language="en",
            response_format="json",
        )

    def test_rejects_empty_audio_before_calling_api(self):
        with self.assertRaisesRegex(ValueError, "audio is empty"):
            transcribe_audio(b"", "en", "test-api-key")

    def test_rejects_missing_api_key_before_calling_api(self):
        with self.assertRaisesRegex(ValueError, "GROQ_API_KEY"):
            transcribe_audio(b"wav-data", "en", "")

    @patch("tools.voice_agent.Groq")
    def test_rejects_recordings_without_detected_speech(self, groq_client):
        groq_client.return_value.audio.transcriptions.create.return_value.text = "  "

        with self.assertRaisesRegex(ValueError, "No speech was detected"):
            transcribe_audio(b"wav-data", "en", "test-api-key")


def _comparison_periods():
    baseline = _period([
        ("2026-01-01 00:00", "Office", 10, 20, 24, 40, 10, 50, 100),
        ("2026-01-01 00:00", "Lobby", 50, 20, 24, 10, 10, 30, 50),
        ("2026-01-02 00:00", "Office", 10, 20, 24, 40, 10, 50, 100),
        ("2026-01-02 00:00", "Lobby", 50, 20, 24, 10, 10, 30, 50),
    ])
    post = _period([
        ("2026-02-01 00:00", "Office", 10, 20, 24, 30, 10, 40, 80),
        ("2026-02-01 00:00", "Lobby", 50, 20, 24, 10, 10, 30, 50),
    ])
    return baseline, post


class AnomalyEvidenceTests(unittest.TestCase):
    def test_low_occupancy_anomaly_includes_trigger_and_thresholds(self):
        df = _period([
            ("2026-01-01 00:00", "Office", 10, 20, 24, 5, 2, 3, 10),
            ("2026-01-01 01:00", "Office", 10, 20, 24, 10, 5, 5, 20),
        ])

        anomaly = detect_energy_anomalies(df).iloc[0]

        self.assertEqual(anomaly["trigger_reason"], "Low occupancy with high energy use")
        self.assertEqual(anomaly["low_occupancy_threshold_pct"], 20)
        self.assertAlmostEqual(anomaly["low_occupancy_load_threshold_kwh"], 17.25)
        self.assertEqual(anomaly["z_score_threshold"], 1.8)

    def test_high_z_score_anomaly_explains_rule(self):
        df = _period([
            (f"2026-01-01 {hour:02}:00", "Office", 80, 20, 24, kwh, 0, 0, kwh)
            for hour, kwh in enumerate([1, 1, 1, 1, 1, 30])
        ])

        anomalies = detect_energy_anomalies(df)

        self.assertIn("High z-score", anomalies["trigger_reason"].tolist())


class EnergyForecastTests(unittest.TestCase):
    def test_forecast_uses_zone_hour_averages_and_calculates_cost_and_carbon(self):
        readings = _period([
            ("2026-01-01 09:00", "Office", 10, 20, 24, 6, 2, 2, 10),
            ("2026-01-01 09:00", "Lobby", 10, 20, 24, 2, 1, 1, 4),
            ("2026-01-02 09:00", "Office", 10, 20, 24, 8, 2, 4, 14),
            ("2026-01-02 09:00", "Lobby", 10, 20, 24, 1, 1, 0, 2),
        ])

        forecast, historical_p90 = forecast_next_24_hours(
            readings, tariff_inr=10, co2_kg_per_kwh=0.82,
            now=pd.Timestamp("2026-01-03 08:35"),
        )

        first_hour = forecast.iloc[0]
        self.assertEqual(len(forecast), 24)
        self.assertEqual(first_hour["timestamp"], pd.Timestamp("2026-01-03 09:00"))
        self.assertEqual(first_hour["predicted_kwh"], 15)
        self.assertEqual(first_hour["predicted_cost_inr"], 150)
        self.assertAlmostEqual(first_hour["predicted_co2_kg"], 12.3)
        self.assertEqual(first_hour["top_zone"], "Office")
        self.assertEqual(historical_p90, 15.8)

    def test_forecast_alerts_when_projection_exceeds_historic_p90(self):
        readings = _period([
            (f"2026-01-{day:02} 01:00", "Office", 10, 20, 24, 10, 0, 0, 10)
            for day in range(1, 10)
        ] + [
            ("2026-01-10 02:00", "Office", 10, 20, 24, 100, 0, 0, 100),
        ])

        forecast, historical_p90 = forecast_next_24_hours(
            readings, tariff_inr=8.5, co2_kg_per_kwh=0.82,
            now=pd.Timestamp("2026-01-10 01:00"),
        )
        high_hour = forecast.loc[forecast["timestamp"].dt.hour == 2].iloc[0]

        self.assertAlmostEqual(historical_p90, 19)
        self.assertEqual(high_hour["predicted_kwh"], 100)
        self.assertTrue(high_hour["alert"])

    def test_forecast_rejects_data_without_valid_energy_readings(self):
        readings = _period([
            ("not-a-date", "Office", 10, 20, 24, 1, 1, 1, -1),
        ])

        with self.assertRaisesRegex(ValueError, "valid timestamps"):
            forecast_next_24_hours(readings, tariff_inr=8.5, co2_kg_per_kwh=0.82)


class MeasuredSavingsTests(unittest.TestCase):
    def test_comparison_normalizes_by_observed_days_and_includes_zones(self):
        baseline, post = _comparison_periods()

        comparison = compare_savings_periods(baseline, post)

        self.assertEqual(comparison["baseline_days"], 2)
        self.assertEqual(comparison["post_days"], 1)
        self.assertEqual(comparison["baseline_daily_kwh"], 150)
        self.assertEqual(comparison["post_daily_kwh"], 130)
        self.assertEqual(comparison["predicted_savings_daily_kwh"], 14)
        self.assertEqual(comparison["measured_savings_daily_kwh"], 20)
        office = next(row for row in comparison["zone_breakdown"] if row["zone"] == "Office")
        self.assertEqual(office["measured_savings_daily_kwh"], 20)

    def test_comparison_rejects_different_zone_sets(self):
        baseline, post = _comparison_periods()
        post = post[post["zone"] == "Office"]

        with self.assertRaisesRegex(ValueError, "same zones"):
            compare_savings_periods(baseline, post)

    def test_comparison_rejects_missing_zone_day(self):
        baseline, post = _comparison_periods()
        baseline = baseline.drop(index=1)

        with self.assertRaisesRegex(ValueError, "every zone on every observed date"):
            compare_savings_periods(baseline, post)

    def test_comparison_history_persists_summary_and_zone_details(self):
        baseline, post = _comparison_periods()
        comparison = compare_savings_periods(baseline, post)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "history.sqlite3"
            comparison_id = save_savings_comparison(
                comparison,
                reviewer="Facility Manager",
                note="Reviewed",
                db_path=db_path,
            )
            history = load_savings_history(db_path)

        self.assertEqual(history[0]["id"], comparison_id)
        self.assertEqual(history[0]["reviewer"], "Facility Manager")
        self.assertEqual(history[0]["measured_savings_daily_kwh"], 20)
        self.assertEqual(len(history[0]["zone_breakdown"]), 2)


if __name__ == "__main__":
    unittest.main()
