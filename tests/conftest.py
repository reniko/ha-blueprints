import pytest, shutil, pathlib
from datetime import datetime, timedelta
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

R = pathlib.Path(__file__).parent.parent


class H:
    async def settle(s):
        import asyncio

        for _ in range(60):
            await asyncio.sleep(0)

    def __init__(s, hass, freezer):
        s.h = hass
        s.f = freezer

    async def go(s, sec):
        # In steps, so that waiting times and timers fire when they should
        while sec > 0:
            d = min(sec, s.step)
            s.f.tick(d)
            async_fire_time_changed(s.h, dt_util.utcnow())
            await s.settle()
            sec -= d

    step = 5

    async def set(s, e, v, **a):
        s.h.states.async_set(
            e, v, a or (s.h.states.get(e).attributes if s.h.states.get(e) else {})
        )
        await s.settle()

    def st(s, e):
        return s.h.states.get(e).state

    async def call(s, d, v, e, **k):
        await s.h.services.async_call(d, v, {"entity_id": e, **k}, blocking=True)
        await s.settle()

    async def auto(s, bp, **inp):
        await async_setup_component(s.h, "homeassistant", {})
        assert await async_setup_component(
            s.h,
            "automation",
            {
                "automation": [
                    {
                        "id": "x",
                        "alias": "X",
                        "use_blueprint": {"path": bp, "input": inp},
                    }
                ]
            },
        )
        await s.settle()
        assert s.st("automation.x") == "on"

    def booting(s):
        from homeassistant.core import CoreState

        s.h.set_state(CoreState.not_running)

    async def booted(s):
        await s.h.async_start()
        await s.settle()
        assert s.h.is_running


@pytest.fixture
async def ha(hass, freezer, tmp_path):
    hass.config.config_dir = str(tmp_path)
    d = tmp_path / "blueprints/automation"
    d.mkdir(parents=True)
    for f in R.glob("*.yaml"):
        shutil.copy(f, d)
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-30T10:00:00+01:00")
    return H(hass, freezer)


@pytest.fixture(scope="session")
def mock_bluetooth_adapters():
    yield


@pytest.fixture
def expected_lingering_timers():
    return True
