# Home Assistant blueprints

What a blueprint does and what it needs is in its description. The tests run
them in a simulated Home Assistant: `pip install -r tests/requirements.txt`,
then `python -m pytest`.

## Climate control: what happens when

The numbers are the defaults. The first line that fits counts.

| Inside | Outside | PV energy to spare | Mode |
|---|---|---|---|
| unknown | | | off |
| up to 10 °C | from 18 °C | | ventilate |
| up to 10 °C | | | heat |
| from 30 °C | up to 28 °C | | ventilate |
| from 30 °C | | | cool |
| below 18 °C | more than 2 K warmer than inside | | ventilate |
| below 18 °C | | yes | heat |
| above 28 °C | more than 2 K cooler than inside | | ventilate |
| above 28 °C | | yes | cool |
| 18 to 28 °C, above 20 °C, and the forecast is 28 °C or more | | yes | cool |
| 18 to 28 °C, below 26 °C, and the forecast is 18 °C or less | | yes | heat |
| anything else | | | off |

If a device cannot do what is needed, cooling becomes ventilation, and
everything else becomes off.
