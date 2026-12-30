"""Type stubs for the ``eikogram_cgm`` extension module.

CGM (ISO/IEC 8632) metafile model: binary-encoding framing (ISO/IEC 8632-3),
the clear-text encoding (ISO/IEC 8632-4), the ISO/IEC 8632-1 element
catalogue, the precision machinery, WebCGM 2.1 profile validation, the
diagnostics-v1 conformance report and the Eikogram Drawing Model projection.

Exported names are also available as attributes of ``eikogram_cgm``.
"""

from typing import Any, Iterator, Literal

__version__: str
__all__: list[str]

Encoding = Literal["binary", "clear_text"]
"""The ISO/IEC 8632 encoding a document was parsed from."""

Precision = Literal["fixed16_16", "fixed32_32", "float32", "float64"]
"""How real parameters are encoded."""

Severity = Literal["error", "warning"]
"""The severity of a WebCGM 2.1 profile diagnostic."""

DiagnosticCode = Literal[
    "non_binary_encoding",
    "missing_begin_metafile",
    "missing_end_metafile",
    "missing_metafile_version",
    "unsupported_metafile_version",
    "missing_metafile_description",
    "duplicate_element",
    "missing_profile_id",
    "missing_profile_edition",
    "missing_colour_class",
    "missing_metafile_element_list",
    "missing_character_coding_announcer",
    "invalid_character_coding_announcer",
    "missing_scaling_mode",
    "invalid_scaling_mode",
    "missing_begin_picture",
    "multiple_pictures",
    "missing_begin_picture_body",
    "missing_end_picture",
    "picture_structure",
    "prohibited_element",
    "element_requires_version",
    "unknown_element",
    "invalid_vdc_extent",
    "invalid_clip_rectangle",
    "invalid_precision",
    "prohibited_interior_style",
    "missing_font_list",
    "missing_character_set_list",
]
"""The snake-case code of a WebCGM 2.1 profile diagnostic."""

DecodeKind = Literal[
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
]
"""How an element's parameter list is decoded."""

Vocabulary = Literal[
    "coding_announcers",
    "colour_selection_modes",
    "interior_styles",
    "on_off",
    "scaling_modes",
    "specification_modes",
    "text_paths",
    "text_precisions",
    "vdc_types",
]
"""An enumerated vocabulary the decoder maps integer values against."""

class CgmError(ValueError):
    """Base class for eikogram-cgm errors."""

class ParseError(CgmError):
    """A binary CGM framing error (ISO/IEC 8632-3), naming the cause and the byte offset."""

class ClearTextError(CgmError):
    """A clear-text CGM encoding error (ISO/IEC 8632-4), naming the cause and the byte offset."""

class LossError(CgmError):
    """A lossy Eikogram projection; ``losses`` holds the LossReport naming every loss."""

    losses: LossReport

class Span:
    """A byte range in the document input."""

    def __init__(self, offset: int, len: int) -> None: ...
    @property
    def offset(self) -> int:
        """The byte offset of the span in the document input."""

    @property
    def len(self) -> int:
        """The span length in bytes."""

class Element:
    """One framed element of a CGM metafile (immutable)."""

    @property
    def class_(self) -> int:
        """The element class in bits 15 to 12 of the header word (0-7)."""

    @property
    def id(self) -> int:
        """The element identifier in bits 11 to 5 of the header word."""

    @property
    def name(self) -> str | None:
        """The ISO/IEC 8632-1 catalogue name; ``None`` outside the inventory."""

    @property
    def class_name(self) -> str:
        """The class name (e.g. ``"Delimiter"``, ``"Graphical primitive"``)."""

    @property
    def span(self) -> Span:
        """The byte span of the whole element."""

    @property
    def partitions(self) -> list[Span]:
        """The byte spans of the parameter partitions (padding excluded)."""

    @property
    def long_form(self) -> bool:
        """Whether the element is framed in the long form."""

    @property
    def params(self) -> bytes:
        """The parameter list: partitions concatenated, padding excluded."""

