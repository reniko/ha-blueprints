"""Room occupancy, bathroom fan, light and wall switch working together."""

from homeassistant.setup import async_setup_component

BE = "input_boolean.besetzt"
HA = "input_boolean.hand"
VS = "input_boolean.virt"
L = "light.bad"
F = "switch.luft"
LE = "light.ein"
D = "binary_sensor.tuer"
M = "binary_sensor.bew"
W0 = "binary_sensor.w0"
W1 = "binary_sensor.w1"
ME = "binary_sensor.bew_e"
WE = "binary_sensor.we"


async def start(ha, hass):
    ha.step = 5
    for dom in ("light", "switch"):
        for svc, v in (("turn_on", "on"), ("turn_off", "off")):

            async def h(call, v=v):
                e = call.data["entity_id"]
                for x in [e] if isinstance(e, str) else e:
                    hass.states.async_set(x, v)

            hass.services.async_register(dom, svc, h)
    for e in (L, F, LE, M, W0, W1, ME, WE):
        await ha.set(e, "off")
    await ha.set(D, "on")
    for e in ("sensor.lux", "sensor.rate"):
        await ha.set(e, "0")
    await ha.set("sensor.hum", "50")
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(
        hass,
        "input_boolean",
        {"input_boolean": {k: {} for k in ("besetzt", "hand", "virt")}},
    )
    assert await async_setup_component(
        hass,
        "binary_sensor",
        {
            "binary_sensor": [
                {
                    "platform": "group",
                    "name": "bob",
                    "entities": ["binary_sensor.bes", M],
                }
            ]
        },
    )
    assert await async_setup_component(
        hass,
        "template",
        {
            "template": [
                {
                    "binary_sensor": [
                        {
                            "name": "bes",
                            "state": "{{ states('input_boolean.besetzt') }}",
                        }
                    ]
                }
            ]
        },
    )
    await ha.settle()
    assert ha.st("binary_sensor.bob") == "off"
    A = [
        ("room-occupancy", dict(doors=[D], motion=[M], occupied=BE, door_delay=45)),
        (
            "bathroom-fan",
            dict(
                fan=F,
                humidity="sensor.hum",
                humidity_rate="sensor.rate",
                dry=60,
                occupied=BE,
                manual_switch=HA,
            ),
        ),
        (
            "smart-light-bypass",
            dict(
                motion_sensor="binary_sensor.bob",
                target_light=L,
                time_delay_seconds=15,
                illuminance_sensor="sensor.lux",
                illuminance_cutoff=10,
                bypass_switch=W0,
                bypass_auto_off_minutes=15,
            ),
        ),
        ("wall-switch", dict(wall_switch=W1, target_entity=HA, behavior="toggle")),
        ("wall-switch", dict(wall_switch=WE, target_entity=VS, behavior="toggle")),
        (
            "smart-light-bypass",
            dict(
                motion_sensor=ME,
                target_light=LE,
                time_delay_seconds=15,
                illuminance_sensor="sensor.lux",
                illuminance_cutoff=7,
                bypass_switch=VS,
                bypass_auto_off_minutes=5,
            ),
        ),
    ]
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "id": f"a{i}",
                    "alias": f"A{i}",
                    "use_blueprint": {"path": p + ".yaml", "input": x},
                }
                for i, (p, x) in enumerate(A)
            ]
        },
    )
    await ha.settle()
    assert len(hass.states.async_all("automation")) == 6


async def rein(ha):
    await ha.set(M, "on")
    await ha.go(5)
    await ha.set(D, "off")
    await ha.go(50)


async def flip(ha, e):
    await ha.set(e, "off" if ha.st(e) == "on" else "on")
    await ha.go(5)


