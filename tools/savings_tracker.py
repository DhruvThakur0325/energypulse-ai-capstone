"""Compare predicted energy savings with later meter readings."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Union

import numpy as np
import pandas as pd

from tools.energy_tools import detect_energy_anomalies, simulate_savings


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "savings_history.sqlite3"


def _prepare_period(df: pd.DataFrame, label: str) -> pd.DataFrame:
    if df.empty:
        raise ValueError(f"{label} period has no readings.")
    required = {"timestamp", "zone", "total_kwh"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{label} period is missing required columns: {sorted(missing)}")

    prepared = df.copy()
    prepared["timestamp"] = pd.to_datetime(prepared["timestamp"], errors="coerce")
    if prepared["timestamp"].isna().any():
        raise ValueError(f"{label} period contains invalid timestamps.")

    prepared["total_kwh"] = pd.to_numeric(prepared["total_kwh"], errors="coerce")
    totals = prepared["total_kwh"].to_numpy(dtype=float)
    if not np.isfinite(totals).all():
        raise ValueError(f"{label} period contains missing or non-finite total_kwh readings.")

    if prepared["zone"].isna().any():
        raise ValueError(f"{label} period contains readings without a zone.")
    prepared["zone"] = prepared["zone"].astype(str).str.strip()
    if prepared["zone"].eq("").any():
        raise ValueError(f"{label} period contains readings with an empty zone.")
    return prepared


def _daily_totals(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    daily_by_zone = (
        df.assign(day=df["timestamp"].dt.normalize())
        .groupby(["day", "zone"])["total_kwh"]
        .sum()
    )
    daily_total = daily_by_zone.groupby(level="day").sum()
    return daily_total, daily_by_zone.groupby(level="zone").mean()


def _validate_daily_coverage(df: pd.DataFrame, label: str) -> dict:
    dated = df.assign(day=df["timestamp"].dt.normalize())
    samples = dated.groupby(["day", "zone"]).size()
    expected_samples = dated["day"].nunique() * dated["zone"].nunique()
    if len(samples) != expected_samples:
        raise ValueError(
            f"{label} period must contain readings for every zone on every observed date."
        )
    if samples.nunique() != 1:
        raise ValueError(
            f"{label} period has inconsistent readings per zone/day; "
            "use complete periods with the same sampling frequency."
        )
    return samples.groupby(level="zone").first().to_dict()


def compare_savings_periods(
    baseline_df: pd.DataFrame,
    post_df: pd.DataFrame,
    occ_threshold: int = 20,
    hvac_reduction_pct: float = 0.25,
    lighting_reduction_pct: float = 0.40,
) -> dict:
    """Return estimated and observed average daily savings for two CSV periods."""
    baseline = _prepare_period(baseline_df, "Baseline")
    post = _prepare_period(post_df, "Post-action")

    baseline_zones = set(baseline["zone"])
    post_zones = set(post["zone"])
    if baseline_zones != post_zones:
        raise ValueError(
            "Baseline and post-action CSVs must contain the same zones. "
            f"Missing after action: {sorted(baseline_zones - post_zones)}; "
            f"new after action: {sorted(post_zones - baseline_zones)}."
        )
    baseline_samples = _validate_daily_coverage(baseline, "Baseline")
    post_samples = _validate_daily_coverage(post, "Post-action")
    if baseline_samples != post_samples:
        raise ValueError(
            "Baseline and post-action CSVs must use the same readings per zone/day "
            "so their sampling frequencies are comparable."
        )

    baseline_daily, baseline_zone_daily = _daily_totals(baseline)
    post_daily, post_zone_daily = _daily_totals(post)
    baseline_days = len(baseline_daily)
    post_days = len(post_daily)
    if not baseline_days or not post_days:
        raise ValueError("Both periods must contain at least one day of readings.")

    anomalies = detect_energy_anomalies(baseline, occ_threshold=occ_threshold)
    predicted_total = simulate_savings(
        anomalies,
        hvac_reduction_pct=hvac_reduction_pct,
        lighting_reduction_pct=lighting_reduction_pct,
    )["kwh_saved"]
    predicted_by_zone = {}
    if not anomalies.empty:
        zone_savings = (
            anomalies.assign(
                estimated_kwh=(
                    anomalies["hvac_kwh"] * hvac_reduction_pct
                    + anomalies["lighting_kwh"] * lighting_reduction_pct
                )
            )
            .groupby("zone")["estimated_kwh"]
            .sum()
            .div(baseline_days)
        )
        predicted_by_zone = zone_savings.to_dict()

    zone_breakdown = []
    for zone in sorted(baseline_zones):
        baseline_kwh = float(baseline_zone_daily[zone])
        post_kwh = float(post_zone_daily[zone])
        zone_breakdown.append({
            "zone": zone,
            "baseline_daily_kwh": round(baseline_kwh, 4),
            "post_daily_kwh": round(post_kwh, 4),
            "predicted_savings_daily_kwh": round(
                float(predicted_by_zone.get(zone, 0.0)), 4
            ),
            "measured_savings_daily_kwh": round(baseline_kwh - post_kwh, 4),
        })

    baseline_start = baseline["timestamp"].min()
    baseline_end = baseline["timestamp"].max()
    post_start = post["timestamp"].min()
    post_end = post["timestamp"].max()
    return {
        "baseline_start": baseline_start.strftime("%Y-%m-%d"),
        "baseline_end": baseline_end.strftime("%Y-%m-%d"),
        "baseline_days": baseline_days,
        "post_start": post_start.strftime("%Y-%m-%d"),
        "post_end": post_end.strftime("%Y-%m-%d"),
        "post_days": post_days,
        "baseline_daily_kwh": round(float(baseline_daily.mean()), 4),
        "post_daily_kwh": round(float(post_daily.mean()), 4),
        "predicted_savings_daily_kwh": round(predicted_total / baseline_days, 4),
        "measured_savings_daily_kwh": round(
            float(baseline_daily.mean() - post_daily.mean()), 4
        ),
        "zone_breakdown": zone_breakdown,
    }


def save_savings_comparison(
    comparison: dict,
    reviewer: str,
    note: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> int:
    """Persist comparison summaries and zone breakdowns, not raw meter readings."""
    if not reviewer.strip():
        raise ValueError("Reviewer name is required to save a comparison.")

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS savings_comparisons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    baseline_start TEXT NOT NULL,
                    baseline_end TEXT NOT NULL,
                    baseline_days INTEGER NOT NULL,
                    post_start TEXT NOT NULL,
                    post_end TEXT NOT NULL,
                    post_days INTEGER NOT NULL,
                    baseline_daily_kwh REAL NOT NULL,
                    post_daily_kwh REAL NOT NULL,
                    predicted_savings_daily_kwh REAL NOT NULL,
                    measured_savings_daily_kwh REAL NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT NOT NULL,
                    zone_breakdown_json TEXT NOT NULL
                )
                """
            )
            cursor = connection.execute(
                """
                INSERT INTO savings_comparisons (
                    created_at, baseline_start, baseline_end, baseline_days,
                    post_start, post_end, post_days, baseline_daily_kwh,
                    post_daily_kwh, predicted_savings_daily_kwh,
                    measured_savings_daily_kwh, reviewer, note, zone_breakdown_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                    comparison["baseline_start"],
                    comparison["baseline_end"],
                    comparison["baseline_days"],
                    comparison["post_start"],
                    comparison["post_end"],
                    comparison["post_days"],
                    comparison["baseline_daily_kwh"],
                    comparison["post_daily_kwh"],
                    comparison["predicted_savings_daily_kwh"],
                    comparison["measured_savings_daily_kwh"],
                    reviewer.strip(),
                    note.strip(),
                    json.dumps(comparison["zone_breakdown"], allow_nan=False),
                ),
            )
            return int(cursor.lastrowid)


def load_savings_history(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> list[dict]:
    """Read saved comparison summaries, returning an empty list before first save."""
    path = Path(db_path)
    if not path.exists():
        return []

    with closing(sqlite3.connect(path, timeout=10)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT * FROM savings_comparisons ORDER BY id DESC"
        ).fetchall()
    history = []
    for row in rows:
        record = dict(row)
        record["zone_breakdown"] = json.loads(record.pop("zone_breakdown_json"))
        history.append(record)
    return history
