At a high level, the `Simulation` component iterates over time and coordinates the interaction between the Controller and the `EnergySystem` (and thus its containing components). The `EnergySystem` applies control actions, advances the simulation, and handles building of the resulting system state. The controller sends a component-specific action to each controllable, such as a scalar setpoint or dataclass. Each controllable interprets its action and returns actual signed power in kW per bus. Fixed production and consumption are represented separately through `ContributesToPowerBalanceMixin` and grouped by named power bus.

Conceptually, each simulation step consists of three stages:

1. State Building: A new `State` of the EnergySystem and all its components is built. The `State` contains (1) arbitrary information of components published through `PublishesStateMixin`, (2) uncontrolled power contributions per bus provided through `ContributesToPowerBalanceMixin` and (3) information about the current date time and time step.
2. Control: Based on the `State`, the controller computes component-specific actions. The `EnergySystem` dispatches them to `ControllableMixin.apply_action()`. Components enforce constraints, update their state, and return a `PowerContribution` containing the actual applied power per bus. Components actions are not necessarily power values.
3. Results: The simulation combines uncontrolled and applied power contributions (caused by controllable components) per bus. This way a total system power balance is calculated per bus. The `GridBuilder` automatically supplies or absorbs any remaining imbalance on the **electricity bus**. Other buses are not balanced automatically. The results for each time step include the power balance of every bus before electrical grid balancing, along with the electric power supplied or absorbed by the `GridBuilder`.

The diagram below shows the detailed control flow of a single simulation step.

![MDP](../imgs/flowchart_nrgise.drawio.png)

The blue boxes in the diagram represent the available mixins (see [Extending NRGISE](extending.md) for more details about mixins). The mixins indicate where a component participates in the simulation flow. For example, a component implementing `ControllableMixin` receives a control action, while a component implementing `ContributesToPowerBalanceMixin` or `PublishesStateMixin` is queried when the system state is built.

In more detail, the flow is as follows:

1. `Simulation` provides the current state `state_t` to `controller.get_action(state_t)`.
2. The controller returns `action_t` (plus optional additional info).
3. `Simulation` triggers the simulation of one time step in the `EnergySystem`.
4. Inside `EnergySystem`, the action is forwarded to all components implementing `ControllableMixin`. Each component returns the power that was actually applied to each of the used buses as a `PowerContribution`. The component owns this bus assignment. Applied power may differ from power requested by an action, for example due to power limits or state-of-charge constraints.
5. The internal time step is advanced to `t+1`. As part of this step, all components implementing `TimeStepAwareMixin` are notified via `handle_time_step_update(...)`.
6. The next state `state_t+1` is built. During this step, all components implementing `PublishesStateMixin` and `ContributesToPowerBalanceMixin` are queried for their contribution to the `State`.
7. `simulate_one_time_step(...)` returns `power_applied`, `state_t+1`, and `done` back to `Simulation`.
8. Back in `Simulation`, the default electricity bus is balanced via the `GridBuilder`. Other buses are currently reported without automatic balancing.
9. The results of this simulation step are recorded. This includes the state, `actions_requested`, bus-aware applied power, the pre-grid balance of every bus, power supplied by the `GridBuilder`, and any additional information returned by the controller. Applied and uncontrolled contribution mappings are component-first, with flattened `power_applied.<component>.<bus>` and `uncontrolled_power_contribution_per_component_and_bus.<component>.<bus>` columns. For simplicity, one requested controllable with one applied contribution leaf is stored in the scalar `power_applied` column, while no controllables produces scalar `0.0`. Step results and hooks keep `actions_requested` as a component-keyed `ControlAction` dictionary. In the exported DataFrame, exactly one controllable's label is omitted: plain values produce `actions_requested`, and dictionary/dataclass fields produce `actions_requested.<field>`. With multiple controllables, these columns are `actions_requested.<component>` and `actions_requested.<component>.<field>`. Nested field paths are retained. The requested-action formatting depends only on the number of controllables, not the number of buses. Enums are recorded by value. These fields are copied mechanically without interpreting their meaning. No controllables means an empty requested-command mapping and no requested-command DataFrame columns.
10. The loop starts again.
