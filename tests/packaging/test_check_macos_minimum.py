from __future__ import annotations

import importlib.util
import plistlib
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_PATH = ROOT / "packaging" / "check_macos_minimum.py"
_SPEC = importlib.util.spec_from_file_location("_optees_packaging_check_macos_minimum", _PATH)
check = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check
_SPEC.loader.exec_module(check)

ARM64 = 0x0100000C
X86_64 = 0x01000007


def _encode(version: str) -> int:
    major, minor, patch = check.parse_version(version)
    return (major << 16) | (minor << 8) | patch


def build_version(version: str, platform: int = check.PLATFORM_MACOS) -> bytes:
    return struct.pack("<IIIIII", check.LC_BUILD_VERSION, 24, platform, _encode(version), 0, 0)


def version_min(version: str) -> bytes:
    return struct.pack("<IIII", check.LC_VERSION_MIN_MACOSX, 16, _encode(version), 0)


def unrelated_command() -> bytes:
    return struct.pack("<II", 0x19, 16) + b"\0" * 8


def thin(*commands: bytes, cpu: int = ARM64) -> bytes:
    body = b"".join(commands)
    header = struct.pack(
        "<IiiIIIII", check.MH_MAGIC_64, cpu, 0, 6, len(commands), len(body), 0, 0
    )
    return header + body


def universal(*slices: tuple[int, bytes]) -> bytes:
    offset = 4096
    arches, payload = [], b""
    for cpu, data in slices:
        arches.append(struct.pack(">iiIII", cpu, 0, offset + len(payload), len(data), 12))
        payload += data
    header = struct.pack(">II", check.FAT_MAGIC, len(slices)) + b"".join(arches)
    return header + b"\0" * (offset - len(header)) + payload


def make_bundle(
    tmp_path: Path,
    files: dict[str, bytes],
    plist_minimum: str | None = "26.0",
    plist_extra: dict[str, object] | None = None,
) -> Path:
    bundle = tmp_path / "optees.app"
    for relative, data in files.items():
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if plist_minimum is not None:
        plist = bundle / "Contents" / "Info.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        content = {"LSMinimumSystemVersion": plist_minimum, **(plist_extra or {})}
        plist.write_bytes(plistlib.dumps(content))
    return bundle


def test_reads_both_minimum_load_commands():
    assert check.declared_minimum(thin(unrelated_command(), build_version("14.4"))) == (14, 4, 0)
    assert check.declared_minimum(thin(version_min("11.0"))) == (11, 0, 0)


def test_ignores_build_versions_for_other_platforms():
    assert check.declared_minimum(thin(build_version("17.0", platform=2))) is None


def test_reads_every_slice_of_a_universal_file():
    data = universal(
        (ARM64, thin(build_version("26.0"))),
        (X86_64, thin(version_min("10.15"), cpu=X86_64)),
    )

    slices = check.thin_slices(data)

    assert [name for name, _ in slices] == ["arm64", "x86_64"]
    assert [check.declared_minimum(item) for _, item in slices] == [(26, 0, 0), (10, 15, 0)]


def test_java_class_files_are_not_mistaken_for_universal_binaries():
    assert not check.is_macho(struct.pack(">IHH", check.FAT_MAGIC, 0, 65))


def test_accepts_a_bundle_within_the_promised_minimum(tmp_path):
    bundle = make_bundle(tmp_path, {
        "Contents/MacOS/optees": thin(build_version("11.0")),
        "Contents/Frameworks/QtCore": thin(build_version("26.0")),
        "Contents/Resources/readme.txt": b"plain text",
    })

    report = check.check_bundle(bundle, (26, 0, 0))

    assert report.problems == []
    assert report.highest == (26, 0, 0)
    assert len(report.slices) == 2


def test_rejects_a_binary_above_the_promised_minimum(tmp_path):
    bundle = make_bundle(tmp_path, {
        "Contents/Frameworks/Shiboken.so": thin(build_version("26.0")),
    }, plist_minimum="15.0")

    report = check.check_bundle(bundle, (15, 0, 0))

    assert report.problems == ["Contents/Frameworks/Shiboken.so (arm64) requires macOS 26.0"]


def test_rejects_binaries_without_a_declaration_or_unreadable(tmp_path):
    truncated = thin(build_version("11.0"))[:40]
    bundle = make_bundle(tmp_path, {
        "Contents/MacOS/undeclared": thin(unrelated_command()),
        "Contents/MacOS/truncated": truncated,
    })

    problems = check.check_bundle(bundle, (26, 0, 0)).problems

    assert "Contents/MacOS/undeclared (arm64) declares no macOS minimum" in problems
    assert "Contents/MacOS/truncated is not a readable Mach-O file" in problems


@pytest.mark.parametrize("plist_minimum", ["13.0", None])
def test_rejects_an_info_plist_that_differs_or_is_missing(tmp_path, plist_minimum):
    bundle = make_bundle(
        tmp_path,
        {"Contents/MacOS/optees": thin(build_version("11.0"))},
        plist_minimum=plist_minimum,
    )

    problems = check.check_bundle(bundle, (26, 0, 0)).problems

    assert len(problems) == 1
    assert "Info.plist" in problems[0]


@pytest.mark.parametrize(
    ("key", "value"),
    [("LSBackgroundOnly", True), ("LSBackgroundOnly", "1"), ("LSUIElement", True)],
)
def test_rejects_an_info_plist_that_hides_the_application(tmp_path, key, value):
    bundle = make_bundle(
        tmp_path,
        {"Contents/MacOS/optees": thin(build_version("11.0"))},
        plist_extra={key: value},
    )

    problems = check.check_bundle(bundle, (26, 0, 0)).problems

    assert len(problems) == 1
    assert f"Info.plist {key}" in problems[0]
    assert "no Dock icon" in problems[0]


def test_accepts_an_info_plist_that_keeps_the_application_visible(tmp_path):
    bundle = make_bundle(
        tmp_path,
        {"Contents/MacOS/optees": thin(build_version("11.0"))},
        plist_extra={"LSBackgroundOnly": False, "LSUIElement": "0"},
    )

    assert check.check_bundle(bundle, (26, 0, 0)).problems == []


def test_skips_symbolic_links(tmp_path):
    bundle = make_bundle(tmp_path, {"Contents/Frameworks/QtCore": thin(build_version("26.0"))})
    (bundle / "Contents" / "Resources").mkdir()
    (bundle / "Contents" / "Resources" / "QtCore").symlink_to("../Frameworks/QtCore")

    assert len(check.check_bundle(bundle, (26, 0, 0)).slices) == 1


def test_command_line_reports_and_fails(tmp_path, capsys):
    bundle = make_bundle(tmp_path, {"Contents/MacOS/optees": thin(build_version("26.0"))})

    assert check.main([str(bundle), "--minimum", "26.0"]) == 0
    assert "Highest declared minimum: 26.0" in capsys.readouterr().out
    assert check.main([str(bundle), "--minimum", "15.0"]) == 1
    assert "requires macOS 26.0" in capsys.readouterr().err


def test_default_minimum_comes_from_build_metadata():
    from optees.core.build_metadata import MACOS_MINIMUM_SYSTEM_VERSION

    assert check._promised_minimum() == MACOS_MINIMUM_SYSTEM_VERSION


@pytest.mark.parametrize("text", ["", "26.x", "1.2.3.4"])
def test_rejects_malformed_versions(text):
    with pytest.raises(ValueError):
        check.parse_version(text)
