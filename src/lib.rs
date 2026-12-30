//! Python bindings for the `eikogram-cgm` CGM (ISO/IEC 8632) metafile model.
//!
//! The extension module is a thin PyO3 shell over `eikogram-cgm`: the binary
//! and clear-text encodings, the element catalogue, the precision machinery,
//! the WebCGM 2.1 profile validation and conformance lens, and the Eikogram
//! drawing projection all come from the Rust core; this crate only converts
//! between Python objects and the core's data model.
//!
//! ```python
//! import eikogram_cgm
//!
//! document = eikogram_cgm.parse(data)
//! document.encoding            # "binary"
//! document.elements[0].name    # "BEGIN METAFILE"
//! eikogram_cgm.validate(document).is_valid()   # True
//! report = eikogram_cgm.conform(data)
//! report.profile_id            # "webcgm-2.1"
//! report.to_dict()["schema_version"]           # 1
//! projection = eikogram_cgm.project(document)
//! projection.is_faithful()     # True
//! ```

use pyo3::create_exception;
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyList, PyString, PyTuple};

use ::eikogram::diagnostics::Report as CoreDiagnosticsReport;
use ::eikogram::LossReport as CoreLossReport;
use ::eikogram_cgm::catalogue::{
    name_for as core_name_for, spec_for as core_spec_for, DecodeKind,
    ElementSpec as CoreElementSpec, Vocabulary, INVENTORY as CORE_INVENTORY,
};
use ::eikogram_cgm::conform::{
    validate as core_conform_validate, validate_document as core_conform_validate_document,
    Error as CoreConformError, PROFILE_ID as CONFORM_PROFILE_ID,
    PROFILE_NAME as CONFORM_PROFILE_NAME,
};
use ::eikogram_cgm::eikogram as projection;
use ::eikogram_cgm::framing::{
    read_partition as core_read_partition, read_signed as core_read_signed,
    read_unsigned as core_read_unsigned, ElementHeader as CoreElementHeader,
    Partition as CorePartition, Precision as CorePrecision, PrecisionState as CorePrecisionState,
    CLASS_NAMES, CONTINUATION, LONG_FORM, PARTITION_LENGTH,
};
use ::eikogram_cgm::model::Span as CoreSpan;
use ::eikogram_cgm::webcgm::{
    validate as core_validate, Diagnostic as CoreDiagnostic, DiagnosticCode, Severity,
    ValidationReport as CoreValidationReport,
};
use ::eikogram_cgm::{
    Document as CoreDocument, Element as CoreElement, Encoding as CoreEncoding,
    ParseError as CoreParseError,
};

// ---------------------------------------------------------------------------
// Errors
// ---------------------------------------------------------------------------

create_exception!(
    eikogram_cgm,
    CgmError,
    PyValueError,
    "Base class for eikogram-cgm errors. Subclasses ValueError."
);

create_exception!(
    eikogram_cgm,
    ParseError,
    CgmError,
    "A binary CGM framing error (ISO/IEC 8632-3), naming the cause and the byte offset."
);

create_exception!(
    eikogram_cgm,
    ClearTextError,
    CgmError,
    "A clear-text CGM encoding error (ISO/IEC 8632-4), naming the cause and the byte offset."
);

create_exception!(
    eikogram_cgm,
    LossError,
    CgmError,
    "A lossy Eikogram projection: the drawing model cannot carry the source faithfully. \
     `losses` holds the LossReport naming every loss."
);

fn parse_error(error: CoreParseError) -> PyErr {
    ParseError::new_err(error.to_string())
}

fn loss_error(py: Python<'_>, report: CoreLossReport) -> PyErr {
    let error = LossError::new_err(report.to_string());
    if let Ok(report) = Py::new(py, LossReport { inner: report }) {
        let _ = error.value(py).setattr("losses", report);
    }
    error
}

fn conform_error(error: CoreConformError) -> PyErr {
    match error {
        CoreConformError::Decode(_) => ParseError::new_err(error.to_string()),
        CoreConformError::UnknownProfile { .. } => CgmError::new_err(error.to_string()),
    }
}

/// Rejects a profile the lens does not define with the same error the lens
/// raises for raw bytes; `validate_document` takes no profile argument, so
/// the parsed-document path checks the name here.
fn accepts_conform_profile(profile: Option<&str>) -> Result<(), CoreConformError> {
    match profile {
        None | Some(CONFORM_PROFILE_NAME) | Some(CONFORM_PROFILE_ID) => Ok(()),
        Some(name) => Err(CoreConformError::UnknownProfile {
            name: name.to_string(),
        }),
    }
}

// ---------------------------------------------------------------------------
// Argument helpers
// ---------------------------------------------------------------------------

fn parse_offset(value: i64, name: &str) -> PyResult<usize> {
    usize::try_from(value).map_err(|_| CgmError::new_err(format!("invalid {name} {value}")))
}

fn parse_width(value: i64) -> PyResult<u8> {
    u8::try_from(value).map_err(|_| CgmError::new_err(format!("invalid width {value}")))
}

/// Formats a bool the way Python's repr does ("True" / "False").
fn py_bool(value: bool) -> &'static str {
    if value {
        "True"
    } else {
        "False"
    }
}

fn parse_precision(value: &str) -> PyResult<CorePrecision> {
    match value.to_ascii_lowercase().as_str() {
        "fixed16_16" => Ok(CorePrecision::Fixed16_16),
        "fixed32_32" => Ok(CorePrecision::Fixed32_32),
        "float32" => Ok(CorePrecision::Float32),
        "float64" => Ok(CorePrecision::Float64),
        _ => Err(CgmError::new_err(format!(
            "unknown precision {value:?} (expected 'fixed16_16', 'fixed32_32', 'float32' or 'float64')"
        ))),
    }
}

