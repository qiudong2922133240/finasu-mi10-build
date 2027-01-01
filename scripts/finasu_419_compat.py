#!/usr/bin/env python3
"""OnePlus 9R (SM8250 / Linux 4.19.325) compatibility fix for FinaSU v2.3.0.

FinaSU v2.3.0 already ships the 4.19 compatibility layer
(kernel/compat/legacy.mk).  The only upstream omission that still has to be
patched for this kernel is the ARM64 block-mapping check in
kernel/hook/arm64/patch_memory.c:

    On 4.19 there is no pud_leaf()/pmd_leaf(), only pud_sect()/pmd_sect().
    A 2MB/1GB section descriptor is rejected by pud_bad()/pmd_bad(), so the
    page-table walk fails for .rodata (which contains sys_call_table) when it
    is mapped in a block entry and the syscall hook cannot be installed.

The edit is idempotent and fails loudly when the anchor moves, so a FinaSU
version bump cannot silently produce a broken kernel.

Usage:
    python3 finasu_a17_compat.py --finasu /path/to/FinaSU
"""

from pathlib import Path
import argparse
import sys


def patch(path: Path, replacements):
    data = path.read_text(encoding="utf-8")
    original = data
    for old, new in replacements:
        if new in data:
            continue
        if old not in data:
            raise SystemExit(f"[compat] anchor not found in {path}: {old[:70]!r}")
        data = data.replace(old, new, 1)
    if data != original:
        path.write_text(data, encoding="utf-8")
        print(f"[compat] patched {path}")
    else:
        print(f"[compat] {path} already patched")


def patch_memory(finasu: Path):
    path = finasu / "kernel" / "hook" / "arm64" / "patch_memory.c"

    replacements = [
        # Make sure LINUX_VERSION_CODE is visible even if no transitive header
        # happens to pull <linux/version.h> in.
        (
            '#include "asm-generic/fixmap.h"\n',
            '#include "asm-generic/fixmap.h"\n'
            '#include <linux/version.h>\n',
        ),
        # 1GB block mapping (PUD section) before pud_bad() rejects it.
        (
            "    pud = pud_offset(p4d, addr);\n"
            "    if (pud_none(*pud) || pud_bad(*pud))\n"
            "        goto fail;\n"
            "#if defined(pud_leaf)\n"
            "    if (pud_leaf(*pud)) {\n"
            "        return __pud_to_phys(*pud) + ((addr & ~PUD_MASK));\n"
            "    }\n"
            "#endif\n",
            "    pud = pud_offset(p4d, addr);\n"
            "#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 20, 0)\n"
            "    if (pud_sect(*pud))\n"
            "        return __pud_to_phys(*pud) + (addr & ~PUD_MASK);\n"
            "#elif defined(pud_leaf)\n"
            "    if (pud_leaf(*pud)) {\n"
            "        return __pud_to_phys(*pud) + ((addr & ~PUD_MASK));\n"
            "    }\n"
            "#endif\n"
            "    if (pud_none(*pud) || pud_bad(*pud))\n"
            "        goto fail;\n",
        ),
        # 2MB block mapping (PMD section) before pmd_bad() rejects it.
        (
            "    pmd = pmd_offset(pud, addr);\n"
            "#if defined(pmd_leaf)\n"
            "    if (pmd_leaf(*pmd)) {\n"
            "        return __pmd_to_phys(*pmd) + ((addr & ~PMD_MASK));\n"
            "    }\n"
            "#endif\n"
            "\n"
            "    if (pmd_none(*pmd) || pmd_bad(*pmd))\n"
            "        goto fail;\n",
            "    pmd = pmd_offset(pud, addr);\n"
            "#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 20, 0)\n"
            "    if (pmd_sect(*pmd))\n"
            "        return __pmd_to_phys(*pmd) + (addr & ~PMD_MASK);\n"
            "#elif defined(pmd_leaf)\n"
            "    if (pmd_leaf(*pmd)) {\n"
            "        return __pmd_to_phys(*pmd) + ((addr & ~PMD_MASK));\n"
            "    }\n"
            "#endif\n"
            "\n"
            "    if (pmd_none(*pmd) || pmd_bad(*pmd))\n"
            "        goto fail;\n",
        ),
    ]
    patch(path, replacements)

    # Sanity: both section checks must be present in the final file.
    final = path.read_text(encoding="utf-8")
    for needle in ("pud_sect(*pud)", "pmd_sect(*pmd)"):
        if needle not in final:
            raise SystemExit(f"[compat] {needle} missing after patching {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--finasu", type=Path, required=True, help="FinaSU checkout")
    args = parser.parse_args()
    if not (args.finasu / "kernel" / "hook" / "arm64" / "patch_memory.c").exists():
        print(f"[compat] not a FinaSU checkout: {args.finasu}", file=sys.stderr)
        return 1
    patch_memory(args.finasu)
    return 0


if __name__ == "__main__":
    sys.exit(main())
