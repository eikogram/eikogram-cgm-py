"""The CGM conformance lens: diagnostics-v1 reports from conform()."""

from __future__ import annotations

import json

import pytest

import eikogram_cgm

from cgm_builder import cat, element, fixed16_16, i16s, rgb, string, webcgm_valid_bytes

WEBCGM_URI = "https://www.w3.org/TR/WebCGM21/"

# The report's producer is the published eikogram-cgm engine crate, a
# separate distribution from this Python package; both are at 0.1.2.
ENGINE_VERSION = "0.1.2"
PACKAGE_VERSION = "0.1.2"


def webcgm_without_profile_id() -> bytes:
    """A WebCGM 2.1 metafile whose METAFILE DESCRIPTION omits ProfileId."""
    return cat(
        element(0, 1, string("webcgm")),
        element(1, 1, i16s(1)),
        element(1, 2, string("ProfileEd:2.1 ColourClass:colour")),
        element(1, 15, string("DRAWINGPLUS")),
        element(1, 12, i16s(1)),
        element(0, 3, string("P")),
        element(2, 1, i16s(1) + fixed16_16(1.0)),
        element(2, 6, i16s(0, 0, 100, 100)),
        element(0, 4),
        element(2, 2, i16s(1)),
        element(5, 4, rgb(255, 0, 0)),
        element(4, 1, i16s(1, 1, 10, 10)),
        element(0, 5),
        element(0, 2),
    )


def test_conform_accepts_bytes_and_reports_a_conforming_metafile():
    report = eikogram_cgm.conform(webcgm_valid_bytes())
    assert report.valid is True
    assert report.producer_name == "eikogram-cgm"
    assert report.producer_version == ENGINE_VERSION
    assert report.profile_id == "webcgm-2.1"
    assert report.errors == 0
    assert report.warnings == 0
    assert report.infos == 0
    assert repr(report) == (
        "Report(profile='webcgm-2.1', valid=True, errors=0, warnings=0, infos=0)"
    )


def test_producer_version_is_the_engine_crate_version():
    report = eikogram_cgm.conform(webcgm_valid_bytes())
    assert eikogram_cgm.__version__ == PACKAGE_VERSION
    assert report.producer_version == ENGINE_VERSION


def test_conform_accepts_a_parsed_document():
    raw = webcgm_valid_bytes()
    document = eikogram_cgm.parse(raw)
    assert eikogram_cgm.conform(document) == eikogram_cgm.conform(raw)


def test_conform_accepts_bytes_like():
    raw = webcgm_valid_bytes()
    assert eikogram_cgm.conform(bytearray(raw)) == eikogram_cgm.conform(raw)
    assert eikogram_cgm.conform(list(raw)) == eikogram_cgm.conform(raw)


def test_profile_defaults_to_webcgm21():
    raw = webcgm_valid_bytes()
    document = eikogram_cgm.parse(raw)
    default = eikogram_cgm.conform(raw)
    assert eikogram_cgm.conform(raw, "webcgm21") == default
    assert eikogram_cgm.conform(raw, "webcgm-2.1") == default
    assert eikogram_cgm.conform(document, None) == default
    assert eikogram_cgm.conform(document, "webcgm21") == default
    assert eikogram_cgm.conform(document, "webcgm-2.1") == default


def test_unknown_profile_is_a_cgm_error():
    raw = webcgm_valid_bytes()
    for source in (raw, eikogram_cgm.parse(raw)):
        with pytest.raises(eikogram_cgm.CgmError) as info:
            eikogram_cgm.conform(source, "webcgm20")
        assert isinstance(info.value, ValueError)
        message = str(info.value)
        assert "unknown profile `webcgm20` for cgm" in message
        assert "webcgm21" in message


def test_missing_profile_id_produces_a_nonconformant_report():
    report = eikogram_cgm.conform(webcgm_without_profile_id())
    assert report.valid is False
    assert report.producer_name == "eikogram-cgm"
    assert report.producer_version == ENGINE_VERSION
    assert report.profile_id == "webcgm-2.1"
    assert report.errors >= 1
    data = report.to_dict()
    assert report.errors == data["summary"]["errors"]
    assert report.warnings == data["summary"]["warnings"]
    assert report.infos == data["summary"]["infos"]
    finding = next(
        diagnostic
        for diagnostic in data["diagnostics"]
        if diagnostic["kind"] == "missing_profile_id"
    )
    assert finding["severity"] == "error"
    assert finding["requirement_id"] == "webcgm.missing_profile_id"
    assert finding["message"] == (
        "METAFILE DESCRIPTION lacks the ProfileId:WebCGM keyword"
    )
    assert finding["context"]["code"] == "missing_profile_id"
    assert finding["context"]["offset"] > 0
    assert finding["location"]["type"] == "binary"
    assert finding["location"]["byte_offset"] == finding["context"]["offset"]
    assert finding["citations"][0]["uri"] == WEBCGM_URI


def test_clear_text_metafiles_are_reported_as_non_binary_encoding():
    document = eikogram_cgm.parse(webcgm_valid_bytes())
    cleartext = document.to_cleartext()
    report = eikogram_cgm.conform(cleartext)
    assert report.valid is False
    data = report.to_dict()
    kinds = [diagnostic["kind"] for diagnostic in data["diagnostics"]]
    assert "non_binary_encoding" in kinds
    non_binary = next(
        diagnostic
        for diagnostic in data["diagnostics"]
        if diagnostic["kind"] == "non_binary_encoding"
    )
    assert non_binary["requirement_id"] == "webcgm.non_binary_encoding"
    assert all(
        diagnostic["location"]["type"] == "binary"
        for diagnostic in data["diagnostics"]
    )
    assert report.errors == data["summary"]["errors"]
    # A parsed clear-text Document yields the same report as its bytes.
    parsed = eikogram_cgm.parse_cleartext(cleartext)
    assert eikogram_cgm.conform(parsed) == report


def test_report_json_is_canonical_and_round_trips():
    report = eikogram_cgm.conform(webcgm_without_profile_id())
    wire = report.to_json()
    assert wire.endswith("}\n")
    data = report.to_dict()
    assert json.loads(wire) == data
    assert report.to_json() == json.dumps(data, indent=2) + "\n"
    assert data["schema_version"] == 1
    assert data["producer"] == {
        "name": "eikogram-cgm",
        "version": ENGINE_VERSION,
    }
    assert data["profile"]["id"] == "webcgm-2.1"
    assert data["profile"]["citations"][0]["uri"] == WEBCGM_URI
    assert data["valid"] is False


def test_malformed_bytes_raise_parse_error():
    with pytest.raises(eikogram_cgm.ParseError) as info:
        eikogram_cgm.conform(b"BEGMF")
    assert isinstance(info.value, eikogram_cgm.CgmError)
    assert isinstance(info.value, ValueError)
    assert "cannot parse CGM input" in str(info.value)


def test_conform_rejects_str():
    with pytest.raises(TypeError):
        eikogram_cgm.conform("BEGMF 'p'; ENDMF;")


def test_report_is_frozen():
    report = eikogram_cgm.conform(webcgm_valid_bytes())
    with pytest.raises(AttributeError):
        report.valid = False
