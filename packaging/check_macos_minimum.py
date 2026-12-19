"""Check that a macOS application bundle supports the promised macOS version.

Every Mach-O slice in the bundle declares the oldest macOS it was built for,
in ``LC_BUILD_VERSION`` or the older ``LC_VERSION_MIN_MACOSX`` load command.
The bundle may not promise less than the highest of those declarations, and
its ``Info.plist`` must state exactly the promised minimum. The ``Info.plist``
must also leave the application visible to the user: PyInstaller marks a
bundle background-only when a console executable is collected last.

Usage::

    python packaging/check_macos_minimum.py dist/optees.app [--minimum 26.0]

Without ``--minimum`` the promised value is ``MACOS_MINIMUM_SYSTEM_VERSION``
from ``optees.core.build_metadata``. The script uses the standard library
only, so it can also inspect a bundle extracted on Linux.
"""

from __future__ import annotations

import argparse
import plistlib
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

MH_MAGIC = 0xFEEDFACE
MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1
# Java class files share FAT_MAGIC; their version field reads as a large count.
MAX_FAT_ARCHITECTURES = 16
CPU_NAMES = {0x01000007: "x86_64", 0x0100000C: "arm64"}
# Launch Services keys that hide an application from the Dock and app switcher.
HIDDEN_APPLICATION_KEYS = ("LSBackgroundOnly", "LSUIElement")

Version = tuple[int, int, int]


class MachOError(ValueError):
    """Raised when a file starts like Mach-O but cannot be parsed."""


@dataclass(frozen=True)
class Slice:
    path: str
    architecture: str
    minimum: Version | None


@dataclass
class Report:
    slices: list[Slice] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def highest(self) -> Version | None:
        declared = [item.minimum for item in self.slices if item.minimum is not None]
        return max(declared, default=None)


def parse_version(text: str) -> Version:
    parts = text.strip().split(".")
    if not 1 <= len(parts) <= 3 or not all(part.isdigit() for part in parts):
        raise ValueError(f"invalid macOS version: {text!r}")
    numbers = [int(part) for part in parts] + [0] * (3 - len(parts))
    return numbers[0], numbers[1], numbers[2]


def format_version(version: Version) -> str:
    major, minor, patch = version
    return f"{major}.{minor}" if patch == 0 else f"{major}.{minor}.{patch}"


def _decode(encoded: int) -> Version:
    return encoded >> 16, (encoded >> 8) & 0xFF, encoded & 0xFF


def is_macho(header: bytes) -> bool:
    if len(header) < 8:
        return False
    big = struct.unpack_from(">I", header)[0]
    if big in (FAT_MAGIC, FAT_MAGIC_64):
        count = struct.unpack_from(">I", header, 4)[0]
        return 1 <= count <= MAX_FAT_ARCHITECTURES
    return struct.unpack_from("<I", header)[0] in (MH_MAGIC, MH_MAGIC_64)


def thin_slices(data: bytes) -> list[tuple[str, bytes]]:
    """Return ``(architecture, bytes)`` for each architecture in the file."""
    try:
        big = struct.unpack_from(">I", data)[0]
        if big in (FAT_MAGIC, FAT_MAGIC_64):
            count = struct.unpack_from(">I", data, 4)[0]
            result = []
            for index in range(count):
                if big == FAT_MAGIC:
                    cpu, _, offset, size, _ = struct.unpack_from(
                        ">iiIII", data, 8 + index * 20
                    )
                else:
                    cpu, _, offset, size, _, _ = struct.unpack_from(
                        ">iiQQII", data, 8 + index * 32
                    )
                if offset + size > len(data):
                    raise MachOError("universal slice extends past the end of the file")
                result.append((_cpu_name(cpu), data[offset:offset + size]))
            return result
        cpu = struct.unpack_from("<i", data, 4)[0]
        return [(_cpu_name(cpu), data)]
    except struct.error as error:
        raise MachOError(str(error)) from error


def _cpu_name(cpu: int) -> str:
    value = cpu & 0xFFFFFFFF
    return CPU_NAMES.get(value, hex(value))


