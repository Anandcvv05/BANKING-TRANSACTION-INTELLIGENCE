"""Rule R04 – Transactions in Distant Locations Within a Short Time (Haversine)."""

from __future__ import annotations

import math
from typing import Tuple

import pandas as pd

from .. import config

EARTH_RADIUS_KM = 6371.0

ALERT_COLUMNS = [
    "transaction_id",
    "account_id",
    "detection_rule",
    "rule_name",
    "reason_for_flagging",
    "rule_metric_value",
    "related_transaction_ids",
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def _extract_coordinates(row: pd.Series, has_lat_lon_cols: bool) -> Tuple[float, float] | None:
    """Return (lat, lon) from explicit coordinate columns or documented city mapping."""
    if has_lat_lon_cols:
        lat = row.get("latitude")
        lon = row.get("longitude")
        if pd.notna(lat) and pd.notna(lon):
            try:
                return (float(lat), float(lon))
            except (TypeError, ValueError):
                return None
    return config.resolve_city_coordinates(row.get("transaction_location"))


def detect_distant_location_transactions(
    df: pd.DataFrame,
    max_time_minutes: int | None = None,
    min_distance_km: float | None = None,
    exclude_negative_refunds: bool | None = None,
) -> pd.DataFrame:
    """Flag consecutive same-account transactions exceeding distance & time thresholds.

    Uses explicit `latitude`/`longitude` columns when present, otherwise resolves
    known city names via `config.CITY_COORDINATES` (documented WGS84 centers) and
    computes exact Haversine distance. Missing or unmapped locations are skipped
    safely (never assumed suspicious simply because strings differ).
    """
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    max_min = config.R04_MAX_TIME_MINUTES if max_time_minutes is None else int(max_time_minutes)
    min_km = config.R04_MIN_DISTANCE_KM if min_distance_km is None else float(min_distance_km)
    excl_neg = (
        config.EXCLUDE_NEGATIVE_REFUNDS_IN_VELOCITY
        if exclude_negative_refunds is None
        else bool(exclude_negative_refunds)
    )

    work = df.copy()
    if excl_neg:
        work = work.loc[work["transaction_amount"] > 0]
    if work.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    has_lat_lon_cols = {"latitude", "longitude"}.issubset(work.columns)
    rule_name = str(config.RULE_METADATA["R04"]["name"])
    rows = []

    for account_id, group in work.groupby("account_id", sort=True):
        g = group.sort_values(["transaction_timestamp", "transaction_id"], kind="mergesort").reset_index(drop=True)
        prev_row = None
        prev_coords = None

        for _, row in g.iterrows():
            curr_coords = _extract_coordinates(row, has_lat_lon_cols)
            if curr_coords is None:
                # Skip unmapped/NULL locations without fabricating distance or chaining past gap
                prev_row = None
                prev_coords = None
                continue

            if prev_row is not None and prev_coords is not None:
                delta_min = (
                    row["transaction_timestamp"] - prev_row["transaction_timestamp"]
                ).total_seconds() / 60.0
                if 0.0 <= delta_min <= float(max_min):
                    dist_km = haversine_km(
                        prev_coords[0], prev_coords[1], curr_coords[0], curr_coords[1]
                    )
                    if dist_km > min_km:
                        prev_loc = prev_row.get("transaction_location") or f"({prev_coords[0]:.2f},{prev_coords[1]:.2f})"
                        curr_loc = row.get("transaction_location") or f"({curr_coords[0]:.2f},{curr_coords[1]:.2f})"
                        prev_tid = str(prev_row["transaction_id"])
                        curr_tid = str(row["transaction_id"])
                        coord_src = "explicit lat/lon" if (
                            has_lat_lon_cols
                            and pd.notna(row.get("latitude"))
                            and pd.notna(row.get("longitude"))
                            and pd.notna(prev_row.get("latitude"))
                            and pd.notna(prev_row.get("longitude"))
                        ) else "city-center coordinate map"
                        rows.append(
                            {
                                "transaction_id": curr_tid,
                                "account_id": str(account_id),
                                "detection_rule": "R04",
                                "rule_name": rule_name,
                                "reason_for_flagging": (
                                    f"Consecutive transactions from {prev_loc} ({prev_tid}) to "
                                    f"{curr_loc} ({curr_tid}) are {dist_km:,.1f} km apart "
                                    f"(>{min_km:,.0f} km threshold, via {coord_src}) within "
                                    f"{delta_min:.1f} min (<={max_min} min threshold)."
                                ),
                                "rule_metric_value": f"{dist_km:.2f}",
                                "related_transaction_ids": prev_tid,
                            }
                        )

            prev_row = row
            prev_coords = curr_coords

    return pd.DataFrame(rows, columns=ALERT_COLUMNS)
