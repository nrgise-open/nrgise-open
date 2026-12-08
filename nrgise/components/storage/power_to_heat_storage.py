# Assisted-by: GitHub Copilot:GPT-6.1 Sol
from math import isfinite

from nrgise.common.constants import ELECTRICITY_BUS
from nrgise.common.types import Bus, PowerContribution
from nrgise.components.capabilities.controllable_mixin import ControllableMixin
from nrgise.components.capabilities.publishes_state_mixin import PublishesStateMixin


class PowerToHeatStorage(ControllableMixin[float], PublishesStateMixin):
    """
    Electrical-to-thermal conversion with an integrated thermal reservoir.

    A negative action consumes electrical power to store heat. A positive
    action releases stored heat to the heat bus. The component does not feed
    electricity back to the electrical bus or supply heat while charging.

    Args:
        label: Unique component identifier within the energy system.
        nom_power_charge: Maximum electrical charging input in kW, non-negative.
        nom_power_discharge: Maximum thermal discharge output in kW, non-negative.
        capacity: Thermal storage capacity in kWh, non-negative. Zero disables storage.
        time_delta_seconds: Positive duration of one time step. Must match the simulation interval.
        initial_soc: Initial fraction of stored thermal energy, between zero and one.
        cop: Positive constant coefficient of performance, default 1. Values above
            one represent additional heat obtained from the environment.
        efficiency_charge: Fraction of converted heat retained in storage, in (0, 1], default 1.
        efficiency_discharge: Fraction of withdrawn stored heat delivered to the heat bus,
            in (0, 1], default 1.
        electricity_bus: Electrical input bus, default `ELECTRICITY_BUS`.
        heat_bus: Thermal output bus, default "heat". Must differ from the input bus.

    Note:
        This idealized reservoir has no standing losses, temperature dependence,
        stratification, direct heat bypass, or simultaneous charging/discharging.
        It intentionally does not implement the single-bus `StorageABC` and is
        not supported by battery aging wrappers or electricity-only MPC models.
        Controllers must account for the different buses and power units.
    """

    def __init__(
            self,
            label: str,
            nom_power_charge: float,
            nom_power_discharge: float,
            capacity: float,
            time_delta_seconds: int,
            initial_soc: float = 0,
            cop: float = 1,
            efficiency_charge: float = 1,
            efficiency_discharge: float = 1,
            electricity_bus: Bus = ELECTRICITY_BUS,
            heat_bus: Bus = "heat",
    ) -> None:
        non_negative = {
            "nom_power_charge": nom_power_charge,
            "nom_power_discharge": nom_power_discharge,
            "capacity": capacity,
        }
        for name, value in non_negative.items():
            if not isfinite(value) or value < 0:
                raise ValueError(f"`{name}` must be finite and non-negative.")
        if not isfinite(time_delta_seconds) or time_delta_seconds <= 0:
            raise ValueError("`time_delta_seconds` must be finite and greater than zero.")
        if not isfinite(initial_soc) or not 0 <= initial_soc <= 1:
            raise ValueError("`initial_soc` must be finite and between zero and one.")
        if not isfinite(cop) or cop <= 0:
            raise ValueError("`cop` must be finite and greater than zero.")
        for name, value in {"efficiency_charge": efficiency_charge, "efficiency_discharge": efficiency_discharge}.items():
            if not isfinite(value) or not 0 < value <= 1:
                raise ValueError(f"`{name}` must be finite and in (0, 1].")
        for name, bus in {"electricity_bus": electricity_bus, "heat_bus": heat_bus}.items():
            if not isinstance(bus, str) or not bus.strip():
                raise ValueError(f"`{name}` must be a non-empty bus identifier.")
        if electricity_bus == heat_bus:
            raise ValueError("`electricity_bus` and `heat_bus` must differ.")

        self._label = label
        self._nom_power_charge = nom_power_charge
        self._nom_power_discharge = nom_power_discharge
        self._capacity = capacity
        self._time_delta_seconds = time_delta_seconds
        self._initial_soc = initial_soc
        self._soc = initial_soc
        self._cop = cop
        self._efficiency_charge = efficiency_charge
        self._efficiency_discharge = efficiency_discharge
        self._electricity_bus = electricity_bus
        self._heat_bus = heat_bus

    # Assisted-by: GitHub Copilot:GPT-6.1 Sol
    def apply_action(self, requested_power_contribution: float) -> PowerContribution:
        """
        Apply a signed action and update the thermal state of charge.

        Args:
            requested_power_contribution: Negative: requested electrical input in kW. Positive: requested
                thermal output in kW. Zero leaves the state of charge unchanged.

        Returns:
            Actual contributions for both buses. Charging returns negative
            electricity and zero heat; discharging returns zero electricity
            and positive heat. Power and energy limits may reduce the action.

        Raises:
            ValueError: If the requested power is not finite. State is left unchanged.

        Caution: Generated methodological logic; verification needed.

        Method summary:
        - Bound electrical charging and thermal discharging by directional
          power limits and the thermal reservoir's remaining energy/headroom.
        - Update stored energy using COP and separate conversion losses.

        Reasoning:
        - Energy accounting in kWh thermal matches the reservoir capacity.
        - Charging stores electrical input times COP times charging efficiency;
          discharging withdraws thermal output divided by discharge efficiency.

        Assumptions and Limitations:
        - Power, COP and efficiencies are constant during each time step.
        - COP above one includes environmental heat not modeled as a bus.
        - No standing losses, temperature model, heat bypass or simultaneous
          charging/discharging; one call represents one complete time step.

        Confidence Level: High
        """
        if not isfinite(requested_power_contribution):
            raise ValueError("`requested_power_contribution` must be finite.")

        contributions = {self._electricity_bus: 0.0, self._heat_bus: 0.0}
        if self._capacity == 0 or requested_power_contribution == 0:
            return contributions

        time_delta_h = self._time_delta_seconds / 3600
        if requested_power_contribution < 0:
            available_power = (
                (1 - self._soc) * self._capacity
                / time_delta_h / self._cop / self._efficiency_charge
            )
            applied_power = min(-requested_power_contribution, self._nom_power_charge, available_power)
            if applied_power == available_power:
                self._soc = 1.0
            else:
                self._soc = min(
                    1.0,
                    self._soc + applied_power * time_delta_h * self._cop * self._efficiency_charge / self._capacity,
                )
            contributions[self._electricity_bus] = -applied_power
        else:
            available_power = self._soc * self._capacity * self._efficiency_discharge / time_delta_h
            applied_power = min(requested_power_contribution, self._nom_power_discharge, available_power)
            if applied_power == available_power:
                self._soc = 0.0
            else:
                self._soc = max(
                    0.0,
                    self._soc - applied_power * time_delta_h / self._efficiency_discharge / self._capacity,
                )
            contributions[self._heat_bus] = applied_power
        return contributions

    def get_state(self) -> dict[str, float]:
        """
        Returns the fraction of stored thermal energy as `soc`.
        """
        return {"soc": self._soc}

    def reset(self) -> None:
        """
        Restores the initial thermal state of charge.
        """
        self._soc = self._initial_soc

    @property
    def label(self) -> str:
        return self._label

    @property
    def nom_power_charge(self) -> float:
        return self._nom_power_charge

    @property
    def nom_power_discharge(self) -> float:
        return self._nom_power_discharge

    @property
    def capacity(self) -> float:
        return self._capacity

    @property
    def time_delta_seconds(self) -> int:
        return self._time_delta_seconds

    @property
    def initial_soc(self) -> float:
        return self._initial_soc

    @property
    def soc(self) -> float:
        return self._soc

    @property
    def cop(self) -> float:
        return self._cop

    @property
    def eta_charge(self) -> float:
        return self._efficiency_charge

    @property
    def eta_discharge(self) -> float:
        return self._efficiency_discharge

    @property
    def electricity_bus(self) -> Bus:
        return self._electricity_bus

    @property
    def heat_bus(self) -> Bus:
        return self._heat_bus
