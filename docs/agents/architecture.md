# Architecture

How Battery Pilot is put together, for someone about to change it. Paths are under
`battery_pilot/pilot/` unless they start with `tests/` or `tools/`. The user-facing reference is
`battery_pilot/DOCS.md`; this file is about the code.

## Data flow

`app.App.step()` every 10 s → `tick()` reads entities → `meter.QuarterMeter` integrates
power into quarter-hour `QuarterRecord`s → peaks, shadow bill, stored records. Every 5 min
`refresh()` reads prices (`prices.parse_state`; ENTSO-e has the list on its *average* sensor, so a
`current_electricity_market_price` without a list is followed to it, and a sensor without a list is logged once) and the solar forecast (websocket
`energy/solar_forecast`, else daily totals spread by `solar.hourly_from_daily`), then `replan()`.
`controller.decide()` turns the current plan step + live readings into one `solis.Solis` command.
Once a night `nightly()` learns shade and load from yesterday's records and replays yesterday (the
replay runs in a thread; from the main loop `nightly(wait=False)` leaves it running, so ticks go on).

## Module map

| File | What it holds |
| --- | --- |
| `__main__.py` | entry point: reads the options, builds `HA` and `App`, serves the page |
| `app.py` | `App`: the 10 s loop, refresh every 5 min, the nightly learning and replay, state, status for the page |
| `planner.py` | the dynamic programme and `make_plan` (winter rule, extreme slots, boost) |
| `simulate.py` | `Battery` and `step`: the energy balance shared by plan replay, night target and tests |
| `controller.py` | `decide`: one plan step + live readings → one inverter command |
| `solis.py` | `Solis`: the commands, through the Solis Modbus integration's entities |
| `marstek.py` | `Marstek`: the same interface as `Solis` for a Marstek Venus (Local API passive mode, Auto button); `choose`: local reading first, cloud when the local one is stale |
| `discovery.py` | finds the user's entities by name (`ENTITIES`), unless the options name them |
| `config.py` | `Options` (every setting with its default), validation, `from_dict` |
| `tariffs.py` | buy and sell price per contract (fixed, dynamic, variable: buys at a monthly index, built with the month's market average; fixed and variable sell at the month's plain market average, the `market_avg` passed to `sell`), `kinds` (which are compared), break-even |
| `prices.py` | price lists from ENTSO-e, Nord Pool or a generic sensor → `PriceSlot` |
| `solar.py` | `PvForecast` (shade, intraday correction) and `ShadeModel` |
| `load.py` | `LoadProfile`: 7 × 24 house consumption |
| `meter.py` | `QuarterMeter`, `QuarterRecord`, `PeakTracker` |
| `compare.py` | `Comparison` (shadow bill per month) and `replay_day` |
| `car.py` | car charging detection (`CarState`, sources) |
| `efficiency.py` | measured round-trip efficiency (display only) |
| `trading.py` | best trade margins of the next 24 h (display only) |
| `dayplan.py` | *Plan per contract*: a day's plan on each contract from a chosen start level (display only) |
| `history.py` | planned vs actual per day |
| `helpers.py` | the three `input_boolean` helpers |
| `settings.py` | export and import of the options |
| `migrate.py` | takes over from Battery Playbook 1.x |
| `ha.py` | REST and websocket client; `supervisor()` for the app's own options |
| `web.py` | the ingress page and its JSON routes |
| `static/index.html` | the whole page: one file, no build step |

## The planner (`planner.py`)

