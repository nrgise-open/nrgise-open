from typing import List, Union

import pandas as pd

from nrgise.common.constants import ELECTRICITY_BUS
from nrgise.common.state import State
from nrgise.common.types import Bus, PowerContribution
from nrgise.components.capabilities.contributes_to_power_balance_mixin import ContributesToPowerBalanceMixin
from nrgise.components.capabilities.publishes_state_mixin import PublishesStateMixin
from nrgise.components.component_abc import ComponentABC


def build_state(components: List[ComponentABC],
                time_step: int,
                date_time: Union[pd.Timestamp, None] = None,
                include_components_state: bool = True,
                ) -> State:
    """
    Helper function to build the `State` used by the `EnergySystem` in each time step.
    """
    if date_time is None:
        date_time = pd.Timestamp.now()
    date_time = pd.Timestamp(date_time)

    power_balances, power_contributions, components_states = _get_state_values(
        components,
        include_components_state,
    )

    return State(
        time_step=time_step,
        date_time=date_time,
        uncontrolled_power_balance_per_bus=power_balances,
        uncontrolled_power_contribution_per_component_and_bus=power_contributions,
        components_states=components_states,
    )


def _get_state_values(
        components: List[ComponentABC],
        include_components_state: bool,
        ) -> tuple[dict[Bus, float], dict[str, PowerContribution], dict]:
    power_balances = {ELECTRICITY_BUS: 0.0}
    power_contributions: dict[str, PowerContribution] = {}
    components_states = {}

    for component in components:
        if isinstance(component, ContributesToPowerBalanceMixin):
            component_power_contributions = dict(component.uncontrolled_power_contributions())
            power_contributions[component.label] = component_power_contributions
            for power_bus, power_contribution in component_power_contributions.items():
                power_balances[power_bus] = power_balances.get(power_bus, 0.0) + power_contribution

        if include_components_state and isinstance(component, PublishesStateMixin):
            components_states[component.label] = component.get_state()

    return power_balances, power_contributions, components_states
