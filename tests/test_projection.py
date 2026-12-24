"""The Eikogram Drawing Model projection: project, drawing_to_*, losses."""

from __future__ import annotations

import pytest

import eikogram_cgm

from cgm_builder import (
    cat,
    element,
    extent,
    fixed16_16,
    i16s,
    minimal_bytes_with,
    point,
    rgb,
    string,
)


def full_fixture_bytes() -> bytes:
    """Every primitive and attribute the projection understands, one picture."""
    return cat(
        element(0, 1, string("fixture")),  # BEGIN METAFILE
        element(1, 1, i16s(1)),  # METAFILE VERSION 1
        element(1, 10, string("Helvetica")),  # FONT LIST
        element(0, 3, string("Picture")),  # BEGIN PICTURE
        element(2, 2, i16s(1)),  # COLOUR SELECTION MODE direct
        element(2, 6, extent(0, 0, 200, 100)),  # VDC EXTENT
        element(2, 3, i16s(0)),  # LINE WIDTH SPEC MODE absolute
        element(2, 5, i16s(0)),  # EDGE WIDTH SPEC MODE absolute
        element(0, 4),  # BEGIN PICTURE BODY
        # POLYLINE: red, width 3
        element(5, 4, rgb(255, 0, 0)),  # LINE COLOUR
        element(5, 3, i16s(3)),  # LINE WIDTH (absolute VDC 3)
        element(5, 2, i16s(1)),  # LINE TYPE 1
        element(4, 1, cat(point(10, 10), point(50, 10), point(50, 40))),
        # POLYGON: green fill, blue edge, width 2
        element(5, 22, i16s(1)),  # INTERIOR STYLE solid
        element(5, 23, rgb(0, 255, 0)),  # FILL COLOUR
        element(5, 30, i16s(1)),  # EDGE VISIBILITY on
        element(5, 29, rgb(0, 0, 255)),  # EDGE COLOUR
        element(5, 28, i16s(2)),  # EDGE WIDTH
        element(5, 27, i16s(1)),  # EDGE TYPE 1
        element(
            4,
            7,
            cat(point(20, 10), point(60, 10), point(60, 50), point(20, 50)),
        ),
        # RECTANGLE: same area state
        element(4, 11, extent(100, 20, 160, 70)),
        # CIRCLE: centre (100, 50), radius 10
        element(4, 12, cat(point(100, 50), i16s(10))),
        # ELLIPSE: centre (150, 50), conjugate endpoints (170, 50), (150, 60)
        element(4, 17, cat(point(150, 50), point(170, 50), point(150, 60))),
        # TEXT
        element(5, 14, rgb(0, 0, 0)),  # TEXT COLOUR
        element(5, 15, i16s(12)),  # CHARACTER HEIGHT
        element(5, 16, i16s(0, 1, 1, 0)),  # CHARACTER ORIENTATION up, base
        element(5, 18, cat(i16s(1, 4), fixed16_16(0.0), fixed16_16(0.0))),
        element(5, 17, i16s(0)),  # TEXT PATH right
        element(4, 4, cat(point(10, 90), i16s(1), string("hi"))),
        # CLIP RECTANGLE
        element(3, 5, extent(5, 5, 50, 50)),
        # SAVE/RESTORE primitive context with a colour change in between
        element(3, 11),
        element(5, 4, rgb(1, 2, 3)),
        element(3, 12),
        # POLYLINE after restore: the restored line colour is red
        element(4, 1, cat(point(10, 20), point(30, 40))),
        element(0, 5),  # END PICTURE
        element(0, 2),  # END METAFILE
    )


