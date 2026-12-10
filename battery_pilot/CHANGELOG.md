# Changelog

## 2.27.1

- **Plainer wording.** The settings, messages and documentation now say "more expensive" and "most
  expensive" where they said "dearer" and "dearest" (an older British word for expensive). Nothing
  else changes.

## 2.27.0

On a winter day the battery can now sell high and buy back low.

- **Selling on winter days when buying back pays.** Under the winter strategy *full day* (the
  default), the battery did not export on a winter day unless selling beat buying the energy back
  at the most expensive later price. The evening peak on a dynamic contract almost never passed
  that. It now sells wherever selling pays even after buying the energy back at the cheapest later
  price in the plan, after the losses and the wear: on a dynamic contract, usually the evening peak
  against the next cheap night. It sells down to the battery reserve, as on other days, and only
  when such a cheaper hour is in the plan.
- Example, a dynamic winter day with 106 c at 18:00 and 33 c at night: the battery used to stay
  idle at the peak. It now sells about 7.5 kWh between 17:00 and 19:00 and charges again later.
  The day's cost drops from about €6.11 to €4.35.
- On a fixed contract nothing changes: its sell price never beats buying back.
- The nightly *Fixed or dynamic* replay and the *Plan per contract* tab plan the same way, so the
  dynamic contract's cost on winter days goes down there too.

## 2.26.0

The winter level (*Winter: keep the battery at*) is kept only on days when cycling the battery does
not pay.

- **On every contract, the plan now prefers whatever pays more.** Keeping the level means the house
  runs on the grid while the battery waits. On a day when charging at the cheapest hours and using the
  battery in the most expensive ones pays more, the plan does that instead: it charges as far as that
  pays (below, up to or above the level) and uses the battery for the house, also below the level.
- **Decided per day from that day's prices.** A kWh bought at the day's cheapest price, after the
  charge loss, is compared with the kWh it replaces in the day's most expensive hours, after the
  discharge loss and the battery wear. With the default fixed day and night rates cycling never
  pays, so a fixed contract keeps the level as before. On a dynamic contract it usually pays on a
  winter day. A fixed contract with a much cheaper night rate cycles too.
- The *Plan* tab says which it is. On *Plan per contract*, the note under each chart says whether that
  contract keeps the level or cycles the battery.
- The nightly *Fixed or dynamic* replay plans the same way, so with a winter level set, the dynamic
  contract's cost on winter days goes down.

## 2.25.0

A new tab, **Plan per contract**: how Battery Pilot would plan a day on each contract, so on a fixed
contract you can see what the battery would do on a dynamic one (and on a variable one when it is
filled in).

- **One plan per contract**, side by side, made as Battery Pilot would make it at midnight: the same
  solar forecast after shade and the same usual consumption, each contract with its own prices. The
  bars use one price scale for every contract. A table gives the battery at the start and end of the
  day, the kWh bought and sold, and the cost of the day, also with the change in the battery taken
  into account.
- **The battery at 00:00 is a slider per contract.** It depends on the day before, so the contracts
  start differently. By default: the level measured at midnight; today, on the contracts you are not
  on, where the nightly replay left that contract's simulated battery; later days, where the plan for
  the day before ends.
- **◀ ▶ through the days:** yesterday and the day before, today, and every later day your solar
  forecast reaches. Hours whose dynamic price is not published yet are pale: the plan uses the same
  hour a day earlier.
- The tab only shows plans: the battery keeps following the plan of your own contract.
- On the *Plan* tab, a negative buy price is now drawn as a bar below zero instead of an empty slot.

## 2.24.1

Sold kWh are now priced the way Eneco and Fluvius bill them. Checked against Eneco's November 2026
tariff cards, its published index values and Fluvius's 2026 injection tariffs.

- **No injection fee for home solar.** The default *Injection fee* was 0.19 c/kWh, taken off every
  sold kWh on every contract. Fluvius charges no injection tariff for solar panels up to 10 kVA
  (0.1751 c/kWh excl. VAT only above that), so the default is now 0.
- **Fixed sell price without the 5 % cut.** The default *Fixed: sell price × market* was
  0.084 × 0.95, on the assumption that Eneco's injection index ("Belpex-injectie") sits about 5 %
  below the plain monthly average. It does not: it is the plain average of the day-ahead prices,
  which is what Battery Pilot calculates (Eneco's published values match it to the cent). The
  defaults are now the current Eneco Injection card: 0.076 × Belpex − 3 c/kWh.
- **A variable contract sells at the month's average market price.** It used to sell at the same
  index it buys at, so with a published index such as Belpex-RLP-M (a few percent above the plain
  average) the sell price came out about 0.5 c/kWh too high. Suppliers like Eneco index injection
  on the plain Belpex average; the published index now prices buying only. The setting is now
  called *Variable: sell price × market*.

Settings you already saved are not changed by an update: on the Configuration tab set *Injection
fee* to 0, and *Fixed: sell price × market* and *Fixed: sell price +* to the factor and the
number on your own injection tariff card.

## 2.24.0

When something else changes the inverter, the log now says who, and what Battery Pilot does about it.

- **Who changed it.** When the time-of-use, peak-shaving or feed-in priority switch is found
  different from what Battery Pilot set, the event gives the time and who changed it: an
  automation or script in Home Assistant, a user or an app in Home Assistant, or nobody in Home
  Assistant (then the change was read from the inverter: the Solis app, SolisCloud or the
  inverter itself).
- **What happens next.** The event used to end with "correcting it" even when nothing was
  sent. It now says what Battery Pilot does: for example *Battery Pilot sets peak shaving: …*, or
  *Battery Pilot leaves it in self-use: self-use down to the winter level (80 %)*. Between the
  winter level and 5 points above it both modes are allowed, so a peak-shaving switch turned off
  there (say at 82 % with a winter level of 80 %) stays off until the battery is down to the level.
- **Self-Use is switched back on.** The Solis Modbus integration switches the inverter's
  *Self-Use mode* off whenever peak shaving or feed-in priority goes on, and nothing switched it on
  again, so after peak shaving the inverter was left with no storage mode switched on. Battery
  Pilot now switches *Self-Use mode* on whenever it ends peak shaving or solar hold, and with every
  charge or discharge command. The switch is found automatically (`switch.…_self_use_mode`;
  `self_use_switch` to pick another); without it nothing changes.

## 2.23.0

The inverter's own use can now be read at the inverter's grid connection.

- **Read where it is drawn.** With the Solis *AC Grid Port Power* sensor (found
  automatically; `inverter_grid_power` to pick another), Battery Pilot reads the inverter's own
  use as what flows into its grid port at night, while the battery is idle and there is no sun.
  Before, it was only worked out from the grid meter and the house load. That figure is still
  measured and shown next to it as a check: on the page, *Inverter's own use: 80 W (1.9 kWh a
  day, read at its grid port; the meters give 82 W)*, and on `sensor.battery_pilot_inverter_draw`
  as the attributes `source`, `grid_port_w` and `meters_w`.
