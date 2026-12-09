# Extending NRGISE

## Adding a New Component

NRGISE uses a capability-based component model:

- Every component must implement the base `ComponentABC` contract.
- Optional capabilities are added by inheriting dedicated mixins (abstract base classes).
- `EnergySystem` and `State` discovers capabilities via `isinstance(...)` checks and integrate components accordingly.

This keeps components modular and avoids one large base class with many optional methods.

### Base Contract: `ComponentABC`

Every component must inherit from `nrgise.components.ComponentABC` and implement:

- `label` property: unique identifier in an `EnergySystem`
- `reset()` method: Called at the start of a simulation to restore initial state.
Minimal template:

```python
from nrgise.components import ComponentABC


class MyComponent(ComponentABC):
	def __init__(self, label: str):
		self._label = label

	@property
	def label(self) -> str:
		return self._label

	def reset(self):
		pass
```

### Add Components Capabilities Using Mixins

Mixins define optional capabilities. You can combine multiple mixins in one component.

- `ControllableMixin[ActionT]` makes components receive an action through `apply_action(...)`. The action can be different types such as a single value (e.g. float, bool) or a nested structure, such as a dictionary or dataclass. The component carries out the action (e.g. charging or discharging a battery) and returns the resulting power exchanged with each bus as a `PowerContribution`, expressed in signed kW (positive for supply, negative for consumption). Note that interpretation of an Action belong to the component, but interpretation of bus power contribution belongs to the framework (it is always power in kW per bus).
- `TimeStepAwareMixin` makes components be notified when the simulation advances to the next time step via `handle_time_step_update(...)`. This might be used for components having an internal data profile which needs to be advanced according to the new time step.
- `DataProfileMixin` marks a component as having an associated data profile. Unlike the other mixins, it does not affect the simulation itself. Instead, it is used by utility functions and validation logic, for example to ensure that all data profiles in an `EnergySystem` have the same length or to enable `EnergySystem.stretch_time()`.
- `ContributesToPowerBalanceMixin` makes components add their uncontrolled power contributions (kW) per named bus via `uncontrolled_power_contributions()` to the `State` in each time step.
- `PublishesStateMixin` makes the component dump arbitrary information (dict) into `State` through `get_state()` to be visible to the controller and in the results.
  
**Note:** Both `ContributesToPowerBalanceMixin` and `PublishesStateMixin` contribute information to the `State`, which is passed to the controller to compute the action. However, they serve different purposes. `ContributesToPowerBalanceMixin` contributes power per named bus for the current time step (positive: supplying a bus; negative: consuming from it). `PublishesStateMixin`, on the other hand, allows arbitrary information to be exposed as a dictionary.

**Additional Information**

- More detailed docs for all mixins see: [API Docs](../api/components/components.md).
- For a detailed view of how each mixin causes the component to be included where in the simulation flow see: [Simulation Flow](simulation-flow.md).

### Example: New Component

The example below shows a simplified electric heater controlled by an action interpreted as 
electrical power command (negative kW means consumption which causes heating). It publishes its internal
`temperature_c`, allowing a controller to use that state.

For simplicity, this component consumes electricity and only changes its own
internal state: it does not contribute to the heat bus. The temperature update
is illustrative, not a physical thermal model.

```python
from typing import Any

from nrgise import ELECTRICITY_BUS, PowerContribution
from nrgise.components import ControllableMixin, PublishesStateMixin


class ElectricHeater(ControllableMixin[float], PublishesStateMixin):
    def __init__(self, label: str, initial_temperature_c: float = 20.0):
        self._label = label
        self._initial_temperature_c = initial_temperature_c
        self._temperature_c = initial_temperature_c

    @property
    def label(self) -> str:
        return self._label

    def reset(self):
        self._temperature_c = self._initial_temperature_c

    def apply_action(self, requested_electrical_power: float) -> PowerContribution:
        assert requested_electrical_power <= 0.0, "Heater can only consume power (negative values)."
        self._temperature_c += (-requested_electrical_power) * 0.01
        # No heat-bus contribution: only the internal temperature is updated.
        return {ELECTRICITY_BUS: requested_electrical_power}

    def get_state(self) -> dict[str, Any]:
        return {
            "temperature_c": self._temperature_c,
        }
```

### Common Pitfalls

- Non-unique labels: `EnergySystem.add_components(...)` requires unique labels.
- Mismatched action count: number of controller actions must match controllable components of energy system.
- Wrong sign convention: positive/negative direction should match NRGISE convention.
- Missing reset logic: stale state carries across runs.
- Data profile length mismatch vs `EnergySystem.time_index`.


## Adding a New Controller

Add a controller by implementing the `ControllerABC` abstract base class and its `get_action(state)` method.

During simulation, the controller receives the current `State` and returns one Action composed of
a subaction per controllable component.

Whenever `get_action(state)` is called, it returns: 

- A mapping (dict) from `controllable_label` to the component's subaction (for example a float or dataclass). The controllable component 
    determines which buses receive actual power contributions.
- Optional additional information, which is stored in simulation results.

### Minimal example:

```python
from typing import Any

from nrgise import ELECTRICITY_BUS
from nrgise.common.state import State
from nrgise.controllers import ControllerABC


class MyController(ControllerABC):
    def __init__(self, storage_label: str):
        self._storage_label = storage_label

    def get_action(self, state: State) -> tuple[dict[str, float], Any]:
        # Example: compensate current uncontrolled power balance
        power_setpoint = -1 * state.uncontrolled_power_balance_per_bus[ELECTRICITY_BUS]

        action = {
            self._storage_label: power_setpoint,
        }
        controller_info = {
            "strategy": "balance",
        }
        return action, controller_info
```

### Important Checks

- Return power values in **kW** using NRGISE sign convention
    (positive: contributes power to the system,
    negative: consumes power from the system).
- Ensure the returned dict keys are labels of controllable components in the
    `EnergySystem`.
- Ensure action count matches number of controllables
    (one action per controllable).
- Remember that requested power (by a action) and actually applied power of the component 
    can differ due to component constraints.

## Injecting Custom Logic into the Simulation Flow

You can inject custom logic into a running simulation by registering a hook
with `Simulation.register_hook(...)`. The hook is executed after each
simulation step and receives the simulation object and the current step result.

For details (including the exact hook function signature), see
[Simulation API](../api/simulation.md#nrgise.Simulation.register_hook).

