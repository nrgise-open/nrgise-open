from nrgise.common.constants import ELECTRICITY_BUS
from nrgise.common.types import Bus, PowerContribution
from nrgise.components.capabilities.controllable_mixin import ControllableMixin


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
class PowerToHeat(ControllableMixin[float]):
    """Supply requested thermal output power using electricity.

    Args:
        label: Unique identifier of the component.
        cop: Constant coefficient of performance, defined as thermal output
            power divided by electrical input power.
        electricity_bus: Bus from which electrical power is consumed.
        heat_bus: Bus to which thermal power is supplied.
    """

    def __init__(
            self,
            label: str,
            cop: float = 1,
            electricity_bus: Bus = ELECTRICITY_BUS,
            heat_bus: Bus = "heat",
    ) -> None:
        if cop <= 0:
            raise ValueError("`cop` must be greater than zero.")
        if electricity_bus == heat_bus:
            raise ValueError("`electricity_bus` and `heat_bus` must be different.")

        self._label = label
        self._cop = cop
        self._electricity_bus = electricity_bus
        self._heat_bus = heat_bus

    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    def apply_action(self, requested_thermal_power: float) -> PowerContribution:
        """
        Args:
            requested_thermal_power: Non-negative thermal output power in kW.

        Returns:
            Negative electrical and positive thermal power contributions in kW.
        """
        if requested_thermal_power < 0:
            raise ValueError("Requested thermal power must not be negative.")

        return {
            self._electricity_bus: -requested_thermal_power / self._cop,
            self._heat_bus: requested_thermal_power,
        }

    def reset(self) -> None:
        """Reset the stateless component."""
        pass

    @property
    def label(self) -> str:
        return self._label

    @property
    def cop(self) -> float:
        return self._cop

    @property
    def electricity_bus(self) -> Bus:
        return self._electricity_bus

    @property
    def heat_bus(self) -> Bus:
        return self._heat_bus