`planner.optimize()`: dynamic programme over SOC in 1 % levels. Actions are only what a Solis can
execute: self-use, grid charge (at least `MIN_CHARGE_KW`, at most import limit −
`CHARGE_HEADROOM_KW`), discharge/export (not below reserve), and `peak_shave` when the inverter's
peak-shaving switch was found (`App.can_peak_shave`, passed as `peak_shave=` to `make_plan`,
`optimize` and `replay_day`): the grid feeds the house up to the import limit, the battery gives
only what is above it (`_shave_kwh`). It has no action cost and no switch cost against self-use,
and is chosen over self-use only when it also wins on a second valuation (`low`) in which energy
left at the end is worth what the cheapest hour saves: with the normal terminal value alone the
battery was held all night before sunny days, which cost money in `yearsim`. Costs: buy − sell, wear, penalty above
the import limit, `ACTION_COST_C_PER_H`; terminal value for energy left. Charge and discharge move
whole SOC points; self-use moves a fraction of one per slot, so its rounding error is carried to the
next slot (`whole`), it is costed with the flows of the exact change (`_flow`) and the value of the
next slot is interpolated. Rounding each slot by itself made the plan drift from the battery, badly
on 15-minute slots. `make_plan()` adds the
winter rule: when the next day's corrected solar < threshold, a soft target (`night_target()`) at
the end of the night window, and no export. The target is set only when `night_charge_pays()`
(cheapest night buy / eta_c < mean day buy × eta_d − wear): with the default day/night rates it
does not, and a forced refill also made the plan hold the battery with a day-rate trickle charge
in the evening. Tests that need a winter night charge use `fake_ha.CHEAP_NIGHT`. Rules that give way to money: in `extreme_slots()`
(selling beats buying back at the most expensive later price) export is allowed in winter and down to the
minimum (`Step.reserve`); in `resale_slots()` (selling beats buying back at the cheapest later price in
the plan, after losses and wear: on dynamic the evening peak against the next cheap night) export is
allowed in winter down to the reserve (`optimize(resale=)`, an ordinary discharge step, so the
controller and the replay need nothing); `_boost()` re-plans with higher import limits for charging only
(`optimize(charge_limit_kw=...)`: peak shaving and self-use stay at the import limit, as the
inverter and the replay do) and keeps one only when it
beats the normal plan after the capacity cost, priced once per month above
max(month peak so far, `capacity_min_kw`) (`Step.limit_kw`, `Plan.boost`). Controller, simulator
and replay follow those step fields. These constants were tuned against observed
behaviour (see the planner tests); changing them changes behaviour on fixed contracts.

Steadiness: `optimize(first_action=...)` charges `SWITCH_COST_C` for changing what the previous
plan is still doing now (`planner.sticky_action`; a finished step is not sticky).
`planner.step_to_follow()` is the step `App.tick` hands to the controller: the minutes left before
a slot boundary are a first slot too short for one SOC point, which the optimizer can only make
self-use (equal prices are merged, different ones are not); a running charge or discharge that the
next step continues carries on through it. It never starts one.

## The simulator and the controller (`simulate.py`, `controller.py`)

`simulate.step()` is the shared energy-balance model (plan replay, night target, tests).
`controller` must stay consistent with it: charging is paced to the step's SOC, follows house load
in 5 A steps, pauses when the quarter-hour projection exceeds the limit.

## The Solis and the safety net (`solis.py`, `App.tick`)

