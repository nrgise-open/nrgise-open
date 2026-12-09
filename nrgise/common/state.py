from dataclasses import dataclass
from typing import Any

import pandas as pd

from nrgise.common.types import Bus, PowerContribution


@dataclass(frozen=True)
class State:
    """
    Describes the state of the EnergySystem.

    It is generated in each simulation time step and used by the controllers
    as decision criteria. Later, the information from the state per time step
    is available
    in the simulation results.

    The state contains:

    - Information about the time step and datetime of the state.
    - Information about the state of all components of the EnergySystem which implement `PublishesStateMixin`
        interface. The state of the components is published by their implementation of `get_state()`.
    - Information about uncontrolled power contributions per bus. These contributions happen independently of system
        control.
    """

    time_step: int
    date_time: pd.Timestamp
    uncontrolled_power_balance_per_bus: dict[Bus, float]
    uncontrolled_power_contribution_per_component_and_bus: dict[str, PowerContribution]
    components_states: dict

    def __getitem__(self, item: str) -> Any:
        try:
            return getattr(self, item)
        except AttributeError as err:
            raise KeyError(f"{item} not found in {self.__class__.__name__}") from err
