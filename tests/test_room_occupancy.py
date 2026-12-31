import pytest
from homeassistant.setup import async_setup_component as setup

O = "input_boolean.o"
D = "binary_sensor.d"
D2 = "binary_sensor.d2"
M = "binary_sensor.m"
M2 = "binary_sensor.m2"


async def mk(ha, doors=(D,), motion=(M,), init="off", door="off", boot=False, **k):
    if boot:
        ha.booting()
    assert await setup(
        ha.h, "input_boolean", {"input_boolean": {"o": {"initial": init == "on"}}}
    )
    for x in doors:
        await ha.set(x, door)
    for x in motion:
        await ha.set(x, "off")
    await ha.auto(
        "room-occupancy.yaml", doors=list(doors), motion=list(motion), occupied=O, **k
    )
    await (ha.booted() if boot else ha.go(60))
    return ha


async def test_neue_bewegung(ha):
    await mk(ha)
    await ha.set(M, "on")
    assert ha.st(O) == "on"
    await ha.set(M, "off")
    await ha.go(7200)
    assert ha.st(O) == "on"
    await ha.set(D, "on")
    assert ha.st(O) == "off"


async def test_tuer_offen_nichts(ha):
    await mk(ha, door="on")
    await ha.set(M, "on")
    assert ha.st(O) == "off"


async def test_reingehen(ha):
    await mk(ha, door="on")
    await ha.set(M, "on")
    await ha.set(D, "off")
    await ha.go(40)
    assert ha.st(O) == "off"
    await ha.go(10)
    assert ha.st(O) == "on"


async def test_rausgehen_melder_32s(ha):
    await mk(ha)
    await ha.set(M, "on")
    await ha.set(D, "on")
    await ha.set(D, "off")
    await ha.go(32)
    await ha.set(M, "off")
    await ha.go(120)
    assert ha.st(O) == "off"


async def test_melder_zurueck_ist_keine_bewegung(ha):
    await mk(ha)
    await ha.set(M, "unavailable")
    await ha.set(M, "on")
    assert ha.st(O) == "off"


async def test_zwei_tueren(ha):
    await mk(ha, doors=(D, D2))
    await ha.set(D2, "on")
    await ha.set(M, "on")
    assert ha.st(O) == "off"
    await ha.set(D, "on")
    await ha.set(D, "off")
    await ha.go(30)
    await ha.set(D2, "off")
    await ha.go(20)
    assert ha.st(O) == "off"
    await ha.go(30)
    assert ha.st(O) == "on"
    await ha.set(D, "on")
    assert ha.st(O) == "off"


async def test_max_ruhe(ha):
    ha.step = 30
    await mk(ha, motion=(M, M2), max_quiet=30)
    await ha.set(M, "on")
    await ha.set(M2, "on")
    await ha.set(M, "off")
    await ha.go(1200)
    await ha.set(M2, "off")
    await ha.go(1500)
    assert ha.st(O) == "on"
    await ha.go(330)
    assert ha.st(O) == "off"


async def test_start_offen(ha):
    await mk(ha, init="on", boot=True, door="on")
    assert ha.st(O) == "off"


async def test_start_zu_bleibt(ha):
    await mk(ha, init="on", boot=True)
    await ha.go(7200)
    assert ha.st(O) == "on"


async def test_start_zu_mit_max(ha):
    ha.step = 30
    await mk(ha, init="on", boot=True, max_quiet=30)
    await ha.set(M, "on")
    await ha.set(M, "off")
    await ha.go(1500)
    assert ha.st(O) == "on"
    await ha.go(330)
    assert ha.st(O) == "off"


async def test_start_zu_mit_max_ohne_bewegung(ha):
    ha.step = 30
    await mk(ha, init="on", boot=True, max_quiet=30)
    await ha.go(1750)
    assert ha.st(O) == "on"
    await ha.go(100)
    assert ha.st(O) == "off"