def test_the_full_fixture_projects_to_the_expected_drawing():
    document = eikogram_cgm.parse(full_fixture_bytes())
    projection = eikogram_cgm.project(document)
    assert projection.is_faithful(), str(projection.losses)
    assert projection.losses.entries == []
    assert len(projection.losses) == 0
    assert projection.losses.is_faithful()
    assert str(projection.losses) == "faithful projection"
    assert repr(projection.losses) == "LossReport(faithful)"

    drawing = projection.drawing
    assert isinstance(drawing, eikogram_cgm.Drawing)
    canvas = drawing.canvas
    assert isinstance(canvas, eikogram_cgm.Canvas)
    assert canvas.width == 200.0
    assert canvas.height == 100.0
    assert canvas.scale == 1
    assert canvas.preamble == (0.0, 0.0)
    assert repr(canvas) == "Canvas(width=200.0, height=100.0, scale=1)"
    assert len(drawing) == 10
    assert repr(drawing) == "Drawing(width=200.0, height=100.0, items=10)"
    assert repr(projection) == (
        "Projection(drawing=Drawing(width=200.0, height=100.0, items=10), losses=0)"
    )

    direct = eikogram_cgm.document_to_drawing(document)
    assert isinstance(direct, eikogram_cgm.Drawing)
    assert direct == drawing


def test_the_full_fixture_round_trips_through_drawing_lowering():
    document = eikogram_cgm.parse(full_fixture_bytes())
    drawing = eikogram_cgm.document_to_drawing(document)
    lowered = eikogram_cgm.drawing_to_document(drawing)
    emitted = eikogram_cgm.drawing_to_cgm_bytes(drawing)
    assert lowered.encoding == "binary"
    assert lowered.to_bytes() == emitted
    reparsed = eikogram_cgm.parse(emitted)
    assert reparsed == lowered
    redrawn = eikogram_cgm.document_to_drawing(reparsed)
    assert redrawn == drawing
    assert eikogram_cgm.project(reparsed).is_faithful()


def test_real_vdc_fractional_geometry_round_trips():
    raw = cat(
        element(0, 1, string("real")),
        element(1, 1, i16s(1)),
        element(1, 3, i16s(1)),  # VDC TYPE real
        element(0, 3, string("P")),
        element(2, 2, i16s(1)),  # COLOUR SELECTION MODE direct
        element(
            2,
            6,
            cat(
                fixed16_16(0.0),
                fixed16_16(0.0),
                fixed16_16(10.5),
                fixed16_16(4.25),
            ),
        ),
        element(2, 3, i16s(0)),
        element(2, 5, i16s(0)),
        element(0, 4),
        element(5, 4, rgb(10, 20, 30)),
        element(5, 3, fixed16_16(1.5)),  # absolute width as real VDC
        element(
            4,
            1,
            cat(
                fixed16_16(1.5),
                fixed16_16(1.5),
                fixed16_16(8.25),
                fixed16_16(2.5),
            ),
        ),
        element(0, 5),
        element(0, 2),
    )
    document = eikogram_cgm.parse(raw)
    drawing = eikogram_cgm.document_to_drawing(document)
    assert drawing.canvas.width == 10.5
    assert drawing.canvas.height == 4.25
    lowered = eikogram_cgm.drawing_to_document(drawing)
    redrawn = eikogram_cgm.document_to_drawing(eikogram_cgm.parse(lowered.to_bytes()))
    assert redrawn == drawing


def test_lossy_cgm_content_is_reported_loudly():
    gdp = minimal_bytes_with(element(4, 10, cat(point(1, 2))))
    document = eikogram_cgm.parse(gdp)
    projection = eikogram_cgm.project(document)
    assert not projection.is_faithful()
    assert not projection.losses.is_faithful()
    assert len(projection.losses) >= 1
    entries = projection.losses.entries
    assert any(
        entry.code == "cgm-unsupported-element"
        and "GENERALIZED DRAWING PRIMITIVE" in entry.detail
        for entry in entries
    )
    assert list(projection.losses) == entries
    assert len(projection.drawing) == 0

    with pytest.raises(eikogram_cgm.LossError) as info:
        eikogram_cgm.document_to_drawing(document)
    error = info.value
    assert isinstance(error, eikogram_cgm.CgmError)
    assert isinstance(error, ValueError)
    assert isinstance(error.losses, eikogram_cgm.LossReport)
    assert error.losses == projection.losses
    assert str(error) == str(projection.losses)


