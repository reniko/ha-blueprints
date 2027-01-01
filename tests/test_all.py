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


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_groups_of_inputs(file):
    sections = {
        key: value
        for key, value in load_yaml_dict(str(file))["blueprint"]["input"].items()
        if "input" in value
    }
    # Home Assistant does not collapse a group with an input that is needed
    for key, section in sections.items():
        if section.get("collapsed"):
            needed = [k for k, v in section["input"].items() if "default" not in v]
            assert not needed, f"{key}: {needed}"
    if "texts" in sections:
        assert sections["texts"].get("collapsed")
        assert list(sections)[-1] == "texts"


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_texts_are_in_their_group(file):
    for key, value in load_yaml_dict(str(file))["blueprint"]["input"].items():
        if key == "texts":
            continue
        for name, item in value.get("input", {key: value}).items():
            if re.search(r"(^|_)(title|message|text)(_|$)", name):
                assert "default" not in item, f"{name} belongs to the group texts"
