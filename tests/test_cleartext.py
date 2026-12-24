"""Clear-text encoding (ISO/IEC 8632-4): parse, serialize and round trips."""

from __future__ import annotations

import pytest

import eikogram_cgm

from cgm_builder import element, i16s, string, webcgm_valid_bytes

SAMPLE = """
% a hand-written clear-text metafile %
begmf 'sample';
mfversion 1;
mfdesc 'Murphy''s Law: "If it can go wrong, it will."';
colourprecision 8;
vdctype INTEGER;
integerprecision 16;
indexprecision 16;
realprec FIXED 16 16;
begpic "P";
colrmode DIRECT;
vdcext (0,0) (200,100);
linewidthmode ABSOLUTE;
edgewidthmode ABSOLUTE;
begpicbody;
linecolour 255,0,0;
linewidth 3;
linetype 1;
line (10,10) (50,10) (50,40);
polygon (20,10),(60,10),(60,50),(20,50);
interiorstyle SOLID;
fillcolour 0 255 0;
edgevis ON;
edgecolour 0,0,255;
edgewidth 2;
edgetype 1;
rect 100 20 160 70;
circle (100,50) 10;
ellipse (150,50) (170,50) (150,60);
textcolour 0,0,0;
charheight 12;
charori (0,1) (1,0);
textalign LEFT, BASE, 0.0, 0.0;
textpath RIGHT;
text (10,90) FINAL 'hi';
endpic;
endmf;
"""

EXPECTED_ELEMENTS = [
    (0, 1),
    (1, 1),
    (1, 2),
    (1, 7),
    (1, 3),
    (1, 4),
    (1, 6),
    (1, 5),
    (0, 3),
    (2, 2),
    (2, 6),
    (2, 3),
    (2, 5),
    (0, 4),
    (5, 4),
    (5, 3),
    (5, 2),
    (4, 1),
    (4, 7),
    (5, 22),
    (5, 23),
    (5, 30),
    (5, 29),
    (5, 28),
    (5, 27),
    (4, 11),
    (4, 12),
    (4, 17),
    (5, 14),
    (5, 15),
    (5, 16),
    (5, 18),
    (5, 17),
    (4, 4),
    (0, 5),
    (0, 2),
]


def test_a_clear_text_document_parses_into_the_element_model():
    document = eikogram_cgm.parse_cleartext(SAMPLE)
    assert document.encoding == "clear_text"
    assert document.to_bytes() == SAMPLE.encode()
    assert len(document) == len(EXPECTED_ELEMENTS)
    actual = [(item.class_, item.id) for item in document.elements]
    assert actual == EXPECTED_ELEMENTS
    names = [item.name for item in document.elements]
    assert names[:4] == [
        "BEGIN METAFILE",
        "METAFILE VERSION",
        "METAFILE DESCRIPTION",
        "COLOUR PRECISION",
    ]
    assert names[-1] == "END METAFILE"


def test_clear_text_strings_decode_with_doubled_quote_escape():
    document = eikogram_cgm.parse_cleartext(SAMPLE)
    mfdesc = next(
        item for item in document.elements if item.class_ == 1 and item.id == 2
    )
    params = mfdesc.params
    length = params[0]
    decoded = params[1 : 1 + length]
    assert decoded == b"Murphy's Law: \"If it can go wrong, it will.\""


def test_parse_cleartext_accepts_str_and_bytes():
    text_document = eikogram_cgm.parse_cleartext(SAMPLE)
    bytes_document = eikogram_cgm.parse_cleartext(SAMPLE.encode())
    assert text_document == bytes_document
    assert bytes_document.to_bytes() == SAMPLE.encode()


def test_clear_text_projects_to_the_same_drawing_structure():
    document = eikogram_cgm.parse_cleartext(SAMPLE)
    projection = eikogram_cgm.project(document)
    assert projection.is_faithful(), str(projection.losses)
    assert projection.drawing.canvas.width == 200.0
    assert projection.drawing.canvas.height == 100.0
    # polyline, polygon, rectangle, circle, ellipse, text
    assert len(projection.drawing) == 6


