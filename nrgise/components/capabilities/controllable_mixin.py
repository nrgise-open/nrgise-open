from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from nrgise.common.types import PowerContribution
from nrgise.components.component_abc import ComponentABC

# Assisted-by: GitHub Copilot:GPT-6.1 Sol
ActionT = TypeVar('ActionT', contravariant=True)


class ControllableMixin(ComponentABC, Generic[ActionT], ABC):
    """
    Receive component-specific commands from a `ControllerABC`.

    `ActionT` defines the component's command type, such as a float or a dataclass.
    The controller returns one subaction for each controllable, keyed by its label.
    The `EnergySystem` dispatching those subactions to the controllables.
    """

    @abstractmethod
    def apply_action(self, action: ActionT) -> PowerContribution:
        """
        Apply an action for the current time step and update internal state.

        The component defines and validates the action's meaning and enforces
        its physical constraints. The returned powers describe the actual
        interaction with the buses, not necessarily the requested command.

        Args:
            action: Component-specific subaction. Its units and interpretation
                are defined by the receiving component.

        Returns:
            Actual power contribution per bus in kW. Positive values supply a bus;
            negative values consume power from it. The component determines
            which buses receive contributions.
        """
