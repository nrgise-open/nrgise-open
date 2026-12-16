import warnings

import numpy as np
import pandas as pd
import pytest

from nrgise.common.constants import ELECTRICITY_BUS
from nrgise.components import (
    Generator,
    Grid,
    Load,
    PowerProfile,
    Pv,
    PvCurtailable,
)
from nrgise.components.power_to_heat import PowerToHeat


@pytest.mark.parametrize("component_class", [Pv, PowerProfile, Load])
@pytest.mark.parametrize("power_profile, expected",
                         [
                             ([1, 2, 3], [1, 2, 3]),
                         ],
                         )
def test_power_profile_component_returns_power_values(component_class, power_profile, expected):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        component = component_class(label='', power_profile=power_profile)
        for time_step in range(len(power_profile)):
            component.handle_time_step_update(time_step)
            power_contribution = component.uncontrolled_power_contributions()[ELECTRICITY_BUS]
            assert power_contribution == expected[time_step]


@pytest.mark.parametrize("component_class", [Pv, PowerProfile, Load])
def test_power_profile_component_reset(component_class):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        power_profile_component = component_class(label='', power_profile=[1, 2, 3])
        power_profile_component.reset()
        assert power_profile_component.uncontrolled_power_contributions()[ELECTRICITY_BUS] == 1


def test_pv_system_warns_when_negative_power_contribution():
    with warnings.catch_warnings(record=True) as w:
        Pv(label='', power_profile=[-1, -10])
        assert len(w) == 1


def test_load_warns_when_positive_power_contribution():
    with warnings.catch_warnings(record=True) as w:
        Load(label='', power_profile=[1, 10])
        assert len(w) == 1


def test_generator_fail_on_feed_in():
    # Test is checking if generator will accept -ve power value, which indicates a feed-in to the generator
    generator = Generator(label='', power_supply_limit=100)
    with pytest.raises(Exception) as exception_info:
        generator.supply_power(-10)
    assert exception_info.errisinstance(ValueError)


def test_grid_capacity_limits():
    grid = Grid(label='', power_supply_limit=100, feed_in_limit=-100)
    with pytest.raises(Exception) as exception_info:
        grid.supply_power(-120)
    assert exception_info.errisinstance(ValueError)
    with pytest.raises(Exception) as exception_info:
        grid.supply_power(120)
    assert exception_info.errisinstance(ValueError)

def test_controllable_pv_component():
    pv = PvCurtailable(label='pv', power_profile=np.array([100, 100, 100]))
    assert pv.apply_action(200)[ELECTRICITY_BUS] == 100
    assert pv.apply_action(-100)[ELECTRICITY_BUS] == 0
    assert pv.apply_action(50)[ELECTRICITY_BUS] == 50

def test_wrong_grid_generator_supply_feed_polarity():
    # Positive feed in
    with pytest.raises(Exception) as exception_info:
        Grid(label='', power_supply_limit=10, feed_in_limit=10)
    assert exception_info.errisinstance(ValueError)
    # Negative `power_supply_limit`
    with pytest.raises(Exception) as exception_info:
        Grid(label='', power_supply_limit=-10, feed_in_limit=-10)
    assert exception_info.errisinstance(ValueError)


def test_power_profile_component_fails_when_passing_data_frame():
    datetime_index = pd.date_range(start='2019-01-01 00:00:00', end='2019-01-31 23:45:00', freq='15min')
    data_profile = pd.DataFrame(index=datetime_index, data={'load': 11})
    with pytest.raises(Exception) as exception_info:
        PowerProfile(label='data', power_profile=data_profile)  # type: ignore
    assert exception_info.errisinstance(TypeError)


@pytest.mark.parametrize(
    ('nominal_electric_power', 'cop', 'requested_heat',
     'expected_heat', 'expected_electricity'),
    [
        (100.0, 1.0, 50.0,  50.0,  -50.0),
        (100.0, 2.0, 150.0, 150.0, -75.0),
        (100.0, 2.0, 250.0, 200.0, -100.0),
        (100.0, 0.5, 80.0,  50.0,  -100.0),
        (100.0, 3.0, 0.0,   0.0,   0.0),
    ],
)
def test_action_requests_thermal_output(
    nominal_electric_power, cop, requested_heat,
    expected_heat, expected_electricity,
):
    component = PowerToHeat(
        label='power_to_heat',
        nominal_electric_power=nominal_electric_power,
        cop=cop)

    power_bus_contributions = component.apply_action(requested_thermal_power=requested_heat)

    assert power_bus_contributions == pytest.approx({
        'electricity': expected_electricity,
        'heat': expected_heat,
    })
