"""Validation tests for ha-iqua2 manifest, HACS metadata, brand icons, services, translations parity, blueprints, and vendored library."""

from __future__ import annotations

import ast
import importlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP_DIR = ROOT / "custom_components" / "iqua2"


def test_manifest_and_hacs_json() -> None:
    manifest = json.loads((COMP_DIR / "manifest.json").read_text())
    assert manifest["domain"] == "iqua2"
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "cloud_polling"
    assert manifest["version"] == "0.2.0"

    hacs = json.loads((ROOT / "hacs.json").read_text())
    assert hacs["name"] == manifest["name"]


def test_brand_png_assets_exist_and_dimensions() -> None:
    brand_dir = COMP_DIR / "brand"
    expected = {
        "icon.png": (256, 256),
        "logo.png": (256, 256),
        "icon@2x.png": (512, 512),
        "logo@2x.png": (512, 512),
    }
    for fname, (exp_w, exp_h) in expected.items():
        path = brand_dir / fname
        assert path.is_file(), f"Missing brand asset {fname}"
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (exp_w, exp_h)


def test_strings_and_en_translations_match() -> None:
    strings = json.loads((COMP_DIR / "strings.json").read_text())
    en_trans = json.loads((COMP_DIR / "translations" / "en.json").read_text())
    assert strings == en_trans


def test_services_yaml_matches_strings() -> None:
    services_text = (COMP_DIR / "services.yaml").read_text()
    strings = json.loads((COMP_DIR / "strings.json").read_text())
    for svc_name in ("wake_live_stream", "dismiss_alerts"):
        assert f"{svc_name}:" in services_text
        assert svc_name in strings["services"]


def test_all_python_files_parse_and_translation_keys_exist() -> None:
    strings = json.loads((COMP_DIR / "strings.json").read_text())
    entity_strings = strings["entity"]

    platform_files = {
        "valve": COMP_DIR / "valve.py",
        "sensor": COMP_DIR / "sensor.py",
        "binary_sensor": COMP_DIR / "binary_sensor.py",
        "button": COMP_DIR / "button.py",
        "switch": COMP_DIR / "switch.py",
        "select": COMP_DIR / "select.py",
    }

    for py_file in COMP_DIR.rglob("*.py"):
        tree = ast.parse(py_file.read_text(), filename=str(py_file))
        assert tree is not None

    for platform, filepath in platform_files.items():
        source = filepath.read_text()
        tree = ast.parse(source, filename=str(filepath))
        found_keys: list[str] = []
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.keyword)
                and node.arg == "translation_key"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                found_keys.append(node.value.value)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id == "_attr_translation_key"
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)
                    ):
                        found_keys.append(node.value.value)

        assert found_keys, f"Expected translation_keys in {platform}"
        for tkey in found_keys:
            assert tkey in entity_strings[platform], (
                f"Missing translation key '{tkey}' under entity.{platform} in strings.json"
            )


def test_blueprints_structure() -> None:
    bp_dir = ROOT / "blueprints" / "automation" / "iqua2"
    yaml_files = list(bp_dir.glob("*.yaml"))
    assert len(yaml_files) == 2
    for yf in yaml_files:
        text = yf.read_text()
        assert "blueprint:" in text
        assert "domain: automation" in text
        assert "valve.close_valve" in text


def test_vendored_aioiqua2_imports_cleanly() -> None:
    vendor_dir = COMP_DIR / "vendor"
    assert (vendor_dir / "aioiqua2" / "client.py").is_file()
    sys.path.insert(0, str(vendor_dir))
    try:
        vendored = importlib.import_module("aioiqua2")
        assert vendored.__version__ == "0.2.0"
        assert vendored.ApiRegion.IQUA2.value == "iqua2"
        assert vendored.ValveStatus.OPEN.value == "open"
        assert vendored.RegenerationEvent is not None
    finally:
        sys.path.remove(str(vendor_dir))
