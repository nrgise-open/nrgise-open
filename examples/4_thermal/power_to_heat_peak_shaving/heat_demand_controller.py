# Assisted-by: OpenCode:fhgenie-pro/gpt-5.6-sol
from typing import Any
from dataclasses import replace

from nrgise.common.state import State
from nrgise.common.types import ControlAction
from nrgise.common.constants import ELECTRICITY_BUS, HEAT_BUS
from nrgise.components import GasBurner, PowerToHeat, Battery, PowerToHeatStorage
from nrgise.controllers import ControllerABC, PeakShavingController
from nrgise.energy_system import EnergySystem


class HeatDemandController(ControllerABC):
    """Charge during the first 12 steps and discharge afterward."""

    def __init__(
        self,
        energy_system: EnergySystem,
        power_to_heat_label: str,
        thermal_storage_label: str,
        gas_burner_label: str,
    ) -> None:
        self._energy_system = energy_system
        self._power_to_heat_label = power_to_heat_label
        self._thermal_storage_label = thermal_storage_label
        self._gas_burner_label = gas_burner_label

    def get_action(self, state: State) -> tuple[ControlAction, Any]:
        """
        Caution: Generated methodological logic; verification needed.

        Method summary:
        - Charge using spare electric-heater capacity.
        - Discharge when heat demand exceeds electric-heater capacity.
        - Use power-to-heat generation to keep the heat bus balanced.

        Reasoning:
        - Charging adds to heat demand, while discharging reduces heat demand.
        - Reserve gas generation for demand not covered by heater and storage.

        Assumptions and Limitations:
        - The simulation has 24 one-hour steps and the storage can apply the scheduled power.
        - COP is constant and heat demand remains above discharge power.
        - This is a rule-based baseline, not an optimal or predictive strategy.

        Confidence Level: High
        """

        self._electric_heater = self._energy_system.get_component_by_label(self._power_to_heat_label)
        self._thermal_storage = self._energy_system.get_component_by_label(self._thermal_storage_label)
        self._gas_burner = self._energy_system.get_component_by_label(self._gas_burner_label)

        if not isinstance(self._electric_heater, PowerToHeat):
            raise TypeError(
                f"{self._power_to_heat_label!r} must identify a PowerToHeat component."
            )
        """
        if not isinstance(self._thermal_storage, ThermalStorage):
            raise TypeError(
                f"{self._thermal_storage_label!r} must identify a ThermalStorage component."
            )
        """
        if not isinstance(self._thermal_storage, PowerToHeatStorage):
            raise TypeError(
                f"{self._thermal_storage_label!r} must identify a PowerToHeatStorage component."
            )
        if not isinstance(self._gas_burner, GasBurner):
            raise TypeError(
                f"{self._gas_burner_label!r} must identify a GasBurner component."
            )
        
        if not self._electric_heater.heat_bus == self._thermal_storage.heat_bus == self._gas_burner.heat_bus:
            raise ValueError("All components must use the same heat bus.") 

        net_heat = state.uncontrolled_power_balance_per_bus[self._electric_heater.heat_bus]
        heat_demand = max(0.0, -net_heat)

        soc = float(state.components_states[self._thermal_storage_label]["soc"])

        # Validate storage parameters before proceeding with calculations
        if not 0 <= soc <= 1:
            raise ValueError("Storage SOC must be finite and in [0, 1].")
        if self._thermal_storage.time_delta_seconds <= 0:
            raise ValueError("Storage timestep must be positive.")
        if self._thermal_storage.capacity < 0:
            raise ValueError("Storage capacity must be non-negative.")
        """
        if not 0 <= self._thermal_storage.loss_per_timestep <= 1:
            raise ValueError("Storage loss must be in [0, 1].")
        """
        if not 0 <= self._thermal_storage.loss_rate <= 1:
                    raise ValueError("Storage loss must be in [0, 1].")
        if not (
            0 < self._thermal_storage.eta_charge <= 1
            and 0 < self._thermal_storage.eta_discharge <= 1
        ):
            raise ValueError("Storage efficiencies must be in (0, 1].")
        if self._thermal_storage.max_charge_power < 0 or self._thermal_storage.max_discharge_power < 0:
            raise ValueError("Storage power limits must be non-negative.")

        dt_hours = self._thermal_storage.time_delta_seconds / 3600
        capacity = self._thermal_storage.capacity
        #stored_energy = soc * capacity * (1 - self._thermal_storage.loss_per_timestep)
        stored_energy = soc * capacity * (1 - self._thermal_storage.loss_rate)

        max_charge = min(
            self._thermal_storage.max_charge_power,
            (capacity - stored_energy)
            / (self._thermal_storage.eta_charge * dt_hours),
        )
        max_discharge = min(
            self._thermal_storage.max_discharge_power,
            stored_energy * self._thermal_storage.eta_discharge / dt_hours,
        )
 
        max_heater_heat = (
            float("inf")
            if self._electric_heater.electric_heater_size is None
            else self._electric_heater.electric_heater_size * self._electric_heater.efficiency
        )
        max_burner_heat = (
            self._gas_burner.gas_burner_size
            * self._gas_burner.efficiency
        )

        if heat_demand < max_heater_heat:
            spare_heater_heat = max_heater_heat - heat_demand
            storage_power = -min(max_charge, spare_heater_heat)
        else:
            missing_heat = heat_demand - max_heater_heat
            storage_power = min(max_discharge, missing_heat)

        required_heat = heat_demand - storage_power
        heater_heat = min(required_heat, max_heater_heat)
        burner_heat = min(
            max(0.0, required_heat - heater_heat),
            max_burner_heat,
        )
        
        return {
            self._electric_heater.label: heater_heat / self._electric_heater.efficiency,
            self._thermal_storage.label: storage_power,
            self._gas_burner.label: burner_heat / self._gas_burner.efficiency,
        }, None

   