- It needs the *Battery Power Net* entity as well, to tell when the battery is idle. Without
  the grid-port sensor everything works as before.
- The measured round trip still takes the meters' figure off when there is one, because the
  battery's flow comes from the same meters.
- **Starts from zero.** The grid-port figure shows after 8 idle hours, usually after the first
  one or two nights; until then the meters' figure is shown.
- The documentation says why the measured figure (about 80 W on an S6-EH1P at night) is
  higher than the datasheet's self-consumption (under 40 W on the S6-EH1P L-PLUS): it is the
  inverter connected and awake, ready for the battery.

## 2.22.0

Tree shade is now learned per week instead of per month.

- **The shade correction follows the season day by day.** Battery Pilot compares what your
  panels deliver with the forecast for every week of the year and hour of the day. Each day's
  correction blends the weeks around it, the nearest most, so it changes a little every day
  instead of jumping on the 1st of the month, and one cloudy or sunny day still does not throw
  it off. This matters most in March and September, when the sun at a given hour climbs past
  or drops behind the trees within a few weeks. A week per cell without the blending was
  tried and is worse: each cell then sees too few days to average out the weather.
- **Summer time no longer mixes two suns in one hour.** The hours are kept on winter time.
  Before, the last week of March and of October counted 09:00 summer time (the sun an hour
  lower) together with 09:00 winter time.
- **Old learning fades.** What was learned counts half after a year, so a tree that was cut
  down or a new obstacle is picked up within a season. Before, a dim winter hour could hold on
  to its old value for years.
- **What was learned is kept.** On the first start, the shade learned per month is carried
  over to the weeks (the log says so). Nothing to do.
- **The page** shows the shade per week, 52 rows from January at the top. A cell's tooltip
  gives the week, the hour, the share of the forecast the panels deliver, and how much that
  week learned from itself.
- **Expect a small change.** In a simulated year (`tools/yearsim.py`, with trees that follow
  the sun's position) the learned shade was 3.4 % of the forecast off instead of 3.9 % (5.6
  instead of 6.8 % with an inaccurate weather forecast); the plan and the yearly costs barely
  moved. Checked in simulation only.

## 2.21.0

For a hybrid inverter with more panels than AC output, for example 6.5 kWp on a 5 kW Solis
S6-EH1P5K.

- **New setting: *Inverter AC output* (`inverter_ac_kw`).** Set it to your inverter's rated
  AC output (5 for an S6-EH1P5K). The limit is on the AC side only: the house and the grid
  together get at most that much from the inverter, while the battery charges on the DC side
  on top of it. With 6.5 kW of sun the battery takes the extra 1.5 kW while it has room; only
  when it is full, or in solar hold, is the extra held back. The plan and the contract
  comparison now count that loss. Before, they counted on the full export limit on top of what
  the house used. A solar hold in an hour above the inverter's output is planned only when
  keeping room in the battery is still worth more.
- **Shade learning no longer mistakes a held-back inverter for shade.** Hours in which the
  inverter was at its AC output (with the setting) or export was at the export limit (for
  everyone) are left out. Before, a full battery on a clear day could teach Battery Pilot that
  the panels are shaded at noon.
- **What you have to do:** an update never changes your settings, so set *Inverter AC output*
  yourself if your panels can give more than the inverter (0, the default, changes nothing).
  For the plan to see those hours, the solar forecast must not be cut off at the inverter:
  leave Forecast.Solar's *inverter size* empty, or give Solcast the panels' size as its AC
  capacity.
- **Not yet checked on a real inverter.** On a clear day, *Total PV Power* should go above the
  inverter's output while the battery charges and stay near it once the battery is full.
  Please also report what it does with *feed-in priority* (solar hold) on: if the battery
  still takes the extra in that mode, solar hold could use it.

## 2.20.0

A third contract type: **variable**, a Belgian monthly-indexed contract whose price changes
each month with an index (usually Belpex, the Belgian day-ahead price).

- **Variable contract.** Enter the formula from your supplier's tariff sheet: a factor times the
  index plus a fixed part, for day, night and injection, and the yearly fee (the new *Variable*
  settings; leave night at 0 for a single-rate meter). Battery Pilot works out the index as the
  month's average market price from the price sensor it already reads. When your supplier
  publishes a month's index (for example Belpex RLP), enter it with that month in *Variable:
  published index* and *Variable: month of that index*: only that month uses it, and it stays
  with that month when you enter the next one.
- **Plan on it** with *Your contract now* set to `variable`. Within a month the price is the
  same every hour apart from day and night, so the battery is planned as on a fixed contract.
- **Compare it** without switching: once its formula is filled in, the comparison gets a
  variable column (same usage and best battery use) and a "variable − fixed" total. Days
  replayed before you filled it in count for fixed and dynamic only; the "variable − fixed"
  total sets variable against fixed on the same days.
