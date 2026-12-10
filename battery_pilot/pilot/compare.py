"""Fixed versus dynamic contract (and a variable one, when it is filled in), from your own
measured energy flows.

Two views, kept per month:

* **Same usage** - every quarter-hour, what you actually bought and sold is
  priced on both contracts. Simple and exact, but your battery behaved as it
  does on your current contract.
* **With the battery strategy of each contract** - every night, yesterday is
  replayed quarter by quarter with your measured house load and solar: the
  planner runs every hour as it would have on that contract (charging in
  cheap hours, exporting in expensive ones, selling surplus solar, the winter night
  target), and the battery simulator applies its commands. Each contract keeps
  its own simulated battery from day to day. This answers "what would each
  contract have cost me, with the battery used the best way for it".
  Battery wear (wear cost x kWh discharged) is included, because a strategy
  that cycles more wears the battery more. What the simulated battery holds more (or less)
  at midnight than it did the midnight before is credited (or charged) at the value the
  planner gives stored energy, so a day is not charged for what the next day uses.

Contract fees and the capacity tariff are added at report time, for the part of the month
the amounts cover (the quarter-hours with a price, or the days replayed).
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Options
from .load import LoadProfile
from .meter import QuarterRecord
from .planner import make_plan, market_at, sticky_action, stored_value_c_kwh
from .prices import PriceSlot, price_at
from .simulate import Battery
from .simulate import step as sim_step
from .tariffs import capacity_month_eur, is_night, kinds, tariff

KINDS = ("fixed", "dynamic", "variable")      # kept for each month; `tariffs.kinds` says which are compared


def _replay_blank():
    return {"cost_c": 0.0, "imp": 0.0, "exp": 0.0, "charged": 0.0, "discharged": 0.0, "grid_charged": 0.0,
            "stored_c": 0.0, "peak_kw": 0.0, "days": 0,
            # (variable only) fixed on the same days, so the two are set against each other on equal terms
            "fixed_cost_c": 0.0, "fixed_peak_kw": 0.0}


def _month(t: datetime, tz: ZoneInfo) -> str:
    return t.astimezone(tz).strftime("%Y-%m")


def _month_days(key: str) -> int:
    year, month = key.split("-")
    return calendar.monthrange(int(year), int(month))[1]


def _blank():
    return {"imp_day": 0.0, "imp_night": 0.0, "exp": 0.0, "market_sum": 0.0, "market_n": 0,
            # the same three for the quarters that have a market price (what both contracts are priced on)
            "p_imp_day": 0.0, "p_imp_night": 0.0, "p_exp": 0.0,
            "dyn_c": 0.0, "quarters": 0, "replay": {k: _replay_blank() for k in KINDS},
            "replay_days": 0, "peak_kw": 0.0, "estimated": 0}


@dataclass
class Comparison:
    months: dict = field(default_factory=dict)            # "YYYY-MM" -> accumulators
    sim_soc: dict = field(default_factory=dict)           # contract -> simulated SOC carried over
    imported: dict = field(default_factory=dict)          # months imported from Battery Playbook
    sim_day: dict = field(default_factory=dict)           # contract -> the day replayed last (sim_soc: its end)

    def month(self, key: str) -> dict:
        m = self.months.setdefault(key, _blank())
        if "p_exp" not in m:                              # saved before 2.4.1: the share that had a price
            n, quarters = m.get("market_n", 0), m.get("quarters", 0)
            # (a month taken over from Battery Playbook has a market average and no quarters: all of it)
            share = min(n / quarters, 1.0) if quarters else (1.0 if n else 0.0)
            for k in ("imp_day", "imp_night", "exp"):
                m["p_" + k] = m.get(k, 0.0) * share
        for k, v in _blank().items():                     # older state files: add new fields
            m.setdefault(k, v)
        for k in KINDS:                                   # (before 2.20.0: no variable contract)
            m["replay"].setdefault(k, _replay_blank())
        return m

    # ---------------------------------------------------------------- same usage
    def add_quarter(self, rec: QuarterRecord, market: float | None, o: Options, tz: ZoneInfo,
                    estimated: bool = False) -> None:
        """`market`: the quarter's market price; `estimated` when it had none and the planner's
        estimate is used (the price the day before), so both contracts price the same usage.
        A quarter without any price (no price data at all) counts for the kWh and the peak only:
        once the month has prices, both contracts are priced on the quarters that have one."""
        if rec.covered.get("import", 0) < 0.5:
            return
        m = self.month(_month(rec.start, tz))
        local = (rec.start + timedelta(minutes=7, seconds=30)).astimezone(tz)
        imp = rec.kwh.get("import", 0.0)
        exp = rec.kwh.get("export", 0.0) if rec.covered.get("export", 0) >= 0.5 else 0.0
        when = "imp_night" if is_night(local, o) else "imp_day"
        m[when] += imp
        m["exp"] += exp
        m["quarters"] += 1
        m["peak_kw"] = max(m["peak_kw"], imp * 4 / min(rec.covered["import"], 1.0))   # power of the part measured
        if market is not None:
            m["market_sum"] += market
            m["market_n"] += 1
            m["estimated"] += estimated
            m["p_" + when] += imp
            m["p_exp"] += exp
            dyn = tariff("dynamic", o)
            m["dyn_c"] += imp * dyn.buy(local, market) - exp * dyn.sell(local, market)

    # ---------------------------------------------------------------- replay
    def add_replay(self, key: str, kind: str, result: dict, fixed: dict | None = None) -> None:
        """`fixed`: for the variable contract, fixed's result of the same day."""
        r = self.month(key)["replay"][kind]
        for k in ("cost_c", "imp", "exp", "charged", "discharged", "grid_charged", "stored_c"):
            r[k] = r.get(k, 0.0) + result.get(k, 0.0)
        r["peak_kw"] = max(r["peak_kw"], result["peak_kw"])
        r["days"] = r.get("days", 0) + 1
        if fixed is not None:
            r["fixed_cost_c"] = r.get("fixed_cost_c", 0.0) + fixed["cost_c"]
            r["fixed_peak_kw"] = max(r.get("fixed_peak_kw", 0.0), fixed["peak_kw"])

    # ---------------------------------------------------------------- report
    def report(self, key: str, o: Options) -> dict:
        m = self.month(key)
        avg = m["market_sum"] / m["market_n"] if m["market_n"] else None
        fixed = tariff("fixed", o)
        fixed_sell = fixed.sell(None, None, avg if avg is not None else 0.0)
        p = "p_" if m["market_n"] else ""        # with prices: the same quarters as the dynamic side
        fixed_energy = (m[p + "imp_day"] * (o.fixed_day_rate + o.grid_fees_c_kwh)
                        + m[p + "imp_night"] * (o.fixed_night_rate + o.grid_fees_c_kwh) - m[p + "exp"] * fixed_sell) / 100
        # Fees and the capacity tariff count for the part of the month that is in the bill: a few
        # priced hours against a whole month of fees made the contract with the lower fee look cheaper.
        days = _month_days(key)
        counted = m["market_n"] if p else m["quarters"]
        share = min(counted / (days * 96), 1.0) if m["quarters"] else 1.0     # (taken over from Playbook: whole month)
        cap = capacity_month_eur(m["peak_kw"], o) * share
        variable_eur = None
        if o.variable_set and m["market_n"]:
            # it buys at its index: the one published for the month when it was set (kept with the month),
            # else the average; it sells at the average
            var = tariff("variable", o, m.get("variable_index") or avg)
            # Its price is the same all month, apart from day and night: priced on the month's totals.
            variable_eur = round((m["p_imp_day"] * var.rate(False) + m["p_imp_night"] * var.rate(True)
                                  - m["p_exp"] * var.sell(None, None, avg)) / 100
                                 + o.variable_yearly_fee_eur / 12 * share + cap, 2)
        out = {
            "month": key,
            "market_avg_eur_mwh": round(avg, 1) if avg is not None else None,
            "bought_kwh": round(m["imp_day"] + m["imp_night"], 1),
            "sold_kwh": round(m["exp"], 1),
            "peak_kw": round(m["peak_kw"], 2),
            "same_usage": {
                "fixed_eur": round(fixed_energy + o.fixed_yearly_fee_eur / 12 * share + cap, 2),
                "dynamic_eur": round(m["dyn_c"] / 100 + o.dynamic_yearly_fee_eur / 12 * share + cap, 2)
                if m["market_n"] else None,
                **({"variable_eur": variable_eur} if o.variable_set else {}),
            },
            "days": round(days * share, 1),          # days of the month the same-usage amounts cover
            "month_days": days,
            "replay_days": m["replay_days"],
            "estimated_quarters": m["estimated"],
            "with_strategy": None,
        }
        if m["replay_days"]:
            ws = {}
            for kind in kinds(o):
                r = m["replay"][kind]
                # fixed and dynamic are replayed together (`replay_days`); variable counts its own days
                n = r.get("days", 0) if kind == "variable" else m["replay_days"]
                if not n:           # (a variable contract filled in after this month's replays began)
                    continue
                part = min(n / days, 1.0)         # the replayed days' part of the month
                fee = tariff(kind, o).yearly_fee_eur / 12
                ws[kind] = {"eur": round(r["cost_c"] / 100 + (fee + capacity_month_eur(r["peak_kw"], o)) * part, 2),
                            "bought_kwh": round(r["imp"], 1), "sold_kwh": round(r["exp"], 1),
                            "battery_in_kwh": round(r["charged"], 1), "battery_out_kwh": round(r["discharged"], 1),
                            "grid_charged_kwh": round(r.get("grid_charged", 0.0), 1),
                            "stored_eur": round(r.get("stored_c", 0.0) / 100, 2),
                            "peak_kw": round(r["peak_kw"], 2), "days": n}
                if kind == "variable":       # fixed on the same days (it may have been filled in mid-month)
                    ws[kind]["fixed_eur"] = round(r.get("fixed_cost_c", 0.0) / 100 + (
                        o.fixed_yearly_fee_eur / 12 + capacity_month_eur(r.get("fixed_peak_kw", 0.0), o)) * part, 2)
            out["with_strategy"] = ws
        if key in self.imported:
            out["imported_from_playbook"] = self.imported[key]
        return out

    def summary(self, o: Options, now: datetime, tz: ZoneInfo) -> dict:
        """Last 12 months (incl. the current one): totals and the difference dynamic - fixed."""
        keys = sorted(set(self.months) | set(self.imported))[-12:]
        reports = [self.report(k, o) for k in keys]
        same = [r for r in reports if r["same_usage"]["dynamic_eur"] is not None]
        strat = [r for r in reports if r["with_strategy"]]
        res = {"months": reports, "current": _month(now, tz)}
        if same:
            f = sum(r["same_usage"]["fixed_eur"] for r in same)
            d = sum(r["same_usage"]["dynamic_eur"] for r in same)
            res["same_usage"] = {"fixed_eur": round(f, 2), "dynamic_eur": round(d, 2),
                                 "dynamic_minus_fixed_eur": round(d - f, 2), "months": len(same)}
            var = [r for r in same if r["same_usage"].get("variable_eur") is not None]
            if var:          # over the months it has, against fixed over the same months
                v = sum(r["same_usage"]["variable_eur"] for r in var)
                fv = sum(r["same_usage"]["fixed_eur"] for r in var)
                res["same_usage"].update({"variable_eur": round(v, 2), "variable_minus_fixed_eur": round(v - fv, 2),
                                          "variable_months": len(var)})
        if strat:
            f = sum(r["with_strategy"]["fixed"]["eur"] for r in strat)
            d = sum(r["with_strategy"]["dynamic"]["eur"] for r in strat)
            res["with_strategy"] = {"fixed_eur": round(f, 2), "dynamic_eur": round(d, 2),
                                    "dynamic_minus_fixed_eur": round(d - f, 2),
                                    "days": sum(r["replay_days"] for r in strat)}
            var = [r for r in strat if "variable" in r["with_strategy"]]
            if var:
                ws = [r["with_strategy"] for r in var]
                v = sum(w["variable"]["eur"] for w in ws)
                fv = sum(w["variable"]["fixed_eur"] for w in ws)
                res["with_strategy"].update({"variable_eur": round(v, 2), "variable_minus_fixed_eur": round(v - fv, 2),
                                             "variable_days": sum(w["variable"]["days"] for w in ws)})
        return res

    def prune(self, keep: int = 14) -> None:
        for k in sorted(self.months)[:-keep]:
            del self.months[k]

    def to_json(self):
        return {"months": self.months, "sim_soc": self.sim_soc, "imported": self.imported, "sim_day": self.sim_day}

    @classmethod
    def from_json(cls, d):
        d = d or {}
        return cls(dict(d.get("months", {})), dict(d.get("sim_soc", {})), dict(d.get("imported", {})),
                   dict(d.get("sim_day", {})))