def declared_minimum(thin: bytes) -> Version | None:
    """Return the macOS minimum declared by one Mach-O slice, if any."""
    try:
        magic = struct.unpack_from("<I", thin)[0]
        if magic not in (MH_MAGIC, MH_MAGIC_64):
            raise MachOError("slice is not a little-endian Mach-O image")
        offset = 32 if magic == MH_MAGIC_64 else 28
        count = struct.unpack_from("<I", thin, 16)[0]
        for _ in range(count):
            command, size = struct.unpack_from("<II", thin, offset)
            if command == LC_BUILD_VERSION:
                platform, minimum = struct.unpack_from("<II", thin, offset + 8)
                if platform == PLATFORM_MACOS:
                    return _decode(minimum)
            elif command == LC_VERSION_MIN_MACOSX:
                return _decode(struct.unpack_from("<I", thin, offset + 8)[0])
            if size < 8:
                raise MachOError("load command with an invalid size")
            offset += size
    except struct.error as error:
        raise MachOError(str(error)) from error
    return None


def scan(root: Path) -> Report:
    report = Report()
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if not is_macho(stream.read(8)):
                continue
        relative = path.relative_to(root).as_posix()
        try:
            for architecture, thin in thin_slices(path.read_bytes()):
                report.slices.append(
                    Slice(relative, architecture, declared_minimum(thin))
                )
        except MachOError:
            report.unreadable.append(relative)
    return report


def check_bundle(bundle: Path, minimum: Version) -> Report:
    report = scan(bundle)
    if not report.slices:
        report.problems.append("no Mach-O binaries found in the bundle")
    for item in report.slices:
        if item.minimum is None:
            report.problems.append(
                f"{item.path} ({item.architecture}) declares no macOS minimum"
            )
        elif item.minimum > minimum:
            report.problems.append(
                f"{item.path} ({item.architecture}) requires macOS "
                f"{format_version(item.minimum)}"
            )
    for path in report.unreadable:
        report.problems.append(f"{path} is not a readable Mach-O file")

    plist_path = bundle / "Contents" / "Info.plist"
    if not plist_path.is_file():
        report.problems.append("Contents/Info.plist is missing")
    else:
        with plist_path.open("rb") as stream:
            plist = plistlib.load(stream)
        declared = plist.get("LSMinimumSystemVersion")
        expected = format_version(minimum)
        if not isinstance(declared, str) or parse_version(declared) != minimum:
            report.problems.append(
                f"Info.plist LSMinimumSystemVersion is {declared!r}, expected {expected!r}"
            )
        for key in HIDDEN_APPLICATION_KEYS:
            if _plist_true(plist.get(key)):
                report.problems.append(
                    f"Info.plist {key} is {plist[key]!r}; the application would have "
                    "no Dock icon, app switcher entry, or menu bar"
                )
    return report


def _plist_true(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def _promised_minimum() -> str:
    from optees.core.build_metadata import MACOS_MINIMUM_SYSTEM_VERSION

    return MACOS_MINIMUM_SYSTEM_VERSION


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bundle", type=Path, help="path to the .app bundle")
    parser.add_argument(
        "--minimum",
        help="promised macOS minimum (default: MACOS_MINIMUM_SYSTEM_VERSION)",
    )
    arguments = parser.parse_args(argv)
    minimum = parse_version(arguments.minimum or _promised_minimum())

    report = check_bundle(arguments.bundle, minimum)
    counts = Counter(
        format_version(item.minimum) if item.minimum else "none"
        for item in report.slices
    )
    print(f"Promised macOS minimum: {format_version(minimum)}")
    print(f"Mach-O slices: {len(report.slices)}")
    for version in sorted(
        counts, key=lambda text: (1, (0, 0, 0)) if text == "none" else (0, parse_version(text))
    ):
        print(f"  declared {version}: {counts[version]}")
    highest = report.highest
    print(f"Highest declared minimum: {format_version(highest) if highest else 'none'}")
    if report.problems:
        shown = report.problems[:50]
        print(f"FAILED: {len(report.problems)} problem(s)", file=sys.stderr)
        for problem in shown:
            print(f"  {problem}", file=sys.stderr)
        if len(report.problems) > len(shown):
            print(f"  ... {len(report.problems) - len(shown)} more", file=sys.stderr)
        return 1
    print("macOS minimum check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
