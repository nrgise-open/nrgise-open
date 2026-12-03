from datetime import date
from pathlib import Path
from typing import Optional, Sequence

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
import pandas as pd

# Paths for results and output plots
EXAMPLE_DIRECTORY = Path(__file__).resolve().parent
DEFAULT_RESULTS_PATH = EXAMPLE_DIRECTORY / "results" / "simulation_results.csv"
DEFAULT_OUTPUT_PATH = EXAMPLE_DIRECTORY / "results" / "power_to_heat.png"
# Grid columns
GRID_USAGE_COLUMN = "grid_builder_usage"
GRID_IMPORT_LIMIT_COLUMN = "additional_control_info.grid_import_limit_kw"
# Power contribution columns
ELECTRIC_LOAD_COLUMN = (
    "uncontrolled_power_contribution_per_component_and_bus.electric_load.electricity"
)
HEAT_LOAD_COLUMN = (
    "uncontrolled_power_contribution_per_component_and_bus.heat_load.heat"
)
PV_POWER_COLUMN = (
    "uncontrolled_power_contribution_per_component_and_bus.pv.electricity"
)
STEAM_GENERATOR_LOSS_COLUMN = (
    "uncontrolled_power_contribution_per_component_and_bus.steam_generator.heat"
)

# P2H and gas burner
POWER_TO_HEAT_ELECTRICITY_COLUMN = "power_applied.power_to_heat.electricity"
POWER_TO_HEAT_HEAT_COLUMN = "power_applied.power_to_heat.heat"
GAS_BURNER_HEAT_COLUMN = "power_applied.gas_burner.heat"

# Battery
BATTERY_POWER_COLUMN = "power_applied.battery.electricity"
BATTERY_SOC_COLUMN = "components_states.battery.soc"

# Thermal storage
THERMAL_STORAGE_POWER_COLUMN = "power_applied.thermal_storage.heat"
THERMAL_STORAGE_ELECTRICITY_COLUMN = "power_applied.thermal_storage.electricity"
THERMAL_STORAGE_CHARGING_COLUMN = "additional_control_info.tes_charge_heat_kw"
THERMAL_STORAGE_SOC_COLUMN = "components_states.thermal_storage.soc"
# Plot style settings
PLOT_STYLE = {
    "font.size": 14,
    "axes.titlesize": 16,
    "axes.labelsize": 14,
    "xtick.labelsize": 12,
    "ytick.labelsize": 12,
    "legend.fontsize": 10,
    "figure.titlesize": 20,
}
COLORS = {
    "p2h": "#E66C25",
    "p2h_tes": "#F4B183",
    "tes": "#0BA14A",
    "bess": "#CC79A7",
    "bess_discharge": "#F8CAE3",
    "bess_charge": "#B4237A",
    "gas": "#8C3B3B",
    "pv": "#E0BB14",
    "grid": "#00A6D6",
    "grid_reference": "#666666",
    "grid_limit": "#C62828",
    "electric_load": "#2447D8",
    "heat_demand": "#222222",
}


def load_results(
    results_path: Path,
    plot_date: Optional[str],
) -> pd.DataFrame:
    results = pd.read_csv(
        results_path,
        index_col="date_time",
        parse_dates=["date_time"],
    )

    if plot_date is not None:
        selected_date = date.fromisoformat(plot_date)
        results = results.loc[results.index.date == selected_date]

    if results.empty:
        raise ValueError(
            f"No simulation results exist for {plot_date}."
            if plot_date is not None
            else "No simulation results exist in the selected plot period."
        )

    required_columns = (
        GRID_USAGE_COLUMN,
        GRID_IMPORT_LIMIT_COLUMN,
        ELECTRIC_LOAD_COLUMN,
        HEAT_LOAD_COLUMN,
        PV_POWER_COLUMN,
        POWER_TO_HEAT_ELECTRICITY_COLUMN,
        POWER_TO_HEAT_HEAT_COLUMN,
        GAS_BURNER_HEAT_COLUMN,
        BATTERY_POWER_COLUMN,
        BATTERY_SOC_COLUMN,
        THERMAL_STORAGE_POWER_COLUMN,
        THERMAL_STORAGE_SOC_COLUMN,
        THERMAL_STORAGE_ELECTRICITY_COLUMN,
        THERMAL_STORAGE_CHARGING_COLUMN,
    )
    missing_columns = [
        column for column in required_columns
        if column not in results.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Results file {results_path} is missing required columns: "
            f"{', '.join(missing_columns)}. "
            "If controller information is missing, rerun the simulation "
            "with the updated controller and save the results again."
        )

    return results


