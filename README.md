# eikogram-cgm (Python)

Python bindings for the Eikogram CGM metafile model — a clean-room
ISO/IEC 8632 Computer Graphics Metafile engine: the binary-encoding framing
(ISO/IEC 8632-3) and precision machinery, the clear-text encoding
(ISO/IEC 8632-4), the element catalogue of ISO/IEC 8632-1, WebCGM 2.1
profile validation and the diagnostics-v1 conformance report, and projection
to the Eikogram Drawing Model. Built
with [PyO3](https://github.com/PyO3/pyo3) +
[maturin](https://github.com/PyO3/maturin).

The engine lives in [`eikogram/eikogram-cgm`](https://github.com/eikogram/eikogram-cgm)
(crate `eikogram-cgm`, published on crates.io) and lands here as a Cargo
dependency; this repository owns only the Python surface and the packaging. The
companion Ruby model lives in
[`eikogram/eikogram-cgm-ruby`](https://github.com/eikogram/eikogram-cgm-ruby).

## Install

```sh
pip install eikogram-cgm
```

## Usage

```python
import eikogram_cgm

# Parse a binary CGM metafile (ISO/IEC 8632-3). Every element is framed with
# its class, identifier, byte span and parameter partitions.
document = eikogram_cgm.parse(data)

document.encoding             # "binary"
element = document.elements[0]
element.name                  # "BEGIN METAFILE"
element.class_                # 0
element.id                    # 1
element.span                  # Span(offset=0, len=16)
element.partitions            # [Span(offset=2, len=8)]
element.params                # b"..." (the canonical binary parameter list)
element.long_form             # False (True for long-form framed elements)

document.to_bytes()           # the input bytes, byte-identical to what was parsed
len(document)                 # number of elements
```

### Element catalogue

```python
spec = eikogram_cgm.spec_for(0, 1)
spec.name         # "BEGIN METAFILE"
spec.kind         # "string" (how the parameter list is decoded)
spec.vocabulary   # None (or a vocabulary name such as "interior_styles")

eikogram_cgm.name_for(4, 1)          # "POLYLINE"
len(eikogram_cgm.INVENTORY)          # 116 (elements of ISO/IEC 8632-1)

element.name         # catalogue name, or None outside the inventory
element.class_name   # "Delimiter", "Graphical primitive", ...
```

### Clear-text encoding

```python
text = "BEGMF 'sample'; MFVERSION 1; ENDMF;"
document = eikogram_cgm.parse_cleartext(text)     # str or bytes
document.encoding        # "clear_text"
document.to_bytes()      # the clear-text source bytes

# Serialize a binary or clear-text document to canonical clear text
document.to_cleartext()  # bytes
```

`parse_cleartext(text)` accepts a `str` or `bytes` and raises
`eikogram_cgm.ClearTextError` (with the byte offset of the fault) when the
metafile is malformed.

### WebCGM 2.1 validation

```python
report = eikogram_cgm.validate(document)

report.is_valid()               # True when no error-severity diagnostic
report.is_empty()               # True when there is no diagnostic at all
report.diagnostics              # [Diagnostic(...), ...]
report.has_code("missing_font_list")   # True when a diagnostic has that code

for diagnostic in report.diagnostics:
    diagnostic.code      # "missing_font_list" (snake-case code)
    diagnostic.severity  # "error" or "warning"
    diagnostic.offset    # byte offset of the offending element
    diagnostic.message   # human-readable finding
    str(diagnostic)      # "error at byte 0: ..."
```

### Conformance report (diagnostics-v1)

```python
report = eikogram_cgm.conform(data)              # raw CGM bytes (binary or clear text)
report = eikogram_cgm.conform(document)          # or a parsed Document
report = eikogram_cgm.conform(data, "webcgm21")  # profile name; "webcgm-2.1" or None

report.valid              # True when the report holds no error diagnostic
report.producer_name      # "eikogram-cgm"
report.producer_version   # "0.1.2" (the eikogram-cgm engine crate version)
report.profile_id         # "webcgm-2.1"
report.errors, report.warnings, report.infos   # summary counts

report.to_json()          # canonical diagnostics-v1 JSON (schema version 1)
report.to_dict()          # the same report as a Python dictionary
```

`conform()` runs the WebCGM 2.1 conformance lens and renders the findings as
a diagnostics-v1 report: `schema_version` 1, the producer, the profile with
its W3C WebCGM 2.1 citation, the verdict, the derived summary, and the
diagnostics (`kind`, `requirement_id` such as `webcgm.missing_profile_id`,
`severity`, `message`, `context`, a binary `location` and `citations`). The
producer is `eikogram-cgm` at the engine crate's version (`"0.1.2"` for the
`eikogram-cgm` crate this package pins), which is separate from this
package's own version (`eikogram_cgm.__version__`). The default profile is
`webcgm21`; `"webcgm21"` and `"webcgm-2.1"` are both accepted. Malformed
bytes raise `ParseError`; an unknown profile name raises `CgmError`.

### Eikogram Drawing Model projection

```python
projection = eikogram_cgm.project(document)
projection.is_faithful()   # True when nothing was lost
projection.losses          # LossReport: entries of LossEntry(code, detail)
projection.drawing         # the Eikogram Drawing (partial when lossy)
projection.drawing.canvas.width, projection.drawing.canvas.height

# Refuse any loss: returns the Drawing or raises LossError with .losses
drawing = eikogram_cgm.document_to_drawing(document)

# Lower a drawing back to canonical CGM binary bytes / a parsed Document
cgm_bytes = eikogram_cgm.drawing_to_cgm_bytes(drawing)
lowered = eikogram_cgm.drawing_to_document(drawing)
```

`projection.drawing` is the format-free Eikogram Drawing: the canvas
dimensions (`width`, `height`, `scale`, `preamble`) and the ordered display
list (`len(drawing)` items). CGM content the drawing model cannot carry
(indexed colours, unsupported primitives, …) is reported loudly in
`projection.losses` with a stable code and a human-readable detail; the
`LossReport` is also the error value (as `LossError.losses`).

### Binary framing helpers

```python
header = eikogram_cgm.ElementHeader.decode(b"\x10\xa6")
header.class_      # 1
header.id          # 5
header.length      # 6
header.long_form   # False

eikogram_cgm.ElementHeader.encode(0, 1, 8)   # b"\x00\x28"
eikogram_cgm.ElementHeader.encode_long(0, 1) # b"\x00\x3f"

partition, next_position = eikogram_cgm.read_partition(data, position)
partition.data        # Span(offset=..., len=...)
partition.continues   # False

eikogram_cgm.read_signed(b"\xff\xfe", 2)     # -2
eikogram_cgm.read_unsigned(b"\xff\xfe", 2)   # 65534
```

The precision state governs parameter decoding:

```python
state = eikogram_cgm.PrecisionState(
    integer_bytes=2, real="fixed16_16", index_bytes=1, colour_bytes=1,
    colour_index_bytes=1,
)
state.read_int(b"\x00\x2a")             # 42
state.read_real(b"\x00\x01\x80\x00")    # 1.5 (16.16 fixed point)
```

`real` is one of `"fixed16_16"`, `"fixed32_32"`, `"float32"` or `"float64"`.

### Errors

Every failure from the CGM engine raises a subclass of
`eikogram_cgm.CgmError` (itself a `ValueError`); passing the wrong Python
type (for example a `str` to `parse()`) raises `TypeError`.

| Exception | Raised by |
|---|---|
| `CgmError` | base class (invalid argument values, e.g. unknown precision or unknown conformance profile) |
| `ParseError` | `parse()` on malformed binary input (names cause and byte offset); `conform()` on input that is not a parseable CGM metafile in either encoding |
| `ClearTextError` | `parse_cleartext()` / `Document.to_cleartext()` on malformed clear text |
| `LossError` | `document_to_drawing()`, `drawing_to_cgm_bytes()`, `drawing_to_document()` when the projection is lossy; `.losses` holds the `LossReport` |

```python
import eikogram_cgm

try:
    eikogram_cgm.parse(b"\xa0\x24\xab")      # truncated parameter list
except eikogram_cgm.ParseError as exc:       # also a CgmError and ValueError
    print(exc)                               # parameters at byte 0 declare 4 bytes past the input
```

## Python API

| Member | Description |
|---|---|
| `parse(data)` | Parse binary CGM bytes (ISO/IEC 8632-3); returns `Document` |
| `parse_cleartext(data)` | Parse clear-text CGM (`str` or bytes, ISO/IEC 8632-4); returns `Document` |
| `validate(document)` | Validate against the WebCGM 2.1 profile; returns `ValidationReport` |
| `conform(input, profile=None)` | Run the WebCGM 2.1 conformance lens on CGM bytes or a `Document`; returns `Report` |
| `project(document)` | Project into the Eikogram Drawing Model; returns `Projection` |
| `document_to_drawing(document)` | Project, refusing any loss; returns `Drawing` or raises `LossError` |
| `drawing_to_cgm_bytes(drawing)` | Lower a drawing to canonical CGM binary bytes |
| `drawing_to_document(drawing)` | Lower a drawing to a parsed `Document` |
| `spec_for(class_, id)` | Inventory lookup; returns `ElementSpec` or `None` |
| `name_for(class_, id)` | Inventory element name or `None` |
| `INVENTORY` | `tuple[ElementSpec, ...]`: the 116 ISO/IEC 8632-1 elements |
| `Document.elements` | `list[Element]` in stream order |
| `Document.encoding` | `"binary"` or `"clear_text"` |
| `Document.to_bytes()` | The input bytes, byte-identical to what was parsed |
| `Document.to_cleartext()` | Canonical clear-text serialization (`bytes`) |
| `Element.class_`, `.id` | Element class (0-7) and identifier (0-127) |
| `Element.name`, `.class_name` | Catalogue name and class name |
| `Element.span`, `.partitions`, `.long_form` | Framing: spans and long-form flag |
| `Element.params` | Parameter list bytes (partitions concatenated, padding excluded) |
| `Span.offset`, `.len` | Byte range in the input |
| `ElementSpec.class_`, `.id`, `.name`, `.kind`, `.vocabulary` | Inventory entry |
| `ValidationReport.diagnostics`, `.is_valid()`, `.is_empty()`, `.has_code(code)` | Validation result |
| `Diagnostic.code`, `.severity`, `.offset`, `.message` | One profile diagnostic |
| `Report.valid`, `.producer_name`, `.producer_version`, `.profile_id` | Conformance report verdict and identity |
| `Report.errors`, `.warnings`, `.infos`, `.to_json()`, `.to_dict()` | Summary counts; canonical diagnostics-v1 JSON and its dict form |
| `Projection.drawing`, `.losses`, `.is_faithful()` | Projection result |
| `Drawing.canvas`, `len(drawing)` | Canvas (`width`, `height`, `scale`, `preamble`) and item count |
| `LossReport.entries`, `.is_faithful()`, `len(report)`, iteration | Losses, one `LossEntry(code, detail)` each |
| `ElementHeader.decode/encode/encode_long`, `.class_`, `.id`, `.length`, `.long_form` | Binary element header |
| `Partition.data`, `.continues` | Parameter partition |
| `PrecisionState(...)`, `.read_int/read_index/read_colour/read_colour_index/read_real` | Precision machinery |
| `read_partition(data, position, offset=0)` | One partition word and its octets |
| `read_signed(data, width, offset=0)`, `read_unsigned(data, width, offset=0)` | Big-endian parameter readers |
| `CLASS_NAMES`, `LONG_FORM`, `CONTINUATION`, `PARTITION_LENGTH` | Framing constants |
| `CgmError`, `ParseError`, `ClearTextError`, `LossError` | Exceptions (`ValueError` subclasses) |

`Document`, `Element`, `ElementSpec`, `Diagnostic`, `ValidationReport`,
`Report`, `Span`, `ElementHeader`, `Partition`, `PrecisionState`, `Canvas`,
`Drawing`, `LossEntry`, `LossReport` and `Projection` compare by value.

## Typing

The package ships PEP 561 type information (`python/eikogram_cgm/py.typed`
and `__init__.pyi`), so mypy and pyright see the full API, including
`Literal` types for the encoding, precision, severity, diagnostic codes,
decode kinds and vocabularies.

```sh
mypy --strict your_script.py
```

## Development

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install maturin pytest mypy
maturin develop            # builds the extension into the venv
python -m pytest -q
mypy --strict tests/typecheck_usage.py   # checks the shipped stub

cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

Layout: the Rust extension crate is `src/lib.rs`; `python/eikogram_cgm/`
holds the package `__init__.py`, the type stub `__init__.pyi` and the
`py.typed` marker (maturin's mixed source layout, `python-source =
"python"`), and the compiled extension is placed inside the package at
build time.

`eikogram-cgm` is a crates.io dependency in `Cargo.toml`. To pick up a newer
engine release, bump the version there (and refresh `Cargo.lock`).

## License

BSD-3-Clause. Same as the engine.
