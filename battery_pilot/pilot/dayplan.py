"""Plan per contract: the plan Battery Pilot would make at midnight of a day on each contract
(fixed, dynamic, variable when it is filled in), from a battery level the page chooses.

Display only: nothing here reaches the inverter or the live plan. It is `planner.make_plan` with
another tariff, the forecast without today's weather correction, the usual consumption (no car) and
a copy of the winter days, so the live plan's dict is never touched. `App.contract_plans` takes a
snapshot (`Inputs`) on the main loop and runs `contract_days` in a worker thread.

The start level of a day, unless the page sets one, is where that contract's battery is expected to
be at 00:00 (`defaults`): measured for today and past days; today, for the other contracts, where
the nightly replay left that contract's simulated battery; for later days, where the plan for the
day before ends (for the contract you are on, the live plan's level at midnight).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Options
from .controller import expected_modes
from .history import day_bounds
from .load import LoadProfile
from .planner import make_plan, market_at, stored_value_c_kwh
from .prices import PriceSlot
from .simulate import Battery
from .solar import PvForecast, ShadeModel
from .tariffs import kinds, tariff

MAX_DAYS_AHEAD = 7        # a forecast that reaches further is not offered beyond this


@dataclass
class Inputs:
    """What the day plans need, copied from the app on the main loop (shade and load are shared:
    only the nightly learning changes them, as for the nightly replay)."""
    o: Options
    tz: ZoneInfo
    now: datetime
    days: list[date]                          # the days offered (`offered_days`)
    price_slots: list[PriceSlot]
    forecast: dict[datetime, float]           # raw hourly solar forecast (UTC hour -> kWh), archive + current
    shade: ShadeModel
    load: LoadProfile
    winter_days: dict[date, bool] = field(default_factory=dict)
    peak_shave: bool = False
    solar_hold: bool = False
    curtail_negative: bool = False
    month_peak_kw: float = 0.0
    market_avg: dict[date, float | None] = field(default_factory=dict)    # the month's average, per day
    var_index: dict[date, float | None] = field(default_factory=dict)     # the variable index, per day
    measured_soc: dict[date, float] = field(default_factory=dict)         # measured at 00:00
    live_midnight: dict[date, float] = field(default_factory=dict)        # the live plan's level at 00:00
    replay_soc: dict[str, float] = field(default_factory=dict)            # replayed battery at today's 00:00
    live_soc: float | None = None
    buffer_soc: float | None = None           # the peak buffer level (drawn on the chart), None: off


def offered_days(now: datetime, tz: ZoneInfo, forecast: dict[datetime, float], keep_days: int) -> list[date]:
    """The days a plan can be shown for: past days whose midnight is still inside the `keep_days` of
    records, prices and forecast the app keeps (and that have a forecast), today, and later days while
    the forecast reaches their late morning (the rule `planner.is_winter_day` uses)."""
    today = now.astimezone(tz).date()
    until = max(forecast) + timedelta(hours=1) if forecast else None
    out = []
    for back in range(keep_days, 0, -1):
        d = today - timedelta(days=back)
        start, end = day_bounds(d, tz)
        if start > now - timedelta(days=keep_days) and any(start <= h < end for h in forecast):
            out.append(d)
    out.append(today)
    for ahead in range(1, MAX_DAYS_AHEAD + 1):
        d = today + timedelta(days=ahead)
        if until is None or until < day_bounds(d, tz)[0] + timedelta(hours=12):
            break
        out.append(d)
    return out


def day_plan(inp: Inputs, kind: str, day: date, soc: float) -> dict:
    """The plan for one contract and day, from `soc` at 00:00: the plan's JSON with the day's steps
    only, and the day's totals. `{"error": ...}` when the contract cannot be priced."""
    o, tz = inp.o, inp.tz
    start, end = day_bounds(day, tz)
    avg = inp.market_avg.get(day)
    tar = tariff(kind, o, inp.var_index.get(day) if kind == "variable" else avg)
    if kind == "dynamic" and not inp.price_slots:
        return {"error": "no market prices: check the price sensor"}
    if kind == "variable" and tar.index() is None:
        return {"error": "no index for this month: no market prices, and no index set for it"}
    pv = PvForecast(inp.forecast, inp.shade, tz)
    plan = make_plan(start, tz, o, tar, inp.price_slots, lambda a, z: inp.load.kwh(a, z, tz), pv.kwh, soc,
                     market_avg=avg, curtail_negative=inp.curtail_negative, forecast_until=pv.until,
                     peak_kw=lambda a, z: inp.load.peak_kw(a, z, tz), month_peak_kw=inp.month_peak_kw,
                     peak_shave=inp.peak_shave, solar_hold=inp.solar_hold, winter_days=dict(inp.winter_days))
    for s, (mode, why) in zip(plan.steps, expected_modes(plan.steps, o, tz, "self_use", inp.peak_shave)):
        s.mode, s.why = mode, why
    steps = [s for s in plan.steps if s.start < end]
    if not steps:
        return {"error": "no plan"}
    out = plan.to_json()
    out["winter_cycling"] = [d for d in plan.winter_cycling if d == day.isoformat()]   # (this day only)
    out["steps"] = []
    for s in steps:
        d = s.to_json()
        if kind == "dynamic":       # the market price of this step is an estimate (not published yet)
            d["est"] = not market_at(inp.price_slots, s.start + timedelta(hours=s.hours / 2))[1]
        out["steps"].append(d)
    cost_c = sum(s.cost_c for s in steps)
    out["cost_eur"] = round(cost_c / 100, 2)
    out["buffer_soc"] = inp.buffer_soc
    b = Battery.from_options(o)
    soc_end = steps[-1].soc_end
    # What the battery holds more (or less) at the end of the day, valued as the planner values
    # stored energy (as the nightly replay does): a contract that ends fuller is not billed for tomorrow.
    stored_c = -b.kwh(soc_end - soc) * stored_value_c_kwh(b, [s.buy for s in steps])
    return {"plan": out, "soc_start": round(soc, 1), "soc_end": round(soc_end, 1),
            "import_kwh": round(sum(s.import_kwh for s in steps), 2),
            "export_kwh": round(sum(s.export_kwh for s in steps), 2),
            "cost_eur": round(cost_c / 100, 2), "stored_eur": round(stored_c / 100, 2),
            "net_eur": round((cost_c + stored_c) / 100, 2)}


