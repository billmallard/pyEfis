#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""Tests for the config-editor instrument schema exporter."""

import json
import re
import subprocess

from pyefis.editor import schema as eschema
from pyefis.screens import screenbuilder_factory as factory


def test_every_factory_type_is_in_schema():
    """The schema must describe exactly the instrument types the screen
    builder can create -- no missing types, no invented ones."""
    s = eschema.build_schema()
    assert set(s["instruments"]) == set(factory.INSTRUMENT_FACTORIES)


def test_curated_metadata_keys_are_real_types():
    """Curated metadata can only reference real instrument types, so the
    curation can't drift away from the registry."""
    real = set(factory.INSTRUMENT_FACTORIES)
    for name, mapping in (
        ("_CATEGORIES", eschema._CATEGORIES),
        ("_LABELS", eschema._LABELS),
        ("_REQUIRED_OPTIONS", eschema._REQUIRED_OPTIONS),
        ("_OPTIONS", eschema._OPTIONS),
    ):
        unknown = set(mapping) - real
        assert not unknown, f"{name} references unknown types: {unknown}"
    for name, members in (
        ("_NOT_OFFSCREEN_RENDERABLE", eschema._NOT_OFFSCREEN_RENDERABLE),
        ("_SVS_CAPABLE", eschema._SVS_CAPABLE),
        ("_KEEP_ASPECT", eschema._KEEP_ASPECT),
    ):
        unknown = members - real
        assert not unknown, f"{name} references unknown types: {unknown}"


def test_dbkeys_come_from_registry():
    """Default FIX dbkeys mirror INSTRUMENT_DEFAULTS."""
    s = eschema.build_schema()
    assert s["instruments"]["airspeed_tape"]["dbkeys"] == ["IAS"]
    assert s["instruments"]["horizontal_situation_indicator"]["dbkeys"] == [
        "COURSE", "CDI", "GSI", "HEAD", "BRG1", "BRG2", "BRG1SRC", "BRG2SRC"]
    # A type with no declared defaults gets an empty list, never missing.
    assert s["instruments"]["static_text"]["dbkeys"] == []


def test_every_option_has_help():
    """Every editable option carries help text, which the editor renders as a
    tooltip (the configurator's optionField info icon). Enforced so tooltip
    coverage cannot regress when an instrument gains an option."""
    s = eschema.build_schema()
    missing = [(t, name) for t, e in s["instruments"].items()
               for name, opt in e.get("options", {}).items()
               if not opt.get("help")]
    assert missing == [], f"options without help=: {missing}"


def test_default_options_are_typed():
    """Migrated instruments expose typed default options sourced from their
    record. heading_display moved off the legacy INSTRUMENT_DEFAULT_OPTIONS: its
    no-op font_size option is gone, replaced by a background-opacity control."""
    s = eschema.build_schema()
    opt = s["instruments"]["heading_display"]["default_options"]
    assert opt == {
        "fg_color": {"type": "color", "default": "#ffffff"},
        "bg_color": {"type": "color", "default": "#000000"},
        "bg_opacity": {"type": "integer", "default": 100},
    }
    assert "font_size" not in opt


def test_gl_types_flagged_not_offscreen_renderable():
    """SVS/compositor widgets are flagged so the render service placeholders
    them instead of hanging the offscreen platform."""
    s = eschema.build_schema()
    assert s["instruments"]["virtual_vfr"]["offscreen_renderable"] is False
    assert s["instruments"]["weston"]["offscreen_renderable"] is False
    # A plain QPainter widget renders offscreen fine.
    assert s["instruments"]["airspeed_tape"]["offscreen_renderable"] is True


def test_required_options_present():
    s = eschema.build_schema()
    # The button is now defined inline (its fields ARE the options); dbkey is the
    # one that must be set (the configurator auto-allocates a TSBTN key). The
    # legacy external 'config' path is optional, for hand-authored panels.
    assert s["instruments"]["button"]["required_options"] == ["dbkey"]
    assert s["instruments"]["static_text"]["required_options"] == ["text"]


def test_options_are_well_formed():
    """The curated per-type options drive the editor properties panel."""
    s = eschema.build_schema()
    # numeric_display keeps an editable dbkey (airspeed_tape no longer exposes
    # one -- hard-wired to IAS). The dbkey is a FIX key, exported as the
    # "fixkey" field type so the editor renders its type-ahead key picker.
    asi = s["instruments"]["numeric_display"]["options"]
    assert asi["dbkey"]["type"] == "fixkey"
    align = s["instruments"]["static_text"]["options"]["alignment"]
    assert align["type"] == "enum" and "AlignLeft" in align["enum"]
    color = s["instruments"]["heading_display"]["options"]["fg_color"]
    assert color["type"] == "color"
    # every option carries a type
    for inst in s["instruments"].values():
        for spec in inst["options"].values():
            assert "type" in spec


def test_containers_are_well_formed():
    """Category-4 container slots (a property whose value is a subtree, not a
    leaf -- e.g. tab_section's `tabs`) carry a name + label, and every entry
    has the key even when empty, matching the uniform-shape rule the other
    three categories follow."""
    s = eschema.build_schema()
    for t, entry in s["instruments"].items():
        assert "containers" in entry, f"{t}: missing 'containers' key"
        for slot in entry["containers"]:
            assert slot.get("name"), f"{t}: container slot missing name"
            assert slot.get("label"), f"{t}: container slot missing label"
    tabs = s["instruments"]["tab_section"]["containers"]
    assert [c["name"] for c in tabs] == ["tabs"]


