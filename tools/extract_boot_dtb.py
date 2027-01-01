#!/usr/bin/env python3
"""Extract the DTB area from an Android boot image (header v2).

Usage:
    python extract_boot_dtb.py boot.img stock-dtb.bin
"""
import struct
import sys
from pathlib import Path

MAGIC = b"ANDROID!"


def align_up(value: int, page: int) -> int:
    return (value + page - 1) // page * page


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    data = src.read_bytes()
    if data[:8] != MAGIC:
        raise SystemExit("not an Android boot image")
    fields = struct.unpack_from("<10I", data, 8)
    kernel_size, _, ramdisk_size, _, second_size, _, _, page_size, header_version, _ = fields
    if header_version != 2:
        raise SystemExit(f"only boot header v2 is supported, got v{header_version}")
    dtb_size = struct.unpack_from("<I", data, 1648)[0]
    recovery_size = struct.unpack_from("<I", data, 1632)[0]
    off = page_size
    off += align_up(kernel_size, page_size)
    off += align_up(ramdisk_size, page_size)
    off += align_up(second_size, page_size)
    off += align_up(recovery_size, page_size)
    if off + dtb_size > len(data):
        raise SystemExit("boot image is truncated")
    dst.write_bytes(data[off : off + dtb_size])
    print(f"dtb: {dtb_size} bytes at 0x{off:x} -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
