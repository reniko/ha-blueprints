"""Climate control: decisions, missing readings and failing devices."""

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component as setup
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

IN, OUT, FC, PV = "sensor.inside", "sensor.outside", "sensor.forecast", "switch.pv"
HEATER, FAN, AC = "switch.heater", "switch.fan", "climate.ac"
NEXT, MODE = "input_datetime.next", "input_text.mode"


async def start(
    ha, inside=22, outside=22, forecast=22, pv="off", drop=(), run=True, **inputs
):
    """Set up devices that do what they are told, and run once."""
    assert await setup(
        ha.h,
        "input_datetime",
        {"input_datetime": {"next": {"has_date": True, "has_time": True}}},
    )
    assert await setup(ha.h, "input_text", {"input_text": {"mode": {}}})
    ha.broken = {}
    ha.runs = 0

    def device(domain, service, change):
        async def handle(call):
            if domain == "climate":
                ha.runs += 1
            if error := ha.broken.get(domain):
                raise error
            for entity in call.data["entity_id"]:
                change(entity, call.data)

        ha.h.services.async_register(domain, service, handle)

    put = ha.h.states.async_set
    device("switch", "turn_on", lambda e, d: put(e, "on"))
    device("switch", "turn_off", lambda e, d: put(e, "off"))
    device("climate", "set_hvac_mode", lambda e, d: put(e, d["hvac_mode"]))
    device(
        "climate",
        "set_temperature",
        lambda e, d: put(e, d["hvac_mode"], {"temperature": d["temperature"]}),
    )
    async_mock_service(ha.h, "climate", "set_fan_mode")
    ha.log = async_mock_service(ha.h, "logbook", "log")
    ha.sent = async_mock_service(ha.h, "notify", "x")
    for entity, value in {
        IN: inside,
        OUT: outside,
        FC: forecast,
        PV: pv,
        HEATER: "off",
        FAN: "off",
        AC: "off",
    }.items():
        await ha.set(entity, str(value))
    config = {
        "climate_entity": [AC],
        "heater_switch": [HEATER],
        "inside_temperature_sensor": IN,
        "outside_temperature_sensor": OUT,
        "weather_forecast_max_sensor": [FC],
        "pv_surplus_enable_boolean": PV,
        "datetime_helper": NEXT,
        "mode_helper": [MODE],
        "notify_entity": "notify.x",
        **inputs,
    }
    await ha.auto(
        "climate-control.yaml", **{k: v for k, v in config.items() if k not in drop}
    )
    if run:
        await now(ha)


async def now(ha):
    """Make the next run due and let it happen."""
    await ha.call(
        "input_datetime",
        "set_datetime",
        NEXT,
        timestamp=dt_util.utcnow().timestamp() - 60,
    )
    ha.h.bus.async_fire("automation_reloaded")
    await done(ha)


async def done(ha):
    """A run has many steps, so give it enough turns."""
    for _ in range(8):
        await ha.settle()


def result(ha):
    return ha.st(MODE), ha.st(HEATER), ha.st(AC)


HEAT, VENT, COOL, OFF = (
    ("HEAT", "on", "off"),
    ("VENT", "off", "fan_only"),
    ("COOL", "off", "cool"),
    ("OFF", "off", "off"),
)