def plot_electrical(axis: Axes, results: pd.DataFrame) -> None:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Display electrical powers and the recorded grid limit in MW.
    - Remove the BESS contribution from the recorded grid exchange.
    - Shade the difference during BESS discharge and charge.

    Reasoning:
    - Preserve the existing comparison at otherwise unchanged dispatch.
    - The direct heater and integrated TES represent one shared P2H module.

    Assumptions and Limitations:
    - Input powers are in kW.
    - Positive grid exchange means import; negative means export.
    - Positive BESS power means discharge; negative means charge.
    - This is not a separate simulation without BESS.
    - Import-related shading labels assume operation in the import range.

    Confidence Level: High
    """
    grid_exchange = results[GRID_USAGE_COLUMN] / 1000
    bess_power = results[BATTERY_POWER_COLUMN] / 1000
    grid_without_bess = grid_exchange + bess_power

    bess_discharge = bess_power.clip(lower=0)
    bess_charge = -bess_power.clip(upper=0)
    
    p2h_direct = -results[POWER_TO_HEAT_ELECTRICITY_COLUMN] / 1000
    p2h_to_tes = -results[THERMAL_STORAGE_ELECTRICITY_COLUMN] / 1000
    p2h_total = p2h_direct + p2h_to_tes

    axis.step(
        results.index,
        grid_without_bess,
        where="post",
        label="Grid exchange without BESS: import (+), export (-)",
        color=COLORS["grid_reference"],
        linestyle="--",
        linewidth=1.5,
        zorder=5,
    )
    axis.step(
        results.index,
        grid_exchange,
        where="post",
        label="Grid exchange with BESS: import (+), export (-)",
        color=COLORS["grid"],
        linewidth=1.2,
        zorder=3,
    )
    axis.fill_between(
        results.index,
        grid_exchange,
        grid_exchange + bess_discharge,
        step="post",
        label="BESS discharge: grid exchange reduction",
        facecolor=COLORS["bess_discharge"],
        edgecolor="none",
        alpha=0.55,
    )
    axis.fill_between(
        results.index,
        grid_exchange - bess_charge,
        grid_exchange,
        step="post",
        label="BESS charge: grid exchange increase",
        facecolor=COLORS["bess_charge"],
        edgecolor="none",
        alpha=0.40,
    )
    axis.step(
        results.index,
        results[GRID_IMPORT_LIMIT_COLUMN] / 1000,
        where="post",
        label="Grid import limit",
        color=COLORS["grid_limit"],
        linestyle=":",
    )
    axis.step(
        results.index,
        -results[ELECTRIC_LOAD_COLUMN] / 1000,
        where="post",
        label="Electrical load",
        color=COLORS["electric_load"],
        linewidth=1.6,
    )
    axis.step(
        results.index,
        results[PV_POWER_COLUMN] / 1000,
        where="post",
        label="PV generation",
        color=COLORS["pv"],
        linewidth=1.2,
    )
    axis.step(
        results.index,
        p2h_total,
        where="post",
        label="P2H total electricity consumption",
        color=COLORS["p2h"],
        linewidth=1.2,
    )
    axis.step(
        results.index,
        p2h_to_tes,
        where="post",
        label="P2H electricity for TES charging",
        color=COLORS["p2h_tes"],
        linestyle="--",
        linewidth=1.2,
    )

    axis.set_title("Electrical operation")
    axis.set_ylabel("Electrical power [MW]")


def plot_thermal(axis: Axes, results: pd.DataFrame) -> None:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Display thermal powers in MW.
    - Stack P2H, TES discharge, and gas burner heat.
    - Include recorded steam generator losses in heat demand.
    - Add TES charging to obtain total thermal demand.

    Reasoning:
    - Preserve the existing heat supply and demand comparison.

    Assumptions and Limitations:
    - Input powers are in kW.
    - Heat load and steam generator losses use negative contributions.
    - Positive TES power means discharge; negative means charge.
    - Steam losses are included only when their column exists.
    - Visualization does not independently validate the heat balance.

    Confidence Level: High
    """
    tes_power = results[THERMAL_STORAGE_POWER_COLUMN] / 1000
    tes_charge = results[THERMAL_STORAGE_CHARGING_COLUMN] / 1000
    tes_discharge = tes_power.clip(lower=0)

    heat_demand = -results[HEAT_LOAD_COLUMN] / 1000
    heat_demand_label = "Heat demand"

    if STEAM_GENERATOR_LOSS_COLUMN in results.columns:
        heat_demand = (
            heat_demand - results[STEAM_GENERATOR_LOSS_COLUMN] / 1000
        )
        heat_demand_label = "Heat demand including steam generator losses"

    axis.stackplot(
        results.index,
        results[POWER_TO_HEAT_HEAT_COLUMN] / 1000,
        tes_charge,
        tes_discharge,
        results[GAS_BURNER_HEAT_COLUMN] / 1000,
        labels=[
            "Thermal power - P2H based",
            "Thermal power - TES charging",
            "Thermal power - TES discharging",
            "Thermal power - Gas based",
        ],
        colors=[
            COLORS["p2h"],
            COLORS["p2h_tes"],
            COLORS["tes"],
            COLORS["gas"],
        ],
        alpha=0.75,
        step="post",
    )
    axis.step(
        results.index,
        heat_demand,
        where="post",
        label=heat_demand_label,
        color=COLORS["heat_demand"],
        linestyle="--",
        linewidth=1.5,
        zorder=6,
    )
    axis.step(
        results.index,
        heat_demand + tes_charge,
        where="post",
        label="Total demand including TES charging",
        color=COLORS["heat_demand"],
        linestyle="-",
        linewidth=1.5,
        zorder=5,
    )

    axis.set_title("Thermal demand coverage")
    axis.set_ylabel("Thermal power [MW]")
    axis.set_ylim(bottom=0)