class _Defaults:
    """The default start level per contract and day (see the module text), with where it comes from.
    Later days are chained: the plan for the day before is made from its own default."""

    def __init__(self, inp: Inputs):
        self.inp = inp
        self.today = inp.now.astimezone(inp.tz).date()
        self.memo: dict[tuple[str, date], tuple[float, str]] = {}
        self.plans: dict[tuple[str, date], dict] = {}

    def fallback(self) -> tuple[float, str]:
        return (self.inp.live_soc, "now") if self.inp.live_soc is not None else (50.0, "assumed")

    def plan(self, kind: str, day: date) -> dict:
        key = (kind, day)
        if key not in self.plans:
            self.plans[key] = day_plan(self.inp, kind, day, self.soc(kind, day)[0])
        return self.plans[key]

    def soc(self, kind: str, day: date) -> tuple[float, str]:
        key = (kind, day)
        if key in self.memo:
            return self.memo[key]
        inp = self.inp
        if day > self.today:
            if kind == inp.o.contract and day in inp.live_midnight:
                found = (inp.live_midnight[day], "live")
            else:
                prev = self.plan(kind, day - timedelta(days=1))
                found = (prev["soc_end"], "previous") if "soc_end" in prev else self.fallback()
        elif day == self.today and kind != inp.o.contract and kind in inp.replay_soc:
            found = (inp.replay_soc[kind], "replay")
        elif day in inp.measured_soc:
            found = (inp.measured_soc[day], "measured")
        else:
            found = self.fallback()
        self.memo[key] = found
        return found


def contract_days(inp: Inputs, day: date | None, socs: dict[str, float]) -> dict | None:
    """The page's answer for one day (None: today): every compared contract's plan from its default
    start level, or from the level in `socs`. None when the day is not offered."""
    today = inp.now.astimezone(inp.tz).date()
    day = day or today
    if day not in inp.days:
        return None
    defaults = _Defaults(inp)
    plans = {}
    for kind in kinds(inp.o):
        soc, source = defaults.soc(kind, day)
        chosen = socs.get(kind)
        res = defaults.plan(kind, day) if chosen is None else day_plan(inp, kind, day, chosen)
        plans[kind] = {**res, "default_soc": round(soc, 1), "default_from": source, "chosen": chosen is not None}
    start, end = day_bounds(day, inp.tz)
    return {"day": day.isoformat(), "today": today.isoformat(), "days": [d.isoformat() for d in inp.days],
            "now": inp.now.isoformat(), "start": start.isoformat(), "end": end.isoformat(),
            "contract": inp.o.contract, "kinds": list(kinds(inp.o)), "min_soc": inp.o.battery_min_soc,
            "plans": plans}


__all__ = ["Inputs", "offered_days", "day_plan", "contract_days"]
