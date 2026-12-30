"""eikogram_cgm — CGM (ISO/IEC 8632) metafile model, clear-text encoding,
WebCGM 2.1 validation, diagnostics-v1 conformance reports and Eikogram
drawing projection.

The compiled extension module lives in ``eikogram_cgm.eikogram_cgm``; this
package re-exports its public API (``parse``, ``parse_cleartext``,
``validate``, ``conform``, ``project``, ``document_to_drawing``,
``drawing_to_cgm_bytes``, ``drawing_to_document``, ``spec_for``, ``name_for``,
``INVENTORY``, ``Document``, ``Element``, ``Span``, ``ElementSpec``,
``ValidationReport``, ``Report``, ``Diagnostic``, ``Projection``, ``Drawing``,
``Canvas``, ``LossReport``, ``LossEntry``, ``ElementHeader``, ``Partition``,
``PrecisionState``, ``CgmError``, ``ParseError``, ``ClearTextError`` and
``LossError``).
"""

from .eikogram_cgm import *  # noqa: F403
from . import eikogram_cgm

__doc__ = eikogram_cgm.__doc__
if hasattr(eikogram_cgm, "__all__"):
    __all__ = eikogram_cgm.__all__