/// Extracts bytes-like input (bytes, bytearray or a sequence of integers in
/// 0..255). A `str` is rejected with a TypeError naming the right entry point.
fn binary_data(value: &Bound<'_, PyAny>, name: &str) -> PyResult<Vec<u8>> {
    if value.is_instance_of::<PyString>() {
        return Err(PyTypeError::new_err(format!(
            "{name} must be bytes or bytes-like, not str"
        )));
    }
    value.extract::<Vec<u8>>().map_err(|_| {
        CgmError::new_err(format!(
            "{name} must be bytes, a bytearray or a sequence of integers in 0..255"
        ))
    })
}

// ---------------------------------------------------------------------------
// Element names and vocabularies (Rust enums exposed as snake-case strings)
// ---------------------------------------------------------------------------

fn encoding_name(encoding: CoreEncoding) -> &'static str {
    match encoding {
        CoreEncoding::Binary => "binary",
        CoreEncoding::ClearText => "clear_text",
    }
}

fn precision_name(precision: CorePrecision) -> &'static str {
    match precision {
        CorePrecision::Fixed16_16 => "fixed16_16",
        CorePrecision::Fixed32_32 => "fixed32_32",
        CorePrecision::Float32 => "float32",
        CorePrecision::Float64 => "float64",
    }
}

fn decode_kind_name(kind: DecodeKind) -> &'static str {
    match kind {
        DecodeKind::Circle => "circle",
        DecodeKind::CodingAnnouncer => "coding_announcer",
        DecodeKind::Colour => "colour",
        DecodeKind::ColourIndex => "colour_index",
        DecodeKind::EdgeSize => "edge_size",
        DecodeKind::Ellipse => "ellipse",
        DecodeKind::Empty => "empty",
        DecodeKind::Enum => "enum",
        DecodeKind::Extent => "extent",
        DecodeKind::FontList => "font_list",
        DecodeKind::Index => "index",
        DecodeKind::LineSize => "line_size",
        DecodeKind::MarkerSize => "marker_size",
        DecodeKind::PointList => "point_list",
        DecodeKind::Precision => "precision",
        DecodeKind::Raw => "raw",
        DecodeKind::Real => "real",
        DecodeKind::RealPrecision => "real_precision",
        DecodeKind::RestrictedText => "restricted_text",
        DecodeKind::ScalingMode => "scaling_mode",
        DecodeKind::String => "string",
        DecodeKind::Text => "text",
        DecodeKind::Vdc => "vdc",
        DecodeKind::VdcType => "vdc_type",
        DecodeKind::Version => "version",
    }
}

fn vocabulary_name(vocabulary: Vocabulary) -> &'static str {
    match vocabulary {
        Vocabulary::CodingAnnouncers => "coding_announcers",
        Vocabulary::ColourSelectionModes => "colour_selection_modes",
        Vocabulary::InteriorStyles => "interior_styles",
        Vocabulary::OnOff => "on_off",
        Vocabulary::ScalingModes => "scaling_modes",
        Vocabulary::SpecificationModes => "specification_modes",
        Vocabulary::TextPaths => "text_paths",
        Vocabulary::TextPrecisions => "text_precisions",
        Vocabulary::VdcTypes => "vdc_types",
    }
}

fn severity_name(severity: Severity) -> &'static str {
    match severity {
        Severity::Error => "error",
        Severity::Warning => "warning",
    }
}

fn diagnostic_code_name(code: DiagnosticCode) -> &'static str {
    match code {
        DiagnosticCode::NonBinaryEncoding => "non_binary_encoding",
        DiagnosticCode::MissingBeginMetafile => "missing_begin_metafile",
        DiagnosticCode::MissingEndMetafile => "missing_end_metafile",
        DiagnosticCode::MissingMetafileVersion => "missing_metafile_version",
        DiagnosticCode::UnsupportedMetafileVersion => "unsupported_metafile_version",
        DiagnosticCode::MissingMetafileDescription => "missing_metafile_description",
        DiagnosticCode::DuplicateElement => "duplicate_element",
        DiagnosticCode::MissingProfileId => "missing_profile_id",
        DiagnosticCode::MissingProfileEdition => "missing_profile_edition",
        DiagnosticCode::MissingColourClass => "missing_colour_class",
        DiagnosticCode::MissingMetafileElementList => "missing_metafile_element_list",
        DiagnosticCode::MissingCharacterCodingAnnouncer => "missing_character_coding_announcer",
        DiagnosticCode::InvalidCharacterCodingAnnouncer => "invalid_character_coding_announcer",
        DiagnosticCode::MissingScalingMode => "missing_scaling_mode",
        DiagnosticCode::InvalidScalingMode => "invalid_scaling_mode",
        DiagnosticCode::MissingBeginPicture => "missing_begin_picture",
        DiagnosticCode::MultiplePictures => "multiple_pictures",
        DiagnosticCode::MissingBeginPictureBody => "missing_begin_picture_body",
        DiagnosticCode::MissingEndPicture => "missing_end_picture",
        DiagnosticCode::PictureStructure => "picture_structure",
        DiagnosticCode::ProhibitedElement => "prohibited_element",
        DiagnosticCode::ElementRequiresVersion => "element_requires_version",
        DiagnosticCode::UnknownElement => "unknown_element",
        DiagnosticCode::InvalidVdcExtent => "invalid_vdc_extent",
        DiagnosticCode::InvalidClipRectangle => "invalid_clip_rectangle",
        DiagnosticCode::InvalidPrecision => "invalid_precision",
        DiagnosticCode::ProhibitedInteriorStyle => "prohibited_interior_style",
        DiagnosticCode::MissingFontList => "missing_font_list",
        DiagnosticCode::MissingCharacterSetList => "missing_character_set_list",
    }
}

/// Normalizes a diagnostic code spelling: case-insensitive, separators ignored.
fn normalize_code(code: &str) -> String {
    code.chars()
        .filter(|c| *c != '_' && *c != '-' && *c != ' ')
        .flat_map(char::to_lowercase)
        .collect()
}

