"""Historical-pattern energy forecasts for the dashboard."""
from __future__ import annotations

from datetime import datetime
import math

import pandas as pd


def forecast_next_24_hours(
    df: pd.DataFrame,
    tariff_inr: float,
    co2_kg_per_kwh: float,
    now: datetime | pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, float]:
    """Estimate 24 hourly loads from zone/hour averages and return the historic P90."""
    required = {"timestamp", "zone", "total_kwh"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Forecast data is missing required columns: {sorted(missing)}")
    if not math.isfinite(tariff_inr) or tariff_inr < 0:
        raise ValueError("Tariff must be a finite, non-negative number.")
    if not math.isfinite(co2_kg_per_kwh) or co2_kg_per_kwh < 0:
        raise ValueError("CO2 factor must be a finite, non-negative number.")

    history = df[["timestamp", "zone", "total_kwh"]].copy()
    history["timestamp"] = pd.to_datetime(history["timestamp"], errors="coerce")
    history["zone"] = history["zone"].where(history["zone"].notna()).astype("string").str.strip()
    history["total_kwh"] = pd.to_numeric(history["total_kwh"], errors="coerce")
    valid_rows = (
        history["timestamp"].notna()
        & history["zone"].notna()
        & history["zone"].ne("")
        & history["total_kwh"].notna()
        & history["total_kwh"].ge(0)
        & history["total_kwh"].map(math.isfinite)
    )
    history = history.loc[valid_rows].copy()
    if history.empty:
        raise ValueError("Forecast data needs valid timestamps, zones, and non-negative energy readings.")

    history["hour"] = history["timestamp"].dt.hour
    zone_hour_means = history.groupby(["zone", "hour"])["total_kwh"].mean()
    zone_means = history.groupby("zone")["total_kwh"].mean()
    hourly_totals = history.groupby("timestamp")["total_kwh"].sum()
    historical_p90_kwh = float(hourly_totals.quantile(0.90))

    current_time = pd.Timestamp.now().astimezone() if now is None else pd.Timestamp(now)
    first_hour = current_time.floor("h") + pd.Timedelta(hours=1)
    future_hours = pd.date_range(start=first_hour, periods=24, freq="h")
    forecasts = []

    for timestamp in future_hours:
        zone_loads = {
            zone: float(zone_hour_means.get((zone, timestamp.hour), average))
            for zone, average in zone_means.items()
        }
        predicted_kwh = sum(zone_loads.values())
        forecasts.append({
            "timestamp": timestamp,
            "predicted_kwh": predicted_kwh,
            "predicted_cost_inr": predicted_kwh * tariff_inr,
            "predicted_co2_kg": predicted_kwh * co2_kg_per_kwh,
            "top_zone": max(zone_loads, key=zone_loads.get),
            "alert": predicted_kwh > historical_p90_kwh,
        })

    return pd.DataFrame(forecasts), historical_p90_kwh
