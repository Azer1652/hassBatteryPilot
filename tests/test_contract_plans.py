"""Plan per contract: the plan each contract would get for a day, from a chosen battery level."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fake_ha import TZ, FakeHA, utc

from pilot import dayplan as DP
from pilot.app import App
from pilot.compare import Comparison
from pilot.config import Options
from pilot.history import day_bounds
from pilot.load import LoadProfile
from pilot.meter import QuarterRecord
from pilot.prices import PriceSlot
from pilot.solar import ShadeModel
from pilot.web import make_web


@pytest.fixture
def tmpdata(tmp_path):
    return str(tmp_path / "data")


def forecast(day: date, kwh: float) -> dict:
    """kwh spread over 09-16 local."""
    return {datetime(day.year, day.month, day.day, h, tzinfo=TZ).astimezone(timezone.utc): kwh / 7
            for h in range(9, 16)}


def prices(first: date, days: int, cheap=(2, 3, 4), cheap_eur=-20.0, base=80.0) -> list[PriceSlot]:
    out = []
    t = datetime.combine(first, datetime.min.time(), TZ).astimezone(timezone.utc)
    end = datetime.combine(first + timedelta(days=days), datetime.min.time(), TZ).astimezone(timezone.utc)
    while t < end:
        h = t.astimezone(TZ).hour
        out.append(PriceSlot(t, t + timedelta(hours=1), cheap_eur if h in cheap else base))
        t += timedelta(hours=1)
    return out


def inputs(now: datetime, slots, fc, **kw) -> DP.Inputs:
    o = kw.pop("o", Options())
    days = DP.offered_days(now, TZ, fc, 3)
    return DP.Inputs(o=o, tz=TZ, now=now, days=days, price_slots=slots, forecast=fc, shade=ShadeModel(),
                     load=LoadProfile(), market_avg={d: 80.0 for d in days}, var_index={d: 80.0 for d in days},
                     **kw)


def local_hour(step) -> int:
    return datetime.fromisoformat(step["start"]).astimezone(TZ).hour


def test_dynamic_charges_at_negative_prices_and_fixed_does_not():
    day = date(2026, 3, 10)
    sunny = {**forecast(day, 20), **forecast(day + timedelta(days=1), 20)}     # (no winter night target)
    inp = inputs(utc(2026, 3, 10, 14, 0), prices(day, 2), sunny)
    dyn = DP.day_plan(inp, "dynamic", day, 30)
    fixed = DP.day_plan(inp, "fixed", day, 30)
    charging = [local_hour(s) for s in dyn["plan"]["steps"] if s["action"] == "charge"]
    assert charging and set(charging) <= {2, 3, 4}
    assert not [s for s in fixed["plan"]["steps"] if s["action"] == "charge"]
    assert dyn["plan"]["contract"] == "dynamic" and fixed["plan"]["contract"] == "fixed"


def test_the_winter_level_is_kept_on_fixed_and_dynamic_cycles_where_that_pays():
    day = date(2026, 3, 10)
    dull = {**forecast(day, 2), **forecast(day + timedelta(days=1), 2)}
    inp = inputs(utc(2026, 3, 10, 14, 0), prices(day, 3), dull, o=Options(winter_hold_soc=80), peak_shave=True)
    fixed = DP.day_plan(inp, "fixed", day, 60)["plan"]
    dyn = DP.day_plan(inp, "dynamic", day, 60)["plan"]
    assert all(s["hold"] == 80 for s in fixed["steps"]) and fixed["winter_cycling"] == []
    assert all(s["hold"] == 0 for s in dyn["steps"]) and day.isoformat() in dyn["winter_cycling"]
    kept = min(s["soc_end"] for s in fixed["steps"])
    assert kept >= 59                                     # below the level from the start: kept, the house on the grid
    assert {local_hour(s) for s in dyn["steps"] if s["action"] == "charge"} <= {2, 3, 4}
    assert min(s["soc_end"] for s in dyn["steps"]) < kept  # dynamic uses the battery below it


def test_the_day_is_covered_from_midnight_and_starts_at_the_chosen_level():
    day = date(2026, 3, 10)
    inp = inputs(utc(2026, 3, 10, 14, 0), prices(day, 2), forecast(day, 6))
    start, end = day_bounds(day, TZ)
    for kind in ("fixed", "dynamic"):
        res = DP.day_plan(inp, kind, day, 62)
        steps = res["plan"]["steps"]
        assert datetime.fromisoformat(steps[0]["start"]) == start
        last = steps[-1]
        assert datetime.fromisoformat(last["start"]) + timedelta(hours=last["hours"]) == end
        assert steps[0]["soc_start"] == res["soc_start"] == 62
        assert res["soc_end"] == pytest.approx(last["soc_end"], abs=0.05)
        assert res["cost_eur"] == pytest.approx(sum(s["cost_c"] for s in steps) / 100, abs=0.01)
        assert res["import_kwh"] == pytest.approx(sum(s["import_kwh"] for s in steps), abs=0.02)
        assert res["net_eur"] == pytest.approx(res["cost_eur"] + res["stored_eur"], abs=0.01)
        assert all(s["mode"] for s in steps)                  # coloured as the inverter would run it
    low, high = DP.day_plan(inp, "dynamic", day, 15), DP.day_plan(inp, "dynamic", day, 95)
    assert low["plan"]["steps"] != high["plan"]["steps"]


def test_a_clock_change_day_has_25_hours():
    day = date(2026, 10, 25)
    inp = inputs(utc(2026, 10, 25, 10, 0), prices(day, 2), forecast(day, 5))
    steps = DP.day_plan(inp, "dynamic", day, 50)["plan"]["steps"]
    assert sum(s["hours"] for s in steps) == pytest.approx(25)


def test_prices_not_published_yet_are_marked_on_the_dynamic_plan():
    day = date(2026, 3, 10)
    inp = inputs(utc(2026, 3, 10, 9, 0), prices(day, 1), {**forecast(day, 6), **forecast(day + timedelta(days=1), 6)})
    assert inp.days == [day, day + timedelta(days=1)]
    today = DP.day_plan(inp, "dynamic", day, 50)["plan"]["steps"]
    tomorrow = DP.day_plan(inp, "dynamic", day + timedelta(days=1), 50)["plan"]["steps"]
    assert not any(s["est"] for s in today) and all(s["est"] for s in tomorrow)
    assert "est" not in DP.day_plan(inp, "fixed", day, 50)["plan"]["steps"][0]


def test_days_offered_follow_the_kept_data_and_the_forecast():
    now = utc(2026, 3, 10, 14, 0)
    fc = {}
    for back in range(-3, 4):
        fc.update(forecast(date(2026, 3, 10) + timedelta(days=back), 5))
    days = DP.offered_days(now, TZ, fc, 3)
    # The 7th: its midnight is more than 3 days ago. The 13th: the forecast reaches its late afternoon.
    assert days == [date(2026, 3, d) for d in (8, 9, 10, 11, 12, 13)]
    fc = forecast(date(2026, 3, 10), 5)                       # a fresh install: no forecast kept for past days
    assert DP.offered_days(now, TZ, fc, 3) == [date(2026, 3, 10)]
    assert DP.offered_days(now, TZ, {}, 3) == [date(2026, 3, 10)]


def test_a_contract_without_prices_says_so():
    day = date(2026, 3, 10)
    inp = inputs(utc(2026, 3, 10, 14, 0), [], forecast(day, 6))
    doc = DP.contract_days(inp, None, {})
    assert "error" in doc["plans"]["dynamic"] and "plan" in doc["plans"]["fixed"]
    assert DP.contract_days(inp, date(2026, 3, 12), {}) is None              # not offered


def test_default_levels():
    day = date(2026, 3, 10)
    nxt = day + timedelta(days=1)
    fc = {**forecast(day - timedelta(days=1), 6), **forecast(day, 6), **forecast(nxt, 6)}
    inp = inputs(utc(2026, 3, 10, 14, 0), prices(day - timedelta(days=1), 3), fc,
                 measured_soc={day: 41.0, day - timedelta(days=1): 23.0}, replay_soc={"dynamic": 77.0},
                 live_midnight={nxt: 64.0}, live_soc=48.0)
    today = DP.contract_days(inp, None, {})["plans"]
    assert (today["fixed"]["soc_start"], today["fixed"]["default_from"]) == (41.0, "measured")
    assert (today["dynamic"]["soc_start"], today["dynamic"]["default_from"]) == (77.0, "replay")
    past = DP.contract_days(inp, day - timedelta(days=1), {})["plans"]
    assert past["fixed"]["soc_start"] == past["dynamic"]["soc_start"] == 23.0      # (the replay is today's only)
    ahead = DP.contract_days(inp, nxt, {})["plans"]
    assert (ahead["fixed"]["soc_start"], ahead["fixed"]["default_from"]) == (64.0, "live")
    assert ahead["dynamic"]["default_from"] == "previous"
    assert ahead["dynamic"]["soc_start"] == today["dynamic"]["soc_end"]   # where today's dynamic plan ends
    chosen = DP.contract_days(inp, nxt, {"dynamic": 90.0})["plans"]["dynamic"]
    assert chosen["soc_start"] == 90 and chosen["chosen"] and chosen["default_soc"] == ahead["dynamic"]["soc_start"]
    bare = inputs(utc(2026, 3, 10, 14, 0), prices(day, 2), fc)
    assert DP.contract_days(bare, None, {})["plans"]["fixed"]["default_from"] == "assumed"


def test_the_replayed_day_is_kept_with_the_simulated_battery():
    c = Comparison(sim_soc={"dynamic": 55.0}, sim_day={"dynamic": "2026-03-09"})
    assert Comparison.from_json(c.to_json()).sim_day == {"dynamic": "2026-03-09"}
    assert Comparison.from_json({"months": {}, "sim_soc": {"dynamic": 55.0}}).sim_day == {}   # saved before 2.25.0


def _app_prices(first: datetime, hours: int):
    return [{"time": (first + timedelta(hours=h)).isoformat(),
             "price": -0.02 if (first + timedelta(hours=h)).hour in (2, 3, 4) else 0.09} for h in range(hours)]


async def test_plans_per_contract_from_the_app(tmpdata, aiohttp_client):
    day = datetime(2026, 3, 10, tzinfo=TZ)
    fc = {**forecast(date(2026, 3, 10), 8), **forecast(date(2026, 3, 11), 8)}
    fake = FakeHA(utc(2026, 3, 10, 14, 0), soc=40, prices=_app_prices(day, 48), forecast=fc)
    app = App(Options(), fake, data_dir=tmpdata, clock=lambda: fake.now)
    assert await app.setup()
    await app.step()
    midnight = day.astimezone(timezone.utc)
    app.records.insert(0, QuarterRecord(midnight, {"load": 0.1}, {"load": 1.0}, soc=36.0))
    app.comparison.sim_soc["dynamic"], app.comparison.sim_day["dynamic"] = 71.0, "2026-03-09"
    plan, winter = app.plan, dict(app.winter_days)

    client = await aiohttp_client(make_web(app, None))
    r = await client.get("/api/contract_plans")
    assert r.status == 200
    doc = await r.json()
    assert doc["day"] == doc["today"] == "2026-03-10" and doc["days"] == ["2026-03-10", "2026-03-11"]
    assert doc["kinds"] == ["fixed", "dynamic"] and doc["contract"] == "fixed"
    assert (doc["plans"]["fixed"]["soc_start"], doc["plans"]["fixed"]["default_from"]) == (36.0, "measured")
    assert (doc["plans"]["dynamic"]["soc_start"], doc["plans"]["dynamic"]["default_from"]) == (71.0, "replay")
    assert any(s["action"] == "charge" for s in doc["plans"]["dynamic"]["plan"]["steps"])

    r = await client.get("/api/contract_plans?day=2026-03-11&dynamic=90&fixed=-5")
    tomorrow = (await r.json())["plans"]
    assert tomorrow["dynamic"]["soc_start"] == 90 and tomorrow["fixed"]["soc_start"] == 0       # (clamped)
    live = app.plan.step_at(datetime(2026, 3, 11, tzinfo=TZ).astimezone(timezone.utc))
    assert tomorrow["fixed"]["default_from"] == "live"
    assert tomorrow["fixed"]["default_soc"] == pytest.approx(live.soc_start, abs=0.1)

    app.comparison.sim_day["dynamic"] = "2026-03-08"            # not yesterday's replay: the measured level
    doc = await (await client.get("/api/contract_plans")).json()
    assert doc["plans"]["dynamic"]["default_from"] == "measured"

    for bad in ("2026-03-09", "2026-03-12", "2026-02-30", "x", "2026-3-10"):
        assert (await client.get("/api/contract_plans?day=" + bad)).status == 404, bad
    assert (await client.get("/api/contract_plans?dynamic=abc")).status == 400
    assert (await client.get("/api/contract_plans?dynamic=nan")).status == 400
    assert app.plan is plan and app.winter_days == winter       # the live plan is not touched
    outside = await aiohttp_client(make_web(app, {"172.30.32.2"}))
    assert (await outside.get("/api/contract_plans")).status == 403


async def test_the_replay_records_which_day_it_replayed(tmpdata):
    fake = FakeHA(utc(2026, 3, 10, 2, 0))
    app = App(Options(), fake, data_dir=tmpdata, clock=lambda: fake.now)
    assert await app.setup()
    res = {"cost_c": 100.0, "peak_kw": 1.0, "soc_end": 44.0}
    app._apply_replay(date(2026, 3, 9), {"fixed": dict(res), "dynamic": {**res, "soc_end": 66.0}})
    assert app.comparison.sim_soc == {"fixed": 44.0, "dynamic": 66.0}
    assert app.comparison.sim_day == {"fixed": "2026-03-09", "dynamic": "2026-03-09"}