@pytest.mark.parametrize(
    ("inside", "outside", "forecast", "pv", "expected"),
    [
        # Always, at the limits
        (10, 5, 5, "off", HEAT),
        (10, 17.9, 5, "off", HEAT),
        (10, 18, 20, "off", VENT),
        (30, 35, 35, "off", COOL),
        (30, 28.1, 35, "off", COOL),
        (30, 28, 35, "off", VENT),
        # Early, because of the inside temperature
        (10.1, 5, 5, "off", OFF),
        (10.1, 5, 5, "on", HEAT),
        (17.9, 5, 25, "on", HEAT),
        (15, 17, 25, "off", OFF),
        (15, 17.1, 25, "on", VENT),
        (28.1, 35, 35, "off", OFF),
        (28.1, 35, 25, "on", COOL),
        (29, 27, 35, "off", OFF),
        (29, 26.9, 35, "on", VENT),
        # Early, because of the forecast
        (18, 5, 18, "on", HEAT),
        (25.9, 5, 18, "on", HEAT),
        (26, 5, 18, "on", OFF),
        (22, 5, 18.1, "on", OFF),
        (22, 5, 5, "off", OFF),
        (28, 20, 28, "on", COOL),
        (20.1, 20, 28, "on", COOL),
        (20, 20, 28, "on", OFF),
        (22, 20, 27.9, "on", OFF),
        (22, 20, 35, "off", OFF),
    ],
)
async def test_decision(ha, inside, outside, forecast, pv, expected):
    await start(ha, inside, outside, forecast, pv)
    assert result(ha) == expected


@pytest.mark.parametrize("gone", ["unavailable", "unknown", "nan"])
@pytest.mark.parametrize(
    ("missing", "inside", "outside", "forecast", "expected"),
    [
        (IN, 5, 2, 3, OFF),
        (OUT, 8, 2, 3, HEAT),
        (OUT, 31, 35, 35, COOL),
        (OUT, 15, 30, 25, HEAT),
        (FC, 20, 2, 3, OFF),
        (FC, 8, 2, 3, HEAT),
    ],
)
async def test_missing_reading(ha, gone, missing, inside, outside, forecast, expected):
    await start(ha, inside, outside, forecast, "on")
    await ha.set(HEATER, "on")
    await ha.set(missing, gone)
    await now(ha)
    await ha.go(125)
    assert result(ha) == expected


async def test_short_gap_is_waited_for(ha):
    await start(ha, 8, 2, 3)
    assert result(ha) == HEAT
    await ha.set(IN, "unavailable")
    await now(ha)
    await ha.go(60)
    assert result(ha) == HEAT
    await ha.set(IN, "31")
    await done(ha)
    assert result(ha) == VENT


@pytest.mark.parametrize("inputs", [{}, {"drop": ("weather_forecast_max_sensor",)}])
async def test_without_pv_switch_only_the_limits_count(ha, inputs):
    drop = ("pv_surplus_enable_boolean", *inputs.get("drop", ()))
    await start(ha, 12, 2, 3, "on", drop=drop)
    assert result(ha) == OFF
    await ha.set(IN, "9")
    await now(ha)
    await ha.go(5)
    assert result(ha) == HEAT


@pytest.mark.parametrize(
    ("inputs", "cold", "hot"),
    [
        ({}, ("HEAT", "on", "off", "off"), ("COOL", "off", "off", "cool")),
        (
            {"climate_can_cool": False, "climate_can_heat": False},
            ("HEAT", "on", "off", "off"),
            ("VENT", "off", "off", "fan_only"),
        ),
        (
            {"heater_switch": []},
            ("HEAT", "off", "off", "heat"),
            ("COOL", "off", "off", "cool"),
        ),
        (
            {"heater_switch": [], "climate_can_heat": False},
            ("OFF", "off", "off", "off"),
            ("COOL", "off", "off", "cool"),
        ),
        (
            {"vent_switch": [FAN], "climate_can_cool": False},
            ("HEAT", "on", "off", "off"),
            ("VENT", "off", "on", "fan_only"),
        ),
        (
            {"climate_entity": [], "vent_switch": [FAN]},
            ("HEAT", "on", "off", "off"),
            ("VENT", "off", "on", "off"),
        ),
        (
            {"climate_entity": []},
            ("HEAT", "on", "off", "off"),
            ("OFF", "off", "off", "off"),
        ),
    ],
)
async def test_devices(ha, inputs, cold, hot):
    await start(ha, 5, 2, 3, **inputs)
    assert (ha.st(MODE), ha.st(HEATER), ha.st(FAN), ha.st(AC)) == cold
    await ha.set(IN, "35")
    await ha.set(OUT, "40")
    await now(ha)
    assert (ha.st(MODE), ha.st(HEATER), ha.st(FAN), ha.st(AC)) == hot


