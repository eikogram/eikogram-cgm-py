"""PEP 561 type information: the stub and py.typed marker ship with the package."""

from __future__ import annotations

import importlib.resources
import re

import eikogram_cgm

CONSTANT_NAMES = {
    "CLASS_NAMES",
    "CONTINUATION",
    "INVENTORY",
    "LONG_FORM",
    "PARTITION_LENGTH",
    "__version__",
}


def test_package_ships_pep561_type_information():
    package = importlib.resources.files("eikogram_cgm")
    assert (package / "py.typed").is_file()
    stub = (package / "__init__.pyi").read_text(encoding="utf-8")
    assert "__version__: str" in stub
    for name in eikogram_cgm.__all__:
        assert hasattr(eikogram_cgm, name), f"{name} is missing at runtime"
        if name in CONSTANT_NAMES:
            continue
        if name[0].isupper():
            assert re.search(rf"^class {name}\b", stub, re.M), (
                f"{name} missing from the stub"
            )
        else:
            assert re.search(rf"^def {name}\b", stub, re.M), (
                f"{name} missing from the stub"
            )


def test_stub_declares_the_constants():
    package = importlib.resources.files("eikogram_cgm")
    stub = (package / "__init__.pyi").read_text(encoding="utf-8")
    for name in (
        "INVENTORY",
        "CLASS_NAMES",
        "LONG_FORM",
        "CONTINUATION",
        "PARTITION_LENGTH",
    ):
        assert re.search(rf"^{name}: ", stub, re.M), f"{name} missing from the stub"


def test_extension_submodule_is_importable():
    assert eikogram_cgm.eikogram_cgm.__version__ == "0.1.0"
    assert eikogram_cgm.eikogram_cgm.__all__ == eikogram_cgm.__all__