- Nothing changes for an existing install until the variable settings are filled in: they
  default to 0, which leaves the variable contract out.

## 2.19.2

- **Marstek: the taurgis integration works too.** Besides Marstek Local API (jaapp), the
  *Marstek* integration (taurgis/has-marstek-local-api, actions under `marstek`) is now
  supported. Before, the app stopped with "Required entities are missing:
  marstek_auto_mode_button", a button that integration does not have. Its *Battery level*,
  *Battery power* (+ discharging) and *Operating mode* select (`marstek_mode_select`) are found
  by themselves; self-use picks the select's *auto* option, and the battery is steered through
  `marstek.set_passive_mode`. It has no *Last message received* sensor, so none is asked for; a
  silent link shows as unavailable entities, and the cloud takes over.
- With a Marstek, the app checks at the start that Home Assistant has a `set_passive_mode`
  action of one of the two integrations, and says which to install if not.
- DOCS: why Passive mode (a power with a countdown) is used and not Manual (the app's schedule).

## 2.19.1

Fixes from a code review, each with a test.

- **A night charge goes on through the last minute before midnight.** The 23:00 charge or
  discharge slot is now set as 23:00–00:00 instead of 23:00–23:59, which left the inverter in
  self-use for that minute. (A slot across midnight is assumed to work as a night window such as
  22:00–06:00 does on a Solis; watch the first night charge that runs up to midnight.)
- **The export limit put back after a negative-price block is the one the inverter had**, not
  the lower of that and *Normal export limit*.
- **A settings import outside the allowed ranges is refused** with a message, instead of the
  check saying fine and the save then failing. An empty *Notify service* is left out.
- **A price sensor without a unit is reported once**, with the unit that was assumed (EUR/kWh or
  EUR/MWh, guessed from the size of the numbers).
- **A big battery charging slowly is no longer taken for a frozen SOC reading.** The wait is now
  30 minutes or the time two SOC points take at that current, whichever is longer.
- **A boost (charging above the import limit at a price spike) now plans peak shaving at the
  normal import limit**, as the inverter does. The battery no longer falls behind the plan in the
  evening after a boost.
- **Peak shaving and the feed-in switch are read back without a readable time-of-use switch**
  (optional with the force action).
- **The winter level stays all day** on a dull day with a night window that does not cross
  midnight (01:00–06:00, for example).
- **After a failed command or a Home Assistant restart the battery is not grid-charged** to the
  peak buffer or by the fill switch: an unknown inverter state is no longer taken for a charge.
- **The control loop keeps running during the nightly replay**, and at a stop the inverter is
  put back to self-use first.
- **The autumn clock change:** no 70- or 90-minute first plan slot in the first 02:xx, and price
  lists with local times keep both 02:00 hours.
- **The month peak and the comparison count a partly measured quarter at its measured power**,
  and a clock that is set back does not count energy twice.

## 2.19.0

- **A Marstek Venus battery can be steered instead of a Solis.** Set *Battery*
  (`battery_system`) to `marstek`. The grid, house and solar readings come from your
  inverter's integration; a Solax on Solax Modbus is found by itself. The battery is steered
  through the Marstek Local API integration (passive mode for a charge or discharge, its Auto
  mode for self-use) and read through it, with the Marstek Cloud integration as a backup: when
  the local link goes silent for 5 minutes (`marstek_stale_s`), the cloud's SOC and power are
  used until it answers again. A passive command lasts 5 minutes and is renewed every 2, so
  the battery returns to its own mode soon when commands stop getting through; after a failed
  command (20 s to answer) nothing is sent for a minute. See *A Marstek
  battery* in the documentation. Not yet tried on a real Marstek.
- A Solax *House Load* counts a Marstek's charging as consumption; Battery Pilot takes the
  battery's power back out (`marstek_load_includes_battery`, on).
- **Peak shaving and solar hold with a Marstek**, done by Battery Pilot: in peak shaving the
  passive power follows the grid meter every 10 seconds, so the battery gives only what the
  house takes above the import limit and stores what would be exported. The plan can then keep
  the battery for the evening peak, and the peak buffer and the winter level work.
- **A HomeWizard P1 meter** can be the grid reading (`grid_power`, + import), and its own
  quarter-hour average and month peak (`quarter_average_power`, `month_peak_power`) feed the
  capacity-peak projection and the month's peak. Found by themselves with a Marstek battery.
- With a Marstek, a missing house-load sensor is worked out as grid (P1) + solar (the
  inverter) + the battery's discharge.
- **Charge and discharge at full power** (`full_power`, off): as fast as the limits allow
  instead of spread over the hour, for batteries whose converter draws a fixed power while it
  runs.
- A Solis installation is unchanged.

## 2.18.0

- **The inverter's own use is measured and shown on its own.** A hybrid inverter draws some
  power all day (tens of watts), whether the battery moves or not. The measured round-trip
  efficiency counted it as battery loss, which made the battery look much worse than it is,
  most of all when it charges slowly from a little winter sun. With the new optional entity
  *Battery power* (`battery_power`, the Solis *Battery Power Net*, found automatically), Battery
  Pilot measures the draw in hours without sun while the battery is idle (for example at night
  at its minimum, or held by peak shaving). After 8 such hours it shows it in W and kWh a day,
  on the page and as `sensor.battery_pilot_inverter_draw`, and gives the round trip without
  it, with the figure including it next to it. The hint to change *Round-trip efficiency* now
  compares the setting with the figure without the draw.
- **The round-trip measurement starts again** after this update: the saved totals cannot have
  the draw taken off. Until 150 SOC points each way are measured again the page says how far it
  is, and since when.
- The grid-charging and solar-charging round trips show from 50 SOC points each, instead of
  only after 150.
- The documentation explains the Solis *Battery Saving* setting: it takes the inverter's
  standby power from the grid instead of the battery, does not lower it, and Solis advises
  turning it off with the time-of-use charge and discharge times Battery Pilot uses.

## 2.17.3

- **A Home Assistant restart is ridden out quietly.** While Home Assistant restarts, its API
  answers *502 Bad Gateway* and the Solis Modbus integration is down with it, so no command can
  reach the inverter. Battery Pilot used to count every reading as lost, try to put the inverter
  in self-use (*ERROR Inverter command 'self_use' failed … 502*) and warn about the prices and
  the solar forecast. Now it leaves the inverter as it is (a force command or a time-of-use slot
  ends by itself), logs one line when Home Assistant goes away and one when it is back, sends
  the current command again and reads prices and the forecast right away. Sensors that are still
  loading just after the restart get a minute before a charge or discharge is stopped, and the
  forecast two minutes before it is reported missing.

- 

## 2.17.2

- No more gap in the plan when it is redone in the last minute of an hour. The new plan began at
  the next hour, so for those seconds there was no step: the log showed *self-use (no plan)* at
  xx:59, and with the winter level peak shaving only came back 15 minutes later (xx:14), the
  battery feeding the house in between. A plan now always starts at the moment it is made; those
  seconds belong to the next slot, at its price.

## 2.17.1

- The winter level (*Winter: keep the battery at*) is let go on the evening of a dull day
  followed by a day with enough sun, from *Night start*: tomorrow's sun refills the battery, so
  what was kept would only push solar to the grid. When tomorrow is not forecast yet, or is dull
  too, the level stays as before.

## 2.17.0

**The car is seen after a restart; a switch to force peak shaving.**

- Car detection without a charger sensor no longer misses a car that is already charging when
  Battery Pilot starts (or after a few minutes without readings). There was no jump to see, so
  the car was taken for the house: no peak shaving and its energy learned as house consumption.
  The house's usual consumption for that hour is now the level the jump is measured from.
- A car session that ran when the app stopped goes on after a restart within 15 minutes,
  instead of being reported twice.
- New switch *Force peak shaving* (`input_boolean.battery_pilot_force_peak_shaving`, created
  automatically, and a button on the Plan tab): the inverter stays in peak shaving whatever the
  plan says, until you turn it off. It needs Battery Pilot control on and the inverter's
  peak-shaving switch.

## 2.16.0

**The plan chart shows what the inverter does.**

- The bar colours are now worked out with the live control's own rules, run over the plan. Hours
  below the winter level or the peak buffer where the sun charges the battery now show peak
  shaving (as the inverter does) instead of self-use. The bands and waits, the car charging now,
  the fill switch, a charge paused for room under the limit, and solar hold's 0.3 kW threshold
  show up as well.
- A "now" line marks the inverter's real mode. The *now* figure at the top shows the inverter's
  mode, not the plan's; in shadow mode it says what it would do.
- Dashed lines mark the winter level and minimum + peak buffer.
- The tooltip gives the inverter mode and why, and the plan's energy count when it differs.
- The plan says when a later day is not yet known to be a winter day (the forecast does not reach
  it).
- `sensor.battery_pilot_plan` reports the inverter's mode; `next_hours` gives each hour's `mode`
  next to its `action`. *Planned vs actual* compares the expected inverter mode with what it did
  (days stored before keep the plan's action).

## 2.15.0

**Winter: keep the battery for the car.**

- **New setting *Winter: keep the battery at*** (`winter_hold_soc`, off by default). On winter days
  (the day's shade-corrected solar forecast below *Winter day when solar is below*), self-use stops
  at this level and below it the inverter peak-shaves: the house runs on the grid and the battery
  only covers what is above the import limit. The battery is then part-filled when the car comes,
  so the *Fill the battery for the car* switch is needed less. The car may use it down to the
  minimum + peak buffer. Nothing is bought from the grid to fill it back: solar and the plan's own
  night charging do.
- **No flipping:** peak shaving starts at the level and self-use comes back only 5 points above
  it, never within 15 minutes of the last switch. Whether a day is a winter day is decided once per
  day, so a forecast wobbling around the threshold does not switch the level on and off.
- The plan, the contract comparison and the Plan tab (a note, and how much of the car the battery
  covers from the winter level) count with it. Needs the inverter's peak-shaving switch.
- **Docs:** a new *Modes of operation* section lists every inverter mode, who asks for it and how
  it ends, with diagrams of the loop, the decision order, the plan's choices, the peak buffer and
  winter level, the car and the fill switch.

## 2.14.0

- **New House tab:** the household peaks Battery Pilot has learned, per weekday and hour: the
  highest quarter-hour the house typically reaches, with the hours above the import limit in red
  (the plan keeps battery for those). Tap a cell for the peak and the average load. Nothing new is
  learned: this shows what the planner already used.

## 2.13.0

**How much of the car charges under the import limit.**

- **New on the Plan tab:** with *Car: battery size* (`car_battery_kwh`) and *Car: charging power*
  (`car_charge_kw`, by default a Mercedes EQB 250+ with 70.5 kWh on a 5 kW charger), a line says how much of the car charges before grid import goes over
  the import limit, with the battery as it is now and with a full battery (*Fill the battery for
  the car*). It also gives the charging power at which the car never needs the battery. While
  the car charges, its measured power is used.
- **The car leaves the peak buffer alone.** With a peak buffer, the car now takes the battery
  only down to the minimum plus the buffer; the inverter's peak-shaving baseline is set there
  while the car charges, and back to the minimum afterwards. The buffer stays for the house's
  peaks after the car. Without a peak buffer nothing changes.

## 2.12.0

**Charging and export through the Solis Modbus *Force battery* action.**

- **Why:** on some Solis inverters the time-of-use slots Battery Pilot set did nothing. The page
  said "charging" (also for *Fill the battery for the car*) while the battery stayed where it was.
- **Now**, when Home Assistant has the Solis Modbus actions *Force battery charge*, *Force battery
  discharge* and *Stop force charge/discharge* (recent versions of the integration), every grid
  charge and export goes through them: the plan's charges, the fill switch, the peak-buffer
  refill and exports. The power follows the house so that grid import stays under the import
  limit, as before.
- **Safer when something stops:** each command runs for 30 minutes and is sent again every 10
  minutes while it should go on. If Battery Pilot or Home Assistant stops, the inverter returns
  to its own mode within half an hour. Time of use stays off.
- **New setting *Solis charge command*** (`charge_command`): `auto` (the default) uses the force
  action when it is there and the time-of-use slots otherwise; `force` or `time_slot` to choose.
  With several inverters, set *Solis Modbus slave ID* (`solis_slave`).
- Without the force action nothing changes. The log says at the start which way is used.

## 2.11.3

- **Best battery use no longer charges a day for energy the next day uses.** The replay paid for
  everything bought but gave nothing back for the energy left in its simulated battery at
  midnight, so a winter evening that filled the battery for tomorrow made that day look expensive.
  This mattered most with only a few replayed days. Energy the battery holds more (or less) at
  the end of a day than at its start is now credited (or charged) at the value the plan gives it.
- The comparison shows, under each best-use amount, the kWh that replay bought, plus a note:
  best use covers whole replayed days, while Fixed and Dynamic cover the quarter-hours that have
  a price, so in a month that has just started the two can differ.

## 2.11.2

- **The comparison no longer favours the contract with the lower yearly fee in a month that has
  only just started.** Contract fees and the capacity tariff were counted for the whole month
  from the first priced quarter-hour, so a few hours of energy stood against a month of fees:
  the dynamic contract looked € 4 cheaper while its energy cost more. They now count for the days
  the amounts cover, and a month that is not complete says so ("3.2 of 30 days").

## 2.11.1

- **Default rates brought up to Eneco's November 2026 card** (Zon & Wind Dynamisch, Fluvius
  Antwerpen): dynamic buy price + 0.408 c/kWh (was 1), dynamic sell price − 1.3 c/kWh (was − 1.188),
  dynamic contract fee € 15 per year (was € 100), grid fees and taxes 11.33 c/kWh (was 11.96).
  Settings you already saved are not changed by an update: change them on the Configuration tab or
  with an import.

## 2.11.0

- **Export and import the settings.** A new *Settings* tab on the page: *Export settings*
  keeps the settings of the Configuration tab as a file (or as text to copy). An import first
  lists what would change; *Save these settings* saves them, and they are used after you restart
  the app. Settings missing from the file keep their value. What the app learned is not in the file.
- **Tabs.** The page shows one part at a time: *Plan*, *Planned vs actual*, *Fixed or dynamic*,
  *Solar*, *Peaks*, *Log* and *Settings*. The figures at the top stay in view on every tab, and the
  page opens on the tab you used last.
- The app now asks for access to the Supervisor API (`hassio_api`), to save imported settings.

## 2.10.1

- **ENTSO-e prices were not read.** The ENTSO-e integration keeps its price list on the
  *Average electricity price* sensor; Battery Pilot picked *Current electricity market price*,
  which has none. The result: no dynamic prices and a comparison that stayed on "collecting
  data", without a word in the log. The right sensor is now found, a setting that still names
  the other one is followed to it, and the log warns when a price sensor has no price list.

## 2.10.0

**A buffer in the battery for short peaks.**

- **New setting** *Peak buffer* (`peak_buffer_pct`, off by default): SOC points above the
  battery minimum that the house may not use up. 10 is a good value.
- **How it works.** Self-use stops at minimum + buffer. At or below that level the inverter
  goes to peak shaving: the grid feeds the house up to the import limit and the battery
  gives only what is above it. Before, a battery at its minimum left a kettle-and-hob peak
  to the grid, which sets the capacity tariff.
- **Refill.** When a peak has taken 3 points or more out of the buffer, it is charged back
  from the grid with import kept at the import limit. Solar surplus fills it as well.
- **Needs the inverter's peak-shaving switch.** Without it the setting is ignored and the
  log says so.
- The plan, the nightly replay and the comparison count with the buffer: the plan chart
  shows peak shaving where the battery sits on it. The refill from the grid is not in the
  plan or the replay.
- The buffer is taken out of daily use: with 10 %, that share of the battery is no longer
  cycled.

## 2.9.0

**A button to fill the battery before the car charges.**

- **The button** *Fill the battery for the car* is on the Battery Pilot page, under the plan.
  It is a normal helper, `input_boolean.battery_pilot_fill_battery_for_car`, created at the
  first start after the update, so it also works from a dashboard or an automation.
- **While it is on** (and *Battery Pilot control* is on) the battery is charged from the grid
  to 100 %, with grid import kept at the import limit, and then kept full: with the
  inverter's peak-shaving switch the grid feeds the house and the battery only what is
  above the limit; without it the charge slot stays on at the minimum current.
- **When the car charges**, the 2.8.0 rule applies: the grid gives up to the import limit
  and the full battery the rest.
- **It turns itself off** when the car has charged (with car detection on) or after
  24 hours. Turn it off yourself at any time; the plan is followed again.
- It works without car detection (`car_min_kw`); the switch then ends after 24 hours or by hand.
- The plan on the page does not show the fill; the line next to the button says what it
  is doing.

## 2.8.0

**Battery Pilot knows when the car charges and shaves its peak.**

- **Off by default.** Set *Electric car: smallest charging power* (`car_min_kw`) to switch
  it on. For a charger limited to 5 kW, about 3.5 is a good value. Or set the optional
  entity `car_charger_power` (a power sensor of the charger, never found automatically);
  then `car_min_kw` is not needed.
- **How it sees the car.** Without the charger sensor, a jump in house consumption of at
  least `car_min_kw` above the level of the last 10 minutes, lasting 3 minutes, is the car.
  The session ends when consumption is below that level plus half of `car_min_kw` for
  2 minutes. With the charger sensor, charging is anything above 1 kW.
- **What it does.** While the car charges and the house asks more than the import limit,
  and the inverter's peak-shaving switch was found, the inverter goes to peak shaving
  whatever the plan says: the grid gives up to the import limit and the battery the rest.
  In self-use the battery would feed the whole car, run empty and leave the full charger
  power to the grid, a capacity peak. When the car stops, the plan is followed again.
  Without the switch the car is only measured.
- The car's energy is kept out of the house consumption and the usual peaks that Battery
  Pilot learns. While a session runs, the plan counts the car on top of the house for the
  next hour. The nightly replay uses peak shaving in quarter-hours in which the car charged.
- New sensor `sensor.battery_pilot_car_power` (only with car detection on), a line in the
  plan card, `car` in `/api/status`, and events when a session starts and ends.
- **Limits.** Battery Pilot does not control the charger. A long burst of a hob or oven can
  be taken for a car: the peak is then shaved while cooking, which is harmless, and the
  burst is not learned as house consumption. Slow sessions below `car_min_kw`, for example a charger in
  solar-surplus mode, are not detected without the charger sensor. Not yet checked on a
  real installation: that the inverter's house-load sensor includes the charger. The car's
  own battery level is not read; the code is ready for a car integration.

## 2.7.0

**The plan follows today's weather.**

- **Today's solar forecast is corrected as the day goes.** Until now the forecast was only
  corrected for shade, an average over weeks. Now the plan also compares what the panels
  gave in the last three hours with the forecast after shade, and plans the rest of today
  lower or higher by that ratio (between 0.3 and 1.6). The correction fades with a
  half-life of four hours and never touches tomorrow, so the winter rule and the night
  target are unchanged. Quarter-hours with missing data, with export blocked or at the
  export limit do not count: the inverter held the panels back then. Shade learning is
  unchanged. The nightly replay plans the same way.
- The page shows a line when today differs from the forecast by 15 % or more, and
  `sensor.battery_pilot_solar_today` has the attribute `today_factor`.
- The gain is small. In the year simulation with a forecast that is wrong about the day
  (`tools/yearsim.py --forecast-error`), the dynamic contract goes from €874 to €869 and
  the fixed contract stays at €947. With a forecast that is right about the day it changes
  nothing on fixed and costs €1 on dynamic. Other window lengths and half-lives gave the
  same result within €1.
- **Why it trades, or not.** The plan card now shows the best trade of the next 24 hours
  with your own rates: when to buy and sell, what one bought kWh earns or loses after the
  conversion loss and battery wear, and the selling price from which it would pay. With
  the default rates, a kWh bought at a market price of 0 must be sold at about 180 €/MWh
  to break even, because the grid fees sit on every kWh bought. It also shows what
  charging in the cheapest hour to avoid buying in the most expensive one saves. The plan itself
  is unchanged: it already made these trades when they pay.
- Not new: the plan already keeps battery for your usual consumption peaks (the typical
  highest quarter-hour per weekday and hour), since 2.0.

## 2.6.0

**Solar hold, and the battery's measured efficiency.**

- **Solar hold.** When the Solis Modbus integration has the feed-in priority switch
  (`…feed_in_priority`), the plan can use it: while there is solar surplus the surplus is
  exported and not stored, and the battery keeps its room for later hours in which surplus
  cannot be sold (a negative sell price with export blocked, or more surplus than the
  export limit). The plan picks it only where it lowers the cost. Battery Pilot switches it
  on with at least 0.3 kW of surplus and returns to self-use when the surplus is gone,
  because the battery may not feed the house in this mode. Stopping the app, switching
  control off, lost measurements and a restart all end it. The dashboard shows it in its
  own colour. It is not yet checked on a real inverter: on the first sunny day, check that
  the switch goes on in the morning, that export shows, and that the battery charges again
  at midday. Without the switch nothing changes.
- **Measured efficiency.** Every night the app measures the battery's real round-trip
  efficiency from its own quarter-hour records (battery flow against the SOC change, SOC
  15-95 %, half-life 60 days, a value after 150 SOC points of charging and of discharging).
  The dashboard shows it next to the setting, with a sensor `sensor.battery_pilot_efficiency`.
  The plan keeps using the *Round-trip efficiency* setting: change it yourself when the
  measured value stays 3 points or more away.
- New optional entity setting: `feed_in_priority_switch` (found automatically).
- Year simulation (synthetic year, peak shaving on): the fixed contract stays at €948; dynamic goes
  from €861-862 to €856 with solar hold. It only gains on days that start with a low battery and
  have a long midday with a negative sell price.

## 2.5.0

**No night charging that loses money, and the Solis peak-shaving mode.**

- **A winter night is only filled when it pays.** On a dull day the battery was charged to
  the night target whatever it cost. On a day/night contract with a few cents between the
  rates that loses money: with the default rates a night kWh costs 28.7 c by the time it
  comes out of the battery (two conversions, plus wear) against 27.0 c saved by day. The
  target is now set only when the night price, after losses and wear, is below the day
  price. Otherwise the battery is kept for your peaks, and the plan card says why. A
  contract with a cheap enough night, or a dynamic contract, keeps its target.
- **No more small charge at the day rate in the evening.** With the refill compulsory,
  every kWh the battery gave in the evening had to be bought back at night at a loss, so
  the plan "held" the battery with a minimum grid charge at 17-18h, at the day rate. That
  came from the forced target and is gone with it.
- **Peak shaving.** When the Solis Modbus integration has the peak-shaving switch
  (`…peak_shaving_mode`), the plan can use the inverter's own peak-shaving mode: the grid
  feeds the house up to the *Grid import limit* and the battery only gives what is above
  it. The plan uses it in hours where the battery's energy is worth more later: the night
  hours when the battery cannot carry both the night and the day, and to keep the energy
  for a cooking peak instead of letting the house empty the battery and topping it up
  again. It sets the peak-shaving grid power to the import limit and the baseline SOC to
  the battery minimum, so the inverter never refills from the grid by itself. Stopping the
  app, switching control off, lost measurements and a restart all end it, as for a charge.
  The dashboard shows it in its own colour. In the simulated year it lowers a winter
  week's bill a little on both contracts and changes nothing in summer. Without the
  switch nothing changes.
- New optional entity settings: `peak_shaving_switch`, `peak_shaving_limit`,
  `peak_shaving_soc` (found automatically).
- **The simulated year** (default rates, same house and weather): fixed €988 → €955, and
  €948 with the peak-shaving switch; dynamic €885 → €875, and €862 with it. On the fixed
  contract the battery buys about 150 kWh a year from the grid instead of 1600. Without
  the switch one month's peak rose from 2.24 to 2.60 kW (a cooking peak the battery was
  too empty for); with it every month stays at the 2.3 kW limit.

## 2.4.1

**A check of the planning and comparison logic.** Seven errors fixed. Most of them only
showed on a dynamic contract or with quarter-hour prices.

- **The plan follows the battery in self-use.** The battery's change was rounded to whole
  percents in every slot, so the error always went the same way. On quarter-hour slots a
  house using 0.30 kW never moved the planned battery (after a night the plan was 24
  points too high and had "bought" 3.6 kWh that never crossed the meter), and one using
  0.35 kW emptied it twice as fast. On hourly slots it was up to 4 points. The rounding
  error is now carried to the next slot and self-use is costed with its real grid flows.
  This also makes the dynamic side of the nightly comparison plan better when your price
  sensor gives quarter-hour prices.
- **A charge is no longer stopped before every price boundary.** The plan is redone every
  5 minutes, and the minutes left before a boundary were too short to plan a charge in,
  so the inverter went to self-use and was started again a few minutes later, every
  quarter-hour (or hour). A running charge or export now carries on into the next step
  when the plan continues it. Nothing starts early: with the inverter in self-use those
  minutes stay self-use.
- **A night window inside one day** (for example 01:00–06:00) made every day a winter
  day: the day after the window was taken as empty, without solar.
- **The daily market average** was taken again from what was left of a day while its
  prices were being dropped after 3 days. With quarter-hour prices that is the expensive
  evening, so the fixed contract's sell price (it follows the month's average), the fixed
  side of the replay and the break-even alerts were too high. A day's average now comes
  from the whole day only. Averages stored by an older version from quarter-hour prices
  are dropped once and rebuilt from the prices of the last days.