`Solis.method` (from `discovery.charge_method`: option `charge_command`, and whether HA lists the
three `solis_modbus` force actions) is `force` or `time_slot`. `force`: charge/discharge/set_current
call `solis_modbus.solis_force_battery_charge|discharge` (power = amps × `Solis.volts`, 30 min), time of
use off; `_force_off` sends the stop action; `Solis.renew_due` makes `decide(renew=True)` resend every
`FORCE_RENEW_S`; `discovery.SLOT_ONLY` entities are not required. Amps stay the controller's unit, so
planner/simulator/controller are unchanged. `time_slot`:
`solis.py` sets slot 1 to the current clock hour only (charge or discharge); `controller` renews
them each hour. The Solis repeats slots daily, so `App` records what it left on the inverter
(`/data/inverter.json`) and returns it to self-use at the next start; `Solis.mode` is `failed`
after a failed command (treated as possibly active). `Solis.peak_shave()` turns time of use off,
writes the limit and the baseline SOC (battery minimum; only when changed) and turns the
peak-shaving switch on; every other command turns it off (`_shave_off`). `peak_shave` is in
`controller.ACTIVE` with charge, discharge and failed: control off, blind, stop and restart
return to self-use, and `_reconcile` reads that switch back too. `tick()` stops a charge/discharge after
`BLIND_S` without SOC/import (or a frozen SOC), keeps helper states through short read failures,
and reads the time-of-use, peak-shaving and feed-in priority switches back (`_reconcile`): after two
ticks that disagree, `Solis.mode` becomes what the inverter now does (or `failed`) and `decide` starts
from there, so inside a band that allows both modes (winter level, peak buffer) the new mode is kept.
The event (`_drift` + `_after_drift`) is written after the decision: which switch, when and who
changed it (`changed_by`, from the state's context), and what Battery Pilot does about it.
`refresh()` runs as a background task.
Health: the Dockerfile `HEALTHCHECK` calls `/health` (503 when the main loop stalls,
`App.healthy`); the add-on linter rejects the old `watchdog` key in `config.yaml`.

## A Marstek battery (`marstek.py`, `battery_system: marstek`)

`App.solis` is then a `marstek.Marstek` (same attributes and methods; `force` is always true, so the
renewal and the reconcile paths of the Solis force action apply; peak shaving and solar hold are
emulated, see below). Every action goes through `Marstek._call` with `CALL_TIMEOUT_S` (`HA.call(timeout=)`):
a timeout is `MarstekTimeout`, a command failure (`_cmd_failures`, the problem banner), not `HAUnreachable`.
After a failure `Marstek.failed` sets `retry_at`; `App._marstek_resting` sends nothing before it
(`RETRY_S`), in `_apply` and `_follow`. Passive commands last `PASSIVE_S` (300 s), renewed every
`RENEW_S` (120 s); `follow` sends at most every `FOLLOW_GAP_S` (60 s), `URGENT_GAP_S` (30 s) when the grid
is `URGENT_KW` over the limit, and only changes of `FOLLOW_STEP_W`. Watts are clamped to `max_charge_w`/
`max_discharge_w`. Readings count only with a known age (`choose`); `marstek_last_message` is required with jaapp's integration.
`PeakTracker.observe` ignores the first quarter of a month (the P1 still shows last month's peak).
The fake: `local_down` raises `HAUnreachable` from `TimeoutError` (records the timeout), `marstek_lag_s`
delays a new passive power.
Two local integrations (`marstek.INTEGRATIONS`, picked by `pick_integration` from the services that
have `set_passive_mode`): jaapp's (`marstek_local_api`, power + charging, *Last message received*) and
taurgis's (`marstek`, power + discharging, no last-message sensor: entities go unavailable, so age 0
while available). `registry_match(local=...)` swaps the platform. Charge/discharge =
`<domain>.set_passive_mode` (W = amps × volts, negative = charge, `PASSIVE_S`, renewed every
`RENEW_S`), self-use = jaapp's *Auto mode* button or taurgis's operating-mode select (`Integration.auto_entity`). Passive, not
Manual: Manual writes schedule slots that stay on the battery; Passive is a setpoint with a countdown
(Open API Rev 3.1, mirrored in the taurgis repository's docs folder as marstek_device_openapi.MD). Discovery uses the entity registry
(`config/entity_registry/list`, matched by platform + unique-ID suffix in `marstek.REGISTRY`), with the
local integration's default names as fallback; `discovery.SOLIS_ONLY` keys are not looked for.
`App._battery` picks SOC and power per tick (`marstek.choose`: the local value while *Last message
received* ≤ `marstek_stale_s`, else the cloud's while its report time is that fresh, else None → blind).
With `marstek_load_includes_battery` the battery power (+ discharging) is added to the house load (a
Solax *House Load* counts an AC-coupled battery), live and in `bootstrap`. Peak shaving and solar hold are emulated
(`can_peak_shave`/`can_solar_hold` are true with a Marstek): `Marstek.peak_shave`/`solar_hold` start
passive at 0 W and `App._follow` calls `Marstek.follow` every tick with the grid (+ import) to set the
passive power (`shave_power`: integral on the power last sent, battery only above the limit, surplus
charged, nothing below the shaving level), so planner and simulator semantics are what a Solis does.
`grid_power` (one signed meter, a P1), `quarter_average_power` (`QuarterMeter.projection_kw`) and
`month_peak_power` (`PeakTracker.observe`) are auto-found only with a Marstek. Without `house_load_power` (Marstek only; `pv_power` then required) `App.tick` uses
import − export + pv + battery. `full_power` (any battery):
`controller.decide` charges at the follow current and discharges at the maximum instead of pacing; the
energy per slot, and so planner and simulator, are unchanged (`simulate.step` still paces: only the
timing inside a slot differs). `tests/fake_ha.py` with
`marstek=True` is a Solax + Marstek house (`local_down`, `cloud_down`); `tests/test_marstek.py`.

## Solar hold and the peak buffer

`solar_hold` (the inverter's feed-in priority switch, `feed_in_priority_switch`, found by name): the
surplus is exported and not stored, so the battery keeps its room for hours where surplus cannot be
sold (negative sell price with export blocked, or above the export limit). No action cost; chosen only
where it lowers the cost. `controller.decide` switches it on with at least 0.3 kW surplus and returns
to self-use when it is gone (not within 120 s of the last command), since the battery may not feed the
house then. Like `peak_shave` it is in `controller.ACTIVE`, ended on control off, blind, stop and
restart, and read back by `_reconcile`. Unverified on a real inverter. Without the entity nothing changes.

The inverter's AC output (`inverter_ac_kw`, off by default; `Options.ac_max_kw`, 0 with a Marstek;
`Battery.ac_max_kw`): a hybrid with more panels than AC output passes at most that to the house and
the grid. `simulate.clip_kwh` (solar not stored + what the battery gives, above the rating) is added
to the grid flow and counted as curtailed, in `simulate.step` and in `planner._flow` alike, so the
plan, the replay and `car.coverage` agree. Self-use already stores surplus first, so it clips only
with a full battery or above the maximum charge; solar hold stores nothing (assumed), so above the
rating it holds the panels back, and the plan weighs that loss: a hard "no hold above the rating"
rule made it pick a one-point discharge instead where storing at noon was worth nothing (the battery
fills later anyway with unsellable solar). The controller has nothing to do: the inverter clips by
itself. `solar.held_back` keeps quarters at the export limit or the AC output (house + export −
import ≥ 95 % of it) out of `ShadeModel.learn_records` and `intraday_factor`. `fake_ha(ac_max_kw=)`
models it (`held_kw`, `held_kwh`).

The peak buffer (`peak_buffer_pct`, off by default; `Battery.buffer_soc`/`self_floor`): self-use stops at
minimum + buffer and below it the battery gives only what is above the import limit. `simulate.step`
does that in self-use; `optimize` (`self_move`, only with `peak_shave=True`) the same and labels such a
step `peak_shave`; `controller.decide` switches to peak shaving at the level (leaves it `BUFFER_BAND`
above) and charges back to it from `BUFFER_GAP` below. That refill is not in the planner or the replay.
`App.setup` zeroes the option when the peak-shaving switch was not found.

The winter level (`winter_hold_soc`, off by default; `planner.winter_hold`, only above `self_floor` and
with `peak_shave=True`): on a winter day (`planner.is_winter_day`, the day's corrected forecast below
`winter_solar_threshold_kwh`, decided once per local date in the `winter_days` dict that `App` keeps in
the state file and `replay_day` keeps per replay) each slot gets `Slot.hold` and each step `Step.hold`.
`optimize` uses it as that slot's `sbuf` (self-use stops there) and as the discharge floor outside
extreme slots; `simulate.step(hold=)` stops self-use there; `controller.winter_hold` switches to peak
shaving at the level, back to self-use only `WINTER_BAND` (5) above it, and not within
`WINTER_DWELL_S` (15 min) of the last command, so it cannot flip the inverter. The planner does not
model the band or the dwell (at most 5 points). Nothing charges back to the level from the grid. The
car comes first in `decide` and uses the level down to `car_floor`.

The level is kept only on a day when cycling the battery does not pay (`planner.cycling_pays`, asked in
`make_plan` once per local day). The test runs over the whole day's slots that would carry the level,
past hours included, so a replan later in the day gets the same answer. It compares the cheapest buy
price over `eta_c` with the load-weighted mean buy of the most expensive slots that the energy between
`self_floor` and the level covers at the usual load, times `eta_d`, minus wear. On a day when cycling
pays, its slots get no `hold` and the date goes into `Plan.winter_cycling` (in `to_json`; the page
says which it is). Nothing else changes: the optimizer charges and discharges as it does without a
level, and `simulate.step`, `controller.decide`, `replay_day` and `dayplan` follow the steps. There is
no contract-kind switch. With the default fixed rates it never pays, and on a dynamic winter day it
usually does.

## The car (`car.py`) and the fill switch

`car.py`: `CarState` (charging, power_kw, and `soc`/`plugged`/`target_soc`, None for now) from a source
chosen in `car.make_source`: `ChargerPowerSource` (`car_charger_power` set, never auto-found; above 1 kW),
`LoadStepSource` (`car_min_kw` > 0: jump over the 10-minute median for 3 min), else `NoCar`. A car
integration would be a new source filling `soc`/`plugged`. `App._car` feeds `controller.decide(car_kw=,
can_shave=)`: while the car charges above the import limit it forces `peak_shave`. `QuarterRecord.car`
is kept out of `LoadProfile` and the peaks; the replay uses peak_shave in car quarters; the plan adds
the car's power for the next hour. `status["car"]`, `sensor.battery_pilot_car_power`, `#carnote`.

While the car charges, the peak-shaving baseline is `App.shave_level`: `App._car_floor`, set at the
session start by `App.car_floor(soc)` = minimum + `peak_buffer_pct`, or the SOC the car found when
lower (a Solis refills to its baseline from the grid), never below `_shave_soc`. The tick resends
`peak_shave` when the inverter's baseline (`Solis.shave_set`) differs, so it goes back to the minimum
when the car stops. The replay does the same with `simulate.step(shave_floor=)`. The planner does
not model the car beyond its next-hour load, so it has nothing to agree with here.
`car.coverage()` (display only, `status["car"]["coverage"]`, `#carcover`): quarter-hours of
`simulate.step("peak_shave", shave_floor=)` with the car's power added to the usual house load,
until the import limit would be crossed; `CAR_EFF` 0.9 charging losses; from the SOC now and from 100 %.

The fill switch (`helpers.CAR_FILL`, third helper; the page's `#fillbtn` posts to `/api/car_fill` →
`App.set_fill`): while on and the car is not charging, `controller.decide(fill=True)`
replaces the plan's step by `fill_step` (charge to 100 % in the current clock hour; once full
`peak_shave` when the inverter has it, charging again below `FILL_AGAIN`). The plan is not changed.
`App._fill` turns the helper off when a car session ends or after `FILL_MAX_H` (`fill_since` is persisted).

## The contract comparison (`compare.py`)

`compare.Comparison`: per-month "same usage" shadow bill + nightly `replay_day()` per contract
(plans hourly with forecasts, simulates with measured load/PV, includes wear; `cost_c` also holds
`stored_c`, the day's change in stored DC kWh at the planner's terminal value, so evening charging
for tomorrow is not billed to today and consecutive days telescope). Fees and capacity
tariff are added in `report()`, for the share of the month the amounts cover (priced quarters, or
replayed days, over the calendar month; a month taken over from Playbook counts whole): a full month
of fees against a few priced hours made the contract with the lower fee look cheaper. Both contracts must cover the same hours: a month with market prices
is priced on the quarters that have one (`p_imp_day`, `p_imp_night`, `p_exp`), and a day enters the
replay totals only when both contracts were replayed. `App.daily_market` (the fixed sell price
follows the month's average) is taken from whole days only: the price archive keeps 3 days, and
what is left of a day while it is dropped is its evening. The replay, like the live plan, blocks export at negative sell
prices only when `App.blocks_negative_export` (block switch on and an export-limit entity found).

## Solar forecast and shade (`solar.py`), house load (`load.py`)

`solar.PvForecast.observe()` (called in `App.replan` and, through `replay_day(on_replan=)`, in the
nightly replay and `yearsim`): today's measured solar over the last 3 hours against the forecast after
shade (`intraday_factor`; blocked, incomplete and export-limited quarters skipped, 0.5 kWh pull to 1,
clamp 0.3-1.6) scales the rest of today, fading with a 4-hour half-life. Tomorrow, the winter rule and
shade learning (raw archive) are untouched. `yearsim --forecast-error` makes the forecast wrong about
the day; `--no-nowcast` switches the correction off.

`solar.ShadeModel`: 52 weeks × 24 **winter-time** hours (`winter_time`: the clock minus DST, so a
cell keeps one sun position all year) of actual/forecast factors, each a mean weighted by forecast kWh
(cap 30 kWh per cell). `learn(day, hour)` updates the day's own week (`week_of`); `factor(day, hour)`
blends the cells within 4 weeks of the day (triangular, × their kWh, + 0.5 kWh pull to 1), so it
changes daily with no step at month ends; callers use `at(utc_hour, tz)`. `fade_to(day)` (nightly)
halves the weights per 365 days and stores `faded`. A 12-row state (2.21.0 and before: month × clock
hour) is carried over in `from_json(d, tz)` / `from_months`, weight × 7/30.4 per week. Learning skips
hours with incomplete PV data and hours with a `QuarterRecord.blocked` quarter (export held at 0 by
`App._curtail`: the inverter throttles the panels; the replay uses the forecast there when it is
higher). Why weeks with blending, not days or plain weeks: a cell gets one sample a year per day, so
single days (or unblended weeks) learn the weather, not the trees; simulated in 2.22.0. `status()`
sends the grid in clock hours per week of this year (`ShadeModel.display`). `yearsim.true_shade`
puts trees on a horizon profile around the sun's position (`sun_position`), so it changes daily.
`load.LoadProfile`: 7 × 24 kW EMA.

## Display-only figures (`efficiency.py`, `trading.py`)

`efficiency.EfficiencyMeter`: the battery's measured round-trip efficiency (battery AC flow = load +
export − import − pv against the SOC change, quarters with complete data and SOC 15-95 %, 60-day
half-life, a value after 150 SOC points each way). `learn_records` is called from `App.nightly()`.
The inverter's own use: with the optional `battery_power` entity (Solis *Battery Power Net*, DC,
+ discharging; meter channel `battery`, optional in `meter.CHANNELS`), quarters with |battery| and
pv under 5 Wh give `import − load − export` as the draw (`draw_kwh`, kept between −50 and 200 W).
With the optional `inverter_grid_power` entity as well (Solis *AC Grid Port Power*, + to the grid;
meter channel `grid_port`, the other optional channel; Solis only) the same quarters give
`−grid_port` (`port_kwh`). `draw_kw()` is the grid port's figure when it has 8 hours, else the
meters'; `report` gives both (`draw_meters_w`, `draw_grid_port_w`, `draw_source`). After 8 such
hours `round_trip_pct` is without the draw (draw × hours of each kind taken off what went in, added
to what came out; the meters' draw when there is one, since the flow comes from the same meters)
and `round_trip_with_draw_pct` keeps it; `hours` per kind are counted for that, and state saved
without them starts over (`from_json`). Display only
(`status["efficiency"]`, `sensor.battery_pilot_efficiency`, `sensor.battery_pilot_inverter_draw`):
the plan keeps using `round_trip_efficiency_pct`.

`trading.margins()`: display only (`status["trading"]`, the `#tradenote` line in the plan card): the
best buy-then-sell pair and the best buy-to-avoid-buying pair of the next 24 h per contract, per kWh
bought, with the same efficiencies and wear as the planner. Computed in `App.replan`.

## Plan per contract (`dayplan.py`, display only)

`GET /api/contract_plans?day=&fixed=&dynamic=&variable=` → `App.contract_plans`: `day_plan_inputs()`
copies what is needed on the main loop (`dayplan.Inputs`: prices, forecast archive + current forecast,
a copy of `winter_days`, the measured SOC at 00:00, the live plan's level at each later midnight, the
replayed batteries) and `dayplan.contract_days` runs in the executor. Each plan is `make_plan` at the
day's local midnight with `tariff(kind)`, the raw forecast after shade (no `observe`: no nowcast),
the load profile without the car, `current_action=None`, labelled with `expected_modes` from
self-use, cut to the day. Default start level: measured for today and past days; today, for the
contracts you are not on, `comparison.sim_soc` when `comparison.sim_day` says it is yesterday's
replay (set in `_apply_replay`); later days, the end of that contract's plan for the day before (own
contract: the live plan's level at midnight). Days: past days whose midnight is inside `RECORD_DAYS`
and that have a forecast, today, later days while the forecast reaches their late morning. Dynamic
steps carry `est` where `market_at` had no published price. Totals value the change in stored energy
with `planner.stored_value_c_kwh`, the helper `make_plan` (terminal) and `replay_day` use too.
Nothing reaches the controller, so there is nothing for the simulator to agree with.

## The page and the settings file (`static/index.html`, `web.py`, `settings.py`)

The page (`static/index.html`, one file, no build) shows one `[data-tab]` block at a time (`showTab`, tab
kept in `localStorage`, `#<tab>` in the URL selects one, `#all` shows every card: `tools/screenshots.cjs`
uses that). Charts take their width from the visible card, so `showTab` renders again.
The plan chart colours bars by `Step.mode`, not `Step.action`: `controller.expected_modes` runs
`decide` itself over the plan's steps (readings built from each step, the mode and the time since the
last change carried along), and `App.label_plan` sets the running step to the live `solis.mode`.
Keep it calling `decide`, never a copy of its rules: that is what keeps the chart equal to the
inverter. `history.plan_actions` and `sensor.battery_pilot_plan` use the mode too.
The *House* tab draws `status.load.peak` (`LoadProfile.peak`, kW per weekday × hour, None = not learned)
against the import limit, with `status.load.kw` (the average) in the tooltip.

Settings export/import (`settings.py`, pure; the page's *Settings* tab): `GET /api/settings` gives the saved
options file (`App.options_path`, `saved_options()`); `POST /api/settings/check` and `POST /api/settings`
run `settings.prepare` (known keys only, types as the Supervisor wants them, merged onto the saved options,
validated with `config.from_dict`, empty entity overrides left out). Saving is `App.save_options` →
`HA.supervisor("POST", "/addons/self/options")` (`hassio_api: true`); the running `Options` are not touched,
the user restarts the app. Unverified against a real Supervisor.

## Helpers, history, storage, migration

`helpers.py`: creates the three `input_boolean` helpers over the websocket (no YAML).

`history.py`: planned vs actual. `App._log_plan()` keeps per day (`day_logs`) the day-ahead plan
(the replan at the end of `nightly()`) and the plan at the start of each clock hour; `nightly()`
closes yesterday into `/data/history/YYYY-MM-DD.json` (60 days) with the measured quarters
(`QuarterRecord.mode` = inverter mode). Served by `/api/history` and `/api/history/{day}`.

State lives in `/data/state.json` (`App.save_state`/`load_state`, fsynced; a damaged file is kept as
`state.json.bad` and the app starts fresh).

`migrate.py`: takes over from Battery Playbook 1.x (turns its automations off, imports
`sensor.cw_shadow_bill`, removes `battery_playbook_*.yaml` packages after a config check).

## Tests and tools

`tests/fake_ha.py` is an in-memory HA with a house/battery/Solis physics model (`advance()`;
`override` shows an entity as unavailable or frozen, `fail` makes service calls raise);
`tests/test_app.py`, `test_e2e.py`, `test_safety.py`, `test_steady.py` and `test_robust.py` run
the whole app through simulated time with it. Planner/controller tests
include regressions for the old playbook bugs (overcharge above target, night drain, shade collapse).
`tools/yearsim.py` is a synthetic year (shade, winter dip, peaks, seasonal and negative prices) replayed
with the app's own `replay_day`; `python tools/yearsim.py [--days N --winter-mode peaks_only]` prints a
monthly cost table, and `tests/test_scenarios.py` runs whole weeks of it.
`battery_pilot/DOCS.md` is the user reference (every setting, every entity read and written, every
published sensor); `test_packaging.py` fails when a setting, Solis entity or `sensor.battery_pilot_*`
is missing from it. Screenshots in `docs/screenshots/` come from `python tools/demo_dashboard.py`
(demo data through the real app) + `node tools/screenshots.cjs`; DOCS.md links them by raw GitHub URL
on `main`, the root README by relative path.
`tests/test_packaging.py` checks that `config.yaml` options/schema, `translations/en.yaml`,
`config.Options` defaults and the CHANGELOG version agree — update all of them together.

Developer tools: `tools/check.py` (lint + tests), `tools/release.py` (version + CHANGELOG entry),
`tools/plan_probe.py` (print the plan for a described situation), `tools/pagecheck.cjs` and
`tools/page.sh` (the page in a real browser), `tools/demo_dashboard.py`, `tools/screenshots.cjs`,
`tools/yearsim.py`. See `docs/agents/recipes.md` for when to use which.
