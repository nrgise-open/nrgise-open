import time

import numpy as np
import pandas as pd
import pytest

from nrgise import EnergySystem, Simulation
from nrgise.common.constants import HOURS_PER_YEAR
from nrgise.components import Grid
from nrgise.controllers import (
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