- **Blocked export is not tree shade.** While *Battery Pilot block negative export* holds
  export at 0, the inverter holds the panels back. Those hours were learned as shade, and
  the replay took that low output as the day's solar for both contracts. Such
  quarter-hours are now marked: no shade is learned from them, and the replay uses the
  shade-corrected forecast when it is higher than what was measured.
- **The comparison counts the same hours for both contracts.** A day replayed for the
  fixed contract only (no prices that day) is no longer added to the month. In *same
  usage*, quarter-hours without any market price (a price sensor added during the month)
  counted for fixed and not for dynamic; a month with prices is now priced on the
  quarter-hours that have one, for both.
- **Charging above the import limit:** a trial level at which nothing charged above the
  limit could win the comparison, and the real one was dropped.
- With *Dynamic: buy price × market* at 0 the dashboard and the daily alerts failed
  (division by zero in the break-even price). There is no break-even then, and it is left
  out.

## 2.4.0

**Planned vs actual is easier to read**, on a phone above all:

- **The day in words** at the top: what differed from the forecasts (the house used more or
  less than expected, the panels gave more or less) and where the battery is against the
  plan. Shadow mode is one short note instead of a large banner.
- **A small table of figures** (expected, measured, difference for solar, house and the
  battery) replaces the eight number tiles.