async def test_besuch(ha, hass):
    await start(ha, hass)
    await rein(ha)
    assert (ha.st(BE), ha.st(L), ha.st(F)) == ("on", "on", "off")
    await ha.go(130)
    assert ha.st(F) == "on"
    await ha.set(M, "off")
    await ha.go(300)
    assert (ha.st(L), ha.st(F)) == ("on", "on")
    await ha.set(D, "on")
    await ha.go(10)
    assert (ha.st(BE), ha.st(L)) == ("off", "on")
    await ha.go(15)
    assert ha.st(L) == "off" and ha.st(F) == "on"
    await ha.go(300)
    assert ha.st(F) == "off"


async def test_lange_still(ha, hass):
    await start(ha, hass)
    await rein(ha)
    await ha.set(M, "off")
    t = 0
    while ha.st(L) == "on" and t < 4000:
        await ha.go(30)
        t += 30
    assert (ha.st(BE), ha.st(F)) == ("off", "on")
    assert 1800 < t < 2400
    await ha.set(M, "on")
    await ha.go(5)
    assert (ha.st(BE), ha.st(L)) == ("on", "on")


async def test_lange_still_mit_wandschalter(ha, hass):
    await start(ha, hass)
    await rein(ha)
    await flip(ha, W0)
    await ha.set(M, "off")
    await ha.go(960)
    assert ha.st(L) == "on"
    await ha.set(D, "on")
    await ha.go(30)
    assert ha.st(L) == "off"


async def test_hand_und_belegung(ha, hass):
    await start(ha, hass)
    await flip(ha, W1)
    assert (ha.st(HA), ha.st(F)) == ("on", "on")
    await rein(ha)
    await ha.go(300)
    assert (ha.st(HA), ha.st(F)) == ("off", "on")
    await flip(ha, W1)
    await flip(ha, W1)
    assert (ha.st(HA), ha.st(F)) == ("off", "on")
    await ha.set(D, "on")
    await ha.set(M, "off")
    await ha.go(320)
    assert ha.st(F) == "off"


async def test_dusche_und_hand(ha, hass):
    await start(ha, hass)
    await ha.set("sensor.rate", "2")
    await ha.go(10)
    await ha.set("sensor.hum", "75")
    await flip(ha, W1)
    await ha.go(320)
    assert (ha.st(HA), ha.st(F)) == ("off", "on")


async def test_direkt(ha, hass):
    await start(ha, hass)
    await ha.set(F, "on")
    await ha.go(7200)
    assert ha.st(F) == "on"
    await ha.set(F, "off")
    await rein(ha)
    await ha.go(130)
    assert ha.st(F) == "on"
    await ha.set(F, "off")
    await ha.go(600)
    assert ha.st(F) == "off"
    await flip(ha, W1)
    assert ha.st(F) == "off"


async def test_eingang(ha, hass):
    await start(ha, hass)
    await flip(ha, WE)
    assert ha.st(LE) == "on"
    await ha.go(310)
    assert (ha.st(LE), ha.st(VS)) == ("off", "off")
    await flip(ha, WE)
    assert ha.st(LE) == "on"
    await ha.set(LE, "off")
    await ha.go(5)
    assert ha.st(VS) == "off"
    await flip(ha, WE)
    assert ha.st(LE) == "on"
    await flip(ha, WE)
    assert ha.st(LE) == "off"
    await ha.set(ME, "on")
    await ha.go(5)
    assert ha.st(LE) == "on"
    await flip(ha, WE)
    assert ha.st(VS) == "on"
    await ha.set(ME, "off")
    await ha.go(60)
    assert ha.st(LE) == "on"
    await ha.go(260)
    assert (ha.st(LE), ha.st(VS)) == ("off", "off")
    await ha.set(ME, "on")
    await ha.go(5)
    await flip(ha, WE)
    await flip(ha, WE)
    assert ha.st(LE) == "on"
    await ha.set(ME, "off")
    await ha.go(20)
    assert ha.st(LE) == "off"


async def test_eingang_dashboard_an(ha, hass):
    await start(ha, hass)
    await ha.set(LE, "on")
    await ha.go(1800)
    assert ha.st(LE) == "on"
    await flip(ha, WE)
    assert ha.st(LE) == "on"
    await flip(ha, WE)
    assert ha.st(LE) == "off"
