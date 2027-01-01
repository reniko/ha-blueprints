"""Weather notification: once per text."""

from pytest_homeassistant_custom_component.common import async_mock_service

TEXT = "input_text.rain"


async def start(ha, text=""):
    ha.step = 60
    ha.sent = async_mock_service(ha.h, "notify", "x")
    await ha.set(TEXT, text)
    await ha.auto(
        "weather-notification.yaml", text_input_entity=TEXT, notify_target="notify.x"
    )


def messages(ha):
    new = [c.data["message"] for c in ha.sent]
    ha.sent.clear()
    return new


async def test_once_per_text(ha):
    await start(ha)
    await ha.set(TEXT, "Rain from 10:00")
    assert ha.sent[0].data == {
        "title": "Niederschlag vorhergesagt",
        "message": "Rain from 10:00",
        "data": {
            "tag": "niederschlag",
            "sticky": False,
            "channel": "wetter",
            "alert_once": True,
        },
    }
    messages(ha)
    await ha.go(3600)
    await ha.set(TEXT, "Rain from 10:00", max=200)
    assert messages(ha) == []
    await ha.set(TEXT, "Rain until 11:00")
    assert messages(ha) == ["Rain until 11:00"]
    await ha.set(TEXT, "")
    assert ha.sent[0].data["data"] == {"tag": "niederschlag"}
    assert messages(ha) == ["clear_notification"]
    await ha.go(3600)
    assert messages(ha) == []


async def test_several_lines(ha):
    await start(ha)
    await ha.set(TEXT, "Rain from 10:00\nSnow from 12:00")
    assert messages(ha) == ["Rain from 10:00\nSnow from 12:00"]


async def test_first_text_of_a_new_helper(ha):
    await start(ha, "unknown")
    await ha.set(TEXT, "Rain")
    assert messages(ha) == ["Rain"]


async def test_helper_gone(ha):
    await start(ha, "Rain")
    await ha.set(TEXT, "unavailable")
    assert messages(ha) == []


async def test_restart(ha):
    ha.booting()
    await start(ha, "Rain")
    await ha.booted()
    await ha.go(600)
    assert messages(ha) == []
