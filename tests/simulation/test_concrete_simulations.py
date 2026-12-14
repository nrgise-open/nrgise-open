import numpy as np
import pandas as pd
import pytest

from nrgise import Simulation
from nrgise.controllers import (
    FastChargePointController,
    PeakShavingController,
    SelfConsumptionController,
)
from tests.helpers import (
    build_energy_system_with_battery,
    build_energy_system_with_charge_point,
    build_energy_system_without_controllables,
    build_profile_data,
)


@pytest.mark.parametrize(
    ('load_profile', 'pv_profile', 'expected_power_applied', 'expected_grid_builder_usage'),
    [
        ([-10, -10, -10, 0, -10], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0], [10, 10, 10, 0, 10]),
        ([0, 0, 0, 0, 0], [0, 10, 10, 10, 0], [0, -10, -10, -10, 0], [0, 0, 0, 0, 0]),
        ([-10, -10, -10, -10, -10], [0, 0, 20, 30, 0], [0, 0, -10, -20, 10], [10, 10, 0, 0, 0]),
    ],
    ids=['only_load', 'only_pv', 'mixed_load_and_pv'],
)
def test_self_consumption(
    load_profile,
    pv_profile,
    expected_power_applied,
    expected_grid_builder_usage,
):
    data = build_profile_data(load_profile=load_profile, pv_profile=pv_profile)
    energy_system = build_energy_system_with_battery(data, initial_soc=0)
    controller = SelfConsumptionController(storage_label='battery')
    simulation = Simulation(energy_system, controller)
    results = simulation.run()

    np.testing.assert_equal(results['power_applied'].to_numpy(), expected_power_applied)
    np.testing.assert_equal(results['grid_builder_usage'].to_numpy(), expected_grid_builder_usage)


def test_simulation_without_controller():
    data = build_profile_data(
        load_profile=[-10, -10, -10, -10, -10],
        pv_profile=[0, 0, 20, 30, 0],
    )
    simulation = Simulation(build_energy_system_without_controllables(data))
    results = simulation.run()
    expected_index = data.index.rename('date_time')
    pd.testing.assert_series_equal(
        results['uncontrolled_power_balance_per_bus.electricity'],
        pd.Series(
            [-10.0, -10.0, 10.0, 20.0, -10.0],
            index=expected_index,
            name='uncontrolled_power_balance_per_bus.electricity',
        ),
        check_freq=False,
    )
    pd.testing.assert_series_equal(
        results['grid_builder_usage'],
        pd.Series([10.0, 10.0, -10.0, -20.0, 10.0], index=expected_index, name='grid_builder_usage'),
        check_freq=False,
    )
    assert (results['power_applied'] == 0).all()


def test_peak_shaving():
    data = build_profile_data(
            load_profile=[-10, -10, -10, 0, -10],
            pv_profile=[0, 0, 0, 0, 0],
        )
    es = build_energy_system_with_battery(data, initial_soc=1)
    controller = PeakShavingController(cut_off_power_value=-5, storage_label='battery')
    simulation = Simulation(es, controller)
    results = simulation.run()
    # Check if all peaks could be shaved.
    assert (results['grid_builder_usage'] <= 5).all()
    # Check if power applied to battery causes the balance to be exactly -5 when the load is higher than -5
    assert ((data['demand_el'] + results['power_applied'])[data['demand_el'] < -5] == -5).all()


def test_energy_system_with_charge_point_no_ev():
    charge_event_data = pd.DataFrame({'capacity': [np.nan, np.nan, np.nan, np.nan],
                                      'soc_arrival': [np.nan, np.nan, np.nan, np.nan]})
    es = build_energy_system_with_charge_point(charge_event_data,
                                               load_profile=[0, 0, 0, 0],
                                               pv_profile=[0, 0, 0, 0],
                                               storage_soc=0)
    controller = FastChargePointController(
        charge_point_label='cp',
        stationary_storage_label='battery',
        stationary_storage_charging_power=10,
    )
    simulation = Simulation(es, controller)
    results = simulation.run()
    # battery is charged with 10 kW at every of the 4 time steps
    assert sum(results['grid_builder_usage']) == 40


def test_energy_system_with_charge_point_ev_fast_charge():
    charge_event_data = pd.DataFrame({'capacity': [1000, 1000, 1000, 1000],
                                      'soc_arrival': [0, 0, 0, 0]})
    es = build_energy_system_with_charge_point(charge_event_data,
                                               load_profile=[0, 0, 0, 0],
                                               pv_profile=[0, 0, 0, 0])
    controller = FastChargePointController(
        charge_point_label='cp',
        stationary_storage_label='battery',
        stationary_storage_charging_power=10,
    )
    simulation = Simulation(es, controller)
    results = simulation.run()
    # In the first 2 time steps, the battery can deliver enough power to fast charge: No utilization of the grid
    assert results['grid_builder_usage'].iloc[0] == 0
    assert results['grid_builder_usage'].iloc[1] == 0
    # In the last 2 time steps, the battery is empty: The grid is utilized
    assert results['grid_builder_usage'].iloc[2] == 10
    assert results['grid_builder_usage'].iloc[3] == 10


def test_energy_system_with_charge_point_ev_full():
    charge_event_data = pd.DataFrame({'capacity': [100, 100],
                                      'soc_arrival': [0.9, 0.9]})
    es = build_energy_system_with_charge_point(charge_event_data,
                                               load_profile=[0, 0],
                                               pv_profile=[0, 0])
    controller = FastChargePointController(charge_point_label='cp',
                                           stationary_storage_label='battery',
                                           stationary_storage_charging_power=10)
    simulation = Simulation(es, controller)
    results = simulation.run()
    # The stationary storage is used for fast charging even though the battery of the electric vehicle is full. The
    # power is fed into the grid
    assert results['grid_builder_usage'].iloc[0] == -40
    assert results['grid_builder_usage'].iloc[1] == -50