- **One chart** instead of two: the day-ahead plan. How far each hour's own plan was off is
  one figure under the table, and every hour is still in the hourly table.
- **New House panel**: the consumption per hour against what was expected, on the same
  kWh scale as the solar. The panels have titles, and one rule holds for all of them:
  solid line or bars = measured, dashed = expected. The legend shows only the strip colours
  the day has; the strips and their labels are larger.
- The list of recent days has four columns that fit a phone, with the house consumption.
- The explanation sits under *How to read this*.

## 2.3.3

- The charts on the page now work on a phone (the Home Assistant app has no hover). Tap
  a chart for the values at that point, or slide a finger sideways along it. The details
  stay until you tap elsewhere. This covers all of them:
  - **The 36-hour plan:** the time, what the battery does, the buy and sell price, the
    battery level, the expected solar, house and grid energy, and the night target.
  - **Planned vs actual:** as before with the mouse, now also by tapping.
  - **Solar and tree shade:** the month and hour, how much of the forecast the panels
    deliver there and how much forecast energy that was learned from, or that nothing is
    learned yet. The arrow keys move through months and hours.
  - **Capacity peaks:** the month, its highest quarter-hour and the import limit.
- The plan card explains its chart: the bar height is the buy price (left axis), and the
  circle on the battery line is the night target.

