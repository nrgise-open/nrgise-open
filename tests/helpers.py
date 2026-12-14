from dataclasses import dataclass, field
from typing import Optional, Sequence

import pandas as pd

from nrgise import EnergySystem
from nrgise.common.constants import ELECTRICITY_BUS
from nrgise.common.state import State
from nrgise.common.types import ControlAction, PowerContribution
from nrgise.components import Battery, ChargePoint, ControllableMixin, Grid, PowerProfile
from nrgise.controllers import ControllerABC


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
@dataclass
class DummyAction:
    electricity: float
    heat: float
    details: dict = field(default_factory=dict)


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
class DummyControllable(ControllableMixin[DummyAction]):
    """Test routing and recording independently of a device's physics."""

    def __init__(self, mutate_action: bool = False):
        self.mutate_action = mutate_action
        self.received_action: Optional[DummyAction] = None

    @property
    def label(self) -> str:
        return 'dummy_component'

    def reset(self) -> None:
        self.received_action = None

    def apply_action(self, action: DummyAction) -> PowerContribution:
        self.received_action = action
        contribution = {'electricity': action.electricity, 'heat': action.heat}
        if self.mutate_action:
            action.electricity = 0.0
            action.details['values'].append(99)
        return contribution


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
class DummyActionController(ControllerABC):
    def __init__(self, actions: ControlAction):
        self.actions = actions

    def get_action(self, state: State) -> tuple[ControlAction, None]:  # noqa: ARG002
        return self.actions, None


class DummyControllerMultipleControllables(ControllerABC):
    def get_action(self, state):  # noqa ARG002
        return {'battery': 0, 'battery2': 0, 'battery3': 0, 'battery4': 0}, None


def build_profile_data(
        load_profile: Sequence[float],
        pv_profile: Sequence[float],
        time_index: Optional[pd.DatetimeIndex] = None,
) -> pd.DataFrame:
    if len(load_profile) != len(pv_profile):
        raise ValueError('Load and PV profiles must have equal lengths.')
    if time_index is None:
        time_index = pd.date_range('2012-01-01', periods=len(load_profile), freq='h')
    if len(time_index) != len(load_profile):
        raise ValueError('The time index and power profiles must have equal lengths.')
    return pd.DataFrame({'demand_el': load_profile, 'pv': pv_profile}, index=time_index)


def build_dummy_data() -> pd.DataFrame:
    return build_profile_data(
        load_profile=[0, 0, 0, 0, 0],
        pv_profile=[0, 0, 0, 0, 0],
    )


def build_energy_system_with_battery(
        data: pd.DataFrame,
        initial_soc: float = 0,
        battery_label: str = 'battery',
        battery_capacity: float = 100,
        battery_power: float = 100,
) -> EnergySystem:
    energy_system = EnergySystem(time_index=pd.DatetimeIndex(data.index))
    battery = Battery(
        label=battery_label,
        nom_power=battery_power,
        capacity=battery_capacity,
        time_delta_seconds=energy_system.time_delta_seconds,
        initial_soc=initial_soc,
    )
    load = PowerProfile(label='load', power_profile=data['demand_el'])
    pv = PowerProfile(label='pv', power_profile=data['pv'])
    energy_system.add_components(battery, pv, Grid(label='grid'), load)
    return energy_system


def build_energy_system_with_multiple_empty_batteries(data: pd.DataFrame) -> EnergySystem:
    energy_system = EnergySystem(time_index=pd.DatetimeIndex(data.index))
    batteries = [
        Battery(
            label=label,
            nom_power=100,
            capacity=100,
            initial_soc=0,
            time_delta_seconds=energy_system.time_delta_seconds,
        )
        for label in ('battery', 'battery2', 'battery3', 'battery4')
    ]
    load = PowerProfile(label='load', power_profile=data['demand_el'])
    pv = PowerProfile(label='pv', power_profile=data['pv'])
    energy_system.add_components(*batteries, pv, Grid(label='grid'), load)
    return energy_system


def build_empty_energy_system(data: pd.DataFrame) -> EnergySystem:
    energy_system = EnergySystem(time_index=pd.DatetimeIndex(data.index))
    energy_system.add_components(Grid(label='grid'))
    return energy_system


def build_energy_system_without_controllables(data: pd.DataFrame) -> EnergySystem:
    energy_system = EnergySystem(time_index=pd.DatetimeIndex(data.index))
    load = PowerProfile(label='load', power_profile=data['demand_el'])
    pv = PowerProfile(label='pv', power_profile=data['pv'])
    energy_system.add_components(pv, Grid(label='grid'), load)
    return energy_system


def build_energy_system_with_charge_point(
        charge_event_data: pd.DataFrame,
        load_profile: Optional[Sequence[float]] = None,
        pv_profile: Optional[Sequence[float]] = None,
        storage_soc: float = 1,
) -> EnergySystem:
    profile_length = len(charge_event_data)
    if load_profile is None:
        load_profile = [-float(time_step) for time_step in range(profile_length)]
    if pv_profile is None:
        pv_profile = [float(time_step) for time_step in range(profile_length)]
    data = build_profile_data(load_profile, pv_profile)
    energy_system = build_energy_system_with_battery(data, initial_soc=storage_soc)
    charge_point = ChargePoint(
        label='cp',
        charge_event_data=charge_event_data,
        time_delta_seconds=energy_system.time_delta_seconds,
    )
    energy_system.add_components(charge_point)
    return energy_system


def build_test_state(
        uncontrolled_power_balance_per_bus: Optional[dict[str, float]] = None,
        time_step: int = 0,
        components_states: Optional[dict] = None,
        uncontrolled_power_contribution_per_component_and_bus: Optional[dict[str, dict[str, float]]] = None,
) -> State:
    return State(
        time_step=time_step,
        uncontrolled_power_balance_per_bus=(
            uncontrolled_power_balance_per_bus or {ELECTRICITY_BUS: 0.0}
        ),
        uncontrolled_power_contribution_per_component_and_bus=(
            uncontrolled_power_contribution_per_component_and_bus
            if uncontrolled_power_contribution_per_component_and_bus is not None
            else {}
        ),
        components_states=components_states or {},
        date_time=pd.Timestamp('2024-01-01'),
    )