def test_clear_text_round_trips_through_canonical_serialization():
    document = eikogram_cgm.parse_cleartext(SAMPLE)
    text = document.to_cleartext()
    assert isinstance(text, bytes)
    assert text.startswith(b"BEGMF 'sample';")
    reparse = eikogram_cgm.parse_cleartext(text)
    assert reparse.encoding == "clear_text"
    assert [(item.class_, item.id) for item in reparse.elements] == EXPECTED_ELEMENTS
    assert reparse.to_cleartext() == text
    for before, after in zip(document.elements, reparse.elements):
        assert before.params == after.params
    assert eikogram_cgm.document_to_drawing(reparse) == eikogram_cgm.document_to_drawing(
        document
    )


def test_binary_document_serializes_to_clear_text():
    document = eikogram_cgm.parse(webcgm_valid_bytes())
    text = document.to_cleartext()
    clear = eikogram_cgm.parse_cleartext(text)
    assert clear.encoding == "clear_text"
    assert len(clear) == len(document)


def test_clear_text_projection_projects_identically_after_serialization():
    clear = eikogram_cgm.parse_cleartext(SAMPLE)
    reparsed = eikogram_cgm.parse_cleartext(clear.to_cleartext())
    assert eikogram_cgm.project(clear).drawing == eikogram_cgm.project(reparsed).drawing


def test_unknown_element_is_a_clear_text_error():
    with pytest.raises(eikogram_cgm.ClearTextError) as info:
        eikogram_cgm.parse_cleartext("BOGUS 1;")
    assert "unknown clear-text element BOGUS" in str(info.value)
    assert "byte 0" in str(info.value)
    assert isinstance(info.value, ValueError)


def test_unterminated_string_is_a_clear_text_error():
    with pytest.raises(eikogram_cgm.ClearTextError) as info:
        eikogram_cgm.parse_cleartext("begmf 'unterminated")
    assert "unterminated string" in str(info.value)


def test_missing_element_terminator_is_a_clear_text_error():
    with pytest.raises(eikogram_cgm.ClearTextError) as info:
        eikogram_cgm.parse_cleartext("begmf 'p'")
    assert "terminator" in str(info.value)
    assert "byte 0" in str(info.value)


def test_minimal_clear_text_metafile():
    document = eikogram_cgm.parse_cleartext("BEGMF 'p'; ENDMF;")
    assert len(document) == 2
    assert [item.name for item in document.elements] == [
        "BEGIN METAFILE",
        "END METAFILE",
    ]
    assert document.to_bytes() == b"BEGMF 'p'; ENDMF;"


def test_precision_switches_change_the_canonical_parameter_widths():
    text = "BEGMF 'p';\nVDCINTEGERPREC 8;\nLINE 1,2,3,4;\nENDMF;\n"
    document = eikogram_cgm.parse_cleartext(text)
    line = next(
        item for item in document.elements if item.class_ == 4 and item.id == 1
    )
    assert line.params == b"\x01\x02\x03\x04"

    text = "BEGMF 'p';\nVDCINTEGERPREC 16;\nLINE 1,2,3,4;\nENDMF;\n"
    document = eikogram_cgm.parse_cleartext(text)
    line = next(
        item for item in document.elements if item.class_ == 4 and item.id == 1
    )
    assert line.params == b"\x00\x01\x00\x02\x00\x03\x00\x04"


def test_real_vdc_fixed_point_round_trips_through_the_serializer():
    text = (
        "BEGMF 'r';\nVDCTYPE REAL;\nBEGPIC 'P';\nCOLRMODE DIRECT;\n"
        "VDCEXT (0,0) (10.5,4.25);\nBEGPICBODY;\nLINECOLOUR 10 20 30;\n"
        "LINEWIDTH 1.5;\nLINE (1.5,1.5) (8.25,2.5);\nENDPIC;\nENDMF;\n"
    )
    document = eikogram_cgm.parse_cleartext(text)
    drawing = eikogram_cgm.document_to_drawing(document)
    assert drawing.canvas.width == 10.5
    assert drawing.canvas.height == 4.25
    serialized = document.to_cleartext()
    reparsed = eikogram_cgm.parse_cleartext(serialized)
    redrawn = eikogram_cgm.document_to_drawing(reparsed)
    assert redrawn == drawing


def test_clear_text_binary_parameter_list_matches_the_binary_encoding():
    clear = eikogram_cgm.parse_cleartext("BEGMF 'p'; MFVERSION 1; ENDMF;")
    binary = eikogram_cgm.parse(
        element(0, 1, string("p")) + element(1, 1, i16s(1)) + element(0, 2)
    )
    assert [item.params for item in clear.elements] == [
        item.params for item in binary.elements
    ]