# HomeAssistantError is what Home Assistant can skip, the others end a run
@pytest.mark.parametrize(
    "error", [HomeAssistantError("x"), TimeoutError(), KeyError("x")]
)
async def test_failing_climate_entity(ha, error):
    ha.step = 30
    await start(ha, 8, 2, 3)
    ha.broken["climate"] = error
    await ha.set(HEATER, "off")
    await ha.go(16 * 60)
    assert ha.st(HEATER) == "on"
    await ha.set(IN, "20")
    await ha.go(16 * 60)
    assert ha.st(HEATER) == "off"
    assert ha.st(MODE) == "OFF"
    assert len(ha.sent) == 2
    ha.runs = 0
    await ha.go(3600)
    assert ha.runs == 4


async def test_missing_actions_do_not_stop_the_heater(ha):
    ha.step = 30
    await start(ha, 20, 2, 25, notify_entity="notify.gone")
    for service in ("set_hvac_mode", "set_temperature", "set_fan_mode"):
        ha.h.services.async_remove("climate", service)
    await ha.set(IN, "8")
    await ha.go(16 * 60)
    assert (ha.st(HEATER), ha.st(MODE)) == ("on", "HEAT")
    await ha.set(IN, "20")
    await ha.go(16 * 60)
    assert (ha.st(HEATER), ha.st(MODE)) == ("off", "OFF")


async def test_every_15_minutes(ha):
    ha.step = 30
    await start(ha)
    ha.runs = 0
    await ha.go(6 * 3600)
    assert ha.runs == 24


async def test_clock_goes_back(ha, freezer):
    ha.step = 30
    freezer.move_to("2026-10-25T00:10:00+00:00")
    await start(ha)
    ha.runs = 0
    await ha.go(6 * 3600)
    assert ha.runs >= 20


async def test_clock_goes_forward(ha, freezer):
    ha.step = 30
    freezer.move_to("2027-03-28T00:10:00+00:00")
    await start(ha)
    ha.runs = 0
    await ha.go(6 * 3600)
    assert ha.runs >= 22


async def test_turned_off_for_a_while(ha):
    ha.step = 30
    await start(ha)
    await ha.call("automation", "turn_off", "automation.x")
    await ha.go(3600)
    await ha.call("automation", "turn_on", "automation.x")
    ha.runs = 0
    await ha.go(2 * 3600)
    assert ha.runs >= 4


async def test_start_with_late_sensors(ha):
    ha.booting()
    await start(ha, "unavailable", "unavailable", "unavailable", run=False)
    await ha.booted()
    await ha.go(30)
    assert len(ha.log) == 0
    for entity, value in {IN: "8", OUT: "2", FC: "3"}.items():
        await ha.set(entity, value)
    await done(ha)
    assert result(ha) == HEAT


async def test_notification_only_on_change(ha):
    await start(ha, 8, 2, 3)
    await now(ha)
    await now(ha)
    assert len(ha.sent) == 1
    data = ha.sent[0].data
    assert data["title"] == "Climate Control: heizt"
    assert data["data"] == {"tag": "climate-control-automation.x"}
    assert data["message"] == (
        "Zu kalt, heizt auch ohne PV-Überschuss.\n"
        "Innen 8,0 °C, außen 2,0 °C, heute max. 3,0 °C, PV ?"
    )


async def test_notify_entity(ha):
    ha.entity = async_mock_service(ha.h, "notify", "send_message")
    await ha.set("notify.phone", "unknown")
    await start(ha, 8, 2, 3, notify_entity="notify.phone")
    assert len(ha.entity) == 1
    assert ha.entity[0].data["entity_id"] == ["notify.phone"]


