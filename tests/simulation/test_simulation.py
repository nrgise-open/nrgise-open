import time

import numpy as np
import pandas as pd
import pytest

from nrgise import EnergySystem, Simulation
from nrgise.common.constants import HOURS_PER_YEAR
from nrgise.components import Grid, Load, PowerToHeat
from nrgise.controllers import (
    ControllerABC,
    SelfConsumptionController,
    SelfConsumptionPeakShavingSequentialController,
)
from nrgise.forecasters import DataProfileForecaster, ForecastReplayForecaster
from nrgise.simulator.simulation import SimulationStepResult
from tests.helpers import (
    DummyAction,
    DummyActionController,
    DummyControllable,
    DummyControllerMultipleControllables,
    build_dummy_data,
    build_energy_system_with_battery,
    build_energy_system_with_multiple_empty_batteries,
    build_profile_data,
)


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
class DummyPowerToHeatController(ControllerABC):
    def get_action(self, state):  # noqa: ARG002
        return {'power_to_heat': 1.0}, None


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
def test_power_to_heat_balances_heat_bus_and_grid_usage():
    time_index = pd.date_range('2021-01-01', periods=3, freq='h')
    energy_system = EnergySystem(time_index)
    energy_system.add_components(
        PowerToHeat(label='power_to_heat', nominal_electric_power=100, cop=0.5),
        Load(label='heat_load', power_profile=[-2.0, -2.0, -2.0], power_bus='heat'),
        Grid(label='grid'),
    )

    results = Simulation(energy_system, DummyPowerToHeatController()).run()

    # Uncontrolled balances are like input data profiles
    assert (results['uncontrolled_power_balance_per_bus.heat'] == -2.0).all()
    assert (results['uncontrolled_power_balance_per_bus.electricity'] == 0.0).all()

    # Component consumes electricity to produce heat
    assert (results['power_applied.power_to_heat.heat'] == 1.0).all()
    assert (results['power_applied.power_to_heat.electricity'] == -2.0).all()

    # Heat is only partly covered. No "GridBuilder" covers this.
    assert (results['power_balance_per_bus.heat'] == -1.0).all()
    # Electricity is also not covered. The GridBuilder balances automatically
    assert (results['power_balance_per_bus.electricity'] == -2.0).all()
    assert (results['grid_builder_usage'] == 2.0).all()


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
def test_power_to_heat_reports_bus_absent_from_uncontrolled_state():
    "What happens if thermal load and power2heat component operate on different heat buses"
    time_index = pd.date_range('2021-01-01', periods=3, freq='h')
    energy_system = EnergySystem(time_index)
    energy_system.add_components(
        PowerToHeat(label='power_to_heat', nominal_electric_power=100,cop=0.5, heat_bus='second_heat'),
        Load(label='heat_load', power_profile=[-2.0, -2.0, -2.0], power_bus='heat'),
        Grid(label='grid'),
    )

    results = Simulation(energy_system, DummyPowerToHeatController()).run()

    # The second_heat bus has no uncontrolled contribution before the action.
    assert 'uncontrolled_power_balance_per_bus.second_heat' not in results.columns

    # Applying the action contributes to second_heat bus
    assert (results['power_applied.power_to_heat.second_heat'] == 1.0).all()
    assert (results['power_balance_per_bus.second_heat'] == 1.0).all()

    # Heat bus balance is equal to the heat load, as heat went into second_heat bus
    assert (results['power_balance_per_bus.heat'] == -2.0).all()


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
def test_unsupported_action_fields_fail_before_component_dispatch():
    energy_system = EnergySystem(pd.date_range('2021-01-01', periods=1, freq='h'))
    unit = DummyControllable()
    energy_system.add_components(unit, Grid(label='grid'))
    command = DummyAction(electricity=-2.0, heat=3.0, details={'unsupported': object()})
    simulation = Simulation(energy_system, DummyActionController({'dummy_component': command}))
    with pytest.raises(TypeError, match=r'actions_requested.dummy_component.details.unsupported'):
        simulation.run()
    assert unit.received_action is None


def test_multiple_controllables_runs_without_exception():
    energy_system = build_energy_system_with_multiple_empty_batteries(build_dummy_data())
    controller = DummyControllerMultipleControllables()
    simulation = Simulation(energy_system, controller)
    simulation.run()


def test_energy_system_performance():
    time_index = pd.date_range(start='2021-01-01 00:00', periods=HOURS_PER_YEAR, freq='1h')
    data = build_profile_data([-1] * HOURS_PER_YEAR, [1] * HOURS_PER_YEAR, time_index)
    es = build_energy_system_with_battery(data, battery_label='', battery_capacity=10, battery_power=10)
    controller = SelfConsumptionController(storage_label='')
    simulation = Simulation(es, controller)
    start_time = time.time()
    simulation.run()
    execution_time = time.time() - start_time
    print(execution_time)
    assert execution_time < 1.5


def test_energy_system_performance_with_forecaster():
    time_index = pd.date_range(start='2021-01-01 00:00', periods=HOURS_PER_YEAR, freq='1h')
    data = build_profile_data([-1] * HOURS_PER_YEAR, [1] * HOURS_PER_YEAR, time_index)
    es = build_energy_system_with_battery(data, battery_label='', battery_capacity=10, battery_power=10)

    load_forecaster = DataProfileForecaster(data['demand_el'].to_numpy())
    pv_forecaster = DataProfileForecaster(data['pv'].to_numpy())

    controller = SelfConsumptionPeakShavingSequentialController(
        load_forecaster=load_forecaster,
        pv_generation_forecaster=pv_forecaster,
        peak_shaving_cut_off_power_value=-1,
        forecast_length=10,
        storage_label='',
    )

    simulation = Simulation(es, controller)
    start_time = time.time()
    simulation.run()
    execution_time = time.time() - start_time
    print(execution_time)
    assert execution_time < 1.5


def test_energy_system_performance_with_forecast_data_profile():
    time_index = pd.date_range(start='2021-01-01 00:00', periods=HOURS_PER_YEAR, freq='1h')
    data = build_profile_data([-1] * HOURS_PER_YEAR, [1] * HOURS_PER_YEAR, time_index)
    es = build_energy_system_with_battery(data, battery_label='', battery_capacity=10, battery_power=10)

    forecast_data_profile = pd.DataFrame(np.zeros((len(data), 10)))
    forecast_data_profile.index = es.time_index  # type: ignore

    load_forecaster = ForecastReplayForecaster(forecast_data_profile)
    pv_forecaster = ForecastReplayForecaster(forecast_data_profile)

    controller = SelfConsumptionPeakShavingSequentialController(
        load_forecaster=load_forecaster,
        pv_generation_forecaster=pv_forecaster,
        peak_shaving_cut_off_power_value=-1,
        forecast_length=10,
        storage_label='',
    )

    simulation = Simulation(es, controller)
    start_time = time.time()
    simulation.run()
    execution_time = time.time() - start_time
    print(execution_time)
    assert execution_time < 1.5

def test_hooks():
    hook_calls = []
    def simulation_hook(_: Simulation, simulation_step_result: SimulationStepResult):
        hook_calls.append(simulation_step_result.time_step)

    time_index = pd.date_range(start='2021-01-01 00:00', periods=20, freq='1h')
    data = build_profile_data([-1] * 20, [1] * 20, time_index)
    es = build_energy_system_with_battery(data, battery_label='', battery_capacity=10, battery_power=10)
    controller = SelfConsumptionController(storage_label='')
    simulation = Simulation(es, controller)
    simulation.register_hook(simulation_hook)
    simulation.run()
    assert hook_calls[-1] == 19