## 2.3.2

- The dashboard no longer shows "Cannot reach Battery Pilot: SyntaxError …" when it is
  opened again after the browser or phone slept. Home Assistant's 15-minute ingress session
  had lapsed and its plain-text "401: Unauthorized" was read as data. The dashboard now
  updates as soon as it is visible again, retries within seconds while Home Assistant renews
  the session, and only then warns, in words (session lapsed, app restarting, no
  connection), with the time of the figures still on the page.

## 2.3.1

- The app reports its health to Docker (a health check on its own web server that also
  notices a stalled main loop), replacing the obsolete `watchdog` option. Keep
  **Watchdog** switched on in the app's Info tab: Home Assistant then restarts Battery
  Pilot when it crashes or stops responding, and it puts the inverter back in self-use.

## 2.3.0

Safety and reliability, from a new set of tests that run whole days and failures
through the app:

- **Lost or frozen measurements stop a charge or discharge.** Without the battery SOC
  or grid import for a minute (or a SOC that does not move for 30 minutes while charging
  or discharging), the inverter goes back to self-use until the readings return. Before,
  it kept going until the end of the hour, with no peak protection. A missing
  house-load reading alone no longer stops a night charge.
- **The inverter is never left charging.** The Solis repeats its time-of-use slot every
  day: after a crash or power cut the app (now restarted by the Supervisor watchdog) puts
  it back in self-use, and a failed command no longer leaves it unattended when control
  is switched off. The time-of-use switch is read back and corrected if something else
  changed it while control is on.
