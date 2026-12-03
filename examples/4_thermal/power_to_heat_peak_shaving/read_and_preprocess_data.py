import warnings
from pathlib import Path
from typing import Tuple
import math

import numpy as np
import pandas as pd

INPUT_DIRECTORY = Path(__file__).resolve().parent / "input"

def read_pv_profile(
    input_path: Path,
    time_index: pd.DatetimeIndex,
    pv_peak_power_kwp: float,
) -> pd.Series:
    """Map the 2019 example profile by calendar position to the target year."""
    if pv_peak_power_kwp < 0:
        raise ValueError("PV peak power must be non-negative.")

    if (
        time_index.empty
        or time_index.hasnans
        or time_index.has_duplicates
        or not time_index.is_monotonic_increasing
    ):
        raise ValueError("Simulation timestamps must be valid, unique and sorted.")

    if not (
        time_index.to_series()
        .diff()
        .iloc[1:]
        .eq(pd.Timedelta(minutes=15))
        .all()
    ):
        raise ValueError("PV integration requires quarter-hourly simulation steps.")

    data = pd.read_csv(
        input_path,
        usecols=["time", "pv_generation_1_kwp"],
        index_col="time",
        parse_dates=["time"],
    )

    if (
        not isinstance(data.index, pd.DatetimeIndex)
        or data.empty
        or data.index.hasnans
        or data.index.has_duplicates
        or not data.index.is_monotonic_increasing
    ):
        raise ValueError("PV source timestamps must be valid, unique and sorted.")

    normalized_power = pd.to_numeric(
        data["pv_generation_1_kwp"],
        errors="raise",
    )

    if (
        normalized_power.isna().any()
        or normalized_power.lt(0).any()
    ):
        raise ValueError("PV source power must be non-negative.")

    # Use month/day/time rather than matching different calendar years.
    calendar_profile = pd.Series(
        normalized_power.to_numpy(),
        index=data.index.strftime("%m-%d %H:%M:%S"),
    )
    target_keys = time_index.strftime("%m-%d %H:%M:%S")

    aligned = calendar_profile.reindex(target_keys)
    missing = aligned.isna()

    if missing.any():
        warnings.warn(
            f"PV profile is missing for {int(missing.sum())} simulation "
            "intervals; using zero generation as configured. "
            "This includes February 29 if present in the simulation period.",
            UserWarning,
            stacklevel=2,
        )

    warnings.warn(
        "PV example data from 2019 are mapped by month/day/time to the "
        "simulation calendar; this is a synthetic generation scenario.",
        UserWarning,
        stacklevel=2,
    )

    return pd.Series(
        aligned.fillna(0.0).to_numpy() * pv_peak_power_kwp,
        index=time_index,
        name="pv_generation_kw",
    )

