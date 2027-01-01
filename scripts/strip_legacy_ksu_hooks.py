#!/usr/bin/env python3
"""Neutralize pre-existing manual KernelSU hooks in a kernel source tree.

Some device kernel trees (including the Xiaomi SM8250 tree used by this
project) already contain the old manual-hook integration in fs/, drivers/ and
similar files, guarded by CONFIG_KSU. FinaSU v2.3.0 uses its own Tracepoint
backend and does not define those legacy ksu_handle_* symbols, so enabling
CONFIG_KSU in such a tree leaves unresolved calls at the vmlinux link.

This script runs BEFORE FinaSU is copied into the kernel tree. It renames the
bare CONFIG_KSU token in base kernel C/header/assembly files to an undefined
CONFIG_KSU_LEGACY_MANUAL token, making every old hook block dead. It does not
touch CONFIG_KSU_SUSFS or any other CONFIG_KSU_* option, and it does not edit
Kconfig or Makefiles.

Usage:
    python3 strip_legacy_ksu_hooks.py /path/to/kernel
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

TOKEN = re.compile(rb"(?<![A-Za-z0-9_])CONFIG_KSU(?![A-Za-z0-9_])")
SUFFIXES = {".c", ".h", ".s", ".S"}
TOP_DIRS = (
    "arch",
    "block",
    "certs",
    "crypto",
    "drivers",
    "fs",
    "include",
    "init",
    "ipc",
    "kernel",
    "lib",
    "mm",
    "net",
    "security",
    "sound",
    "techpack",
    "usr",
    "virt",
)
SKIP_DIRS = {".git", "out", "Documentation", "samples", "tools", "kernelsu"}


def iter_files(root: Path):
    for top in TOP_DIRS:
        base = root / top
        if not base.is_dir():
            continue
        for current, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            current_path = Path(current)
            for name in files:
                path = current_path / name
                if path.suffix in SUFFIXES:
                    yield path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="unpatched kernel source tree")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report matching files without changing any file",
    )
    args = parser.parse_args()

    root = args.kernel.resolve()
    if not (root / "Makefile").is_file() or not (root / "fs").is_dir():
        print(f"[strip-ksu] not a kernel tree: {root}", file=sys.stderr)
        return 1

    changed_files = 0
    total = 0
    for path in iter_files(root):
        try:
            data = path.read_bytes()
        except OSError as exc:
            print(f"[strip-ksu] skip {path}: {exc}", file=sys.stderr)
            continue
        if b"CONFIG_KSU" not in data:
            continue
        updated, count = TOKEN.subn(b"CONFIG_KSU_LEGACY_MANUAL", data)
        if not count:
            continue
        total += count
        changed_files += 1
        print(
            f"[strip-ksu] {path.relative_to(root)}: {count} reference(s)"
            + (" (dry-run)" if args.dry_run else ""),
            flush=True,
        )
        if not args.dry_run and updated != data:
            mode = path.stat().st_mode
            path.write_bytes(updated)
            os.chmod(path, mode & 0o7777)

    print(
        f"[strip-ksu] TOTAL files={changed_files} references={total}"
        + (" (dry-run)" if args.dry_run else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
