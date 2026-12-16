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
        electric_heater_size: Maximum electrical input power in kW.
        electricity_bus: Bus from which electrical power is consumed.
        heat_bus: Bus to which thermal power is supplied.
    """

    def __init__(
            self,
            label: str,
            nominal_electric_power: float,
            cop: float = 1,
            electricity_bus: Bus = ELECTRICITY_BUS,
            heat_bus: Bus = "heat",
    ) -> None:
        if nominal_electric_power < 0:
            raise ValueError("`nominal_electric_power` must be non-negative.")
        if cop <= 0:
            raise ValueError("`cop` must be greater than zero.")
        if electricity_bus == heat_bus:
            raise ValueError("`electricity_bus` and `heat_bus` must be different.")

        self._label = label
        self._cop = cop
        self._nominal_electric_power = nominal_electric_power
        self._electricity_bus = electricity_bus
        self._heat_bus = heat_bus

    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    def apply_action(self, requested_thermal_power: float) -> PowerContribution:
        """
        Tries to apply the requested thermal power (kW).

        1. The requested thermal power is converted to electrical input using the COP.
        2. The electrical input is limited to the nominal electrical power.
        3. The actual electrical input and resulting thermal output are returned.

        Args:
            requested_thermal_power: Non-negative thermal output power in kW.

        Returns:
            Negative electrical and positive thermal power contributions in kW.
        """

        if requested_thermal_power < 0:
            raise ValueError("Requested thermal power must not be negative.")

        actual_electric_power = min(
            requested_thermal_power / self._cop,
            self._nominal_electric_power,
        )
        actual_thermal_power = actual_electric_power * self._cop

        return {
            self._electricity_bus: -actual_electric_power,
            self._heat_bus: actual_thermal_power,
        }

    def reset(self) -> None:
        """Reset the stateless component."""
        pass

    @property
    def label(self) -> str:
        return self._label

    @property
    def nominal_electric_power(self) -> float:
        return self._nominal_electric_power

    @property
    def cop(self) -> float:
        return self._cop

    @property
    def electricity_bus(self) -> Bus:
        return self._electricity_bus

    @property
    def heat_bus(self) -> Bus:
        return self._heat_bus