// ---------------------------------------------------------------------------
// Span
// ---------------------------------------------------------------------------

/// A byte range in the document input: `offset` and `len` in bytes.
#[pyclass(name = "Span", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Span {
    offset: usize,
    len: usize,
}

impl Span {
    fn from_core(span: CoreSpan) -> Self {
        Self {
            offset: span.offset,
            len: span.len,
        }
    }
}

#[pymethods]
impl Span {
    #[new]
    fn new(offset: usize, len: usize) -> Self {
        Self { offset, len }
    }

    /// The byte offset of the span in the document input.
    #[getter]
    fn offset(&self) -> usize {
        self.offset
    }

    /// The span length in bytes.
    #[getter]
    fn len(&self) -> usize {
        self.len
    }

    fn __repr__(&self) -> String {
        format!("Span(offset={}, len={})", self.offset, self.len)
    }
}

// ---------------------------------------------------------------------------
// Element
// ---------------------------------------------------------------------------

/// One framed element of a CGM metafile.
///
/// Obtained from `Document.elements`; instances are immutable and not
/// constructed directly.
#[pyclass(name = "Element", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct Element {
    class_: u8,
    id: u8,
    name: Option<String>,
    class_name: &'static str,
    span: Span,
    partitions: Vec<Span>,
    long_form: bool,
    params: Vec<u8>,
}

impl Element {
    fn from_core(element: &CoreElement, input: &[u8]) -> Self {
        Self {
            class_: element.class,
            id: element.id,
            name: core_name_for(element.class, element.id).map(str::to_string),
            class_name: CLASS_NAMES
                .get(usize::from(element.class))
                .copied()
                .unwrap_or("Unknown"),
            span: Span::from_core(element.span),
            partitions: element
                .partitions
                .iter()
                .map(|span| Span::from_core(*span))
                .collect(),
            long_form: element.long_form,
            params: element.params(input),
        }
    }
}

#[pymethods]
impl Element {
    /// The element class in bits 15 to 12 of the header word (0-7).
    #[getter(class_)]
    fn class_(&self) -> u8 {
        self.class_
    }

    /// The element identifier in bits 11 to 5 of the header word.
    #[getter]
    fn id(&self) -> u8 {
        self.id
    }

    /// The ISO/IEC 8632-1 catalogue name (e.g. "BEGIN METAFILE"); None for
    /// an element outside the inventory.
    #[getter]
    fn name(&self) -> Option<&str> {
        self.name.as_deref()
    }

    /// The class name (e.g. "Delimiter", "Graphical primitive").
    #[getter]
    fn class_name(&self) -> &'static str {
        self.class_name
    }

    /// The byte span of the whole element: header, partition words, data and
    /// padding.
    #[getter]
    fn span(&self) -> Span {
        self.span
    }

    /// The byte spans of the parameter partitions (padding excluded).
    #[getter]
    fn partitions(&self) -> Vec<Span> {
        self.partitions.clone()
    }

    /// Whether the element is framed in the long form.
    #[getter]
    fn long_form(&self) -> bool {
        self.long_form
    }

    /// The element's parameter list: the concatenation of the partitions
    /// without padding (the canonical binary parameter list for a document
    /// parsed from clear text).
    #[getter]
    fn params<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &self.params)
    }

    fn __repr__(&self) -> String {
        let name = match &self.name {
            Some(name) => format!("'{name}'"),
            None => "None".to_string(),
        };
        format!(
            "Element(class_={}, id={}, name={name}, span=Span(offset={}, len={}), long_form={})",
            self.class_,
            self.id,
            self.span.offset,
            self.span.len,
            py_bool(self.long_form)
        )
    }
}

// ---------------------------------------------------------------------------
// Document
// ---------------------------------------------------------------------------

/// A parsed CGM metafile: the walkable element list over its input bytes.
///
/// Obtained from `parse()` (binary encoding, ISO/IEC 8632-3) or
/// `parse_cleartext()` (clear-text encoding, ISO/IEC 8632-4); instances are
/// immutable.
#[pyclass(name = "Document", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq)]
pub struct Document {
    inner: CoreDocument,
}

#[pymethods]
impl Document {
    /// The elements in stream order.
    #[getter]
    fn elements(&self) -> Vec<Element> {
        let input = self.inner.to_bytes();
        self.inner
            .elements()
            .iter()
            .map(|element| Element::from_core(element, input))
            .collect()
    }

    /// The encoding this document was parsed from: "binary" or "clear_text".
    #[getter]
    fn encoding(&self) -> &'static str {
        encoding_name(self.inner.encoding())
    }

    /// The raw input bytes, byte-identical to what was parsed.
    fn to_bytes<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, self.inner.to_bytes())
    }

    /// Serialize this document to canonical clear-text bytes.
    ///
    /// Raises `ClearTextError` when a parameter list cannot be decoded for
    /// rendering.
    fn to_cleartext<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        self.inner
            .to_cleartext()
            .map(|bytes| PyBytes::new(py, &bytes))
            .map_err(|error| ClearTextError::new_err(error.to_string()))
    }

    fn __len__(&self) -> usize {
        self.inner.elements().len()
    }

    fn __repr__(&self) -> String {
        format!(
            "Document(encoding='{}', elements={})",
            self.encoding(),
            self.inner.elements().len()
        )
    }
}

// ---------------------------------------------------------------------------
// Catalogue
// ---------------------------------------------------------------------------

/// One entry of the ISO/IEC 8632-1 element inventory.
#[pyclass(name = "ElementSpec", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct ElementSpec {
    class_: u8,
    id: u8,
    name: String,
    kind: &'static str,
    vocabulary: Option<&'static str>,
}

