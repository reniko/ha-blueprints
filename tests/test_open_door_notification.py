"""Open door notification: one message in the evening, then only changes."""

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import async_mock_service

LOCK, DOOR = "lock.door", "binary_sensor.door"
SECURE = "Die Tür ist zu und abgeschlossen."
OPEN = "Die Tür ist offen, aber abgeschlossen."
UNLOCKED = "Die Tür ist zu, aber nicht abgeschlossen."
BOTH = "Die Tür ist offen und nicht abgeschlossen."
UNKNOWN = "Zustand des Schlosses unbekannt, bitte prüfen."


class Phone:
    """What a phone shows, by tag, and every message that made a sound."""

    def __init__(self):
        self.shown, self.heard, self.calls = {}, [], []

    def add(self, call):
        data, tag = call.data, call.data["data"]["tag"]
        self.calls.append(data)
        if data["message"] == "clear_notification":
            self.shown.pop(tag, None)
        else:
            self.shown[tag] = data["message"]
            self.heard.append(data["message"])


async def start(ha, freezer, lock="locked", door="off", at="21:59:30", **inputs):
    ha.step = 10
    freezer.move_to(f"2026-12-30T{at}+01:00")
    ha.phone = Phone()

    async def notify(call):
        ha.phone.add(call)
        if getattr(ha, "broken", None):
            raise ha.broken

    ha.h.services.async_register("notify", "x", notify)
    await ha.set(LOCK, lock)
    await ha.set(DOOR, door)
    await ha.auto(
        "open-door-notification.yaml",
        **{
            "lock_entity": LOCK,
            "door_sensor": DOOR,
            "notify_target": "notify.x",
            **inputs,
        },
    )


def heard(ha):
    """Messages since the last look."""
    new, ha.phone.heard = ha.phone.heard, []
    return new


def shown(ha):
    return list(ha.phone.shown.values())


@pytest.mark.parametrize(
    ("lock", "door", "text"),
    [
        ("locked", "off", SECURE),
        ("locked", "on", OPEN),
        ("unlocked", "off", UNLOCKED),
        ("open", "off", UNLOCKED),
        ("jammed", "off", UNLOCKED),
        ("unlocked", "on", BOTH),
        ("open", "on", BOTH),
    ],
)
async def test_one_message_at_the_start(ha, freezer, lock, door, text):
    await start(ha, freezer, lock, door)
    assert heard(ha) == []
    await ha.go(60)
    assert heard(ha) == [text]
    actions = ha.phone.calls[-1]["data"].get("actions")
    assert bool(actions) == (text == UNLOCKED)
    await ha.go(3600)
    await ha.set(LOCK, lock, battery=50)
    await ha.set(DOOR, door, battery=50)
    await ha.go(60)
    assert heard(ha) == []
    assert shown(ha) == [text]


async def test_night(ha, freezer):
    await start(ha, freezer)
    await ha.go(60)
    assert heard(ha) == [SECURE]
    for lock, door, text in [
        ("unlocked", "off", UNLOCKED),
        ("unlocked", "on", BOTH),
        ("unlocked", "off", UNLOCKED),
        ("locked", "off", SECURE),
        ("locked", "on", OPEN),
        ("locked", "off", SECURE),
    ]:
        await ha.set(LOCK, lock)
        await ha.set(DOOR, door)
        await ha.go(20)
        assert heard(ha) == [text]
        assert shown(ha) == [text]
    await ha.go(8 * 3600)
    assert heard(ha) == []
    assert shown(ha) == []
    await ha.set(LOCK, "unlocked")
    await ha.set(DOOR, "on")
    await ha.go(3600)
    assert heard(ha) == []


async def test_silent_during_the_day_and_back_the_next_evening(ha, freezer):
    await start(ha, freezer, at="12:00:00")
    ha.step = 60
    await ha.set(LOCK, "unlocked")
    await ha.go(9 * 3600)
    assert heard(ha) == []
    await ha.go(2 * 3600)
    assert heard(ha) == [UNLOCKED]
    await ha.go(22 * 3600)
    assert heard(ha) == []
    await ha.go(2 * 3600)
    assert heard(ha) == [UNLOCKED]


@pytest.mark.parametrize(
    "moving", ["locking", "unlocking", "opening", "unavailable", "unknown"]
)
async def test_short_gap_is_no_news(ha, freezer, moving):
    await start(ha, freezer)
    await ha.go(60)
    heard(ha)
    await ha.set(LOCK, moving)
    await ha.go(40)
    await ha.set(LOCK, "locked")
    await ha.go(300)
    assert heard(ha) == []
    assert shown(ha) == [SECURE]


async def test_lock_while_it_starts(ha, freezer):
    await start(ha, freezer, "locking")
    await ha.go(40)
    assert heard(ha) == []
    await ha.set(LOCK, "locked")
    await ha.go(10)
    assert heard(ha) == [SECURE]


@pytest.mark.parametrize("entity", [LOCK, DOOR])
@pytest.mark.parametrize("state", ["unavailable", "unknown"])
async def test_unknown_is_not_secure(ha, freezer, entity, state):
    await start(ha, freezer, **({"lock": state} if entity == LOCK else {"door": state}))
    await ha.go(60)
    assert heard(ha) == []
    await ha.go(60)
    assert heard(ha) == [UNKNOWN]
    await ha.set(entity, "unknown" if state == "unavailable" else "unavailable")
    await ha.go(600)
    assert heard(ha) == []
    await ha.set(entity, "locked" if entity == LOCK else "off")
    await ha.go(10)
    assert heard(ha) == [SECURE]
    assert shown(ha) == [SECURE]


