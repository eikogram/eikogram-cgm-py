"""The ISO/IEC 8632-1 element inventory: spec_for, name_for and INVENTORY."""

from __future__ import annotations

import pytest

import eikogram_cgm

from cgm_builder import element, string

VALID_KINDS = {
    "circle",
    "coding_announcer",
    "colour",
    "colour_index",
    "edge_size",
    "ellipse",
    "empty",
    "enum",
    "extent",
    "font_list",
    "index",
    "line_size",
    "marker_size",
    "point_list",
    "precision",
    "raw",
    "real",
    "real_precision",
    "restricted_text",
    "scaling_mode",
    "string",
    "text",
    "vdc",
    "vdc_type",
    "version",
}

VALID_VOCABULARIES = {
    "coding_announcers",
    "colour_selection_modes",
    "interior_styles",
    "on_off",
    "scaling_modes",
    "specification_modes",
    "text_paths",
    "text_precisions",
    "vdc_types",
}


def test_inventory_basics():
    inventory = eikogram_cgm.INVENTORY
    assert isinstance(inventory, tuple)
    assert len(inventory) == 116
    assert all(isinstance(spec, eikogram_cgm.ElementSpec) for spec in inventory)
    first = inventory[0]
    assert (first.class_, first.id) == (0, 0)
    assert first.name == "NO-OP"
    assert first.kind == "raw"
    assert first.vocabulary is None
    second = inventory[1]
    assert (second.class_, second.id) == (0, 1)
    assert second.name == "BEGIN METAFILE"
    assert second.kind == "string"
    order = [(spec.class_, spec.id) for spec in inventory]
    assert order == sorted(order)
    assert len(set(order)) == len(order)


def test_inventory_kinds_and_vocabularies_are_known_strings():
    for spec in eikogram_cgm.INVENTORY:
        assert spec.kind in VALID_KINDS
        assert spec.vocabulary is None or spec.vocabulary in VALID_VOCABULARIES
        assert 0 <= spec.class_ <= 7
        assert 0 <= spec.id <= 127
        assert spec.name


def test_spec_for():
    spec = eikogram_cgm.spec_for(0, 1)
    assert isinstance(spec, eikogram_cgm.ElementSpec)
    assert spec.class_ == 0
    assert spec.id == 1
    assert spec.name == "BEGIN METAFILE"
    assert spec.kind == "string"
    assert spec.vocabulary is None
    assert repr(spec) == (
        "ElementSpec(class_=0, id=1, name='BEGIN METAFILE', kind='string', "
        "vocabulary=None)"
    )
    assert eikogram_cgm.spec_for(7, 99) is None


def test_spec_for_vocabularies():
    vdc_type = eikogram_cgm.spec_for(1, 3)
    assert vdc_type.name == "VDC TYPE"
    assert vdc_type.kind == "vdc_type"
    assert vdc_type.vocabulary == "vdc_types"
    interior = eikogram_cgm.spec_for(5, 22)
    assert interior.name == "INTERIOR STYLE"
    assert interior.kind == "enum"
    assert interior.vocabulary == "interior_styles"
    colour_mode = eikogram_cgm.spec_for(2, 2)
    assert colour_mode.name == "COLOUR SELECTION MODE"
    assert colour_mode.vocabulary == "colour_selection_modes"


def test_name_for():
    assert eikogram_cgm.name_for(0, 1) == "BEGIN METAFILE"
    assert eikogram_cgm.name_for(4, 1) == "POLYLINE"
    assert eikogram_cgm.name_for(0, 0) == "NO-OP"
    assert eikogram_cgm.name_for(7, 99) is None


def test_spec_for_agrees_with_inventory():
    by_key = {
        (spec.class_, spec.id): spec for spec in eikogram_cgm.INVENTORY
    }
    for (class_, id), spec in by_key.items():
        assert eikogram_cgm.spec_for(class_, id) == spec
    assert eikogram_cgm.spec_for(15, 15) is None


def test_element_spec_is_immutable():
    spec = eikogram_cgm.spec_for(0, 1)
    with pytest.raises(AttributeError):
        spec.name = "renamed"


def test_elements_carry_catalogue_names():
    document = eikogram_cgm.parse(element(0, 1, string("x")) + element(0, 2))
    assert [item.name for item in document.elements] == [
        "BEGIN METAFILE",
        "END METAFILE",
    ]
    assert [item.class_name for item in document.elements] == [
        "Delimiter",
        "Delimiter",
    ]