impl ElementSpec {
    fn from_core(spec: &CoreElementSpec) -> Self {
        Self {
            class_: spec.class,
            id: spec.id,
            name: spec.name.to_string(),
            kind: decode_kind_name(spec.kind),
            vocabulary: spec.vocabulary.map(vocabulary_name),
        }
    }
}

#[pymethods]
impl ElementSpec {
    /// The element class in bits 15 to 12 of the header word.
    #[getter(class_)]
    fn class_(&self) -> u8 {
        self.class_
    }

    /// The element identifier in bits 11 to 5 of the header word.
    #[getter]
    fn id(&self) -> u8 {
        self.id
    }

    /// The element name (e.g. "BEGIN METAFILE").
    #[getter]
    fn name(&self) -> &str {
        &self.name
    }

    /// How the element's parameter list is decoded.
    #[getter]
    fn kind(&self) -> &'static str {
        self.kind
    }

    /// The enumerated vocabulary the element's values map against, if any.
    #[getter]
    fn vocabulary(&self) -> Option<&'static str> {
        self.vocabulary
    }

    fn __repr__(&self) -> String {
        let vocabulary = match self.vocabulary {
            Some(vocabulary) => format!("'{vocabulary}'"),
            None => "None".to_string(),
        };
        format!(
            "ElementSpec(class_={}, id={}, name='{}', kind='{}', vocabulary={vocabulary})",
            self.class_, self.id, self.name, self.kind
        )
    }
}

// ---------------------------------------------------------------------------
// WebCGM 2.1 validation
// ---------------------------------------------------------------------------

/// One typed WebCGM 2.1 profile diagnostic.
#[pyclass(name = "Diagnostic", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct Diagnostic {
    code: &'static str,
    severity: &'static str,
    offset: usize,
    message: String,
}

impl Diagnostic {
    fn from_core(diagnostic: &CoreDiagnostic) -> Self {
        Self {
            code: diagnostic_code_name(diagnostic.code),
            severity: severity_name(diagnostic.severity),
            offset: diagnostic.offset,
            message: diagnostic.message.clone(),
        }
    }
}

#[pymethods]
impl Diagnostic {
    /// The snake-case diagnostic code (e.g. "missing_font_list").
    #[getter]
    fn code(&self) -> &'static str {
        self.code
    }

    /// The diagnostic severity: "error" or "warning".
    #[getter]
    fn severity(&self) -> &'static str {
        self.severity
    }

    /// The byte offset of the offending element (0 for document-level
    /// findings).
    #[getter]
    fn offset(&self) -> usize {
        self.offset
    }

    /// The human-readable finding.
    #[getter]
    fn message(&self) -> &str {
        &self.message
    }

    fn __str__(&self) -> String {
        format!(
            "{} at byte {}: {}",
            self.severity, self.offset, self.message
        )
    }

    fn __repr__(&self) -> String {
        format!(
            "Diagnostic(code='{}', severity='{}', offset={}, message={:?})",
            self.code, self.severity, self.offset, self.message
        )
    }
}

/// The result of validating a document against the WebCGM 2.1 profile:
/// every diagnostic in stream order.
#[pyclass(name = "ValidationReport", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct ValidationReport {
    inner: CoreValidationReport,
}

#[pymethods]
impl ValidationReport {
    /// Every diagnostic in stream order.
    #[getter]
    fn diagnostics(&self) -> Vec<Diagnostic> {
        self.inner
            .diagnostics()
            .iter()
            .map(Diagnostic::from_core)
            .collect()
    }

    /// Whether the document conforms: no error-severity diagnostics.
    fn is_valid(&self) -> bool {
        self.inner.is_valid()
    }

    /// Whether the report holds no diagnostics at all.
    fn is_empty(&self) -> bool {
        self.inner.is_empty()
    }

    /// Whether any diagnostic carries the given code (case-insensitive,
    /// separators ignored: "missing_font_list" or "MissingFontList").
    fn has_code(&self, code: &str) -> bool {
        let wanted = normalize_code(code);
        self.inner
            .diagnostics()
            .iter()
            .any(|diagnostic| normalize_code(diagnostic_code_name(diagnostic.code)) == wanted)
    }

    fn __len__(&self) -> usize {
        self.inner.diagnostics().len()
    }

    fn __str__(&self) -> String {
        self.inner.to_string()
    }

    fn __repr__(&self) -> String {
        format!(
            "ValidationReport(diagnostics={}, valid={})",
            self.inner.diagnostics().len(),
            py_bool(self.inner.is_valid())
        )
    }
}

// ---------------------------------------------------------------------------
// Conformance lens report (diagnostics-v1)
// ---------------------------------------------------------------------------

/// A diagnostics-v1 conformance report: the producer, the profile, the
/// verdict, the severity summary and the diagnostics.
///
/// Obtained from `conform()`. `to_json()` renders the canonical
/// diagnostics-v1 wire JSON (schema version 1); `to_dict()` parses that
/// JSON into a Python dictionary.
#[pyclass(name = "Report", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq)]
pub struct Report {
    inner: CoreDiagnosticsReport,
}

#[pymethods]
impl Report {
    /// Whether the document conforms: the report states no error.
    #[getter]
    fn valid(&self) -> bool {
        self.inner.valid
    }

    /// The producer name: "eikogram-cgm".
    #[getter]
    fn producer_name(&self) -> &str {
        &self.inner.producer.name
    }

    /// The producer version: this package's version.
    #[getter]
    fn producer_version(&self) -> &str {
        &self.inner.producer.version
    }

    /// The diagnostics-v1 profile id: "webcgm-2.1".
    #[getter]
    fn profile_id(&self) -> &str {
        &self.inner.profile.id
    }

    /// The number of error-severity diagnostics (from the summary).
    #[getter]
    fn errors(&self) -> usize {
        self.inner.summary().errors
    }

    /// The number of warning-severity diagnostics (from the summary).
    #[getter]
    fn warnings(&self) -> usize {
        self.inner.summary().warnings
    }