- A single failed read of the control switch no longer interrupts a charge.
- **Zero-export installations stay at zero export** through a negative-price block; the
  export limit found before a block is restored, not the setting.
- **Steadier inverter commands:** the plan no longer switches between discharge and
  self-use several times an hour, and a rising house load lowers the charge current
  instead of pausing and restarting the charge.
- A boost above the import limit is announced once, and its higher limit only applies to
  the boosted hours.
- **The comparison is fair when price data is missing:** such quarter-hours are priced
  with the day before on both contracts (they made dynamic look cheaper), and marked.
- A solar forecast outage keeps the last forecast instead of planning a winter night.
- A slow Home Assistant no longer holds up the 10-second control loop.
- The monthly verdict and renewal reminders catch up after a day the app wasn't running.
- A damaged `state.json` no longer stops the app; a broken settings file gives a clear
  message. The first plan after a start uses the real SOC. Price times without a time
  zone are read in HA's time zone.

## 2.2.0

- **Price spikes earn money.** At a very low or very high price the battery now charges
  above the import limit, as fast as it takes, when that earns more than the higher
  capacity peak costs. The cost is worked out the way Fluvius bills it: the month's
  highest quarter-hour, at least the 2.5 kW minimum, counts once in the 12-month average.
  A peak this month already has costs nothing extra. Without a capacity tariff the import
  limit is never crossed.
