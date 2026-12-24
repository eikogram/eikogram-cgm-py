"""Binary framing primitives: ElementHeader, Partition, PrecisionState, readers."""

from __future__ import annotations

import pytest

import eikogram_cgm


def test_framing_constants():
    assert eikogram_cgm.LONG_FORM == 31
    assert eikogram_cgm.CONTINUATION == 0x8000
    assert eikogram_cgm.PARTITION_LENGTH == 0x7FFF
    assert eikogram_cgm.CLASS_NAMES == (
        "Delimiter",
        "Metafile descriptor",
        "Picture descriptor",
        "Control",
        "Graphical primitive",
        "Attribute",
        "Escape",
        "External",
    )


def test_the_header_word_matches_the_octet_literal():
    header = eikogram_cgm.ElementHeader.decode(b"\x10\xa6")
    assert header.class_ == 1
    assert header.id == 5
    assert header.length == 6
    assert header.long_form is False
    assert repr(header) == (
        "ElementHeader(class_=1, id=5, length=6, long_form=False)"
    )


def test_short_form_headers_round_trip():
    raw = eikogram_cgm.ElementHeader.encode(0, 1, 8)
    assert raw == b"\x00\x28"
    header = eikogram_cgm.ElementHeader.decode(raw)
    assert header.class_ == 0
    assert header.id == 1
    assert header.length == 8
    assert header.long_form is False


def test_long_form_header_round_trips():
    raw = eikogram_cgm.ElementHeader.encode_long(0, 1)
    assert raw == b"\x00\x3f"
    header = eikogram_cgm.ElementHeader.decode(raw)
    assert header.long_form is True
    assert header.length == eikogram_cgm.LONG_FORM


def test_header_constructor_derives_long_form_from_length():
    assert eikogram_cgm.ElementHeader(1, 5, 6) == eikogram_cgm.ElementHeader.decode(
        b"\x10\xa6"
    )
    assert eikogram_cgm.ElementHeader(0, 1, 31).long_form is True
    assert eikogram_cgm.ElementHeader(0, 1, 30).long_form is False


def test_header_decode_accepts_bytes_like_and_errors():
    assert eikogram_cgm.ElementHeader.decode(bytearray(b"\x00\x28")).length == 8
    with pytest.raises(eikogram_cgm.ParseError) as info:
        eikogram_cgm.ElementHeader.decode(b"\x00")
    assert "header" in str(info.value)
    with pytest.raises(eikogram_cgm.CgmError):
        eikogram_cgm.ElementHeader.decode(b"\x00\x00", -1)


def test_read_partition():
    data = (
        eikogram_cgm.ElementHeader.encode_long(4, 1)
        + (0x8000 | 3).to_bytes(2, "big")
        + b"abc\x00"
        + (2).to_bytes(2, "big")
        + b"de"
    )
    partition, next_position = eikogram_cgm.read_partition(data, 2)
    assert isinstance(partition, eikogram_cgm.Partition)
    assert partition.data == eikogram_cgm.Span(4, 3)
    assert partition.continues is True
    assert next_position == 8
    assert repr(partition) == (
        "Partition(data=Span(offset=4, len=3), continues=True)"
    )
    following, end = eikogram_cgm.read_partition(data, next_position)
    assert following.data == eikogram_cgm.Span(10, 2)
    assert following.continues is False
    assert end == len(data)


def test_read_partition_reports_truncation():
    with pytest.raises(eikogram_cgm.ParseError):
        eikogram_cgm.read_partition(b"\x00\x00\x00\x05ab", 2)


def test_signed_and_unsigned_readers():
    assert eikogram_cgm.read_signed(b"\xff", 1) == -1
    assert eikogram_cgm.read_signed(b"\x80", 1) == -128
    assert eikogram_cgm.read_signed(b"\x7f", 1) == 127
    assert eikogram_cgm.read_signed(b"\xff\xfe", 2) == -2
    assert eikogram_cgm.read_unsigned(b"\xff", 1) == 255
    assert eikogram_cgm.read_unsigned(b"\xff\xfe", 2) == 65534
    assert (
        eikogram_cgm.read_signed(b"\x00\x00\x00\x01\x00\x00\x00\x00", 8) == 1 << 32
    )
    with pytest.raises(eikogram_cgm.ParseError):
        eikogram_cgm.read_signed(b"\x00", 2)
    with pytest.raises(eikogram_cgm.ParseError):
        eikogram_cgm.read_unsigned(b"\x00", 0)
    with pytest.raises(eikogram_cgm.CgmError):
        eikogram_cgm.read_signed(b"\x00", 300)
    with pytest.raises(eikogram_cgm.CgmError):
        eikogram_cgm.read_signed(b"\x00", 1, -1)


def test_precision_state_defaults():
    state = eikogram_cgm.PrecisionState()
    assert state.integer_bytes == 2
    assert state.real == "fixed16_16"
    assert state.index_bytes == 1
    assert state.colour_bytes == 1
    assert state.colour_index_bytes == 1
    assert repr(state) == (
        "PrecisionState(integer_bytes=2, real='fixed16_16', index_bytes=1, "
        "colour_bytes=1, colour_index_bytes=1)"
    )
    assert state == eikogram_cgm.PrecisionState(
        integer_bytes=2,
        real="fixed16_16",
        index_bytes=1,
        colour_bytes=1,
        colour_index_bytes=1,
    )


def test_precision_state_reads_parameters():
    state = eikogram_cgm.PrecisionState()
    assert state.read_int(b"\x00\x2a") == 42
    assert state.read_int(b"\xff\xff") == -1
    assert state.read_index(b"\x05") == 5
    assert state.read_colour(b"\xff") == 255
    assert state.read_colour_index(b"\x03") == 3
    assert state.read_real(b"\x00\x01\x80\x00") == 1.5
    assert state.read_real(b"\xff\xff\x00\x00") == -1.0

    wide = eikogram_cgm.PrecisionState(
        integer_bytes=4, real="float32", index_bytes=2, colour_bytes=2,
        colour_index_bytes=4,
    )
    assert wide.read_int(b"\x00\x00\x01\x00") == 256
    assert wide.read_index(b"\x01\x00") == 256
    assert wide.read_colour(b"\x01\x00") == 256
    assert wide.read_colour_index(b"\x00\x00\x01\x00") == 256
    assert wide.read_real(b"\x3f\x80\x00\x00") == 1.0

    assert eikogram_cgm.PrecisionState(real="float64").read_real(
        b"\x40\x09\x21\xfb\x54\x44\x2d\x18"
    ) == 3.141592653589793
    assert eikogram_cgm.PrecisionState(real="fixed32_32").read_real(
        b"\x00\x00\x00\x01\x80\x00\x00\x00"
    ) == 1.5


def test_precision_state_rejects_unknown_precision():
    with pytest.raises(eikogram_cgm.CgmError) as info:
        eikogram_cgm.PrecisionState(real="bogus")
    assert "unknown precision" in str(info.value)


def test_precision_state_reads_report_short_data():
    state = eikogram_cgm.PrecisionState()
    with pytest.raises(eikogram_cgm.ParseError):
        state.read_int(b"\x00")
    with pytest.raises(eikogram_cgm.ParseError):
        state.read_real(b"\x00\x00")
    with pytest.raises(eikogram_cgm.CgmError):
        state.read_int(b"\x00\x00", -1)