    /// The number of info-severity diagnostics (from the summary).
    #[getter]
    fn infos(&self) -> usize {
        self.inner.summary().infos
    }

    /// The canonical diagnostics-v1 JSON (two-space indent, one trailing
    /// newline).
    fn to_json(&self) -> String {
        self.inner.to_json()
    }

    /// The canonical diagnostics-v1 JSON parsed into a Python dictionary.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let json = py.import("json")?;
        let value = json.call_method1("loads", (self.inner.to_json(),))?;
        value
            .cast_into::<PyDict>()
            .map_err(|_| CgmError::new_err("the canonical report JSON is not an object"))
    }

    fn __repr__(&self) -> String {
        format!(
            "Report(profile='{}', valid={}, errors={}, warnings={}, infos={})",
            self.profile_id(),
            py_bool(self.valid()),
            self.errors(),
            self.warnings(),
            self.infos()
        )
    }
}

// ---------------------------------------------------------------------------
// Framing: ElementHeader, Partition, PrecisionState
// ---------------------------------------------------------------------------

/// A decoded binary element header (ISO/IEC 8632-3).
#[pyclass(name = "ElementHeader", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct ElementHeader {
    class_: u8,
    id: u8,
    length: u8,
    long_form: bool,
}

impl ElementHeader {
    fn from_core(header: CoreElementHeader) -> Self {
        Self {
            class_: header.class,
            id: header.id,
            length: header.length,
            long_form: header.long_form,
        }
    }
}

#[pymethods]
impl ElementHeader {
    #[new]
    fn new(class_: u8, id: u8, length: u8) -> Self {
        Self {
            class_,
            id,
            length,
            long_form: u16::from(length) == LONG_FORM,
        }
    }

    /// Decode a header from the two octets at the start of `data`.
    #[staticmethod]
    #[pyo3(signature = (data, offset = 0))]
    fn decode(data: &Bound<'_, PyAny>, offset: i64) -> PyResult<Self> {
        let bytes = binary_data(data, "data")?;
        CoreElementHeader::decode(&bytes, parse_offset(offset, "offset")?)
            .map(Self::from_core)
            .map_err(parse_error)
    }

    /// Encode a short-form header word (length 0-30).
    #[staticmethod]
    fn encode<'py>(py: Python<'py>, class_: u8, id: u8, length: u8) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &CoreElementHeader::encode(class_, id, length))
    }

    /// Encode a long-form announcement header.
    #[staticmethod]
    fn encode_long<'py>(py: Python<'py>, class_: u8, id: u8) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &CoreElementHeader::encode_long(class_, id))
    }

    /// The class in bits 15 to 12.
    #[getter(class_)]
    fn class_(&self) -> u8 {
        self.class_
    }

    /// The identifier in bits 11 to 5.
    #[getter]
    fn id(&self) -> u8 {
        self.id
    }

    /// The short-form length in bits 4 to 0.
    #[getter]
    fn length(&self) -> u8 {
        self.length
    }

    /// Whether the header announces the long form.
    #[getter]
    fn long_form(&self) -> bool {
        self.long_form
    }

    fn __repr__(&self) -> String {
        format!(
            "ElementHeader(class_={}, id={}, length={}, long_form={})",
            self.class_,
            self.id,
            self.length,
            py_bool(self.long_form)
        )
    }
}

/// One parameter partition: its data span and whether more follow.
#[pyclass(name = "Partition", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Partition {
    data: Span,
    continues: bool,
}

impl Partition {
    fn from_core(partition: CorePartition) -> Self {
        Self {
            data: Span::from_core(partition.data),
            continues: partition.continues,
        }
    }
}

#[pymethods]
impl Partition {
    /// The span of the partition's parameter octets.
    #[getter]
    fn data(&self) -> Span {
        self.data
    }

    /// Whether the partition word set the continuation bit.
    #[getter]
    fn continues(&self) -> bool {
        self.continues
    }

    fn __repr__(&self) -> String {
        format!(
            "Partition(data=Span(offset={}, len={}), continues={})",
            self.data.offset,
            self.data.len,
            py_bool(self.continues)
        )
    }
}

/// The precision state that governs parameter decoding.
#[pyclass(name = "PrecisionState", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct PrecisionState {
    inner: CorePrecisionState,
}

#[pymethods]
impl PrecisionState {
    #[new]
    #[pyo3(signature = (integer_bytes = 2, real = "fixed16_16", index_bytes = 1, colour_bytes = 1, colour_index_bytes = 1))]
    fn new(
        integer_bytes: u8,
        real: &str,
        index_bytes: u8,
        colour_bytes: u8,
        colour_index_bytes: u8,
    ) -> PyResult<Self> {
        Ok(Self {
            inner: CorePrecisionState {
                integer_bytes,
                real: parse_precision(real)?,
                index_bytes,
                colour_bytes,
                colour_index_bytes,
            },
        })
    }

    /// The width of a signed integer parameter in octets.
    #[getter]
    fn integer_bytes(&self) -> u8 {
        self.inner.integer_bytes
    }

