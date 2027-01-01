"""Appliance notifications: runs, counters, gaps."""

import json

import pytest
from homeassistant.setup import async_setup_component as setup
from pytest_homeassistant_custom_component.common import async_mock_service

P, E, M = "sensor.power", "sensor.energy", "input_text.memory"


async def start(ha, memory="", **inputs):
    ha.step = 10
    assert await setup(
        ha.h, "input_text", {"input_text": {"memory": {"max": 255, "initial": memory}}}
    )
    ha.sent = async_mock_service(ha.h, "notify", "x")
    await ha.set(P, "1")
    await ha.set(E, "1234.567")
    await ha.auto(
        "appliance-notifications.yaml",
        **{
            "power_sensor": P,
            "energy_sensor": E,
            "appliance_helper": M,
            "notification_target": "notify.x",
            "notification_tag": "t",
            "service_notification_tag": "s",
            "service_notification_reset_action_name": "R",
            **inputs,
        },
    )


async def run(ha, minutes=30):
    await ha.set(P, "500")
    await ha.go(minutes * 60)
    await ha.set(E, str(float(ha.st(E)) + 0.5))
    await ha.set(P, "1")
    await ha.go(70)


def titles(ha):
    return [c.data.get("title") or c.data["message"] for c in ha.sent]


def memory(ha):
    return json.loads(ha.st(M))


async def press(ha, name="R"):
    ha.h.bus.async_fire("mobile_app_notification_action", {"action": name})
    await ha.go(1)


async def test_run(ha):
    await start(ha)
    await ha.set(P, "500")
    await ha.go(50)
    assert titles(ha) == []
    await ha.go(20)
    assert titles(ha) == ["Gerät läuft"]
    await ha.set(P, "1")
    await ha.go(1810)
    assert titles(ha) == ["Gerät läuft", "Gerät fertig"]
    assert ha.sent[1].data["data"] == {
        "tag": "t",
        "sticky": False,
        "channel": "appliance",
    }


async def test_message(ha):
    await start(ha)
    await run(ha, 90)
    assert ha.sent[1].data["message"] == (
        "Das Gerät ist fertig\nDauer: 01:30:00\nEnergieverbrauch: 0.5 kWh\nLäufe: 1"
    )
    assert len(ha.st(M)) < 255


async def test_reminder_after_ten_runs_until_pressed(ha):
    await start(ha)
    for number in range(1, 13):
        ha.sent.clear()
        await run(ha, 3)
        assert memory(ha)["cycles"] == number
        assert ("Wartung fällig" in titles(ha)) == (number >= 10)
    ha.sent.clear()
    await press(ha, "OTHER")
    assert titles(ha) == []
    await press(ha)
    assert titles(ha) == ["clear_notification"]
    assert ha.sent[0].data["data"] == {"tag": "s"}
    for number in range(1, 11):
        ha.sent.clear()
        await run(ha, 3)
        assert ("Wartung fällig" in titles(ha)) == (number == 10)


@pytest.mark.parametrize(
    ("inputs", "gone"),
    [
        ({"add_duration_tracking_to_end_notification": False}, "Dauer"),
        ({"add_energy_tracking_to_end_notification": False}, "Energie"),
        ({"track_energy": False}, "Energie"),
        ({"add_cycle_tracking_to_end_notification": False}, "Läufe"),
        ({"track_cycles": False}, "Läufe"),
    ],
)
async def test_switches(ha, inputs, gone):
    await start(ha, service_threshold=1, **inputs)
    await run(ha)
    lines = ha.sent[1].data["message"].split("\n")
    assert len(lines) == 3
    assert not any(line.startswith(gone) for line in lines)
    counted = inputs.get("track_cycles", True)
    assert memory(ha)["cycles"] == int(counted)
    assert ("Wartung fällig" in titles(ha)) == counted


