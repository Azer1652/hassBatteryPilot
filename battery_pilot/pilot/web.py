"""The dashboard panel in the HA sidebar (ingress) and its JSON endpoint."""
from __future__ import annotations

import math
import os
import re
from datetime import date

from aiohttp import web

from . import settings
from .config import ConfigError

STATIC = os.path.join(os.path.dirname(__file__), "static")
INGRESS_IP = "172.30.32.2"   # the Supervisor's ingress proxy
APP_KEY = web.AppKey("pilot_app", object)
ALLOWED_KEY = web.AppKey("allowed_ips", object)
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@web.middleware
async def only_ingress(request: web.Request, handler):
    allowed = request.app.get(ALLOWED_KEY)
    if allowed is not None and request.remote not in allowed:
        raise web.HTTPForbidden(text="Battery Pilot is only reachable through Home Assistant.")
    return await handler(request)


async def index(request: web.Request):
    return web.FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-cache"})


async def status(request: web.Request):
    return web.json_response(request.app[APP_KEY].status(), dumps=_dumps)


async def health(request: web.Request):
    """The Docker HEALTHCHECK: 503 when the main loop has stalled, so the Supervisor restarts the app."""
    if request.app[APP_KEY].healthy():
        return web.Response(text="ok")
    raise web.HTTPServiceUnavailable(text="the main loop has stalled")


async def history_index(request: web.Request):
    return web.json_response(request.app[APP_KEY].history_index(), dumps=_dumps)


async def history_day(request: web.Request):
    raw = request.match_info["day"]
    try:
        day = date.fromisoformat(raw) if DAY_RE.match(raw) else None
    except ValueError:
        day = None
    doc = request.app[APP_KEY].history_day(day) if day else None
    if doc is None:
        raise web.HTTPNotFound(text="No history for that day.")
    return web.json_response(doc, dumps=_dumps)


async def contract_plans(request: web.Request):
    """*Plan per contract*: `?day=YYYY-MM-DD` (default today) and per contract its battery level at
    00:00 (`fixed=40&dynamic=55`; left out: the default)."""
    q = request.query
    day = None
    if q.get("day"):
        try:
            day = date.fromisoformat(q["day"]) if DAY_RE.match(q["day"]) else None
        except ValueError:
            day = None
        if day is None:
            raise web.HTTPNotFound(text="No plan for that day.")
    socs = {}
    for kind in ("fixed", "dynamic", "variable"):
        if kind in q:
            try:
                v = float(q[kind])
            except ValueError:
                v = math.nan
            if not math.isfinite(v):
                raise web.HTTPBadRequest(text=f"{kind}: a battery level in %, not {q[kind]!r}.")
            socs[kind] = min(max(v, 0.0), 100.0)
    doc = await request.app[APP_KEY].contract_plans(day, socs)
    if doc is None:
        raise web.HTTPNotFound(text="No plan for that day.")
    return web.json_response(doc, dumps=_dumps)


async def _switch(request: web.Request, setter: str):
    """A page button that turns a Battery Pilot helper on or off."""
    try:
        on = (await request.json())["on"]
    except Exception:  # noqa: BLE001
        on = None
    if not isinstance(on, bool):
        raise web.HTTPBadRequest(text='Expected {"on": true} or {"on": false}.')
    try:
        await getattr(request.app[APP_KEY], setter)(on)
    except Exception as e:  # noqa: BLE001
        raise web.HTTPBadGateway(text=f"Home Assistant did not take the change: {e}") from e
    return web.json_response({"on": on})


async def car_fill(request: web.Request):
    """The page's button: turn the "fill the battery for the car" helper on or off."""
    return await _switch(request, "set_fill")


async def force_shave(request: web.Request):
    """The page's button: turn the "force peak shaving" helper on or off."""
    return await _switch(request, "set_force_shave")


async def settings_export(request: web.Request):
    """The saved settings as a file to keep."""
    app = request.app[APP_KEY]
    try:
        doc = settings.export_doc(app.saved_options(), app.version, app.clock().astimezone(app.tz))
    except ConfigError as e:
        raise web.HTTPBadGateway(text=str(e)) from e
    return web.json_response(doc, dumps=_dumps)


async def _prepared(request: web.Request):
    app = request.app[APP_KEY]
    try:
        raw = await request.json()
    except Exception as e:  # noqa: BLE001
        raise web.HTTPBadRequest(text="This is not JSON, so it is not a settings file.") from e
    try:
        current = app.saved_options()
    except ConfigError as e:
        raise web.HTTPBadGateway(text=str(e)) from e
    try:
        return settings.prepare(raw, current)
    except ConfigError as e:
        raise web.HTTPBadRequest(text=f"Not imported: {e}") from e


async def settings_check(request: web.Request):
    """What an import would change. Nothing is saved."""
    _, changes, ignored = await _prepared(request)
    return web.json_response({"changes": changes, "ignored": ignored}, dumps=_dumps)


async def settings_import(request: web.Request):
    """Save imported settings. They are used after a restart of the app."""
    merged, changes, ignored = await _prepared(request)
    if changes:
        try:
            await request.app[APP_KEY].save_options(merged, len(changes))
        except Exception as e:  # noqa: BLE001
            raise web.HTTPBadGateway(text=f"Home Assistant did not save the settings: {e}") from e
    return web.json_response({"saved": bool(changes), "changes": changes, "ignored": ignored}, dumps=_dumps)


def _dumps(obj):
    import json
    return json.dumps(obj, default=str)


def make_web(app, allowed_ips: set[str] | None = None) -> web.Application:
    w = web.Application(middlewares=[only_ingress])
    w[APP_KEY] = app
    w[ALLOWED_KEY] = allowed_ips
    w.router.add_get("/", index)
    w.router.add_get("/api/status", status)
    w.router.add_get("/health", health)
    w.router.add_get("/api/history", history_index)
    w.router.add_get("/api/history/{day}", history_day)
    w.router.add_get("/api/contract_plans", contract_plans)
    w.router.add_post("/api/car_fill", car_fill)
    w.router.add_post("/api/force_shave", force_shave)
    w.router.add_get("/api/settings", settings_export)
    w.router.add_post("/api/settings/check", settings_check)
    w.router.add_post("/api/settings", settings_import)
    w.router.add_static("/static/", STATIC)
    return w


def default_allowed() -> set[str] | None:
    if os.environ.get("BP_ALLOW_ANY_IP"):
        return None
    return {INGRESS_IP, "127.0.0.1", "::1"}
