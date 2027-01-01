#!/usr/bin/env python3
"""Repack an Android boot image (header v2) with a new kernel and DTB.

Usage:
    python repack_boot.py boot.img Image dtb boot-finasu.img [--keep-tail]

The stock ramdisk, command line, addresses, OS version and other header fields
are preserved. The optional --keep-tail copies bytes after the DTB pages (for
example an AVB signature) from the source image; it is off by default for a
custom kernel because the old signature no longer matches the new bytes.
"""
import argparse
import struct
import sys
from pathlib import Path

MAGIC = b"ANDROID!"


def align_up(value: int, page: int) -> int:
    return (value + page - 1) // page * page


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("boot", type=Path)
    ap.add_argument("kernel", type=Path)
    ap.add_argument("dtb", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--keep-tail", action="store_true")
    args = ap.parse_args()

    data = args.boot.read_bytes()
    if data[:8] != MAGIC:
        raise SystemExit("not an Android boot image (missing ANDROID! magic)")

    (
        kernel_size,
        kernel_addr,
        ramdisk_size,
        ramdisk_addr,
        second_size,
        second_addr,
        tags_addr,
        page_size,
        header_version,
        os_version,
    ) = struct.unpack_from("<10I", data, 8)

    if header_version != 2:
        raise SystemExit(f"only boot header v2 is supported, got v{header_version}")
    if page_size < 2048 or page_size & (page_size - 1):
        raise SystemExit(f"unsupported page size: {page_size}")

    header_size = struct.unpack_from("<I", data, 1644)[0]
    dtb_size = struct.unpack_from("<I", data, 1648)[0]
    if header_size < 1660:
        raise SystemExit(f"invalid v2 header size: {header_size}")

    off = page_size
    kernel_off = off
    off += align_up(kernel_size, page_size)
    ramdisk_off = off
    off += align_up(ramdisk_size, page_size)
    second_off = off
    off += align_up(second_size, page_size)
    recovery_off = off
    recovery_size = struct.unpack_from("<I", data, 1632)[0]
    off += align_up(recovery_size, page_size)
    dtb_off = off
    used = off + align_up(dtb_size, page_size)

    if used > len(data):
        raise SystemExit("source boot image is truncated")
    if used > len(data) and args.keep_tail:
        raise SystemExit("cannot keep a tail beyond the source image")

    ramdisk = data[ramdisk_off : ramdisk_off + ramdisk_size]
    second = data[second_off : second_off + second_size]
    recovery = data[recovery_off : recovery_off + recovery_size]

    kernel = args.kernel.read_bytes()
    dtb = args.dtb.read_bytes()
    if not kernel:
        raise SystemExit("kernel image is empty")
    if not dtb:
        raise SystemExit("DTB is empty")

    header = bytearray(data[:page_size])
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 1648, len(dtb))

    out = bytearray()
    out += header
    out += kernel
    out += b"\0" * (-len(out) % page_size)
    out += ramdisk
    out += b"\0" * (-len(out) % page_size)
    out += second
    out += b"\0" * (-len(out) % page_size)
    out += recovery
    out += b"\0" * (-len(out) % page_size)
    out += dtb
    out += b"\0" * (-len(out) % page_size)
    if args.keep_tail:
        out += data[used:]

    if len(out) > len(data):
        raise SystemExit(
            f"new boot image ({len(out)} bytes) exceeds the source partition "
            f"dump size ({len(data)} bytes)"
        )

    args.output.write_bytes(out)
    print(f"kernel     : {len(kernel)} bytes")
    print(f"dtb        : {len(dtb)} bytes")
    print(f"ramdisk    : {len(ramdisk)} bytes (preserved)")
    print(f"boot image : {len(out)} bytes -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