    /// The real-number encoding: "fixed16_16", "fixed32_32", "float32" or "float64".
    #[getter]
    fn real(&self) -> &'static str {
        precision_name(self.inner.real)
    }

    /// The width of an index parameter in octets.
    #[getter]
    fn index_bytes(&self) -> u8 {
        self.inner.index_bytes
    }

    /// The width of a colour component parameter in octets.
    #[getter]
    fn colour_bytes(&self) -> u8 {
        self.inner.colour_bytes
    }

    /// The width of a colour index parameter in octets.
    #[getter]
    fn colour_index_bytes(&self) -> u8 {
        self.inner.colour_index_bytes
    }

    /// Read a signed big-endian integer parameter.
    #[pyo3(signature = (data, offset = 0))]
    fn read_int(&self, data: &Bound<'_, PyAny>, offset: i64) -> PyResult<i64> {
        let bytes = binary_data(data, "data")?;
        self.inner
            .read_int(&bytes, parse_offset(offset, "offset")?)
            .map_err(parse_error)
    }

    /// Read an unsigned index parameter.
    #[pyo3(signature = (data, offset = 0))]
    fn read_index(&self, data: &Bound<'_, PyAny>, offset: i64) -> PyResult<i64> {
        let bytes = binary_data(data, "data")?;
        self.inner
            .read_index(&bytes, parse_offset(offset, "offset")?)
            .map_err(parse_error)
    }

    /// Read an unsigned colour component parameter.
    #[pyo3(signature = (data, offset = 0))]
    fn read_colour(&self, data: &Bound<'_, PyAny>, offset: i64) -> PyResult<i64> {
        let bytes = binary_data(data, "data")?;
        self.inner
            .read_colour(&bytes, parse_offset(offset, "offset")?)
            .map_err(parse_error)
    }

    /// Read an unsigned colour index parameter.
    #[pyo3(signature = (data, offset = 0))]
    fn read_colour_index(&self, data: &Bound<'_, PyAny>, offset: i64) -> PyResult<i64> {
        let bytes = binary_data(data, "data")?;
        self.inner
            .read_colour_index(&bytes, parse_offset(offset, "offset")?)
            .map_err(parse_error)
    }

    /// Read a real parameter in the state's real encoding.
    #[pyo3(signature = (data, offset = 0))]
    fn read_real(&self, data: &Bound<'_, PyAny>, offset: i64) -> PyResult<f64> {
        let bytes = binary_data(data, "data")?;
        self.inner
            .read_real(&bytes, parse_offset(offset, "offset")?)
            .map_err(parse_error)
    }

    fn __repr__(&self) -> String {
        format!(
            "PrecisionState(integer_bytes={}, real='{}', index_bytes={}, colour_bytes={}, colour_index_bytes={})",
            self.inner.integer_bytes,
            precision_name(self.inner.real),
            self.inner.index_bytes,
            self.inner.colour_bytes,
            self.inner.colour_index_bytes
        )
    }
}

// ---------------------------------------------------------------------------
// The Eikogram drawing projection
// ---------------------------------------------------------------------------

/// The Eikogram Drawing Model canvas: output dimensions and scale.
#[pyclass(name = "Canvas", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq)]
pub struct Canvas {
    inner: ::eikogram::Canvas,
}

#[pymethods]
impl Canvas {
    /// The canvas width in output pixels.
    #[getter]
    fn width(&self) -> f64 {
        self.inner.width
    }

    /// The canvas height in output pixels.
    #[getter]
    fn height(&self) -> f64 {
        self.inner.height
    }

    /// The device-units-per-canvas-unit scale (1 for the identity mapping).
    #[getter]
    fn scale(&self) -> u64 {
        self.inner.scale
    }

    /// The preamble anchor (tx, ty) applied to all content.
    #[getter]
    fn preamble(&self) -> (f64, f64) {
        (self.inner.preamble.tx, self.inner.preamble.ty)
    }

    fn __repr__(&self) -> String {
        format!(
            "Canvas(width={:?}, height={:?}, scale={})",
            self.inner.width, self.inner.height, self.inner.scale
        )
    }
}

/// An Eikogram Drawing: the format-free drawing projected from a CGM document.
///
/// Obtained from `project()` or `document_to_drawing()`; pass it to
/// `drawing_to_cgm_bytes()` or `drawing_to_document()` to lower it back to
/// CGM.
#[pyclass(name = "Drawing", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq)]
pub struct Drawing {
    inner: ::eikogram::Drawing,
}

#[pymethods]
impl Drawing {
    /// The drawing canvas.
    #[getter]
    fn canvas(&self) -> Canvas {
        Canvas {
            inner: self.inner.canvas.clone(),
        }
    }

    /// The number of display-list items in the drawing.
    fn __len__(&self) -> usize {
        self.inner.items.len()
    }

    fn __repr__(&self) -> String {
        format!(
            "Drawing(width={:?}, height={:?}, items={})",
            self.inner.canvas.width,
            self.inner.canvas.height,
            self.inner.items.len()
        )
    }
}

/// One recorded projection loss: a stable machine-readable code and a
/// human-readable detail.
#[pyclass(name = "LossEntry", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct LossEntry {
    code: String,
    detail: String,
}

impl LossEntry {
    fn from_core(entry: &::eikogram::LossEntry) -> Self {
        Self {
            code: entry.code.clone(),
            detail: entry.detail.clone(),
        }
    }
}

#[pymethods]
impl LossEntry {
    /// The stable machine-readable loss code (e.g. "cgm-gdp").
    #[getter]
    fn code(&self) -> &str {
        &self.code
    }

    /// The human-readable detail.
    #[getter]
    fn detail(&self) -> &str {
        &self.detail
    }

    fn __str__(&self) -> String {
        format!("{}: {}", self.code, self.detail)
    }

    fn __repr__(&self) -> String {
        format!("LossEntry(code='{}', detail={:?})", self.code, self.detail)
    }
}

/// The report a projection carries: empty when faithful, one entry per loss
/// when lossy. It doubles as the projection error.
#[pyclass(name = "LossReport", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq, Eq)]
pub struct LossReport {
    inner: CoreLossReport,
}

#[pymethods]
impl LossReport {
    /// The recorded losses in order.
    #[getter]
    fn entries(&self) -> Vec<LossEntry> {
        self.inner
            .entries()
            .iter()
            .map(LossEntry::from_core)
            .collect()
    }

    /// Whether the projection lost nothing.
    fn is_faithful(&self) -> bool {
        self.inner.is_faithful()
    }

    fn __len__(&self) -> usize {
        self.inner.entries().len()
    }