def plot_storage(
    power_axis: Axes,
    soc_axis: Axes,
    results: pd.DataFrame,
    *,
    power_column: str,
    soc_column: str,
    label: str,
    color: str,
) -> None:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Display storage power in MW and recorded SOC in percent.

    Reasoning:
    - Use identical plotting behavior for BESS and TES.

    Assumptions and Limitations:
    - Input power is in kW and SOC is a fraction.
    - Positive power means discharge; negative means charge.
    - Recorded SOC timestamps are preserved without interpolation.

    Confidence Level: High
    """
    power_axis.step(
        results.index,
        results[power_column] / 1000,
        where="post",
        label=f"{label}: Discharging (+), Charging (-)",
        color=color,
    )
    power_axis.axhline(0, color="0.5", linewidth=0.8)
    power_axis.set_ylabel("Power [MW]")

    soc_axis.step(
        results.index,
        results[soc_column] * 100,
        where="post",
        label=f"{label}-SOC",
        color=color,
    )
    soc_axis.set_ylabel("SOC [%]")
    soc_axis.set_ylim(0, 105)


def format_legends(
    axes: Sequence[Axes],
    *,
    columns: int,
) -> None:
    for axis in axes:
        axis.grid(True, alpha=0.3)
        axis.legend(
            loc="lower left",
            bbox_to_anchor=(0, 1.02),
            borderaxespad=0,
            ncol=columns,
            fontsize=10,
            frameon=True,
            fancybox=False,
            framealpha=1,
            facecolor="white",
            edgecolor="0.7",
            borderpad=0.4,
            handlelength=2.2,
            handletextpad=0.6,
            columnspacing=1.2,
            labelspacing=0.35,
        )


def format_time_axis(
    bottom_axes: Sequence[Axes],
    results: pd.DataFrame,
) -> None:
    first_timestamp = results.index.min()
    last_timestamp = results.index.max()
    single_day = first_timestamp.date() == last_timestamp.date()

    # All panels share the same x-axis locator and formatter.
    shared_axis = bottom_axes[0]

    if single_day:
        shared_axis.xaxis.set_major_locator(
            mdates.HourLocator(
                byhour=range(0, 24, 3),
                tz=results.index.tz,
            ),
        )
        shared_axis.xaxis.set_major_formatter(
            mdates.DateFormatter(
                "%H:%M",
                tz=results.index.tz,
            ),
        )
        time_label = f"Time | {first_timestamp:%d.%m.%Y}"
    else:
        locator = mdates.AutoDateLocator(
            minticks=4,
            maxticks=8,
            tz=results.index.tz,
        )
        shared_axis.xaxis.set_major_locator(locator)
        shared_axis.xaxis.set_major_formatter(
            mdates.ConciseDateFormatter(
                locator,
                tz=results.index.tz,
            ),
        )
        time_label = "Time"

    for axis in bottom_axes:
        axis.set_xlabel(time_label)
        axis.tick_params(axis="x", labelsize=10, labelrotation=0)


def plot_results(
    results_path: Path = DEFAULT_RESULTS_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    show: bool = False,
    *,
    plot_date: Optional[str] = None,
) -> None:
    """Plot all results or one calendar day, saving PNG and SVG files.

    Args:
        results_path: Simulation CSV including controller information.
        output_path: Output filename; its suffix is replaced for each format.
        show: Whether to display the figure interactively.
        plot_date: Optional calendar day in YYYY-MM-DD format.
    """
    results = load_results(results_path, plot_date)

    tes_plot_column = THERMAL_STORAGE_POWER_COLUMN
    tes_plot_label = "TES"
    
    if THERMAL_STORAGE_ELECTRICITY_COLUMN in results.columns:
        tes_plot_column = "tes_thermal_power_kw"
        results[tes_plot_column] = (
            results[THERMAL_STORAGE_POWER_COLUMN]
            - results[THERMAL_STORAGE_CHARGING_COLUMN]
        )
    

    with plt.rc_context(PLOT_STYLE):
        figure, axes = plt.subplots(
            nrows=3,
            ncols=2,
            sharex=True,
            figsize=(17, 10),
            layout="constrained",
            gridspec_kw={"height_ratios": [3, 1.5, 1.5]},
        )

        try:
            grid_axis, heat_axis = axes[0]
            bess_power_axis, tes_power_axis = axes[1]
            bess_soc_axis, tes_soc_axis = axes[2]

            plot_electrical(grid_axis, results)
            plot_thermal(heat_axis, results)

            plot_storage(
                bess_power_axis,
                bess_soc_axis,
                results,
                power_column=BATTERY_POWER_COLUMN,
                soc_column=BATTERY_SOC_COLUMN,
                label="BESS",
                color=COLORS["bess"],
            )
            plot_storage(
                tes_power_axis,
                tes_soc_axis,
                results,
                power_column=tes_plot_column,
                soc_column=THERMAL_STORAGE_SOC_COLUMN,
                label=tes_plot_label,
                color=COLORS["tes"],
            )

            format_legends(
                (grid_axis, heat_axis),
                columns=2,
            )
            format_legends(
                (
                    bess_power_axis,
                    tes_power_axis,
                    bess_soc_axis,
                    tes_soc_axis,
                ),
                columns=1,
            )

            for axis in (grid_axis, heat_axis):
                axis.set_title(axis.get_title(), y=1.31, pad=6)

            format_time_axis(
                (bess_soc_axis, tes_soc_axis),
                results
            )

            figure.suptitle(
                "Coordinated heat supply and peak shaving",
                weight="bold",
            )

            output_path.parent.mkdir(parents=True, exist_ok=True)
            figure.savefig(output_path.with_suffix(".png"), dpi=300, bbox_inches="tight")
            figure.savefig(output_path.with_suffix(".svg"), dpi=300, bbox_inches="tight")

            if show:
                plt.show()
        finally:
            plt.close(figure)


if __name__ == "__main__":
    plot_results(show=True)