"""WebCGM 2.1 profile validation over parsed CGM documents."""

from __future__ import annotations

import eikogram_cgm

from cgm_builder import (
    cat,
    element,
    fixed16_16,
    i16s,
    minimal_bytes_with,
    string,
    webcgm_valid_bytes,
)


def test_a_conforming_webcgm_metafile_has_no_diagnostics():
    document = eikogram_cgm.parse(webcgm_valid_bytes())
    report = eikogram_cgm.validate(document)
    assert report.is_valid()
    assert report.is_empty()
    assert report.diagnostics == []
    assert len(report) == 0
    assert str(report) == "WebCGM 2.1 profile: no diagnostics"
    assert repr(report) == "ValidationReport(diagnostics=0, valid=True)"


def test_clear_text_is_not_a_conforming_webcgm_encoding():
    document = eikogram_cgm.parse(webcgm_valid_bytes())
    text = document.to_cleartext()
    clear = eikogram_cgm.parse_cleartext(text)
    report = eikogram_cgm.validate(clear)
    assert report.has_code("non_binary_encoding")
    assert [diagnostic.code for diagnostic in report.diagnostics] == [
        "non_binary_encoding"
    ]
    assert not report.is_valid()
    assert not report.is_empty()
    assert len(report) == 1


def test_required_elements_are_enforced():
    minimal = cat(element(0, 1, string("m")), element(0, 2))
    report = eikogram_cgm.validate(eikogram_cgm.parse(minimal))
    assert not report.is_valid()
    for code in [
        "missing_metafile_version",
        "missing_metafile_description",
        "missing_metafile_element_list",
        "missing_character_coding_announcer",
        "missing_scaling_mode",
        "missing_begin_picture",
        "missing_begin_picture_body",
        "missing_end_picture",
    ]:
        assert report.has_code(code), f"missing {code}: {report}"


def test_empty_document_reports_missing_metafile_delimiters():
    report = eikogram_cgm.validate(eikogram_cgm.parse(b""))
    assert report.has_code("missing_begin_metafile")
    assert report.has_code("missing_end_metafile")
    assert [diagnostic.code for diagnostic in report.diagnostics] == [
        "missing_begin_metafile",
        "missing_end_metafile",
    ]


def test_missing_begin_metafile_is_reported():
    no_begin = cat(
        element(1, 1, i16s(1)),
        element(
            1,
            2,
            string("ProfileId:WebCGM ProfileEd:2.1 ColourClass:colour"),
        ),
        element(1, 15, string("DRAWINGPLUS")),
        element(1, 12, i16s(1)),
        element(0, 3, string("P")),
        element(2, 1, i16s(1) + fixed16_16(1.0)),
        element(0, 4),
        element(0, 5),
        element(0, 2),
    )
    report = eikogram_cgm.validate(eikogram_cgm.parse(no_begin))
    assert report.has_code("missing_begin_metafile")


def test_metafile_description_keywords_are_checked():
    raw = cat(
        element(0, 1, string("webcgm")),
        element(1, 1, i16s(1)),
        element(
            1,
            2,
            string("ProfileId:Other ProfileEd:2.0 ColourClass:greyscale"),
        ),
        element(1, 15, string("DRAWINGPLUS")),
        element(1, 12, i16s(1)),
        element(0, 3, string("P")),
        element(2, 1, i16s(1) + fixed16_16(1.0)),
        element(0, 4),
        element(0, 5),
        element(0, 2),
    )
    report = eikogram_cgm.validate(eikogram_cgm.parse(raw))
    assert report.has_code("missing_profile_id")
    assert report.has_code("missing_profile_edition")
    assert report.has_code("missing_colour_class")


def test_unknown_elements_are_reported():
    raw = minimal_bytes_with(element(7, 99, i16s(1)))
    report = eikogram_cgm.validate(eikogram_cgm.parse(raw))
    assert report.has_code("unknown_element")


def test_diagnostic_fields_and_formatting():
    minimal = cat(element(0, 1, string("m")), element(0, 2))
    report = eikogram_cgm.validate(eikogram_cgm.parse(minimal))
    diagnostic = report.diagnostics[0]
    assert isinstance(diagnostic, eikogram_cgm.Diagnostic)
    assert diagnostic.code == "missing_metafile_version"
    assert diagnostic.severity == "error"
    assert diagnostic.offset == 0
    assert diagnostic.message == "METAFILE VERSION is required by WebCGM 2.1"
    assert str(diagnostic) == "error at byte 0: METAFILE VERSION is required by WebCGM 2.1"
    assert repr(diagnostic) == (
        "Diagnostic(code='missing_metafile_version', severity='error', offset=0, "
        'message="METAFILE VERSION is required by WebCGM 2.1")'
    )
    assert report.diagnostics[0] == diagnostic
    assert report.diagnostics[0] != report.diagnostics[1]
    assert "METAFILE VERSION is required" in str(report)


def test_has_code_normalizes_spelling():
    minimal = cat(element(0, 1, string("m")), element(0, 2))
    report = eikogram_cgm.validate(eikogram_cgm.parse(minimal))
    assert report.has_code("missing_metafile_version")
    assert report.has_code("MissingMetafileVersion")
    assert report.has_code("MISSING_METAFILE_VERSION")
    assert not report.has_code("missing_font_list")


def test_reports_compare_by_value():
    minimal = cat(element(0, 1, string("m")), element(0, 2))
    document = eikogram_cgm.parse(minimal)
    assert eikogram_cgm.validate(document) == eikogram_cgm.validate(document)
    assert eikogram_cgm.validate(document) != eikogram_cgm.validate(
        eikogram_cgm.parse(webcgm_valid_bytes())
    )