def test_indexed_colours_used_by_a_primitive_are_a_loss():
    # Default colour selection mode is indexed; LINE COLOUR carries one octet.
    indexed_polyline = minimal_bytes_with(
        element(0, 3, string("P")),
        element(0, 4),
        element(5, 4, b"\x05"),
        element(4, 1, cat(point(1, 2), point(3, 4))),
        element(0, 5),
    )
    document = eikogram_cgm.parse(indexed_polyline)
    projection = eikogram_cgm.project(document)
    assert any(
        entry.code == "cgm-indexed-colour" and "LINE COLOUR" in entry.detail
        for entry in projection.losses.entries
    )
    with pytest.raises(eikogram_cgm.LossError) as info:
        eikogram_cgm.document_to_drawing(document)
    assert info.value.losses == projection.losses


def test_unknown_and_malformed_elements_are_reported():
    unknown = minimal_bytes_with(element(7, 99, b"\x01\x02"))
    loss = eikogram_cgm.project(eikogram_cgm.parse(unknown)).losses
    assert loss.entries[0].code == "cgm-unknown-element"

    malformed = minimal_bytes_with(element(4, 1, b"\x00"))
    loss = eikogram_cgm.project(eikogram_cgm.parse(malformed)).losses
    assert loss.entries[0].code == "cgm-decode"
    assert "POLYLINE" in loss.entries[0].detail

    gdp = minimal_bytes_with(element(4, 10, b"\x00\x00"))
    loss = eikogram_cgm.project(eikogram_cgm.parse(gdp)).losses
    assert any(
        entry.code == "cgm-unsupported-element"
        and "GENERALIZED DRAWING PRIMITIVE" in entry.detail
        for entry in loss.entries
    )


def test_cell_array_image_drawing_cannot_be_lowered_back():
    header = cat(
        element(0, 1, string("coverage")),
        element(1, 1, i16s(1)),
        element(0, 3, string("P")),
        element(2, 2, i16s(1)),
        element(2, 6, extent(0, 0, 100, 100)),
    )
    cells = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255])
    params = cat(point(0, 0), point(20, 0), point(0, 20), i16s(2, 2, 0, 1), cells)
    raw = cat(header, element(0, 4), element(4, 9, params), element(0, 5), element(0, 2))
    document = eikogram_cgm.parse(raw)
    projection = eikogram_cgm.project(document)
    assert projection.is_faithful(), str(projection.losses)
    assert len(projection.drawing) == 1

    drawing = projection.drawing
    with pytest.raises(eikogram_cgm.LossError) as info:
        eikogram_cgm.drawing_to_cgm_bytes(drawing)
    assert info.value.losses.entries[0].code == "cgm-lower-image"
    assert "embedded raster" in info.value.losses.entries[0].detail

    with pytest.raises(eikogram_cgm.LossError) as info:
        eikogram_cgm.drawing_to_document(drawing)
    assert info.value.losses.entries[0].code == "cgm-lower-image"


def test_projection_values_compare_by_value():
    document = eikogram_cgm.parse(full_fixture_bytes())
    assert eikogram_cgm.project(document) == eikogram_cgm.project(document)
    assert (
        eikogram_cgm.project(document).drawing
        == eikogram_cgm.project(document).drawing
    )
    lossy = eikogram_cgm.parse(minimal_bytes_with(element(4, 10, cat(point(1, 2)))))
    assert eikogram_cgm.project(lossy) != eikogram_cgm.project(document)


def test_loss_entry_fields_and_formatting():
    gdp = minimal_bytes_with(element(4, 10, cat(point(1, 2))))
    losses = eikogram_cgm.project(eikogram_cgm.parse(gdp)).losses
    entry = losses.entries[0]
    assert isinstance(entry, eikogram_cgm.LossEntry)
    assert entry.code == "cgm-unsupported-element"
    assert isinstance(entry.detail, str)
    assert str(entry) == f"{entry.code}: {entry.detail}"
    assert repr(entry).startswith("LossEntry(code='cgm-unsupported-element', detail=")
    assert repr(losses) == "LossReport(entries=1)"
    assert str(losses) == f"{entry.code}: {entry.detail}"