# ---------------------------------------------------------------- replay one day
def replay_day(records: list[QuarterRecord], kind: str, o: Options, tz: ZoneInfo, prices: list[PriceSlot],
               load: LoadProfile, pv_forecast, soc0: float, market_avg: float | None,
               replan_every_h: int = 1, block_negative: bool = False, month_peak_kw: float = 0.0,
               peak_shave: bool = False, solar_hold: bool = False, on_replan=None,
               index: float | None = None) -> dict | None:
    """Replay one day of measured quarters on a contract with its battery strategy.

    `pv_forecast(t0, t1)` is the (shade-corrected) forecast the app had; the plan uses
    forecasts, the simulation uses what was measured. Returns None when too much data is missing.
    `block_negative`: export is blocked while this contract's sell price is below zero, as the
    app does with *Battery Pilot block negative export* on (the solar it cannot use is curtailed).
    `month_peak_kw`: this contract's highest quarter-hour so far this month (the plan may charge
    above the import limit when that pays more than a higher peak costs).
    `peak_shave`: the inverter has a peak-shaving switch, so the plan may use it.
    `solar_hold`: it has a feed-in priority switch, so the plan may put solar charging off.
    `on_replan(quarters so far, time)` is called before each plan: the forecast corrects itself with
    the solar measured so far that day, as the app does (`PvForecast.observe`).
    `market_avg`: the month's average market price (the fixed and variable sell price follow it).
    `index`: the variable contract's buy index for the month (without it: `market_avg`).
    `cost_c` includes `stored_c`: the change in stored energy over the day, valued as the planner
    values what is left in the battery (negative when the battery ends fuller: a credit).
    """
    recs = sorted(records, key=lambda r: r.start)
    good = [r for r in recs if r.covered.get("load", 0) >= 0.5 and r.covered.get("pv", 0) >= 0.5]
    if len(recs) < 88 or len(good) < 0.75 * len(recs):
        return None
    b = Battery.from_options(o)
    tar = tariff(kind, o, index if index is not None else market_avg)
    soc = soc0
    car_at: float | None = None          # the floor of the car session that runs (see below)
    winter_days: dict = {}               # each date is a winter day or not once, as in the app
    out = {"cost_c": 0.0, "imp": 0.0, "exp": 0.0, "charged": 0.0, "discharged": 0.0, "peak_kw": 0.0,
           "grid_charged": 0.0, "stored_c": 0.0, "soc_end": soc0, "flows": []}
    buys = []
    plan = None
    for i, r in enumerate(recs):
        if plan is None or (i % (4 * replan_every_h) == 0):
            if on_replan:
                on_replan(recs[:i], r.start)
            plan = make_plan(r.start, tz, o, tar, prices, lambda a, z: load.kwh(a, z, tz), pv_forecast, soc,
                             market_avg=market_avg, curtail_negative=block_negative, horizon_h=30,
                             peak_kw=lambda a, z: load.peak_kw(a, z, tz),
                             month_peak_kw=max(month_peak_kw, out["peak_kw"]),
                             current_action=sticky_action(plan, r.start, soc, o.battery_reserve_soc),
                             peak_shave=peak_shave, solar_hold=solar_hold, winter_days=winter_days)
        st = plan.step_at(r.start + timedelta(minutes=7))
        action, target = (st.action, st.soc_end) if st else ("self_use", soc)
        car_floor = None
        if r.car > 0 and peak_shave:        # the car charged: peak shaving whatever the plan said, as live,
            action = "peak_shave"           # and the battery kept at the peak buffer (or where it was)
            car_floor = car_at if car_at is not None else min(b.self_floor, soc)
        car_at = car_floor
        if r.covered.get("load", 0) >= 0.5 and r.covered.get("pv", 0) >= 0.5:
            load_kwh, pv_kwh = r.kwh["load"], r.kwh["pv"]
            if r.blocked:       # the panels were held back: what was measured is the least they could give
                pv_kwh = max(pv_kwh, pv_forecast(r.start, r.start + timedelta(minutes=15)))
        else:
            load_kwh = load.kwh(r.start, r.start + timedelta(minutes=15), tz)
            pv_kwh = pv_forecast(r.start, r.start + timedelta(minutes=15))
        left = (st.start + timedelta(hours=st.hours) - r.start).total_seconds() / 3600 if st else None
        local = (r.start + timedelta(minutes=7, seconds=30)).astimezone(tz)
        market = price_at(prices, r.start)
        if market is None:          # a gap in the price data: the planner's estimate, not 0 EUR/MWh
            market, _ = market_at(prices, r.start)
        sell = tar.sell(local, market, market_avg)
        res = sim_step(b, soc, action, target, load_kwh, pv_kwh, 0.25, slot_left_h=left,
                       curtail=block_negative and sell < 0, limit_kw=st.limit_kw if st else None,
                       reserve=st.reserve if st else None, shave_floor=car_floor, hold=st.hold if st else 0.0)
        buy = tar.buy(local, market)
        buys.append(buy)
        out["cost_c"] += res.import_kwh * buy - res.export_kwh * sell
        # Battery wear counts too: a strategy that cycles more wears the battery more.
        out["cost_c"] += res.discharge_dc_kwh * o.wear_cost_c_kwh
        out["imp"] += res.import_kwh
        out["exp"] += res.export_kwh
        out["charged"] += res.charge_dc_kwh
        # AC energy into the battery beyond what solar surplus could give: bought from the grid
        out["grid_charged"] += max(res.charge_dc_kwh / b.eta_c - max(pv_kwh - load_kwh, 0.0), 0.0)
        out["discharged"] += res.discharge_dc_kwh
        out["peak_kw"] = max(out["peak_kw"], res.import_kwh * 4)
        out["flows"].append((r.start, res.import_kwh, res.export_kwh))
        soc = res.soc
    out["soc_end"] = soc
    # The battery ends the day fuller or emptier than it started; the next day's replay starts from
    # there. Value the difference as the planner values stored energy (planner.make_plan, `terminal`),
    # or a winter evening that fills the battery for tomorrow charges today for tomorrow's power.
    value = stored_value_c_kwh(b, buys)
    out["stored_c"] = -b.kwh(soc - soc0) * value
    out["cost_c"] += out["stored_c"]
    return out


def day_records(records: list[QuarterRecord], day_start: datetime, day_end: datetime) -> list[QuarterRecord]:
    return [r for r in records if day_start <= r.start < day_end]