def read_power_demand(input_path: Path,) -> Tuple[pd.Series, pd.Series]:
    heat_column = "Qdot_heater_air_total"
    electricity_column = (
        "2:P_elec:time_series_meas_data:TypeTimeSeries:P_elec:no_dim_check:current:./sim_out_fuel.csv"
    )
    
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Read heat demand in W and electricity demand in kW.
    - Convert heat demand to kW and return both demands as non-positive loads.

    Reasoning:
    - nrgise uses kW and negative power for consumption.
    - Electricity is already in kW and must not be divided by 1000.

    Assumptions and Limitations:
    - Source demand values are non-negative.
    - Missing values remain missing.
    - Original timestamps are retained; the two profiles are not aligned here.
    - Temporal overlap must be checked before joint simulation.

    Confidence Level: High
    """
    
    data = pd.read_csv(
        input_path,
        sep=";",
        usecols=["date_time", heat_column, electricity_column],
        index_col="date_time",
        parse_dates=["date_time"],
    )

    if (
        not isinstance(data.index, pd.DatetimeIndex)
        or data.empty
        or data.index.hasnans
        or data.index.has_duplicates
        or not data.index.is_monotonic_increasing
    ):
        raise ValueError(
            "Demand timestamps must be valid, non-empty, unique and sorted."
        )

    heat_demand_w = -pd.to_numeric(data[heat_column], errors="raise")
    electricity_demand_kw = -pd.to_numeric(data[electricity_column], errors="raise")

    for name, demand in (
        ("Heat", heat_demand_w),
        ("Electricity", electricity_demand_kw),
    ):
        if (demand > 0).any():
            raise ValueError(
                f"{name} demand must be negative.",
            )

    return (
        (heat_demand_w / 1000).rename("heat_demand_kw"), 
        (electricity_demand_kw).rename("electricity_demand_kw"),
    )


def aggregate_quarterhourly_power_demand(demand_minute_kw: pd.Series) -> pd.DataFrame:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Calculate hourly mean power demand and count valid minute values.

    Reasoning:
    - Mean power preserves energy for complete, equally weighted intervals.
    - Counts expose incomplete hours instead of silently filling gaps.

    Assumptions and Limitations:
    - Input is a unique, sorted, one-minute series in kW.
    - Values represent mean power for intervals assigned to their timestamp hour.
    - Incomplete hours contain means of available values only.
    - Hourly means do not preserve short-duration power peaks.

    Confidence Level: High
    """
    if not isinstance(demand_minute_kw.index, pd.DatetimeIndex):
        raise ValueError("Power demand requires a DatetimeIndex.")
    if demand_minute_kw.empty or demand_minute_kw.index.hasnans:
        raise ValueError("Power demand requires valid, non-empty timestamps.")

    time_differences = demand_minute_kw.index.to_series().diff().iloc[1:]
    if not time_differences.eq(pd.Timedelta(minutes=1)).all():
        raise ValueError("Power demand must have a regular one-minute index.")

    hourly = demand_minute_kw.resample(
        "15min",
        closed="left",  # 08:00 ≤ timestamp < 08:15
        label="left",  # label the resampled quarter-hour by its starting timestamp
    ).agg(["mean", "count"])  # count: number of valid minute values in each quarter-hour
    # note: locomosa uses maximum values of each hour
    # here we use quarter-hourly mean values, because the billing is based on 15-minute peak demand
    # gas is probably paid hourly; needs verification

    hourly_demand = hourly.rename(
        columns={
            "mean": "power_demand_kw",
            "count": "valid_minutes",
        },
    )
    
    incomplete_intervals = hourly_demand.loc[hourly_demand["valid_minutes"] != 15]
    if not incomplete_intervals.empty:
        warnings.warn(
            "Quarter-hourly power demand contains incomplete intervals; means use available "
            f"minute values only:\n{incomplete_intervals.to_string()}",
            UserWarning,
            stacklevel=2,
        )
    
    return hourly_demand


if __name__ == "__main__":
    heat_demand_minute, electricity_demand_minute = read_power_demand()
    heat_demand_hourly = aggregate_quarterhourly_power_demand(heat_demand_minute)
    electricity_demand_hourly = aggregate_quarterhourly_power_demand(electricity_demand_minute)

    print("Heat demand:")
    print(heat_demand_hourly.head())
    print(f"Number of intervals: {len(heat_demand_hourly)}")
    print(
        f"Period: {heat_demand_hourly.index.min()} "
        f"to {heat_demand_hourly.index.max()}",
    )

    print("\nElectricity demand:")
    print(electricity_demand_hourly.head())
    print(f"Number of intervals: {len(electricity_demand_hourly)}")
    print(
        f"Period: {electricity_demand_hourly.index.min()} "
        f"to {electricity_demand_hourly.index.max()}",
    )

    if not heat_demand_hourly.index.equals(electricity_demand_hourly.index):
        warnings.warn(
            "Heat and electricity demand have different hourly timestamps. "
            "Align the simulation period explicitly before using them together.",
            UserWarning,
        )