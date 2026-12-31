"""Checks that apply to every blueprint in this repository."""

import pathlib
import re

import pytest
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.util.yaml import load_yaml_dict

FILES = sorted(pathlib.Path(__file__).parent.parent.glob("*.yaml"))


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_blueprint(file):
    blueprint = Blueprint(
        load_yaml_dict(str(file)),
        path=file.name,
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    assert re.search(r"[^ ] \(v\d+\.\d+\.\d+\)$", blueprint.name)
