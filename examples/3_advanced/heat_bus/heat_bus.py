# Assisted-by: GitHub Copilot:GPT-6.1 Sol
import os

import pandas as pd

from nrgise import EnergySystem, Simulation, State
from nrgise.components import Grid, Load, PowerToHeat
from nrgise.controllers import ControllerABC

# Illustrative constant thermal demand
THERMAL_LOAD_KW = 150.0
NOMINAL_ELECTRIC_POWER = 100.0
COP = 1.0


class DummyHeatDemandController(ControllerABC):
    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    def get_action(self, state: State):
        heat_demand = -state.uncontrolled_power_balance_per_bus['heat']
        return {'power_to_heat': heat_demand}, None


def read_data() -> pd.DataFrame:
    csv_path = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'load_and_pv.csv')
    data = pd.read_csv(csv_path, index_col=['time'], parse_dates=['time'])
    # Loads consume power, so both load profiles use negative values.
    data['heat_load'] = -THERMAL_LOAD_KW
    return data


def create_energy_system(data: pd.DataFrame) -> EnergySystem:
    es = EnergySystem(time_index=data.index)  # type: ignore[arg-type]
    grid = Grid(label='grid')
    electrical_load = Load(label='load', power_profile=data['load'])
    thermal_load = Load(label='heat_load', power_profile=data['heat_load'], power_bus='heat')
    power_to_heat = PowerToHeat(label='power_to_heat', nominal_electric_power=NOMINAL_ELECTRIC_POWER, cop=COP, heat_bus='heat')
    es.add_components(grid, electrical_load, thermal_load, power_to_heat)
    return es


def simulate_heat_bus(es: EnergySystem) -> pd.DataFrame:
    controller = DummyHeatDemandController()
    simulation = Simulation(energy_system=es, controller=controller)
    return simulation.run()


if __name__ == '__main__':
    data = read_data()
    energy_system = create_energy_system(data)
    results = simulate_heat_bus(energy_system)

    print(results[[
        'uncontrolled_power_balance_per_bus.electricity',
        'uncontrolled_power_balance_per_bus.heat',
        'power_applied.power_to_heat.heat',
        'power_applied.power_to_heat.electricity',
        'power_balance_per_bus.heat',
        'grid_builder_usage',
    ]].head())