- At a price so high that buying the energy back later costs less, the battery is sold
  below the reserve, down to its minimum, and also on a dull winter day (which otherwise
  still never exports).
- The plan card says when the plan does either, and why. A planned higher peak no longer
  triggers the peak warning; the plan sensor has a `boost_kw` attribute.
- The nightly fixed-vs-dynamic replay does the same, so the comparison counts these gains
  and the higher peaks.
- *Normal export limit* now defaults to 5 kW, the Fluvius limit for a single-phase
  connection. **An existing installation keeps its saved value: check it on the
  Configuration tab**, because it is what Battery Pilot restores on the inverter after
  blocking export at a negative price.
- Tests confirm that the battery is sold down before a sunny day that fills it anyway,
  in the best-paid hours, keeping what the house needs until the shade-corrected sun covers
  it.

## 2.1.0

- **Planned vs actual.** A new card on the page shows, day by day, what the plan
  predicted and what really happened: the battery level, the solar (forecast before and
  after the shade correction, and measured) and what the inverter did. One chart shows
  the plan made just after midnight, the other the plan in force at the start of each
  hour. The last 60 days are kept, with a summary per day.
- The plan is redone right after the nightly learning, so it uses the new shade and
  consumption factors at once.
- Dark mode: the battery line is a little darker, for contrast.

## 2.0.2

- Fix: the app could not reach Home Assistant and stayed on "waiting for Home
  Assistant", because the Supervisor token was not passed to it.
- When Home Assistant does not answer, the panel and the log now say why.

## 2.0.1

- The fixed-vs-dynamic comparison follows *Battery Pilot block negative export*: with
  it on, the nightly replay blocks export at negative sell prices, as the app does, so
  a dynamic contract is no longer shown as paying for those exports.
- The plan only counts on blocking negative export when an export-limit entity was
  found, since without one nothing gets blocked.

## 2.0.0

Battery Playbook is now **Battery Pilot**, an always-running app with its own page in
the sidebar. Install Battery Pilot; it takes over from Battery Playbook by itself.

- Plans the battery for 36 hours with an optimizer over prices, losses, wear and the
  capacity tariff, instead of fixed rules. Works for fixed and dynamic contracts.
- Learns tree shade per month and hour of the day instead of one rolling factor.
- Compares fixed and dynamic contracts on your measured usage, and by replaying each
  day with the best battery strategy for each contract (no more estimated monthly gains).
- Every contract, grid, battery and tariff value is a setting; the old Flemish values
  are the defaults.
- Learns your usual quarter-hour peaks per weekday and hour and keeps enough battery to
  cover them under the import limit.
- New winter strategy setting: `full_day` (as before: fill at night to carry the day) or
  `peaks_only` (keep just enough for the peaks). In a simulated year with the default
  settings, `peaks_only` was about €38 cheaper on the fixed contract with the same peaks.
- Starts in shadow mode; switch on "Battery Pilot control" when you trust the plan.
- Returns the inverter to self-use when the app stops; never changes the export limit
  unless you switch on "Battery Pilot block negative export".
- Fixed: grid-charged to 100 % when the battery was already above the night target.
- Fixed: the night target was only checked when the window started, so overnight drain
  was never topped up. It is also capped at what the night window can charge under the
  import limit, so an unreachable target no longer buys at the day rate in the evening.
- Fixed: a missing PV sensor taught the shade correction that it was always dark.
- Fixed: helper changes made in the HA UI were reset on every restart.
- Fixed: the monthly peak was not reset if HA was down at midnight on the 1st.
- Peak warnings now also go to your phone.

## 1.0.0 (Battery Playbook)

- First version: peak shaving, dynamic-tariff rules in shadow mode, contract watch.