class Document:
    """A parsed CGM metafile: the walkable element list over its input bytes."""

    @property
    def elements(self) -> list[Element]:
        """The elements in stream order (a fresh list on every access)."""

    @property
    def encoding(self) -> Encoding:
        """``"binary"`` or ``"clear_text"``."""

    def to_bytes(self) -> bytes:
        """The raw input bytes, byte-identical to what was parsed."""

    def to_cleartext(self) -> bytes:
        """Serialize this document to canonical clear-text bytes."""

    def __len__(self) -> int:
        """The number of elements in the document."""

class ElementSpec:
    """One entry of the ISO/IEC 8632-1 element inventory."""

    @property
    def class_(self) -> int:
        """The element class in bits 15 to 12 of the header word."""

    @property
    def id(self) -> int:
        """The element identifier in bits 11 to 5 of the header word."""

    @property
    def name(self) -> str:
        """The element name (e.g. ``"BEGIN METAFILE"``)."""

    @property
    def kind(self) -> DecodeKind:
        """How the element's parameter list is decoded."""

    @property
    def vocabulary(self) -> Vocabulary | None:
        """The enumerated vocabulary the element's values map against, if any."""

class Diagnostic:
    """One typed WebCGM 2.1 profile diagnostic."""

    @property
    def code(self) -> DiagnosticCode:
        """The snake-case diagnostic code (e.g. ``"missing_font_list"``)."""

    @property
    def severity(self) -> Severity:
        """``"error"`` or ``"warning"``."""

    @property
    def offset(self) -> int:
        """The byte offset of the offending element (0 for document-level findings)."""

    @property
    def message(self) -> str:
        """The human-readable finding."""

    def __str__(self) -> str:
        """``"<severity> at byte <offset>: <message>"``."""

class ValidationReport:
    """The result of validating a document against the WebCGM 2.1 profile."""

    @property
    def diagnostics(self) -> list[Diagnostic]:
        """Every diagnostic in stream order."""

    def is_valid(self) -> bool:
        """Whether the document conforms: no error-severity diagnostics."""

    def is_empty(self) -> bool:
        """Whether the report holds no diagnostics at all."""

    def has_code(self, code: str) -> bool:
        """Whether any diagnostic carries ``code`` (separators ignored)."""

    def __len__(self) -> int:
        """The number of diagnostics."""

    def __str__(self) -> str:
        """One line per diagnostic; a note when there are none."""

class Report:
    """A diagnostics-v1 conformance report (schema version 1), from
    ``conform()``: the producer, the profile, the verdict, the severity
    summary and the diagnostics."""

    @property
    def valid(self) -> bool:
        """Whether the document conforms: the report states no error."""

    @property
    def producer_name(self) -> str:
        """The producer name (``"eikogram-cgm"``)."""

    @property
    def producer_version(self) -> str:
        """The producer version: the ``eikogram-cgm`` engine crate's version (e.g. ``"0.1.2"``)."""

    @property
    def profile_id(self) -> str:
        """The diagnostics-v1 profile id (``"webcgm-2.1"``)."""

    @property
    def errors(self) -> int:
        """The number of error-severity diagnostics."""

    @property
    def warnings(self) -> int:
        """The number of warning-severity diagnostics."""

    @property
    def infos(self) -> int:
        """The number of info-severity diagnostics."""

    def to_json(self) -> str:
        """The canonical diagnostics-v1 JSON (two-space indent, one trailing newline)."""

    def to_dict(self) -> dict[str, Any]:
        """The canonical diagnostics-v1 JSON parsed into a dictionary."""

