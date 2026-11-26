# Assisted-by: Copilot SDK:unknown
from pathlib import Path
import warnings

import pandas as pd
import math
from heat_demand_controller import HeatAndPeakShavingController
from plot_power_to_heat import plot_results
from read_and_preprocess_data import aggregate_quarterhourly_power_demand, read_power_demand, read_pv_profile

from nrgise import EnergySystem, Simulation
from nrgise.common.constants import ELECTRICITY_BUS, HEAT_BUS
from nrgise.components import GasBoiler, Grid, Battery, Load, PowerToHeat, SteamGenerator, ThermalStorage, Pv
from nrgise.simulator.simulation import SimulationStepResult

#Load Labels
ELECTRIC_LOAD_LABEL = "electric_load"
HEAT_LOAD_LABEL = "heat_load"
GRID_IMPORT_LIMIT_KW = 6000.0     # Positive maximum grid import
# PV Parameters
PV_LABEL = "pv"
PV_PEAK_POWER_KWP = 5000.0  # Peak power of the PV system in kWp
# Battery Parameters
BATTERY_LABEL = "battery"
BATTERY_POWER = 2000.0
BATTERY_CAPACITY = 8000.0
BATTERY_INITIAL_SOC = 0.5          # 50%
BATTERY_EFFICIENCY_CHARGE = 0.95
BATTERY_EFFICIENCY_DISCHARGE = 0.95
# Heater Parameters
POWER_TO_HEAT_LABEL = "power_to_heat"
HEATER_EFFICIENCY = 0.95  # Heater efficiency
ELECTRIC_HEATER_SIZE = 10000.0  # No limit on electrical input power
# Gas Boiler Parameters
GAS_BOILER_LABEL = "gas_boiler"
GAS_BOILER_SIZE = 20000.0  # Size of the gas boiler, in kW
GAS_BOILER_EFFICIENCY = 0.80  # Efficiency of the gas boiler
# Steam Generator Parameters
USE_STEAM_GENERATOR = False
STEAM_GENERATOR_LABEL = "steam_generator"
STEAM_GENERATOR_EFFICIENCY = 0.98 
# Thermal Storage Parameters
THERMAL_STORAGE_LABEL = "thermal_storage"
THERMAL_STORAGE_LOSS_PER_TIMESTEP = 0.0004  # assuming loss of 0.04% per timestep (hourly)
THERMAL_STORAGE_CAPACITY = 60000.0
THERMAL_STORAGE_INITIAL_SOC = 0.0  # Initial state of charge for the thermal storage (50%)
THERMAL_STORAGE_POWER = 10000.0
THERMAL_STORAGE_MAX_CHARGE_POWER = 25000.0  # Maximum charge power for the thermal storage
THERMAL_STORAGE_MAX_DISCHARGE_POWER = 12000.0  # Maximum discharge power for the thermal storage
THERMAL_STORAGE_EFFICIENCY_CHARGE = 0.95  # Efficiency for charging the thermal storage
THERMAL_STORAGE_EFFICIENCY_DISCHARGE = 0.95  # Efficiency for discharging the thermal storage

EXAMPLE_DIRECTORY = Path(__file__).resolve().parent
RESULTS_PATH = EXAMPLE_DIRECTORY / "results" / "simulation_results.csv"
PLOT_PATH = EXAMPLE_DIRECTORY / "results" / "power_to_heat.png"
LOAD_DATA_PATH = (EXAMPLE_DIRECTORY.parent.parent / "data" / "Benninghoven_Load_Profile.csv")
PV_DATA_PATH = (EXAMPLE_DIRECTORY.parent.parent / "data" / "load_and_pv.csv")



