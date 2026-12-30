"""Binary encoding (ISO/IEC 8632-3): framing, elements, spans and round trips."""

from __future__ import annotations

import pytest

import eikogram_cgm

from cgm_builder import cat, element, i16s, string

EXPECTED_ALL = {
    "Canvas",
    "CgmError",
    "ClearTextError",
    "Diagnostic",
    "Document",
    "Drawing",
    "Element",
    "ElementHeader",
    "ElementSpec",
    "LossEntry",
    "LossError",
    "LossReport",
    "ParseError",
    "Partition",
    "PrecisionState",
    "Projection",
    "Report",
    "Span",
    "ValidationReport",
    "CLASS_NAMES",
    "CONTINUATION",
    "INVENTORY",
    "LONG_FORM",
    "PARTITION_LENGTH",
    "conform",
    "document_to_drawing",
    "drawing_to_cgm_bytes",
    "drawing_to_document",
    "name_for",
    "parse",
    "parse_cleartext",
    "project",
    "read_partition",
    "read_signed",
    "read_unsigned",
    "spec_for",
    "validate",
    "__version__",
}


def test_module_surface():
    assert eikogram_cgm.__version__ == "0.1.1"
    assert set(eikogram_cgm.__all__) == EXPECTED_ALL
    for name in EXPECTED_ALL:
        assert hasattr(eikogram_cgm, name), f"{name} missing from the package"
    assert issubclass(eikogram_cgm.CgmError, ValueError)
    for error in (
        eikogram_cgm.ParseError,
        eikogram_cgm.ClearTextError,
        eikogram_cgm.LossError,
    ):
        assert issubclass(error, eikogram_cgm.CgmError)


def test_empty_input_yields_no_elements():
    document = eikogram_cgm.parse(b"")
    assert document.elements == []
    assert document.encoding == "binary"
    assert document.to_bytes() == b""
    assert len(document) == 0
    assert repr(document) == "Document(encoding='binary', elements=0)"


def test_short_form_elements_are_framed():
    raw = element(0, 1, b"\xab\xcd")
    document = eikogram_cgm.parse(raw)
    assert len(document) == 1
    (item,) = document.elements
    assert item.class_ == 0
    assert item.id == 1
    assert item.name == "BEGIN METAFILE"
    assert item.class_name == "Delimiter"
    assert item.long_form is False
    assert item.span == eikogram_cgm.Span(0, 4)
    assert item.span.offset == 0
    assert item.span.len == 4
    assert item.partitions == [eikogram_cgm.Span(2, 2)]
    assert item.params == b"\xab\xcd"
    assert document.to_bytes() == raw
    assert document == eikogram_cgm.parse(raw)
    assert repr(item) == (
        "Element(class_=0, id=1, name='BEGIN METAFILE', "
        "span=Span(offset=0, len=4), long_form=False)"
    )


def test_odd_parameter_lists_are_padded():
    raw = element(3, 0x21, b"\x11\x22\x33")
    assert len(raw) == 6
    document = eikogram_cgm.parse(raw)
    item = document.elements[0]
    assert item.long_form is False
    assert item.params == b"\x11\x22\x33"
    assert item.span == eikogram_cgm.Span(0, 6)
    assert item.partitions == [eikogram_cgm.Span(2, 3)]
    assert document.to_bytes() == raw


def test_long_form_elements_concatenate_their_partitions():
    raw = (
        eikogram_cgm.ElementHeader.encode_long(4, 1)
        + (0x8000 | 3).to_bytes(2, "big")
        + b"\x01\x02\x03\x00"
        + (2).to_bytes(2, "big")
        + b"\x04\x05"
    )
    document = eikogram_cgm.parse(raw)
    item = document.elements[0]
    assert item.long_form is True
    assert item.name == "POLYLINE"
    assert item.class_name == "Graphical primitive"
    assert len(item.partitions) == 2
    assert item.partitions == [
        eikogram_cgm.Span(4, 3),
        eikogram_cgm.Span(10, 2),
    ]
    assert item.params == b"\x01\x02\x03\x04\x05"
    assert item.span.len == len(raw)
    assert document.to_bytes() == raw


def test_consecutive_elements_are_spliced():
    raw = element(1, 2, b"\x00\x01") + element(2, 3)
    document = eikogram_cgm.parse(raw)
    assert len(document) == 2
    first, second = document.elements
    assert first.class_ == 1
    assert first.id == 2
    assert first.name == "METAFILE DESCRIPTION"
    assert second.class_ == 2
    assert second.id == 3
    assert second.name == "LINE WIDTH SPECIFICATION MODE"
    assert second.partitions == [eikogram_cgm.Span(len(raw), 0)]
    assert second.params == b""


def test_a_truncated_parameter_list_is_a_typed_error():
    with pytest.raises(eikogram_cgm.ParseError) as info:
        eikogram_cgm.parse(b"\xa0\x24\xab")  # class 10, id 1, length 4
    assert "4" in str(info.value)
    assert "byte 0" in str(info.value)
    assert isinstance(info.value, ValueError)


def test_an_element_header_failure_is_a_typed_error():
    with pytest.raises(eikogram_cgm.ParseError) as info:
        eikogram_cgm.parse(b"\x00")
    assert "header" in str(info.value)


def test_round_trips_are_byte_identical():
    raw = cat(
        element(0, 1, b"\xaa\xbb"),
        element(3, 0x21, b"\x11"),
        element(4, 2, b"\xcc" * 40 + b"\xdd" * 5),
    )
    document = eikogram_cgm.parse(raw)
    assert document.to_bytes() == raw
    assert eikogram_cgm.parse(document.to_bytes()) == document


def test_parse_accepts_bytes_like():
    raw = element(0, 1, b"\xab\xcd")
    assert eikogram_cgm.parse(bytearray(raw)) == eikogram_cgm.parse(raw)
    assert eikogram_cgm.parse([0x00, 0x22, 0xAB, 0xCD]) == eikogram_cgm.parse(raw)


def test_parse_rejects_str():
    with pytest.raises(TypeError):
        eikogram_cgm.parse("not binary")


def test_elements_are_a_fresh_list_each_access():
    document = eikogram_cgm.parse(element(0, 1, b"\xab\xcd"))
    first = document.elements
    first.clear()
    assert len(document.elements) == 1


def test_document_to_cleartext_serializes_a_binary_document():
    raw = cat(element(0, 1, string("x")), element(0, 2))
    document = eikogram_cgm.parse(raw)
    text = document.to_cleartext()
    assert text.startswith(b"BEGMF 'x';")
    assert text.endswith(b"ENDMF;\n")
    round_tripped = eikogram_cgm.parse_cleartext(text)
    assert round_tripped.encoding == "clear_text"
    assert len(round_tripped) == 2


def test_span_value_type():
    span = eikogram_cgm.Span(4, 3)
    assert span.offset == 4
    assert span.len == 3
    assert span == eikogram_cgm.Span(4, 3)
    assert span != eikogram_cgm.Span(4, 4)
    assert repr(span) == "Span(offset=4, len=3)"


def test_element_values_compare_by_value():
    raw = element(0, 1, b"\xab\xcd")
    first = eikogram_cgm.parse(raw).elements[0]
    second = eikogram_cgm.parse(raw).elements[0]
    assert first == second
    other = eikogram_cgm.parse(element(0, 2)).elements[0]
    assert first != other
    # An unknown element has no catalogue name.
    unknown = eikogram_cgm.parse(element(7, 99, i16s(1))).elements[0]
    assert unknown.name is None
    assert unknown.class_name == "External"
