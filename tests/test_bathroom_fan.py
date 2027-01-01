"""Bathroom fan: what it reports when something is wrong."""

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

FAN, HUM, RATE = "switch.fan", "sensor.humidity", "sensor.rate"


async def start(ha, humidity="50", fan="off", **inputs):
    ha.step = 30
    ha.sent = async_mock_service(ha.h, "notify", "x")

    def switch(state):
        async def handle(call):
            for entity in call.data["entity_id"]:
                if ha.st(entity) != "unavailable":
                    ha.h.states.async_set(entity, state)

        return handle

    await ha.set(FAN, fan)
    await ha.set(HUM, humidity)
    await ha.set(RATE, "0")
    await ha.auto(
        "bathroom-fan.yaml",
        fan=FAN,
        humidity=HUM,
        humidity_rate=RATE,
        notify_services=["notify.x"],
        **inputs,
    )
    ha.h.services.async_register("homeassistant", "turn_on", switch("on"))
    ha.h.services.async_register("homeassistant", "turn_off", switch("off"))


def problems(ha):
    return [c.data["message"].split("\n")[0] for c in ha.sent]


async def test_normal_shower(ha):
    await start(ha)
    await ha.set(RATE, "3")
    await ha.set(HUM, "85")
    await ha.go(300)
    assert ha.st(FAN) == "on"
    await ha.set(RATE, "-2")
    await ha.set(HUM, "60")
    await ha.go(3600)
    assert ha.st(FAN) == "off"
    assert problems(ha) == []


async def test_still_too_humid(ha):
    await start(ha)
    await ha.set(RATE, "3")
    await ha.set(HUM, "95")
    await ha.go(4 * 3600)
    assert problems(ha) == ["⚠️ Nach 40 min immer noch zu feucht"]


async def test_fan_unavailable(ha):
    await start(ha, fan="unavailable")
    await ha.set(RATE, "3")
    await ha.set(HUM, "85")
    await ha.go(300)
    assert problems(ha) == ["⚠️ Lüfter nicht erreichbar, sollte angehen"]
    await ha.set(RATE, "-2")
    await ha.set(HUM, "60")
    await ha.go(3600)
    assert problems(ha)[1:] == ["⚠️ Lüfter nicht erreichbar, sollte ausgehen"]


async def test_no_humidity_for_an_hour(ha):
    await start(ha)
    await ha.set(HUM, "unavailable")
    await ha.go(3700)
    assert problems(ha) == ["⚠️ Feuchtesensor liefert seit einer Stunde keine Werte"]


async def test_no_humidity_during_a_run(ha):
    await start(ha)
    await ha.set(RATE, "3")
    await ha.set(HUM, "85")
    await ha.go(300)
    await ha.set(RATE, "unavailable")
    await ha.set(HUM, "unavailable")
    await ha.go(3000)
    assert ha.st(FAN) == "off"
    assert problems(ha)[0] == "⚠️ Feuchtesensor liefert keine Werte"


@pytest.mark.parametrize("level", ["never", "debug"])
async def test_level(ha, level):
    await start(ha, notify_level=level)
    await ha.set(RATE, "3")
    await ha.set(HUM, "95")
    await ha.go(4 * 3600)
    assert bool(problems(ha)) == (level == "debug")