class ElementHeader:
    """A decoded binary element header (ISO/IEC 8632-3)."""

    def __init__(self, class_: int, id: int, length: int) -> None: ...
    @staticmethod
    def decode(data: bytes | bytearray, offset: int = 0) -> ElementHeader:
        """Decode a header from the two octets at the start of ``data``."""

    @staticmethod
    def encode(class_: int, id: int, length: int) -> bytes:
        """Encode a short-form header word (length 0-30)."""

    @staticmethod
    def encode_long(class_: int, id: int) -> bytes:
        """Encode a long-form announcement header."""

    @property
    def class_(self) -> int:
        """The class in bits 15 to 12."""

    @property
    def id(self) -> int:
        """The identifier in bits 11 to 5."""

    @property
    def length(self) -> int:
        """The short-form length in bits 4 to 0."""

    @property
    def long_form(self) -> bool:
        """Whether the header announces the long form."""

class Partition:
    """One parameter partition: its data span and whether more follow."""

    @property
    def data(self) -> Span:
        """The span of the partition's parameter octets."""

    @property
    def continues(self) -> bool:
        """Whether the partition word set the continuation bit."""

class PrecisionState:
    """The precision state that governs parameter decoding."""

    def __init__(
        self,
        integer_bytes: int = 2,
        real: Precision = "fixed16_16",
        index_bytes: int = 1,
        colour_bytes: int = 1,
        colour_index_bytes: int = 1,
    ) -> None: ...
    @property
    def integer_bytes(self) -> int:
        """The width of a signed integer parameter in octets."""

    @property
    def real(self) -> Precision:
        """The real-number encoding."""

    @property
    def index_bytes(self) -> int:
        """The width of an index parameter in octets."""

    @property
    def colour_bytes(self) -> int:
        """The width of a colour component parameter in octets."""

    @property
    def colour_index_bytes(self) -> int:
        """The width of a colour index parameter in octets."""

    def read_int(self, data: bytes | bytearray, offset: int = 0) -> int:
        """Read a signed big-endian integer parameter."""

    def read_index(self, data: bytes | bytearray, offset: int = 0) -> int:
        """Read an unsigned index parameter."""

    def read_colour(self, data: bytes | bytearray, offset: int = 0) -> int:
        """Read an unsigned colour component parameter."""

    def read_colour_index(self, data: bytes | bytearray, offset: int = 0) -> int:
        """Read an unsigned colour index parameter."""

    def read_real(self, data: bytes | bytearray, offset: int = 0) -> float:
        """Read a real parameter in the state's real encoding."""

class Canvas:
    """The Eikogram Drawing Model canvas: output dimensions and scale."""

    @property
    def width(self) -> float:
        """The canvas width in output pixels."""

    @property
    def height(self) -> float:
        """The canvas height in output pixels."""

    @property
    def scale(self) -> int:
        """The device-units-per-canvas-unit scale (1 for the identity mapping)."""

    @property
    def preamble(self) -> tuple[float, float]:
        """The preamble anchor ``(tx, ty)`` applied to all content."""

class Drawing:
    """An Eikogram Drawing: the format-free drawing projected from a CGM document."""

    @property
    def canvas(self) -> Canvas:
        """The drawing canvas."""

    def __len__(self) -> int:
        """The number of display-list items in the drawing."""

class LossEntry:
    """One recorded projection loss: a stable code and a human-readable detail."""

    @property
    def code(self) -> str:
        """The stable machine-readable loss code (e.g. ``"cgm-gdp"``)."""

    @property
    def detail(self) -> str:
        """The human-readable detail."""

    def __str__(self) -> str:
        """``"<code>: <detail>"``."""

class LossReport:
    """The report a projection carries: empty when faithful, one entry per loss
    when lossy. It doubles as the projection error."""

    @property
    def entries(self) -> list[LossEntry]:
        """The recorded losses in order."""

    def is_faithful(self) -> bool:
        """Whether the projection lost nothing."""

    def __len__(self) -> int:
        """The number of recorded losses."""

    def __iter__(self) -> Iterator[LossEntry]:
        """Iterate the recorded losses in order."""

    def __str__(self) -> str:
        """``"faithful projection"`` or ``"<code>: <detail>; ..."``."""

