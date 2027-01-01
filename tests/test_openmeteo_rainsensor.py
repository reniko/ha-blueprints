"""Open-Meteo rain sensor: the text, and gaps in the data."""

from datetime import datetime, timedelta

import pytest
from homeassistant.setup import async_setup_component as setup

SENSOR, TEXT = "sensor.weather", "input_text.rain"


def data(rain=(), snow=(), other=(), first="2026-12-30T10:00"):
    """Values for each quarter of an hour, from 10:00."""
    count = 96
    begin = datetime.fromisoformat(first)

    def fill(values):
        return list(values) + [0.0] * (count - len(values))

    rain, snow, other = fill(rain), fill(snow), fill(other)
    return {
        "minutely_15": {
            "time": [
                (begin + timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M")
                for i in range(count)
            ],
            "rain": rain,
            "snowfall": snow,
            "precipitation": [
                round((a or 0) + (b or 0) + (c or 0), 1)
                for a, b, c in zip(rain, snow, other)
            ],
        }
    }


async def start(ha, values=None, minute=5, initial="", **inputs):
    ha.step = 30
    ha.f.move_to(f"2026-12-30T10:{minute:02}:00+01:00")
    assert await setup(
        ha.h, "input_text", {"input_text": {"rain": {"max": 255, "initial": initial}}}
    )
    await ha.set(SENSOR, "unavailable")
    await ha.auto(
        "openmeteo-rainsensor.yaml", sensor_input=SENSOR, text_input=TEXT, **inputs
    )
    if values:
        await ha.set(SENSOR, "0.0", **values)


@pytest.mark.parametrize(
    ("values", "text"),
    [
        (data(), ""),
        (data([0.5, 0.5]), "Regen (1.0 mm) bis 10:30"),
        (data([0, 0, 0.1, 0.2]), "Regen (0.3 mm) von 10:30 bis 11:00"),
        (data([0, 0] + [0.1] * 20), "Regen (1.0 mm) ab 10:30"),
        (data([0.5, 0, 0, 0.4]), "Regen (0.5 mm) bis 10:15\nRegen (0.4 mm) von 10:45 bis 11:00"),
        (data(snow=[0, 0.07, 0.07, 0.07, 0.07]), "Schnee (0.3 cm) von 10:15 bis 11:15"),
        (data([0, 0.2], [0, 0.7]), "Regen (0.2 mm) und Schnee (0.7 cm) von 10:15 bis 10:30"),
        (data([0, 0.2], [0, 0, 0, 0.7]),
         "Regen (0.2 mm) von 10:15 bis 10:30\nSchnee (0.7 cm) von 10:45 bis 11:00"),
        (data(other=[0, 0.3]), "Niederschlag (0.3 mm) von 10:15 bis 10:30"),
        (data([None, 0.2, None]), "Regen (0.2 mm) von 10:15 bis 10:30"),
        (data([0] * 13 + [1]), ""),
        (data([0] * 95 + [1]), ""),
    ],
)  # fmt: skip
async def test_text(ha, values, text):
    await start(ha, values)
    assert ha.st(TEXT) == text


async def test_look_ahead(ha):
    await start(ha, data([0] * 20 + [1]), time_window=6)
    assert ha.st(TEXT) == "Regen (1.0 mm) von 15:00 bis 15:15"


async def test_own_texts(ha):
    await start(
        ha, data([0, 1]), text_rain="Rain {amount}", text_from_until="{start}-{end}"
    )
    assert ha.st(TEXT) == "Rain 1.0 10:15-10:30"


async def test_too_long(ha):
    await start(ha, data([0, 1] * 48), time_window=24)
    assert len(ha.st(TEXT)) == 255


async def test_gap(ha):
    await start(ha, data([0.5, 0.5]))
    await ha.set(SENSOR, "unavailable", icon="x")
    await ha.go(3500)
    assert ha.st(TEXT) == "Regen (1.0 mm) bis 10:30"
    await ha.go(200)
    assert ha.st(TEXT) == ""
    await ha.set(SENSOR, "0", **data([1], first="2026-12-30T12:00"))
    assert ha.st(TEXT) == "Regen (1.0 mm) von 12:00 bis 12:15"


async def test_short_gap(ha):
    await start(ha, data([0.5, 0.5]))
    await ha.set(SENSOR, "unavailable", icon="x")
    await ha.go(600)
    await ha.set(SENSOR, "0", **data())
    assert ha.st(TEXT) == ""
    await ha.set(SENSOR, "1", **data([0, 0, 1]))
    assert ha.st(TEXT) == "Regen (1.0 mm) von 10:30 bis 10:45"


async def test_restart_without_data(ha):
    ha.booting()
    await start(ha, initial="Regen")
    await ha.booted()
    await ha.go(3500)
    assert ha.st(TEXT) == "Regen"
    await ha.go(200)
    assert ha.st(TEXT) == ""
