import pytest
from homeassistant.setup import async_setup_component as setup
from homeassistant.core import CoreState

L = "input_boolean.l"
T = "timer.t"


@pytest.fixture
async def a(ha):
    assert await setup(ha.h, "input_boolean", {"input_boolean": {"l": {}}})
    assert await setup(ha.h, "timer", {"timer": {"t": {"restore": True}}})
    await ha.auto("auto-off.yaml", target_entity=L, timer_helper=T)
    return ha


async def on(a):
    await a.call("input_boolean", "turn_on", L)


async def off(a):
    await a.call("input_boolean", "turn_off", L)


async def test_ablauf(a):
    await on(a)
    assert a.st(T) == "active"
    await a.go(110)
    assert a.st(L) == "on"
    await a.go(15)
    assert (a.st(L), a.st(T)) == ("off", "idle")


async def test_abbrechen_bleibt_an_dann_normal(a):
    await on(a)
    await a.call("timer", "cancel", T)
    await a.go(3600)
    assert a.st(L) == "on"
    await off(a)
    await on(a)
    assert a.st(T) == "active"
    await a.go(125)
    assert a.st(L) == "off"


async def test_pause(a):
    await on(a)
    await a.call("timer", "pause", T)
    await a.go(3600)
    assert a.st(L) == "on"
    await off(a)
    assert a.st(T) == "idle"
    await on(a)
    assert a.st(T) == "active"


async def test_aus_beendet_timer(a):
    await on(a)
    await off(a)
    assert a.st(T) == "idle"


async def test_wieder_an_volle_zeit(a):
    await on(a)
    await a.go(100)
    await off(a)
    await on(a)
    await a.go(60)
    assert a.st(L) == "on"
    await a.go(65)
    assert a.st(L) == "off"


async def test_ausfall_laufender_timer(a):
    await on(a)
    await a.go(60)
    await a.set(L, "unavailable")
    await a.go(20)
    await a.set(L, "on")
    await a.go(45)
    assert a.st(L) == "off"


async def test_ausfall_ueber_ablauf(a):
    await on(a)
    await a.set(L, "unavailable")
    await a.go(130)
    await a.set(L, "on")
    assert a.st(T) == "active"
    await a.go(125)
    assert a.st(L) == "off"


from datetime import timedelta
from homeassistant.core import State
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import mock_restore_cache


async def boot(ha, licht, timer=None, ende=0):
    ha.booting()
    if timer:
        at = {"duration": "0:02:00", "remaining": "0:01:00"}
        if timer == "active":
            at["finishes_at"] = (dt_util.utcnow() + timedelta(seconds=ende)).isoformat()
        mock_restore_cache(ha.h, [State(T, timer, at)])
    assert await setup(
        ha.h, "input_boolean", {"input_boolean": {"l": {"initial": licht}}}
    )
    assert await setup(ha.h, "timer", {"timer": {"t": {"restore": True}}})
    await ha.auto("auto-off.yaml", target_entity=L, timer_helper=T)
    await ha.booted()


async def test_boot_dauerlicht(ha):
    await boot(ha, True)
    assert ha.st(T) == "active"
    await ha.go(110)
    assert ha.st(L) == "on"
    await ha.go(15)
    assert ha.st(L) == "off"


async def test_boot_timer_laeuft_weiter(ha):
    await boot(ha, True, "active", 30)
    await ha.go(25)
    assert ha.st(L) == "on"
    await ha.go(10)
    assert ha.st(L) == "off"


async def test_boot_timer_waehrenddessen_abgelaufen(ha):
    await boot(ha, True, "active", -60)
    assert ha.st(T) == "active"
    await ha.go(125)
    assert ha.st(L) == "off"


async def test_boot_pausiert(ha):
    await boot(ha, True, "paused")
    assert ha.st(T) == "active"
    await ha.go(125)
    assert ha.st(L) == "off"


async def test_boot_licht_aus(ha):
    await boot(ha, False)
    assert (ha.st(L), ha.st(T)) == ("off", "idle")
