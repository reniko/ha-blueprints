"""Let's Encrypt renewal: every step can fail, and the message says which."""

from datetime import timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

CERT = "sensor.certificate"


async def start(ha, freezer, days=20, after=89, broken=(), **inputs):
    """The certificate is valid for `days`, and for `after` once it is renewed."""
    ha.step = 30
    freezer.move_to("2026-12-30T01:59:00+01:00")
    ha.did, ha.served = [], days

    def text(value):
        if value is None:
            return "unavailable"
        return (dt_util.utcnow() + timedelta(days=value, hours=12)).isoformat()

    def app(name):
        async def handle(call):
            if name in broken:
                raise HomeAssistantError(name)
            ha.did.append((name, call.data["app"]))
            if name == ("start" if inputs.get("restart_proxy") is False else "restart"):
                ha.served = after

        return handle

    async def update(call):
        ha.did.append(("read", None))
        ha.h.states.async_set(CERT, text(ha.served))

    ha.h.services.async_register("hassio", "app_start", app("start"))
    ha.h.services.async_register("hassio", "app_restart", app("restart"))
    ha.sent = async_mock_service(ha.h, "notify", "x")
    await ha.set(CERT, text(days))

    def message(word):
        return [
            {
                "action": "notify.x",
                "data": {"message": word + ": {{ days_left }}|{{ problem }}"},
            }
        ]

    await ha.auto(
        "letsencrypt-renewal.yaml",
        cert_expiry_sensor=CERT,
        success_action=message("good"),
        failure_action=message("bad"),
        **inputs,
    )
    ha.h.services.async_register("homeassistant", "update_entity", update)
    await ha.go(600)


def sent(ha):
    return [c.data["message"] for c in ha.sent]


async def test_renewed(ha, freezer):
    await start(ha, freezer)
    assert sent(ha) == ["good: 89|"]
    assert ha.did == [
        ("start", "core_letsencrypt"),
        ("restart", "core_nginx_proxy"),
        ("read", None),
    ]


@pytest.mark.parametrize(
    ("days", "acts"), [(30, False), (29, False), (28, True), (-3, True)]
)
async def test_only_when_it_is_time(ha, freezer, days, acts):
    await start(ha, freezer, days)
    assert bool(ha.did) == acts
    assert len(ha.sent) == acts


async def test_let_s_encrypt_does_not_start(ha, freezer):
    await start(ha, freezer, broken=("start",))
    assert sent(ha) == ["bad: 20|Das Let's-Encrypt-Add-on ließ sich nicht starten."]
    assert ha.did == [("read", None)]


async def test_proxy_does_not_restart(ha, freezer):
    await start(ha, freezer, broken=("restart",))
    assert sent(ha) == ["bad: 20|Der Proxy ließ sich nicht neu starten."]


async def test_still_the_old_one(ha, freezer):
    await start(ha, freezer, after=20)
    assert sent(ha) == ["bad: 20|Es wird noch das alte Zertifikat ausgeliefert."]


async def test_not_readable(ha, freezer):
    await start(ha, freezer, after=None)
    assert sent(ha) == ["bad: unbekannt|Das Zertifikat ließ sich nicht abrufen."]


async def test_sensor_without_value_is_checked_and_renewed(ha, freezer):
    await start(ha, freezer, days=None)
    assert sent(ha) == ["good: 89|"]


async def test_without_proxy(ha, freezer):
    await start(ha, freezer, restart_proxy=False)
    assert sent(ha) == ["good: 89|"]
    assert ha.did == [("start", "core_letsencrypt"), ("read", None)]


async def test_again_the_next_day(ha, freezer):
    await start(ha, freezer, broken=("start",))
    await ha.go(86400)
    assert len(ha.sent) == 2
