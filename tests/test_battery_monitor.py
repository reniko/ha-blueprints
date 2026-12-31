import pytest
from homeassistant.setup import async_setup_component as setup
from homeassistant.helpers import (
    label_registry as lr,
    entity_registry as er,
    device_registry as dr,
)
from pytest_homeassistant_custom_component.common import (
    async_mock_service,
    MockConfigEntry,
)

P = dict(device_class="battery", unit_of_measurement="%")
MEM = "input_text.m"


@pytest.fixture
async def b(ha):
    ha.step = 600
    assert await setup(ha.h, "input_text", {"input_text": {"m": {"max": 255}}})
    ha.n = async_mock_service(ha.h, "notify", "x")

    async def bat(e, v, **a):
        await ha.set("sensor." + e, v, friendly_name=e, **{**P, **a})

    ha.bat = bat
    lab = lr.async_get(ha.h).async_create("keine Batterie")
    ha.lab = lab.label_id
    await ha.auto(
        "battery-monitor.yaml",
        memory=MEM,
        exclude_label=[ha.lab],
        notify_services=["notify.x"],
    )

    async def tag():
        ha.n.clear()
        await ha.go(86400)
        return [c.data for c in ha.n]

    ha.tag = tag
    return ha


async def test_nur_neue_und_sonntag(b):
    await b.bat("A", "15")
    await b.bat("C", "80")
    r = await b.tag()
    assert (
        len(r) == 1
        and r[0]["message"] == "A: 15 %"
        and r[0]["title"] == "Batterie prüfen"
    )
    assert await b.tag() == []
    await b.bat("C", "20.4")
    assert await b.tag() == []
    await b.bat("C", "20")
    r = await b.tag()
    assert (
        r[0]["message"] == "Neu:\nC: 20 %\nNoch offen:\nA: 15 %"
        and r[0]["title"] == "2 Batterien prüfen"
    )
    r = await b.tag()
    assert r[0]["message"] == "A: 15 %\nC: 20 %"
    assert await b.tag() == []


async def test_schwankung_und_behoben(b):
    await b.bat("A", "20")
    assert len(await b.tag()) == 1
    await b.bat("A", "24")
    assert await b.tag() == []
    await b.bat("A", "19")
    assert await b.tag() == []
    await b.bat("A", "100")
    r = await b.tag()
    assert r[0]["message"] == "clear_notification" and b.st(MEM) == ""
    await b.bat("A", "10")
    r = await b.tag()
    assert r[0]["message"] == "A: 10 %"


async def test_ausfall(b):
    await b.bat("A", "unavailable")
    assert await b.tag() == []
    r = await b.tag()
    assert r[0]["message"] == "A: keine Daten"


async def test_gemeldet_dann_kurz_weg(b):
    await b.bat("A", "10")
    await b.tag()
    await b.go(9 * 3600)
    await b.bat("A", "unavailable")
    assert await b.tag() == []
    assert b.st(MEM)


async def test_ausnahmen_und_fremde(b):
    e = MockConfigEntry()
    e.add_to_hass(b.h)
    d = dr.async_get(b.h).async_get_or_create(
        config_entry_id=e.entry_id, identifiers={("q", "1")}
    )
    dr.async_get(b.h).async_update_device(d.id, labels={b.lab})
    r = er.async_get(b.h)
    x = r.async_get_or_create(
        "sensor", "q", "1", suggested_object_id="tel", device_id=d.id
    )
    y = r.async_get_or_create("sensor", "q", "2", suggested_object_id="sauger")
    r.async_update_entity(y.entity_id, labels={b.lab})
    await b.bat("tel", "5")
    await b.bat("sauger", "5")
    await b.set("sensor.volt", "3", device_class="voltage", unit_of_measurement="V")
    await b.set("sensor.ohne", "3")
    await b.bat("status", "leer")
    assert await b.tag() == []


async def test_binaer_und_doppelt(b):
    e = MockConfigEntry()
    e.add_to_hass(b.h)
    d = dr.async_get(b.h).async_get_or_create(
        config_entry_id=e.entry_id, identifiers={("q", "1")}
    )
    r = er.async_get(b.h)
    r.async_get_or_create(
        "sensor", "q", "1", suggested_object_id="schloss", device_id=d.id
    )
    r.async_get_or_create(
        "binary_sensor", "q", "2", suggested_object_id="schloss", device_id=d.id
    )
    await b.bat("schloss", "12")
    await b.set(
        "binary_sensor.schloss", "on", device_class="battery", friendly_name="S2"
    )
    await b.set(
        "binary_sensor.w", "on", device_class="battery", friendly_name='O\'Wetter, "x"'
    )
    await b.set("binary_sensor.ok", "off", device_class="battery")
    r = await b.tag()
    assert r[0]["message"] == 'O\'Wetter, "x": schwach\nschloss: 12 %'


async def test_von_hand(b):
    await b.bat("A", "10")
    await b.tag()
    b.n.clear()
    await b.call("automation", "trigger", "automation.x")
    assert b.n[0].data["message"] == "A: 10 %"


async def test_viele(b):
    for i in range(40):
        await b.bat(f"n{i}", "5")
    assert len(await b.tag()) == 1
    assert len(b.st(MEM).split()) == 36
