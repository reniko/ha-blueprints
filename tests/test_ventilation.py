"""Ventilation: the recommendation, and when a notification makes sense."""

import pytest
from homeassistant.setup import async_setup_component as setup
from pytest_homeassistant_custom_component.common import async_mock_service

RESULT = "input_boolean.result"
# It is too warm inside, cool and dry outside
GOOD = {
    "sensor.temp_in": 27, "sensor.temp_out": 20, "sensor.dew_in": 15, "sensor.dew_out": 12,
    "sensor.enth_in": 60, "sensor.enth_out": 50, "sensor.low": 15, "sensor.high": 30,
    "sensor.tomorrow": 20, "input_boolean.heating": "off",
}  # fmt: skip


async def start(ha, values=None, windows=None, drop=(), **inputs):
    ha.step = 60
    assert await setup(ha.h, "input_boolean", {"input_boolean": {"result": {}}})
    ha.sent = async_mock_service(ha.h, "notify", "x")
    ha.log = async_mock_service(ha.h, "logbook", "log")
    helpers = {"min": 2, "close": 1, "comfort": 25, "margin": 1}
    for key, value in helpers.items():
        await ha.set(f"input_number.{key}", str(value))
    for entity, state in (windows or {}).items():
        await ha.set(entity, state)
    await change(ha, **{**GOOD, **(values or {})}, run=False)
    config = {
        "room_slug": "Room", "temp_in": "sensor.temp_in", "temp_out": "sensor.temp_out",
        "dew_in": "sensor.dew_in", "dew_out": "sensor.dew_out", "enthalpy_in": "sensor.enth_in",
        "enthalpy_out": "sensor.enth_out", "window_sensors": list(windows or {}),
        "min_delta_helper": "input_number.min", "hysteresis_helper": "input_number.close",
        "comfort_helper": "input_number.comfort", "overheat_margin_helper": "input_number.margin",
        "forecast_low": "sensor.low", "forecast_high": "sensor.high",
        "forecast_high_tomorrow": "sensor.tomorrow", "heating_active": "input_boolean.heating",
        "recommendation_boolean": RESULT, "notify_group": "notify.x", **inputs,
    }  # fmt: skip
    await ha.auto(
        "ventilation.yaml", **{k: v for k, v in config.items() if k not in drop}
    )
    await ha.go(660)


async def change(ha, run=True, **values):
    for entity, value in values.items():
        await ha.set(entity, str(value))
    if run:
        await ha.go(660)


def sent(ha):
    new = [c.data["message"] for c in ha.sent]
    ha.sent.clear()
    return new


@pytest.mark.parametrize(
    ("values", "result"),
    [
        ({}, "on"),
        ({"sensor.temp_out": 25}, "off"),
        ({"sensor.temp_out": 24.9}, "on"),
        ({"sensor.dew_out": 15}, "off"),
        ({"sensor.enth_out": 60}, "off"),
        ({"sensor.enth_out": "unavailable"}, "off"),
        ({"sensor.low": 26}, "off"),
        ({"sensor.low": "unknown"}, "off"),
        ({"input_boolean.heating": "on"}, "off"),
        # Too warm already, so tomorrow does not matter
        ({"sensor.high": 20}, "on"),
        ({"sensor.temp_in": 26, "sensor.high": 26}, "off"),
        ({"sensor.temp_in": 26, "sensor.high": 26.1}, "on"),
        ({"sensor.temp_in": 26, "sensor.high": 20, "sensor.tomorrow": 30}, "on"),
        *[
            ({f"sensor.{s}": "unavailable"}, "off")
            for s in ("temp_in", "temp_out", "dew_in", "dew_out")
        ],
    ],
)
async def test_result(ha, values, result):
    await start(ha, values)
    assert ha.st(RESULT) == result
    assert len(ha.sent) == (result == "on")


async def test_closes_at_the_smaller_difference(ha):
    await start(ha)
    await change(ha, **{"sensor.temp_out": 25.9})
    assert ha.st(RESULT) == "on"
    await change(ha, **{"sensor.temp_out": 26})
    assert ha.st(RESULT) == "off"
    await change(ha, **{"sensor.temp_out": 25.5})
    assert ha.st(RESULT) == "off"


async def test_optional_sensors(ha):
    await start(
        ha,
        {"sensor.temp_in": 23},
        drop=(
            "enthalpy_in",
            "enthalpy_out",
            "forecast_low",
            "forecast_high",
            "forecast_high_tomorrow",
        ),
    )
    assert ha.st(RESULT) == "on"


@pytest.mark.parametrize(("end", "result"), [("09:30:00", "off"), ("22:00:00", "on")])
async def test_time_of_the_day(ha, end, result):
    await start(ha, allow_night=False, time_end=end)
    assert ha.st(RESULT) == result


async def test_notifications(ha):
    await start(ha)
    assert sent(ha) == ["💨 Room: Lüften empfohlen – ΔT 7.0 K"]
    await ha.go(3600)
    assert sent(ha) == []
    await change(ha, **{"sensor.temp_out": 27})
    assert sent(ha) == ["🪟 Room: Fenster schließen – ΔT 0.0 K"]


@pytest.mark.parametrize(
    ("windows", "open_text", "close_text"),
    [
        (("off", "off"), True, False),
        (("on", "off"), False, True),
        (("on", "on"), False, True),
        (("off", "unavailable"), True, True),
    ],
)
async def test_window_contacts(ha, windows, open_text, close_text):
    await start(ha, windows=dict(zip(("binary_sensor.a", "binary_sensor.b"), windows)))
    assert ha.st(RESULT) == "on"
    assert ("Lüften" in sent(ha)[0]) == open_text
    await change(ha, **{"sensor.temp_out": 27})
    assert ha.st(RESULT) == "off"
    assert ("schließen" in sent(ha)[0]) == close_text


async def test_without_notification_but_with_log(ha):
    await start(ha, notify_group="", debug_log=True)
    assert ha.st(RESULT) == "on"
    assert "result=True" in ha.log[0].data["message"]