    fn __iter__(slf: PyRef<'_, Self>) -> PyResult<Py<PyAny>> {
        let entries: Vec<LossEntry> = slf
            .inner
            .entries()
            .iter()
            .map(LossEntry::from_core)
            .collect();
        let list = PyList::new(slf.py(), entries)?;
        Ok(list.call_method0("__iter__")?.unbind())
    }

    fn __str__(&self) -> String {
        self.inner.to_string()
    }

    fn __repr__(&self) -> String {
        if self.inner.is_faithful() {
            "LossReport(faithful)".to_string()
        } else {
            format!("LossReport(entries={})", self.inner.entries().len())
        }
    }
}

/// The result of a CGM-to-drawing projection: the partial drawing plus the
/// report of everything the drawing model could not carry.
#[pyclass(name = "Projection", module = "eikogram_cgm", frozen, eq)]
#[derive(Clone, PartialEq)]
pub struct Projection {
    drawing: ::eikogram::Drawing,
    losses: CoreLossReport,
}

#[pymethods]
impl Projection {
    /// The projected drawing (partial when the projection is lossy).
    #[getter]
    fn drawing(&self) -> Drawing {
        Drawing {
            inner: self.drawing.clone(),
        }
    }

    /// The report of everything the drawing model could not carry.
    #[getter]
    fn losses(&self) -> LossReport {
        LossReport {
            inner: self.losses.clone(),
        }
    }

    /// Whether the projection lost nothing.
    fn is_faithful(&self) -> bool {
        self.losses.is_faithful()
    }

    fn __repr__(&self) -> String {
        format!(
            "Projection(drawing=Drawing(width={:?}, height={:?}, items={}), losses={})",
            self.drawing.canvas.width,
            self.drawing.canvas.height,
            self.drawing.items.len(),
            self.losses.entries().len()
        )
    }
}

// ---------------------------------------------------------------------------
// Module functions
// ---------------------------------------------------------------------------

/// Parse a CGM metafile in the binary encoding (ISO/IEC 8632-3).
///
/// Frames every element per the ISO/IEC 8632-3 header and partition rules.
/// Raises `ParseError` (a `CgmError`, a subclass of `ValueError`) when the
/// input is malformed.
#[pyfunction]
fn parse(data: &Bound<'_, PyAny>) -> PyResult<Document> {
    let bytes = binary_data(data, "data")?;
    CoreDocument::parse(&bytes)
        .map(|inner| Document { inner })
        .map_err(parse_error)
}

/// Parse a CGM metafile in the clear-text encoding (ISO/IEC 8632-4).
///
/// `data` is the clear-text source, either a `str` or bytes. Raises
/// `ClearTextError` (a `CgmError`, a subclass of `ValueError`) with the byte
/// offset of the fault when the text is malformed.
#[pyfunction]
fn parse_cleartext(data: &Bound<'_, PyAny>) -> PyResult<Document> {
    let bytes = match data.extract::<String>() {
        Ok(text) => text.into_bytes(),
        Err(_) => binary_data(data, "data")?,
    };
    CoreDocument::parse_cleartext(&bytes)
        .map(|inner| Document { inner })
        .map_err(|error| ClearTextError::new_err(error.to_string()))
}

/// Validate a document against the WebCGM 2.1 profile.
#[pyfunction]
fn validate(document: PyRef<'_, Document>) -> ValidationReport {
    ValidationReport {
        inner: core_validate(&document.inner),
    }
}

/// Run the CGM conformance lens: the WebCGM 2.1 profile rendered as a
/// diagnostics-v1 `Report`.
///
/// `input` is either raw CGM bytes (binary ISO/IEC 8632-3 or clear text
/// ISO/IEC 8632-4, detected from the input) or a parsed `Document`.
/// `profile` is `None` (the default), `"webcgm21"` or `"webcgm-2.1"`; any
/// other name raises `CgmError`. Raises `ParseError` when the bytes are not
/// a parseable CGM metafile in either encoding.
///
/// The report's producer is `eikogram-cgm` at this package's version
/// (`eikogram_cgm.__version__`).
#[pyfunction]
#[pyo3(signature = (input, profile = None))]
fn conform(input: &Bound<'_, PyAny>, profile: Option<&str>) -> PyResult<Report> {
    let mut inner = if input.is_instance_of::<Document>() {
        accepts_conform_profile(profile).map_err(conform_error)?;
        let document: PyRef<'_, Document> = input.extract()?;
        core_conform_validate_document(&document.inner)
    } else {
        let bytes = binary_data(input, "input")?;
        core_conform_validate(&bytes, profile).map_err(conform_error)?
    };
    // The lens reports the eikogram-cgm crate's version; from Python the
    // installed product is this distribution, so the report carries its
    // version instead.
    inner.producer.version = env!("CARGO_PKG_VERSION").to_string();
    Ok(Report { inner })
}

/// Project a parsed CGM document into the Eikogram Drawing Model.
///
/// Returns the partial drawing even when the projection is lossy, together
/// with the loss report.
#[pyfunction]
fn project(document: PyRef<'_, Document>) -> Projection {
    let projection = projection::project(&document.inner);
    Projection {
        drawing: projection.drawing,
        losses: projection.losses,
    }
}

/// Project a parsed CGM document into the Eikogram Drawing Model, refusing
/// any loss.
///
/// Raises `LossError` when the CGM stream carries drawing content the
/// drawing model cannot carry (or a parameter list that does not decode);
/// the error's `losses` attribute holds the `LossReport`.
#[pyfunction]
fn document_to_drawing(py: Python<'_>, document: PyRef<'_, Document>) -> PyResult<Drawing> {
    projection::document_to_drawing(&document.inner)
        .map(|inner| Drawing { inner })
        .map_err(|report| loss_error(py, report))
}

