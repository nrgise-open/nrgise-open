import pandas as pd
import pytest

from nrgise import EnergySystem, Simulation
from nrgise.common.constants import HOURS_PER_YEAR
from nrgise.common.types import ControlAction
from nrgise.components import Battery, Grid
from nrgise.controllers import (
    ControllerABC,
)
from nrgise.simulator.simulation import SimulationStepResult
from tests.helpers import (
    DummyAction,
    DummyActionController,
    DummyControllable,
    DummyControllerMultipleControllables,
    build_dummy_data,
    build_energy_system_with_multiple_empty_batteries,
)


def test_results_contains_same_date_times_as_input():
    date_time_index = pd.date_range(start='2021-01-01 00:00', periods=HOURS_PER_YEAR, freq='1h')
    grid = Grid(label='grid')
    es = EnergySystem(time_index=date_time_index)
    es.add_components(grid)
    simulation = Simulation(es)
    results = simulation.run()
    assert (results.index == date_time_index).all()

def test_simulation_results_preserve_additional_control_info():
    class ControllerWithListInfo(ControllerABC):
        def get_action(self, state):  # noqa: ARG002
            return {}, {'pv_forecast': [0, 1, 2]}

    date_time_index = pd.date_range(start='2021-01-01 00:00', periods=1, freq='1h')
    energy_system = EnergySystem(time_index=date_time_index)
    energy_system.add_components(Grid(label='grid'))
    results = Simulation(energy_system, ControllerWithListInfo()).run()

    assert results['additional_control_info.pv_forecast'].iloc[0] == [0, 1, 2]


def test_results_with_multiple_controllables_contains_info_for_all_controllables():
    energy_system = build_energy_system_with_multiple_empty_batteries(build_dummy_data())
    controller = DummyControllerMultipleControllables()
    simulation = Simulation(energy_system, controller)
    results = simulation.run()
    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    assert {'power_applied.battery.electricity', 'actions_requested.battery',
            'power_applied.battery2.electricity', 'actions_requested.battery2',
            'power_applied.battery3.electricity', 'actions_requested.battery3',
            'power_applied.battery4.electricity', 'actions_requested.battery4'}.issubset(results.columns)



# Assisted-by: GitHub Copilot:GPT-6.1 Sol
@pytest.mark.parametrize('actions_requested, expected', [
    ({}, {}),
    ({'battery': 3.5}, {'actions_requested': 3.5}),
    ({'battery': True}, {'actions_requested': True}),
    ({'battery': 'direct'}, {'actions_requested': 'direct'}),
    ({'battery': None}, {'actions_requested': None}),
    ({'battery': {'enabled': False}}, {'actions_requested.enabled': False}),
    ({'battery': {'settings': {'temperature': 40.0}}}, {'actions_requested.settings.temperature': 40.0}),
    ({'battery': 3.5, 'pv': False}, {'actions_requested.battery': 3.5, 'actions_requested.pv': False}),
    (
        {'battery': {'enabled': True}, 'other': {'power': 2.0}},
        {'actions_requested.battery.enabled': True, 'actions_requested.other.power': 2.0},
    ),
])
def test_requested_action_result_columns(actions_requested: ControlAction, expected):
    """
    Tests how results are written based on how the control action is structured (and how many controllables present).
    """
    step_result = SimulationStepResult(
        time_step=0,
        date_time=pd.Timestamp('2021-01-01'),
        uncontrolled_power_balance_per_bus={},
        uncontrolled_power_contribution_per_component_and_bus={},
        power_balance_per_bus={},
        components_states={},
        grid_builder_usage=0.0,
        actions_requested=actions_requested,
        power_applied=0.0,
        additional_control_info=None,
    )
    results = Simulation._post_process_simulation_results([step_result])
    requested_columns = {column for column in results.columns if str(column).startswith('actions_requested')}
    assert requested_columns == set(expected)
    for column, value in expected.items():
        assert results[column].iloc[0] == value
    assert step_result.actions_requested is actions_requested


def test_single_battery_requested_action_and_applied_power_are_reported_as_scalars():
    energy_system = EnergySystem(pd.date_range('2021-01-01', periods=1, freq='h'))
    battery = Battery(label='battery', capacity=10, nom_power=10, time_delta_seconds=3600)
    energy_system.add_components(battery, Grid(label='grid'))
    results = Simulation(energy_system, DummyActionController({'battery': -1.0})).run()

    assert results['actions_requested'].iloc[0] == -1.0
    assert results['power_applied'].iloc[0] == -1.0


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
def test_structured_requested_actions_and_applied_powers_are_reported():
    energy_system = EnergySystem(pd.date_range('2021-01-01', periods=1, freq='h'))
    dummy_component = DummyControllable()
    command = DummyAction(electricity=-2.0, heat=3.0)
    battery = Battery(label='battery', capacity=10, nom_power=10, time_delta_seconds=3600)
    actions_requested: ControlAction = {'dummy_component': command, 'battery': -1.0}
    energy_system.add_components(dummy_component, battery, Grid(label='grid'))
    results = Simulation(energy_system, DummyActionController(actions_requested)).run()

    # Action for dummy_component is composable, its all written.
    assert results['actions_requested.dummy_component.electricity'].iloc[0] == -2.0
    assert results['actions_requested.dummy_component.heat'].iloc[0] == 3.0

    # Battery Action is only one "value", so written directly to battery
    assert results['actions_requested.battery'].iloc[0] == -1.0

    assert results['power_applied.dummy_component.electricity'].iloc[0] == -2.0
    assert results['power_applied.dummy_component.heat'].iloc[0] == 3.0
    assert results['power_applied.battery.electricity'].iloc[0] == -1.0