class HeatAndPeakShavingController(ControllerABC):
    """Dispatch heat first, then shave electrical peaks using a battery."""

    def __init__(
        self,
        energy_system: EnergySystem,
        power_to_heat_label: str,
        thermal_storage_label: str,
        gas_burner_label: str,
        battery_label: str,
        grid_import_limit_kw: float,
    ) -> None:
        self._energy_system = energy_system
        self._power_to_heat_label = power_to_heat_label
        self._thermal_storage_label = thermal_storage_label
        self._gas_burner_label = gas_burner_label
        self._battery_label = battery_label
        self._grid_import_limit_kw = grid_import_limit_kw
        self._heat_controller = HeatDemandController(
            energy_system=energy_system,
            power_to_heat_label=power_to_heat_label,
            thermal_storage_label=thermal_storage_label,
            gas_burner_label=gas_burner_label,
        )
        self._peak_controller = PeakShavingController(
            cut_off_power_value=-grid_import_limit_kw,
            storage_label=battery_label,
        )

    def get_action(self, state: State) -> tuple[ControlAction, Any]:
        heater = self._energy_system.get_component_by_label(
            self._power_to_heat_label
        )
        bess = self._energy_system.get_component_by_label(
            self._battery_label
        )
        tes = self._energy_system.get_component_by_label(
            self._thermal_storage_label
        )
        burner = self._energy_system.get_component_by_label(
            self._gas_burner_label
        )

        if not isinstance(heater, PowerToHeat):
            raise TypeError("Configured heater must be a PowerToHeat.")
        """
        if not isinstance(tes, ThermalStorage):
            raise TypeError("Configured TES must be a ThermalStorage.")
        """
        if not isinstance(tes, PowerToHeatStorage):
            raise TypeError("Configured TES must be a PowerToHeatStorage.")
        if not isinstance(burner, GasBurner):
            raise TypeError("Configured burner must be a GasBurner.")
        if not isinstance(bess, Battery):
            raise TypeError("Configured battery must be a Battery.")
        if isinstance(tes, PowerToHeatStorage) and tes.electricity_bus != ELECTRICITY_BUS:
            raise ValueError("Integrated TES must use the standard electricity bus.")
        if not heater.heat_bus == tes.heat_bus == burner.heat_bus == HEAT_BUS:
            raise ValueError("Heat components must use the same heat bus.")
        if not heater.power_bus == bess.power_bus == ELECTRICITY_BUS:
            raise ValueError(
                "Heater and battery must use the standard electricity bus."
            )
            
        dt_hours = tes.time_delta_seconds / 3600
        tes_soc = float(state.components_states[tes.label]["soc"])
        bess_soc = float(state.components_states[bess.label]["soc"])
        heater_limit = heater.electric_heater_size
        electric_balance = state.uncontrolled_power_balance_per_bus[
            ELECTRICITY_BUS
        ]
        heat_balance = state.uncontrolled_power_balance_per_bus[
            HEAT_BUS
        ]
        
        # Wärmebedarf und elektrische Grundlast bestimmen. 
        heat_demand = max(0.0, -heat_balance) # Steam conversion losses, if configured, are already in this balance.
        base_electric_demand = -electric_balance  # Durch das Minuszeichen wird daraus eine positive Nachfrage.
        grid_limit = self._grid_import_limit_kw

        #_________
        # Nutzbare TES-Energie nach Verlusten berechnen (gespeicherte Energie = SOC x Kapazität)
        if heater_limit is None:
            raise ValueError("A shared heater power limit must be configured.")

        if isinstance(tes, PowerToHeatStorage):
            tes_energy = tes_soc * tes.capacity * (1 - tes.loss_rate)
            tes_charge_input_limit = min(
                tes.nom_power_charge,
                (tes.capacity - tes_energy) / (tes.cop * tes.eta_charge * dt_hours),
            )
            tes_discharge_limit = min(
                tes.nom_power_discharge,
                tes_energy * tes.eta_discharge / dt_hours,
            )
        else:
            tes_energy = tes_soc * tes.capacity * (1 - tes.loss_per_timestep)
            tes_charge_input_limit = min(
                tes.max_charge_power,
                (tes.capacity - tes_energy) / (tes.eta_charge * dt_hours),
            ) / heater.efficiency
            tes_discharge_limit = min(
                tes.max_discharge_power,
                tes_energy * tes.eta_discharge / dt_hours,
            )
        #_________
        # BESS-Energie und Leistungsgrenzen berechnen
        bess_energy = bess_soc * bess.capacity
        bess_charge_limit = min(
            bess.nom_power,
            (bess.capacity - bess_energy)
            / (bess.eta_charge * dt_hours),
        )
        bess_discharge_limit = min(
            bess.nom_power,
            bess_energy * bess.eta_discharge / dt_hours,
        )
        #_________
        # First use P2H within the grid budget.
        # Minimum aus technischer Heizerleistung, freier Netzleistung und aktuellem Wärmebedarf
        heater_power = min(
            heater_limit,
            max(0.0, grid_limit - base_electric_demand),
            heat_demand / heater.efficiency,
        )
        # Fehlende Wärme nach dem Einsatz des Heizers
        missing_heat = max(
            0.0,
            heat_demand - heater_power * heater.efficiency,
        )
        # TES zur Deckung des fehlenden Wärmebedarfs einsetzen
        tes_discharge = min(tes_discharge_limit, missing_heat)
        # Fehlende Wärme nach dem Einsatz des TES
        missing_heat = max(0.0, missing_heat - tes_discharge)

        # Reserve battery capability for existing electrical load peaks.
        # Falls bereits die elektrische Grundlast die Netzgrenze überschreitet, wird dafür zuerst Batterieleistung reserviert.
        bess_for_base_load = min(
            bess_discharge_limit,
            max(0.0, base_electric_demand - grid_limit),
        )
        # Verfügbare Batterieleistung für den Heizer
        bess_available_for_heater = (
            bess_discharge_limit - bess_for_base_load
        )

        # Zusätzliche Heizerleistung aus der verfügbaren Batterieleistung
        # Begrenzt durch die verbleibende Heizerleistung, BESS Entladeleistung 
        # und verbleibender Wärmebedarf (umgerechnet in elektrische Leistung)
        extra_heater_power = min(
            max(0.0, heater_limit - heater_power),
            bess_available_for_heater,
            missing_heat / heater.efficiency,
        )
        # Addition zur bisherigen P2H-Leistung
        heater_power += extra_heater_power
        # Fehlende Wärme nach dem Einsatz der zusätzlichen Heizerleistung aktualisieren
        missing_heat = max(
            0.0,
            missing_heat - extra_heater_power * heater.efficiency,
        )

        # Gasburner für verbleibenden Wärmebedarf einsetzen
        burner_heat = min(
            missing_heat,
            burner.gas_burner_size * burner.efficiency,
        )
        missing_heat = max(0.0, missing_heat - burner_heat)

        # Heat supply takes priority over the grid-import target.
        # Falls nötig: Netzgrenze zugunsten der Wärmeversorgung überschreiten
        emergency_heater_power = min(
            max(0.0, heater_limit - heater_power),
            missing_heat / heater.efficiency,
        )
        heater_power += emergency_heater_power
        missing_heat = max(0.0,
            missing_heat - emergency_heater_power * heater.efficiency,
        )

        if missing_heat > 1e-6:
            raise ValueError(
                f"Heat demand cannot be covered at {state.date_time}: "
                f"{missing_heat:.6f} kW missing even when allowing "
                "the grid limit to be exceeded."
            )

        # Ask the existing controller for a battery setpoint including P2H.
        # Gesamten P2H-Verbrauch an den bestehenden Peak-Shaving-Regler übergeben
        balances = dict(state.uncontrolled_power_balance_per_bus)
        balances[ELECTRICITY_BUS] -= heater_power
        peak_state = replace(
            state,
            uncontrolled_power_balance_per_bus=balances,
        )
        peak_action, _ = self._peak_controller.get_action(peak_state)

        # Batteriesollwert auf tatsächlich mögliche Leistung begrenzen
        bess_requested = peak_action[bess.label]
        bess_power = max(
            -bess_charge_limit,
            min(bess_requested, bess_discharge_limit),
        )

        # Erwarteten Netzbezug berechnen
        grid_import = (
            base_electric_demand + heater_power - bess_power
        )

        # Verbleibende Netzreserve zum TES-Laden verwenden
        tes_charge_input = 0.0
        if tes_discharge == 0.0:
            tes_charge_input = min(
                max(0.0, grid_limit - grid_import),
                max(0.0, heater_limit - heater_power),
                tes_charge_input_limit,
            )

        # Abschließenden Netzbezug vorhersagen
        predicted_grid_import = grid_import + tes_charge_input

        if isinstance(tes, PowerToHeatStorage):
            tes_action = tes_discharge - tes_charge_input
        else:
            heater_power += tes_charge_input
            tes_action = tes_discharge - tes_charge_input * heater.efficiency

        #  Stellwerte an die Simulation zurückgeben
        action = {
            heater.label: heater_power,
            tes.label: tes_action,
            burner.label: burner_heat / burner.efficiency,
            bess.label: bess_power,
        }

        info = {
            "grid_import_limit_kw": self._grid_import_limit_kw,
            "heat_demand_kw": heat_demand,
            "tes_charge_electric_kw": tes_charge_input,
            "tes_charge_heat_kw": tes_charge_input * tes.cop,
            "tes_stored_heat_kw": tes_charge_input * tes.cop * tes.eta_charge,
            "tes_discharge_kw": tes_discharge,
            "bess_requested_kw": bess_requested,
            "bess_planned_kw": bess_power,
            "emergency_heater_input_kw": emergency_heater_power,
            "predicted_grid_import_kw": predicted_grid_import,
            "grid_limit_excess_kw": max(
                0.0,
                predicted_grid_import - grid_limit,
            ),
        }

        return action, info