async def test_without_helper_and_notification(ha):
    await start(ha, 8, 2, 3, drop=("mode_helper", "notify_entity"))
    assert ha.st(HEATER) == "on"
    assert len(ha.sent) == 0
    assert ha.log[0].data["entity_id"] == AC


NO_AC = {"climate_can_cool": False, "climate_can_heat": False}


@pytest.mark.parametrize(
    ("values", "inputs", "title", "text"),
    [
        ((22, 22, 22, "off"), {}, "aus", "Temperatur passt"),
        ((22, 22, 22, "on"), {}, "aus", "Temperatur passt"),
        (("unavailable", 22, 22, "on"), {}, "aus", "Innentemperatur fehlt"),
        ((8, 2, 3, "off"), {}, "heizt", "Zu kalt, heizt auch ohne"),
        ((8, 20, 20, "off"), {}, "lüftet", "Zu kalt, draußen ist es wärmer"),
        ((31, 35, 36, "off"), {}, "kühlt", "Zu warm, kühlt auch ohne"),
        ((31, 20, 30, "off"), {}, "lüftet", "Zu warm, draußen ist es kühler"),
        ((15, 10, 12, "on"), {}, "heizt", "Kühl und PV-Überschuss"),
        ((15, 10, 12, "off"), {}, "aus", "Kein PV-Überschuss, deshalb kein vorsorgliches H"),
        ((29, 32, 33, "on"), {}, "kühlt", "Warm und PV-Überschuss"),
        ((29, 32, 33, "off"), {}, "aus", "Kein PV-Überschuss, deshalb kein vorsorgliches K"),
        ((22, 5, 6, "on"), {}, "heizt", "Kalter Tag und PV-Überschuss"),
        ((22, 5, 6, "off"), {}, "aus", "Kein PV-Überschuss, deshalb kein vorsorgliches H"),
        ((24, 29, 33, "on"), {}, "kühlt", "Heißer Tag und PV-Überschuss"),
        ((24, 29, 33, "off"), {}, "aus", "Kein PV-Überschuss, deshalb kein vorsorgliches K"),
        ((31, 35, 36, "off"), NO_AC, "lüftet", "Kühlen wäre sinnvoll"),
        ((8, 2, 3, "off"), {**NO_AC, "heater_switch": []}, "aus", "Heizen wäre sinnvoll"),
        ((31, 20, 30, "off"), {"climate_entity": []}, "aus", "Lüften wäre sinnvoll"),
    ],
)
async def test_texts(ha, values, inputs, title, text):
    await start(ha, *values, **inputs)
    if not ha.sent:
        await ha.go(150)  # It waits for the missing reading
    assert ha.sent[0].data["title"] == f"Climate Control: {title}"
    assert ha.sent[0].data["message"].startswith(text)
    assert ha.log[0].data["message"].startswith(f"{title}: {text}")


async def test_text_when_the_pv_energy_is_gone(ha):
    await start(ha, 18.5, 5.4, 6.1, "on", pv_surplus_sensor=["sensor.power"])
    assert result(ha) == HEAT
    await ha.set(PV, "off")
    await ha.set("sensor.power", "4.4")
    await now(ha)
    assert result(ha) == OFF
    assert len(ha.sent) == 2
    assert ha.sent[1].data["title"] == "Climate Control: heizt nicht mehr"
    assert ha.sent[1].data["message"] == (
        "Kein PV-Überschuss, deshalb kein vorsorgliches Heizen.\n"
        "Innen 18,5 °C, außen 5,4 °C, heute max. 6,1 °C, PV 4 W"
    )
    # Dismissed or not: nothing new as long as the mode stays
    await ha.set(IN, "17")
    await now(ha)
    await now(ha)
    assert len(ha.sent) == 2


async def test_a_broken_text_does_not_stop_the_devices(ha):
    broken = "{{ 1 / 0 }}"
    await start(ha, 8, 2, 3, text_readings=broken, text_too_cold=broken)
    assert result(ha) == HEAT