def create_energy_system() -> EnergySystem:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Use hourly mean useful heat demand in kW with its original timestamps.
    - Negate demand for nrgise and match the electrical placeholder length.

    Reasoning:
    - Preserve the measured demand scale and align both load profiles in time.

    Assumptions and Limitations:
    - Minute powers are assigned to their timestamp hour by the preprocessing.
    - Incomplete hours use available values, with an explicit warning.
    - No year mapping, demand scaling, or component resizing is performed.
    - Electrical demand remains an unvalidated constant placeholder.

    Confidence Level: High
    """
    
    heat_demand_minute, electricity_demand_minute = read_power_demand(LOAD_DATA_PATH)
    heat_demand_quarterhourly = aggregate_quarterhourly_power_demand(heat_demand_minute)
    electricity_demand_quarterhourly = aggregate_quarterhourly_power_demand(electricity_demand_minute)
    
    HEAT_DEMAND_KW = heat_demand_quarterhourly["power_demand_kw"]
    ELECTRIC_LOAD_KW = electricity_demand_quarterhourly["power_demand_kw"]
    
    pv_profile = read_pv_profile(
        input_path=PV_DATA_PATH,
        time_index=pd.DatetimeIndex(heat_demand_quarterhourly.index),
        pv_peak_power_kwp=PV_PEAK_POWER_KWP,
    )

    energy_system = EnergySystem(time_index=pd.DatetimeIndex(heat_demand_quarterhourly.index))
        
    pv = Pv(
        label=PV_LABEL,
        power_profile=pv_profile,
        power_bus=ELECTRICITY_BUS,
    )
    grid = Grid(label="grid")
    electric_load = Load(
        label=ELECTRIC_LOAD_LABEL,
        power_profile=ELECTRIC_LOAD_KW,  # * len(electricity_demand_hourly),
        power_bus=ELECTRICITY_BUS,
    )
    heat_load = Load(
        label=HEAT_LOAD_LABEL,
        power_profile=HEAT_DEMAND_KW,
        power_bus=HEAT_BUS,
    )
    heater = PowerToHeat(
        label=POWER_TO_HEAT_LABEL,
        efficiency=HEATER_EFFICIENCY,
        electric_heater_size=ELECTRIC_HEATER_SIZE,  # added
        heat_bus=HEAT_BUS,
    )
    thermal_storage = ThermalStorage(
        label=THERMAL_STORAGE_LABEL,
        loss_per_timestep=(1 - (1 - THERMAL_STORAGE_LOSS_PER_TIMESTEP) ** (energy_system.time_delta_seconds / 3600)),
        capacity=THERMAL_STORAGE_CAPACITY,
        initial_soc=THERMAL_STORAGE_INITIAL_SOC,  # added, Initial state of charge for the thermal storage
        nom_power=THERMAL_STORAGE_POWER,
        max_charge_power=THERMAL_STORAGE_MAX_CHARGE_POWER,  # Maximum charging power [kW]
        max_discharge_power=THERMAL_STORAGE_MAX_DISCHARGE_POWER,  # Maximum discharging power [kW]
        efficiency_charge=THERMAL_STORAGE_EFFICIENCY_CHARGE,  # added, Efficiency for charging the thermal storage
        efficiency_discharge=THERMAL_STORAGE_EFFICIENCY_DISCHARGE,  # added, Efficiency for discharging the thermal storage
        time_delta_seconds=energy_system.time_delta_seconds,
        heat_bus=HEAT_BUS,
    )
    battery = Battery(
        label=BATTERY_LABEL,
        time_delta_seconds=energy_system.time_delta_seconds,
        nom_power=BATTERY_POWER,
        initial_soc=BATTERY_INITIAL_SOC,
        capacity=BATTERY_CAPACITY,
        efficiency_charge=BATTERY_EFFICIENCY_CHARGE,
        efficiency_discharge=BATTERY_EFFICIENCY_DISCHARGE,
        power_bus=ELECTRICITY_BUS,
    )
    gas_boiler = GasBoiler(
        label=GAS_BOILER_LABEL,
        gas_boiler_size=GAS_BOILER_SIZE,
        efficiency=GAS_BOILER_EFFICIENCY,
        heat_bus=HEAT_BUS,
    )

    energy_system.add_components(grid, 
                                 electric_load, 
                                 heat_load, 
                                 heater, 
                                 thermal_storage, 
                                 gas_boiler,
                                 battery,
                                 pv,
                            )

    if USE_STEAM_GENERATOR:
        steam_generator = SteamGenerator(
            label=STEAM_GENERATOR_LABEL,
            efficiency=STEAM_GENERATOR_EFFICIENCY,
            heat_bus=HEAT_BUS,
        )
        energy_system.add_components(steam_generator)

    return energy_system


def check_heat_supply(_simulation: Simulation, step_result: SimulationStepResult) -> None:
    """
    Caution: Generated methodological logic; verification needed.

    Method summary:
    - Stop unmet heat demand after actual dispatch.

    Reasoning:
    - The simulation grid builder balances electricity, not heat.

    Assumptions and Limitations:
    - A negative heat-bus balance denotes unmet upstream heat demand.
    - Absolute tolerance of 1e-9 kW handles floating-point roundoff only.
    - This check does not establish optimal dispatch or suitable plant sizing.

    Confidence Level: High
    """
    balance = step_result.power_balance_per_bus[HEAT_BUS]
    if balance < 0 and not math.isclose(balance, 0.0, abs_tol=1e-9):
        raise ValueError(
            f"Heat demand not covered at {step_result.date_time}: "
            f"{-balance:.6f} kW unmet demand. Review component sizes and dispatch; "
            "the real heat demand has not been scaled.",
        )


def run_example() -> pd.DataFrame:
    energy_system = create_energy_system()

    controller = HeatAndPeakShavingController(
        energy_system=energy_system,
        power_to_heat_label=POWER_TO_HEAT_LABEL,
        thermal_storage_label=THERMAL_STORAGE_LABEL,
        gas_boiler_label=GAS_BOILER_LABEL,
        battery_label=BATTERY_LABEL,
        grid_import_limit_kw=GRID_IMPORT_LIMIT_KW,
    )

    simulation = Simulation(
        energy_system=energy_system,
        controller=controller,
    )
    simulation.register_hook(check_heat_supply)

    results = simulation.run()

    actual_peak = results["grid_builder_usage"].max()
    print(f"Maximum grid import: {actual_peak:.2f} kW")

    if actual_peak > GRID_IMPORT_LIMIT_KW + 1e-6:
        warnings.warn(
            f"Grid import limit exceeded: {actual_peak:.2f} kW "
            f"> {GRID_IMPORT_LIMIT_KW:.2f} kW. "
            "Battery power, available energy or recharging opportunities "
            "were insufficient.",
            UserWarning,
            stacklevel=2,
        )

    return results


def save_results(results: pd.DataFrame, output_path: Path = RESULTS_PATH) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    results.to_csv(output_path)


if __name__ == "__main__":
    results = run_example()
    #specify the plot date if only a single day should be plotted
    #plot_day="2024-03-27"
    plot_day=None
    #_____
    save_results(results)
    plot_results(results_path=RESULTS_PATH, 
                 output_path=PLOT_PATH.with_name(f"power_to_heat_plot_day_{plot_day}.svg"), 
                 show=False, 
                 plot_date=plot_day)
    print(f"Saved results to {RESULTS_PATH}")
    print(f"Saved plot to {PLOT_PATH.with_name(f'power_to_heat_plot_day_{plot_day}.svg')}")
