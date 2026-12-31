import pytest
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_mock_service

M = "input_text.m"
A, B = "person.a", "person.b"


async def start(
    ha, hass, mem=None, boot=False, a="home", b="not_home", auto=True, **kw
):
    for z, n in (
        ("home", "Zuhause"),
        ("school", "Schule"),
        ("work", "Büro"),
        ("gym", "Halle"),
    ):
        await ha.set("zone." + z, "0", friendly_name=n)
    await ha.set(A, a, friendly_name="Anna")
    await ha.set(B, b, friendly_name="Ben")
    c = {"max": 255}
    if mem is not None:
        c["initial"] = mem
    assert await async_setup_component(hass, "input_text", {"input_text": {"m": c}})
    ha.n = async_mock_service(hass, "notify", "x")
    ha.kw = (
        dict(
            persons=[A, B],
            zones=["zone.home", "zone.school", "zone.work"],
            memory=M,
            notify_services=["notify.x"],
            channel="Orte",
        )
        | kw
    )
    if boot:
        ha.booting()
    await ha.auto("zone-notification.yaml", **ha.kw)
    if boot:
        await ha.booted()
    elif auto:
        hass.bus.async_fire("automation_reloaded")
        await ha.go(130)


def msgs(ha):
    return [(c.data["title"], c.data["message"]) for c in ha.n]


async def test_first_silent_then_leave_arrive(ha, hass):
    await start(ha, hass)
    assert msgs(ha) == [] and len(ha.st(M)) == 19
    await ha.set(A, "not_home")
    await ha.go(110)
    assert msgs(ha) == []
    await ha.go(20)
    assert msgs(ha) == [("Anna", "Verlässt Zuhause")]
    await ha.set(A, "Schule")
    await ha.go(130)
    assert msgs(ha)[1:] == [("Anna", "Betritt Schule")]
    d = ha.n[1].data["data"]
    assert d["channel"] == "Orte" and d["tag"] == ha.n[0].data["data"]["tag"]


async def test_direct(ha, hass):
    await start(ha, hass)
    await ha.set(A, "not_home")
    await ha.go(60)
    await ha.set(A, "Büro")
    await ha.go(130)
    assert msgs(ha) == [("Anna", "Zuhause → Büro")]


async def test_jump(ha, hass):
    await start(ha, hass)
    await ha.set(A, "not_home")
    await ha.go(60)
    await ha.set(A, "home")
    await ha.go(300)
    assert msgs(ha) == []


@pytest.mark.parametrize("u", ["unknown", "unavailable"])
async def test_unknown(ha, hass, u):
    await start(ha, hass)
    await ha.set(A, u)
    await ha.go(600)
    await ha.set(A, "home")
    await ha.go(300)
    assert msgs(ha) == []
    await ha.set(A, u)
    await ha.go(300)
    await ha.set(A, "Schule")
    await ha.go(130)
    assert msgs(ha) == [("Anna", "Zuhause → Schule")]


async def test_other_zone_is_away(ha, hass):
    await start(ha, hass)
    await ha.set(A, "Halle")
    await ha.go(130)
    assert msgs(ha) == [("Anna", "Verlässt Zuhause")]
    await ha.set(A, "not_home")
    await ha.go(300)
    assert len(ha.n) == 1


async def test_all_zones(ha, hass):
    await start(ha, hass, zones=[])
    await ha.set(A, "Halle")
    await ha.go(130)
    assert msgs(ha) == [("Anna", "Zuhause → Halle")]


async def test_two_at_once(ha, hass):
    await start(ha, hass)
    await ha.set(A, "Schule")
    await ha.set(B, "home")
    await ha.go(300)
    assert sorted(msgs(ha)) == [
        ("Anna", "Zuhause → Schule"),
        ("Ben", "Betritt Zuhause"),
    ]
    assert ha.n[0].data["data"]["tag"] != ha.n[1].data["data"]["tag"]


async def test_keep_all(ha, hass):
    await start(ha, hass, replace=False)
    await ha.set(A, "not_home")
    await ha.go(130)
    assert len(ha.n) == 1 and "tag" not in ha.n[0].data["data"]


async def test_reload_reports_pending(ha, hass):
    await start(ha, hass)
    await ha.set(A, "not_home")
    await ha.go(60)
    ha_cfg = {
        "automation": [
            {
                "id": "x",
                "alias": "X",
                "use_blueprint": {"path": "zone-notification.yaml", "input": ha.kw},
            }
        ]
    }
    from unittest.mock import patch

    with patch(
        "homeassistant.config.load_yaml_config_file", autospec=True, return_value=ha_cfg
    ):
        await hass.services.async_call("automation", "reload", blocking=True)
    await ha.go(300)
    assert msgs(ha) == [("Anna", "Verlässt Zuhause")]


