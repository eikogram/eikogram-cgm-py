"""Typed usage sample for the eikogram_cgm stubs; checked with mypy --strict in CI.

Not collected by pytest (the file name does not match the test pattern).
"""

import eikogram_cgm

document: eikogram_cgm.Document = eikogram_cgm.parse(b"")
text_document: eikogram_cgm.Document = eikogram_cgm.parse_cleartext("BEGMF 'p';")
encoded: eikogram_cgm.Encoding = document.encoding

elements: list[eikogram_cgm.Element] = document.elements
element: eikogram_cgm.Element = elements[0]
class_number: int = element.class_
identifier: int = element.id
name: str | None = element.name
class_name: str = element.class_name
span: eikogram_cgm.Span = element.span
span_offset: int = span.offset
span_len: int = span.len
partitions: list[eikogram_cgm.Span] = element.partitions
long_form: bool = element.long_form
params: bytes = element.params
raw: bytes = document.to_bytes()
cleartext: bytes = document.to_cleartext()
element_count: int = len(document)

report: eikogram_cgm.ValidationReport = eikogram_cgm.validate(document)
valid: bool = report.is_valid()
empty: bool = report.is_empty()
has_font_code: bool = report.has_code("missing_font_list")
diagnostics: list[eikogram_cgm.Diagnostic] = report.diagnostics
for diagnostic in diagnostics:
    code: eikogram_cgm.DiagnosticCode = diagnostic.code
    severity: eikogram_cgm.Severity = diagnostic.severity
    diagnostic_offset: int = diagnostic.offset
    message: str = diagnostic.message

conform_report: eikogram_cgm.Report = eikogram_cgm.conform(document)
conform_from_bytes: eikogram_cgm.Report = eikogram_cgm.conform(
    document.to_bytes(), "webcgm21"
)
conform_from_document: eikogram_cgm.Report = eikogram_cgm.conform(
    document, None
)
conform_valid: bool = conform_report.valid
conform_producer_name: str = conform_report.producer_name
conform_producer_version: str = conform_report.producer_version
conform_profile_id: str = conform_report.profile_id
conform_errors: int = conform_report.errors
conform_warnings: int = conform_report.warnings
conform_infos: int = conform_report.infos
conform_json: str = conform_report.to_json()
conform_dict: dict[str, object] = conform_report.to_dict()

projection: eikogram_cgm.Projection = eikogram_cgm.project(document)
faithful: bool = projection.is_faithful()
drawing: eikogram_cgm.Drawing = projection.drawing
losses: eikogram_cgm.LossReport = projection.losses
loss_count: int = len(losses)
loss_entries: list[eikogram_cgm.LossEntry] = losses.entries
for entry in losses:
    loss_code: str = entry.code
    loss_detail: str = entry.detail

canvas: eikogram_cgm.Canvas = drawing.canvas
canvas_width: float = canvas.width
canvas_height: float = canvas.height
canvas_scale: int = canvas.scale
anchor: tuple[float, float] = canvas.preamble
item_count: int = len(drawing)

lowered_drawing: eikogram_cgm.Drawing = eikogram_cgm.document_to_drawing(document)
lowered_bytes: bytes = eikogram_cgm.drawing_to_cgm_bytes(lowered_drawing)
lowered_document: eikogram_cgm.Document = eikogram_cgm.drawing_to_document(
    lowered_drawing
)

spec: eikogram_cgm.ElementSpec | None = eikogram_cgm.spec_for(0, 1)
inventory_name: str | None = eikogram_cgm.name_for(0, 1)
inventory: tuple[eikogram_cgm.ElementSpec, ...] = eikogram_cgm.INVENTORY
for entry_spec in inventory:
    spec_kind: eikogram_cgm.DecodeKind = entry_spec.kind
    spec_vocabulary: eikogram_cgm.Vocabulary | None = entry_spec.vocabulary

header: eikogram_cgm.ElementHeader = eikogram_cgm.ElementHeader.decode(b"\x00\x01")
header_bytes: bytes = eikogram_cgm.ElementHeader.encode(0, 1, 0)
long_header: bytes = eikogram_cgm.ElementHeader.encode_long(0, 1)
constructed_header: eikogram_cgm.ElementHeader = eikogram_cgm.ElementHeader(0, 1, 0)
header_length: int = header.length
header_long_form: bool = header.long_form
class_names: tuple[str, ...] = eikogram_cgm.CLASS_NAMES
long_form_marker: int = eikogram_cgm.LONG_FORM
continuation_bit: int = eikogram_cgm.CONTINUATION
partition_length_mask: int = eikogram_cgm.PARTITION_LENGTH

partition_result: tuple[eikogram_cgm.Partition, int] = eikogram_cgm.read_partition(
    b"\x00\x02\x00\x00", 0
)
partition, next_position = partition_result
partition_span: eikogram_cgm.Span = partition.data
partition_continues: bool = partition.continues

signed_value: int = eikogram_cgm.read_signed(b"\xff", 1)
unsigned_value: int = eikogram_cgm.read_unsigned(b"\xff", 1)

state: eikogram_cgm.PrecisionState = eikogram_cgm.PrecisionState(
    integer_bytes=2,
    real="fixed16_16",
    index_bytes=1,
    colour_bytes=1,
    colour_index_bytes=1,
)
real_precision: eikogram_cgm.Precision = state.real
integer_value: int = state.read_int(b"\x00\x01")
real_value: float = state.read_real(b"\x00\x00\x00\x00")

try:
    eikogram_cgm.parse(b"\x00")
except eikogram_cgm.ParseError as parse_exc:
    parse_message: str = str(parse_exc)
except eikogram_cgm.CgmError as cgm_exc:
    other_message: str = str(cgm_exc)

try:
    eikogram_cgm.document_to_drawing(document)
except eikogram_cgm.LossError as loss_exc:
    loss_report: eikogram_cgm.LossReport = loss_exc.losses