async def test_no_notifications(ha):
    await start(
        ha,
        notify_start=False,
        notify_end=False,
        notify_service_reminder=False,
        service_threshold=1,
    )
    await run(ha)
    assert titles(ha) == []
    assert memory(ha)["cycles"] == 1


@pytest.mark.parametrize("gap", [20, 60, 1200])
async def test_gap_during_a_run(ha, gap):
    await start(ha)
    await ha.set(P, "500")
    await ha.go(600)
    await ha.set(P, "unavailable")
    await ha.go(gap)
    await ha.set(P, "500")
    await ha.go(600)
    await ha.set(P, "1")
    await ha.go(70)
    assert titles(ha) == ["Gerät läuft", "Gerät fertig"]


@pytest.mark.parametrize("before", [0, 30])
async def test_end_during_a_gap(ha, before):
    await start(ha)
    await ha.set(P, "500")
    await ha.go(600)
    if before:
        await ha.set(P, "1")
        await ha.go(before)
    await ha.set(P, "unavailable")
    await ha.go(60)
    await ha.set(P, "1")
    await ha.go(70)
    assert titles(ha) == ["Gerät läuft", "Gerät fertig"]
    ha.sent.clear()
    await run(ha, 60)
    assert titles(ha) == ["Gerät läuft", "Gerät fertig"]
    assert "Dauer: 01:00:00" in ha.sent[1].data["message"]


async def test_start_during_a_gap(ha):
    await start(ha)
    await ha.set(P, "unavailable")
    await ha.go(600)
    await ha.set(P, "500")
    await ha.go(70)
    assert titles(ha) == ["Gerät läuft"]


@pytest.mark.parametrize(("power", "expected"), [("1", ["Gerät fertig"]), ("500", [])])
async def test_restart_during_a_run(ha, power, expected):
    ha.booting()
    await start(
        ha,
        json.dumps(
            {"start_time": "2026-12-30T09:30:00+01:00", "end_time": None, "cycles": 3}
        ),
    )
    await ha.set(P, power)
    await ha.booted()
    await ha.go(200)
    assert titles(ha) == expected


async def test_helper_of_the_previous_version(ha):
    old = {
        "start_time": None,
        "end_time": "2026-12-29T10:00:00.123456+01:00",
        "start_energy": 1230.1,
        "end_energy": 1230.1,
        "energy_consumed": 0.9,
        "cycles": 48,
        "last_service": 0,
    }
    await start(ha, json.dumps(old))
    await run(ha)
    assert titles(ha) == ["Gerät läuft", "Gerät fertig", "Wartung fällig"]
    assert memory(ha)["cycles"] == 49
    await press(ha)
    assert memory(ha)["last_service"] == 49


async def test_energy_missing(ha):
    await start(ha)
    await ha.set(P, "500")
    await ha.set(E, "unavailable")
    await ha.go(600)
    await ha.set(E, "5")
    await ha.set(P, "1")
    await ha.go(70)
    assert "Energie" not in ha.sent[1].data["message"]
    assert "Läufe: 1" in ha.sent[1].data["message"]


async def test_restart_during_a_short_pause(ha):
    ha.booting()
    await start(
        ha,
        json.dumps(
            {"start_time": "2026-12-30T09:30:00+01:00", "end_time": None, "cycles": 3}
        ),
    )
    await ha.booted()
    await ha.go(40)
    await ha.set(P, "500")
    await ha.go(10)
    await ha.set(P, "1")
    await ha.go(40)
    assert titles(ha) == []
    await ha.go(40)
    assert titles(ha) == ["Gerät fertig"]


async def test_restart_with_a_late_sensor(ha):
    ha.booting()
    await start(
        ha,
        json.dumps(
            {"start_time": "2026-12-30T09:30:00+01:00", "end_time": None, "cycles": 3}
        ),
    )
    await ha.set(P, "unavailable")
    await ha.booted()
    await ha.go(300)
    assert titles(ha) == []
    await ha.set(P, "1")
    await ha.go(70)
    assert titles(ha) == ["Gerät fertig"]
