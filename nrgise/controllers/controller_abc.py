from abc import ABC, abstractmethod
from typing import Any, Tuple

from nrgise.common.state import State
from nrgise.common.types import ControlAction


class ControllerABC(ABC):
    """
    Defines the base class for all controllers.
    """

    @abstractmethod
    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    def get_action(self, state: State) -> Tuple[ControlAction, Any]:
        """
        Return one command per controllable component in the energy system.

        Each component defines its command type and semantics. Commands may be
        scalar setpoints or structured dataclasses. Components interpret their
        commands and return the actual power contributions on the affected buses.

        Args:
            state: Current `State` of the EnergySystem

        Returns:
            Mapping from component label to its command for the current time step.
            Additional controller information, which is available in simulation results for later analysis.
        """