def test_schema_is_json_serialisable():
    text = eschema.to_json()
    reparsed = json.loads(text)
    assert reparsed["schema_version"] == eschema.SCHEMA_VERSION
    assert "instruments" in reparsed
    assert reparsed["instruments"]  # non-empty


def test_action_catalogue_is_well_formed():
    """The Button action catalogue drives the configurator's action picker
    (soft-controls Phase B). Every entry is complete and its arg.kind is one the
    editor knows how to render."""
    s = eschema.build_schema()
    actions = s["actions"]
    assert actions, "empty action catalogue"
    KINDS = {"none", "fixkey", "fixkey_number", "fixkey_fixkey",
             "screen", "color", "text", "string", "raw"}
    verbs = [a["verb"] for a in actions]
    assert len(verbs) == len(set(verbs)), "duplicate verbs"
    for a in actions:
        for f in ("verb", "label", "group", "arg", "help"):
            assert a.get(f), f"action {a.get('verb')!r} missing {f}"
        assert a["arg"]["kind"] in KINDS, \
            f"action {a['verb']!r}: unknown arg kind {a['arg'].get('kind')!r}"


def test_a_bindable_step_names_a_verb_in_the_catalogue():
    """MAPNM1 (AER-6954): MAPRANGE is the map's range in NM, so a control
    the configurator binds to it must step the map's ladder, not add 1 NM.
    The record says which action does that, and the action must exist both
    in the catalogue and in pyEfis's own action map."""
    from pyefis.hmi.actionclass import ActionClass
    s = eschema.build_schema()
    verbs = {a["verb"] for a in s["actions"]}
    steps = {}
    for itype, entry in s["instruments"].items():
        for name, field in entry.get("options", {}).items():
            b = field.get("bindable") or {}
            if b.get("step"):
                steps[(itype, name)] = b
    assert steps[("moving_map", "range_nm")] == {
        "semantics": "scalar", "key_option": "range_key", "step": "step value"}
    for b in steps.values():
        assert b["step"] in verbs
        assert ActionClass().findAction(b["step"]) is not None


def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True,
                   capture_output=True, text=True)


def _checkout(root):
    """A throwaway git checkout laid out like pyEfis, one commit deep."""
    mod = root / "src" / "pyefis" / "editor" / "schema.py"
    mod.parent.mkdir(parents=True)
    mod.write_text("# stand-in\n")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    return mod, sha


def test_schema_stamps_the_commit_it_was_built_from(tmp_path):
    """INS4: schema.json names the pyEfis commit it describes (the editor's
    header tooltip). A clean checkout is stamped with HEAD's full SHA, and
    untracked build output does not change that."""
    mod, sha = _checkout(tmp_path)
    assert re.fullmatch(r"[0-9a-f]{40}", sha)
    assert eschema._build_commit(mod) == sha
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "schema.json").write_text("{}")
    assert eschema._build_commit(mod) == sha


def test_schema_is_not_stamped_from_a_tree_that_is_not_the_commit(tmp_path):
    """A tracked change means the tree is not HEAD: no stamp rather than a
    wrong one. Neither is a module outside a checkout, or one sitting inside
    some other repository."""
    mod, _ = _checkout(tmp_path / "repo")
    mod.write_text("# edited\n")
    assert eschema._build_commit(mod) is None

    loose = tmp_path / "loose" / "schema.py"
    loose.parent.mkdir()
    loose.write_text("")
    assert eschema._build_commit(loose) is None

    other, _ = _checkout(tmp_path / "other")
    vendored = other.parent / "site" / "schema.py"
    vendored.parent.mkdir()
    vendored.write_text("")
    _git(tmp_path / "other", "add", "-A")
    _git(tmp_path / "other", "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-qm", "v")
    assert eschema._build_commit(vendored) is None


def test_build_schema_carries_the_stamp_only_when_there_is_one(monkeypatch):
    monkeypatch.setattr(eschema, "_build_commit", lambda: "a" * 40)
    assert eschema.build_schema()["pyefis_commit"] == "a" * 40
    monkeypatch.setattr(eschema, "_build_commit", lambda: None)
    assert "pyefis_commit" not in eschema.build_schema()


def test_common_font_default_is_the_screen_builders(qtbot):
    """INS4: common_options.font_family is the font an instrument draws in when
    its config names none. The screen builder hands every factory that font,
    so a widget's own constructor default is never reached: value_text's says
    Open Sans and still draws DejaVu Sans Condensed. No type needs a per-type
    font_family default while this holds."""
    from PyQt6.QtWidgets import QWidget
    from pyefis.screens import screenbuilder_preferences as prefs

    common = eschema.build_schema()["common_options"]["font_family"]["default"]
    cfg = {"type": "value_text", "options": {"dbkey": "IAS"}}
    font_percent, font_family = prefs.apply_preferences(cfg, {})
    assert font_family == common
    parent = QWidget()
    qtbot.addWidget(parent)
    widget = factory.REGISTRY["value_text"].builder(
        parent, cfg, font_percent=font_percent, font_family=font_family)
    assert widget.font_family == common
    assert not any("font_family" in meta["options"]
                   for meta in eschema.build_schema()["instruments"].values())