/// Lower a drawing to canonical CGM binary bytes.
///
/// Raises `LossError` when the drawing carries something CGM cannot express;
/// the error's `losses` attribute holds the `LossReport`.
#[pyfunction]
fn drawing_to_cgm_bytes<'py>(
    py: Python<'py>,
    drawing: PyRef<'_, Drawing>,
) -> PyResult<Bound<'py, PyBytes>> {
    projection::drawing_to_cgm_bytes(&drawing.inner)
        .map(|bytes| PyBytes::new(py, &bytes))
        .map_err(|report| loss_error(py, report))
}

/// Lower a drawing to a parsed CGM `Document`.
///
/// Raises `LossError` when the drawing cannot be expressed faithfully in
/// CGM; the error's `losses` attribute holds the `LossReport`.
#[pyfunction]
fn drawing_to_document(py: Python<'_>, drawing: PyRef<'_, Drawing>) -> PyResult<Document> {
    projection::drawing_to_document(&drawing.inner)
        .map(|inner| Document { inner })
        .map_err(|report| loss_error(py, report))
}

/// Look up an element of the ISO/IEC 8632-1 inventory by class and id.
#[pyfunction]
fn spec_for(class_: u8, id: u8) -> Option<ElementSpec> {
    core_spec_for(class_, id).map(ElementSpec::from_core)
}

/// The ISO/IEC 8632-1 inventory name for a class and identifier.
#[pyfunction]
fn name_for(class_: u8, id: u8) -> Option<String> {
    core_name_for(class_, id).map(str::to_string)
}

/// Read one parameter partition word at `position` and the parameter octets
/// after it. Returns `(partition, next_position)`.
#[pyfunction]
#[pyo3(signature = (data, position, offset = 0))]
fn read_partition(
    data: &Bound<'_, PyAny>,
    position: i64,
    offset: i64,
) -> PyResult<(Partition, usize)> {
    let bytes = binary_data(data, "data")?;
    let offset = parse_offset(offset, "offset")?;
    let position = parse_offset(position, "position")?;
    core_read_partition(&bytes, offset, position)
        .map(|(partition, next)| (Partition::from_core(partition), next))
        .map_err(parse_error)
}

/// Read a signed big-endian integer of `width` octets.
#[pyfunction]
#[pyo3(signature = (data, width, offset = 0))]
fn read_signed(data: &Bound<'_, PyAny>, width: i64, offset: i64) -> PyResult<i64> {
    let bytes = binary_data(data, "data")?;
    core_read_signed(&bytes, parse_width(width)?, parse_offset(offset, "offset")?)
        .map_err(parse_error)
}

/// Read an unsigned big-endian integer of `width` octets.
#[pyfunction]
#[pyo3(signature = (data, width, offset = 0))]
fn read_unsigned(data: &Bound<'_, PyAny>, width: i64, offset: i64) -> PyResult<i64> {
    let bytes = binary_data(data, "data")?;
    core_read_unsigned(&bytes, parse_width(width)?, parse_offset(offset, "offset")?)
        .map_err(parse_error)
}

// ---------------------------------------------------------------------------
// Module registration
// ---------------------------------------------------------------------------

/// Python bindings for the eikogram-cgm CGM (ISO/IEC 8632) metafile model.
#[pymodule]
fn eikogram_cgm(module: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = module.py();
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add("CgmError", py.get_type::<CgmError>())?;
    module.add("ParseError", py.get_type::<ParseError>())?;
    module.add("ClearTextError", py.get_type::<ClearTextError>())?;
    module.add("LossError", py.get_type::<LossError>())?;
    module.add_class::<Span>()?;
    module.add_class::<Element>()?;
    module.add_class::<Document>()?;
    module.add_class::<ElementSpec>()?;
    module.add_class::<Diagnostic>()?;
    module.add_class::<ValidationReport>()?;
    module.add_class::<Report>()?;
    module.add_class::<ElementHeader>()?;
    module.add_class::<Partition>()?;
    module.add_class::<PrecisionState>()?;
    module.add_class::<Canvas>()?;
    module.add_class::<Drawing>()?;
    module.add_class::<LossEntry>()?;
    module.add_class::<LossReport>()?;
    module.add_class::<Projection>()?;
    module.add_function(wrap_pyfunction!(parse, module)?)?;
    module.add_function(wrap_pyfunction!(parse_cleartext, module)?)?;
    module.add_function(wrap_pyfunction!(validate, module)?)?;
    module.add_function(wrap_pyfunction!(conform, module)?)?;
    module.add_function(wrap_pyfunction!(project, module)?)?;
    module.add_function(wrap_pyfunction!(document_to_drawing, module)?)?;
    module.add_function(wrap_pyfunction!(drawing_to_cgm_bytes, module)?)?;
    module.add_function(wrap_pyfunction!(drawing_to_document, module)?)?;
    module.add_function(wrap_pyfunction!(spec_for, module)?)?;
    module.add_function(wrap_pyfunction!(name_for, module)?)?;
    module.add_function(wrap_pyfunction!(read_partition, module)?)?;
    module.add_function(wrap_pyfunction!(read_signed, module)?)?;
    module.add_function(wrap_pyfunction!(read_unsigned, module)?)?;
    let inventory: Vec<ElementSpec> = CORE_INVENTORY.iter().map(ElementSpec::from_core).collect();
    module.add("INVENTORY", PyTuple::new(py, inventory)?)?;
    module.add("CLASS_NAMES", PyTuple::new(py, CLASS_NAMES)?)?;
    module.add("LONG_FORM", LONG_FORM)?;
    module.add("CONTINUATION", CONTINUATION)?;
    module.add("PARTITION_LENGTH", PARTITION_LENGTH)?;
    // maturin's generated package wrapper re-exports through `import *`,
    // which follows `__all__` — keep `__version__` in it so
    // `eikogram_cgm.__version__` is visible. Set it last: PyO3 appends every
    // name added through `PyModule::add` to an existing list-valued `__all__`.
    module.add(
        "__all__",
        vec![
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
        ],
    )?;
    Ok(())
}