async def test_ha_start(ha, hass):
    import hashlib

    h = lambda s: hashlib.md5(s.encode()).hexdigest()[:4]
    mem = f"{h(A)}:{h('zone.home')} {h(B)}:0000"
    await start(ha, hass, mem=mem, boot=True, a="not_home")
    await ha.go(300)
    assert msgs(ha) == [] and ha.st(M) == f"{h(A)}:0000 {h(B)}:0000"
    await ha.set(A, "home")
    await ha.go(130)
    assert msgs(ha) == [("Anna", "Betritt Zuhause")]


async def test_zero_wait_and_errors(ha, hass, caplog):
    from homeassistant.exceptions import HomeAssistantError

    async def bad(call):
        raise HomeAssistantError("kaputt")

    hass.services.async_register("notify", "bad", bad)
    await start(
        ha,
        hass,
        duration={"hours": 0, "minutes": 0, "seconds": 0},
        notify_services=["notify.bad", "notify.x"],
    )
    await ha.set(A, "not_home")
    await ha.go(10)
    assert msgs(ha) == [("Anna", "Verlässt Zuhause")]


async def test_memory_gone(ha, hass):
    await start(ha, hass)
    await ha.set(M, "unavailable")
    await ha.set(A, "not_home")
    await ha.go(300)
    assert msgs(ha) == []


async def test_25_persons(ha, hass):
    ps = [f"person.p{i}" for i in range(25)]
    for p in ps:
        await ha.set(p, "home", friendly_name=p)
    await start(ha, hass, persons=ps)
    assert len(ha.st(M)) == 249
    for p in ps:
        await ha.set(p, "not_home")
    await ha.go(300)
    assert len(ha.n) == 25


async def test_arrive_at_once(ha, hass):
    await start(ha, hass)
    await ha.set(B, "home")
    await ha.go(5)
    assert msgs(ha) == [("Ben", "Betritt Zuhause")]
    await ha.set(A, "Schule")
    await ha.go(5)
    assert msgs(ha)[1:] == [("Anna", "Zuhause → Schule")]
    await ha.set(A, "not_home")
    await ha.go(115)
    assert len(ha.n) == 2
    await ha.go(10)
    assert msgs(ha)[2:] == [("Anna", "Verlässt Schule")]


async def test_jump_out_stays_silent_when_arriving_at_once(ha, hass):
    await start(ha, hass)
    for _ in range(3):
        await ha.set(A, "not_home")
        await ha.go(100)
        await ha.set(A, "home")
        await ha.go(100)
    assert msgs(ha) == []


async def test_passing_by(ha, hass):
    await start(ha, hass, arrive_duration={"hours": 0, "minutes": 1, "seconds": 0})
    await ha.set(B, "Schule")
    await ha.go(40)
    await ha.set(B, "not_home")
    await ha.go(300)
    assert msgs(ha) == []
    await ha.set(B, "Schule")
    await ha.go(65)
    assert msgs(ha) == [("Ben", "Betritt Schule")]


async def test_arriving_waits_longer_than_leaving(ha, hass):
    await start(
        ha, hass, arrive_duration={"hours": 0, "minutes": 5, "seconds": 0}, auto=False
    )
    hass.bus.async_fire("automation_reloaded")
    await ha.go(310)
    await ha.set(A, "Schule")
    await ha.go(280)
    assert msgs(ha) == []
    await ha.go(30)
    assert msgs(ha) == [("Anna", "Zuhause → Schule")]


async def test_own_texts(ha, hass):
    await start(
        ha,
        hass,
        title="Family",
        text_arrive="{{ person }} arrived at {{ zone }}",
        text_leave="{{ person }} left {{ zone }}",
        text_change="{{ person }}: {{ from_zone }} to {{ zone }}",
    )
    await ha.set(B, "home")
    await ha.go(5)
    await ha.set(A, "Schule")
    await ha.go(5)
    await ha.set(B, "not_home")
    await ha.go(130)
    assert msgs(ha) == [
        ("Family", "Ben arrived at Zuhause"),
        ("Family", "Anna: Zuhause to Schule"),
        ("Family", "Ben left Zuhause"),
    ]