async def test_gap_that_ends_unlocked(ha, freezer):
    await start(ha, freezer, unknown_delay=10)
    await ha.go(60)
    heard(ha)
    await ha.set(LOCK, "unavailable")
    await ha.go(540)
    assert heard(ha) == []
    await ha.set(LOCK, "unlocked")
    await ha.go(10)
    assert heard(ha) == [UNLOCKED]


async def press(ha, lock=LOCK):
    ha.h.bus.async_fire(
        "mobile_app_notification_action", {"action": f"LOCK_DOOR_{lock}"}
    )
    await ha.go(10)


async def test_button(ha, freezer):
    locked = async_mock_service(ha.h, "lock", "lock")
    await start(ha, freezer, "unlocked")
    await ha.go(60)
    assert heard(ha) == [UNLOCKED]
    await press(ha, "lock.other")
    assert len(locked) == 0
    await press(ha)
    assert locked[0].data["entity_id"] == [LOCK]
    await ha.set(LOCK, "locking")
    await ha.go(10)
    assert heard(ha) == []
    await ha.set(LOCK, "locked")
    await ha.go(10)
    assert heard(ha) == [SECURE]
    assert shown(ha) == [SECURE]
    await ha.set(LOCK, "unlocked")
    await ha.go(10)
    assert heard(ha) == [UNLOCKED]


async def test_button_without_effect_warns_again(ha, freezer):
    async def fail(call):
        raise HomeAssistantError("x")

    ha.h.services.async_register("lock", "lock", fail)
    await start(ha, freezer, "unlocked")
    await ha.go(60)
    heard(ha)
    await press(ha)
    await ha.go(70)
    assert heard(ha) == [UNLOCKED]


async def test_button_with_the_door_open_again(ha, freezer):
    locked = async_mock_service(ha.h, "lock", "lock")
    await start(ha, freezer, "unlocked", "on")
    await ha.go(60)
    heard(ha)
    await press(ha)
    assert len(locked) == 0
    assert heard(ha) == [BOTH]


async def test_button_during_the_day(ha, freezer):
    locked = async_mock_service(ha.h, "lock", "lock")
    await start(ha, freezer, "unlocked", at="12:00:00")
    await press(ha)
    await ha.set(LOCK, "locked")
    await ha.go(100)
    assert len(locked) == 1
    assert heard(ha) == []


@pytest.mark.parametrize(
    ("lock", "door", "expected"),
    [("locked", "off", []), ("unlocked", "off", [UNLOCKED]), ("locked", "on", [OPEN])],
)
async def test_restart_at_night(ha, freezer, lock, door, expected):
    ha.booting()
    await start(ha, freezer, "unavailable", "unavailable", at="23:30:00")
    await ha.booted()
    await ha.go(240)
    await ha.set(LOCK, lock)
    await ha.set(DOOR, door)
    await ha.go(60)
    assert heard(ha) == expected
    # It goes on watching
    await ha.set(LOCK, "unlocked")
    await ha.set(DOOR, "on")
    await ha.go(10)
    assert heard(ha)[-1] == BOTH


async def test_restart_removes_an_old_warning(ha, freezer):
    ha.booting()
    await start(ha, freezer, at="09:00:00")
    ha.phone.shown[f"door_alert_{LOCK}"] = UNLOCKED
    await ha.booted()
    await ha.go(60)
    assert shown(ha) == []
    assert heard(ha) == []


async def test_works_again_after_it_was_off(ha, freezer):
    await start(ha, freezer)
    await ha.call("automation", "turn_off", "automation.x")
    await ha.go(600)
    await ha.call("automation", "turn_on", "automation.x")
    await ha.go(60)
    assert heard(ha) == []
    await ha.set(LOCK, "unlocked")
    await ha.go(10)
    assert heard(ha) == [UNLOCKED]
    await ha.set(LOCK, "locked")
    await ha.go(10)
    assert heard(ha) == [SECURE]


async def test_failing_notification(ha, freezer):
    await start(ha, freezer, "unlocked")
    ha.broken = HomeAssistantError("x")
    await ha.go(60)
    ha.broken = None
    await ha.set(LOCK, "locked")
    await ha.go(10)
    assert shown(ha) == [SECURE]


async def test_without_secure_message(ha, freezer):
    await start(ha, freezer, notify_when_secure=False)
    await ha.go(60)
    assert heard(ha) == []
    await ha.set(LOCK, "unlocked")
    await ha.go(10)
    assert shown(ha) == [UNLOCKED]
    await ha.set(LOCK, "locked")
    await ha.go(10)
    assert shown(ha) == []


async def test_run_by_hand_during_the_day(ha, freezer):
    await start(ha, freezer, at="12:00:00")
    await ha.call("automation", "trigger", "automation.x")
    await ha.go(10)
    assert heard(ha) == [SECURE]
    await ha.set(LOCK, "unlocked")
    await ha.go(60)
    assert heard(ha) == []


async def test_window_within_a_day(ha, freezer):
    await start(ha, freezer, at="12:59:30", time_start="13:00:00", time_end="15:00:00")
    await ha.go(60)
    assert heard(ha) == [SECURE]
    await ha.go(2 * 3600)
    assert shown(ha) == []
    await ha.set(LOCK, "unlocked")
    await ha.go(60)
    assert heard(ha) == []
