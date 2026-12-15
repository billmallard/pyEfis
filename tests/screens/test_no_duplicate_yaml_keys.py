"""
No shipped config file repeats a key in one mapping (AER-7818, BACKLOG BRF4).

PyYAML keeps the last of two equal keys and drops the first without a
word. EMS, EMS left-buttons and EMS portrait each declared ``gap`` and
``instruments`` twice in the Temps group, so the loader silently threw one
pair away. The dropped pair happened to be empty, but the next one may not
be, and nothing would say so.

This loads every YAML file shipped under ``src/pyefis/config`` (screens,
includes, buttons, preferences) with a loader that refuses a repeated key,
so the first duplicate fails here instead of vanishing on the glass.
"""
import glob
import os

import pytest
import yaml

CONFIG_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "src", "pyefis", "config"
)


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(loader, node, deep=False):
    loader.flatten_mapping(node)
    seen = {}
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"duplicate key {key!r} (first at line {seen[key] + 1})",
                key_node.start_mark,
            )
        seen[key] = key_node.start_mark.line
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _shipped_yaml_files():
    files = []
    for pattern in ("*.yaml", "*.yaml.*"):
        files += glob.glob(os.path.join(CONFIG_DIR, "**", pattern), recursive=True)
    return sorted(set(files))


SHIPPED = _shipped_yaml_files()


def test_finds_the_shipped_screens():
    names = {os.path.relpath(f, CONFIG_DIR) for f in SHIPPED}
    for screen in ("ems.yaml", "ems-left-buttons.yaml", "ems-portrait.yaml"):
        assert os.path.join("screens", screen) in names


def test_loader_refuses_a_duplicate_key():
    with pytest.raises(yaml.constructor.ConstructorError, match="duplicate key 'gap'"):
        yaml.load("gap: 0\ninstruments:\ngap: 0\n", Loader=_UniqueKeyLoader)


@pytest.mark.parametrize(
    "path", SHIPPED, ids=[os.path.relpath(f, CONFIG_DIR) for f in SHIPPED]
)
def test_shipped_config_has_no_duplicate_keys(path):
    with open(path) as f:
        yaml.load(f, Loader=_UniqueKeyLoader)
