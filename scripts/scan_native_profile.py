"""Scan a Stellaris executable on disk against reviewed native build profiles and 4.6.2 code signatures."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
import sys

from stellaris_autopilot import native_builds
from stellaris_autopilot.native_profile_462 import _SIGNATURES_462


@dataclass(frozen=True)
class PESection:
    name: str
    virtual_address: int
    virtual_size: int
    raw_offset: int
    raw_size: int


def parse_pe_sections(exe_path: Path) -> list[PESection]:
    """Read COFF section headers from a PE executable without loading or executing it."""
    with exe_path.open("rb") as handle:
        dos_header = handle.read(0x40)
        if len(dos_header) < 0x40 or dos_header[:2] != b"MZ":
            raise ValueError(f"Not a valid PE/MZ executable: {exe_path}")
        pe_offset = struct.unpack_from("<I", dos_header, 0x3C)[0]
        handle.seek(pe_offset)
        pe_header = handle.read(24)
        if len(pe_header) < 24 or pe_header[:4] != b"PE\x00\x00":
            raise ValueError(f"Invalid PE signature in {exe_path}")
        num_sections = struct.unpack_from("<H", pe_header, 6)[0]
        opt_header_size = struct.unpack_from("<H", pe_header, 20)[0]
        handle.seek(pe_offset + 24 + opt_header_size)
        raw_sections = handle.read(40 * num_sections)
        if len(raw_sections) < 40 * num_sections:
            raise ValueError(f"Truncated section table in {exe_path}")

    sections: list[PESection] = []
    for index in range(num_sections):
        off = index * 40
        raw_name = raw_sections[off : off + 8].split(b"\x00", 1)[0]
        name = raw_name.decode("ascii", errors="replace")
        vsize, va, rsize, roff = struct.unpack_from("<4I", raw_sections, off + 8)
        sections.append(PESection(name=name, virtual_address=va, virtual_size=vsize, raw_offset=roff, raw_size=rsize))
    return sections


def rva_to_file_offset(sections: list[PESection], rva: int, length: int) -> int | None:
    """Translate an RVA span [rva, rva + length) to a raw file offset inside its PE section."""
    for section in sections:
        span = max(section.virtual_size, section.raw_size)
        if section.virtual_address <= rva and (rva - section.virtual_address) + length <= section.raw_size:
            if (rva - section.virtual_address) + length <= span:
                return section.raw_offset + (rva - section.virtual_address)
    return None


def scan_executable(exe_path: Path) -> dict[str, object]:
    """Hash a PE executable on disk and verify every 4.6.2 code signature against raw sections."""
    if not exe_path.is_file():
        raise FileNotFoundError(f"Executable not found: {exe_path}")

    digest = hashlib.sha256()
    with exe_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    sha256 = digest.hexdigest()
    file_size = exe_path.stat().st_size
    matched_build = native_builds.build_for_hash(sha256)

    sections = parse_pe_sections(exe_path)
    mismatches: list[tuple[int, str, str]] = []
    matched = 0
    with exe_path.open("rb") as handle:
        for rva, expected in _SIGNATURES_462:
            byte_len = len(expected) // 2
            file_off = rva_to_file_offset(sections, rva, byte_len)
            if file_off is None:
                mismatches.append((rva, expected, "<unmapped-rva>"))
                continue
            handle.seek(file_off)
            actual = handle.read(byte_len).hex()
            if actual == expected:
                matched += 1
            else:
                mismatches.append((rva, expected, actual))

    return {
        "path": str(exe_path),
        "size": file_size,
        "sha256": sha256,
        "build": matched_build,
        "matched": matched,
        "total": len(_SIGNATURES_462),
        "mismatches": mismatches,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect a Stellaris executable against native 4.6.2 profile.")
    parser.add_argument("executable", type=Path, help="Path to stellaris.exe on disk")
    parser.add_argument(
        "--require-462",
        action="store_true",
        help="Exit non-zero unless both SHA-256 and all 4.6.2 signatures match.",
    )
    args = parser.parse_args(argv)

    try:
        report = scan_executable(args.executable)
    except (OSError, ValueError) as exc:
        print(f"Error scanning {args.executable}: {exc}", file=sys.stderr)
        return 2

    build = report["build"]
    if isinstance(build, native_builds.NativeBuild):
        profile_desc = f"{build.game_version} (observation_only={build.observation_only})"
    else:
        profile_desc = "unreviewed / unknown"

    print(f"Path: {report['path']}")
    print(f"Size: {report['size']} bytes")
    print(f"SHA-256: {report['sha256']}")
    print(f"Matched profile: {profile_desc}")
    print(f"4.6.2 code signatures: {report['matched']} / {report['total']}")

    mismatches = report["mismatches"]
    if isinstance(mismatches, list) and mismatches:
        for rva, expected, actual in mismatches[:10]:
            print(f"  MISMATCH 0x{rva:x}: expected {expected[:24]}... got {actual[:24]}...")
        if len(mismatches) > 10:
            print(f"  ... ({len(mismatches) - 10} more mismatches)")

    if args.require_462 and (
        not isinstance(build, native_builds.NativeBuild)
        or build.sha256 != native_builds.CORONA_BOREALIS_462_SHA256
        or report["matched"] != report["total"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