class Projection:
    """The result of a CGM-to-drawing projection: the partial drawing plus the
    report of everything the drawing model could not carry."""

    @property
    def drawing(self) -> Drawing:
        """The projected drawing (partial when the projection is lossy)."""

    @property
    def losses(self) -> LossReport:
        """The report of everything the drawing model could not carry."""

    def is_faithful(self) -> bool:
        """Whether the projection lost nothing."""

INVENTORY: tuple[ElementSpec, ...]
"""Every element the ISO/IEC 8632-1 inventory names, ordered by class and id."""

CLASS_NAMES: tuple[str, ...]
"""The names of the eight element classes the header's four class bits encode."""

LONG_FORM: int
"""The parameter length in a short-form header that announces the long form (31)."""

CONTINUATION: int
"""The continuation bit of a partition word (0x8000)."""

PARTITION_LENGTH: int
"""The partition-length mask of a partition word (0x7FFF)."""

def parse(data: bytes | bytearray) -> Document:
    """Parse a CGM metafile in the binary encoding (ISO/IEC 8632-3).

    Raises ``ParseError`` when the input is malformed.
    """

def parse_cleartext(data: bytes | bytearray | str) -> Document:
    """Parse a CGM metafile in the clear-text encoding (ISO/IEC 8632-4).

    ``data`` is the clear-text source, either a ``str`` or bytes. Raises
    ``ClearTextError`` with the byte offset of the fault when malformed.
    """

def validate(document: Document) -> ValidationReport:
    """Validate a document against the WebCGM 2.1 profile."""

def conform(input: Document | bytes | bytearray, profile: str | None = None) -> Report:
    """Run the CGM conformance lens: the WebCGM 2.1 profile as a diagnostics-v1 ``Report``.

    ``input`` is raw CGM bytes (binary or clear text, detected from the
    input) or a parsed ``Document``. ``profile`` is ``None`` (the default),
    ``"webcgm21"`` or ``"webcgm-2.1"``; any other name raises ``CgmError``.
    Raises ``ParseError`` when the bytes are not a parseable CGM metafile.
    """

def project(document: Document) -> Projection:
    """Project a parsed CGM document into the Eikogram Drawing Model.

    Returns the partial drawing even when the projection is lossy, together
    with the loss report.
    """

def document_to_drawing(document: Document) -> Drawing:
    """Project a parsed CGM document into the Eikogram Drawing Model, refusing any loss.

    Raises ``LossError`` when the projection is lossy; ``exc.losses`` holds
    the ``LossReport``.
    """

def drawing_to_cgm_bytes(drawing: Drawing) -> bytes:
    """Lower a drawing to canonical CGM binary bytes.

    Raises ``LossError`` when the drawing carries something CGM cannot
    express; ``exc.losses`` holds the ``LossReport``.
    """

def drawing_to_document(drawing: Drawing) -> Document:
    """Lower a drawing to a parsed CGM ``Document``.

    Raises ``LossError`` when the drawing cannot be expressed faithfully in
    CGM; ``exc.losses`` holds the ``LossReport``.
    """

def spec_for(class_: int, id: int) -> ElementSpec | None:
    """Look up an element of the ISO/IEC 8632-1 inventory by class and id."""

def name_for(class_: int, id: int) -> str | None:
    """The ISO/IEC 8632-1 inventory name for a class and identifier."""

def read_partition(
    data: bytes | bytearray, position: int, offset: int = 0
) -> tuple[Partition, int]:
    """Read one parameter partition word at ``position`` and the parameter
    octets after it. Returns ``(partition, next_position)``."""

def read_signed(data: bytes | bytearray, width: int, offset: int = 0) -> int:
    """Read a signed big-endian integer of ``width`` octets."""

def read_unsigned(data: bytes | bytearray, width: int, offset: int = 0) -> int:
    """Read an unsigned big-endian integer of ``width`` octets."""
