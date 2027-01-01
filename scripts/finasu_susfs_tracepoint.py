#!/usr/bin/env python3
"""Keep the setresuid dispatcher hook active for FinaSU Tracepoint + SUSFS.

FinaSU v2.3.0 registers the setresuid syscall hook only when
CONFIG_KSU_SUSFS is disabled.  The intent is for a SUSFS Inline build to call
ksu_handle_setresuid() directly from kernel/sys.c.  The 4.19 SUSFS v2.4.0
kernel patch used by this project has no such call, so in a Tracepoint build
the Manager never receives its [ksu_driver] file descriptor and reports that
the driver is unavailable even though the kernel booted.

Narrow the guard to the Inline backend only.  Tracepoint builds, including
Tracepoint + SUSFS, retain the dispatcher hook.  The edit is idempotent and
fails if FinaSU changes the two registration sites.

Usage:
    python3 finasu_susfs_tracepoint.py /path/to/FinaSU
"""

from pathlib import Path
import sys


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} FINASU_DIR", file=sys.stderr)
        return 2

    path = Path(sys.argv[1]) / "kernel" / "hook" / "syscall_hook_manager.c"
    data = path.read_text(encoding="utf-8")

    replacements = [
        (
            "#ifndef CONFIG_KSU_SUSFS\n"
            "    err = ksu_register_syscall_hook(__NR_setresuid, ksu_hook_setresuid);",
            "#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
            "    err = ksu_register_syscall_hook(__NR_setresuid, ksu_hook_setresuid);",
        ),
        (
            "#ifndef CONFIG_KSU_SUSFS\n"
            "    ksu_unregister_syscall_hook(__NR_setresuid);",
            "#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
            "    ksu_unregister_syscall_hook(__NR_setresuid);",
        ),
    ]

    for old, new in replacements:
        if new in data:
            continue
        if data.count(old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected exactly one anchor in {path}, "
                f"found {data.count(old)}: {old.splitlines()[-1]!r}"
            )
        data = data.replace(old, new, 1)

    path.write_text(data, encoding="utf-8")

    if data.count("#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE") < 2:
        raise SystemExit(f"[susfs-tracepoint] guard verification failed in {path}")
    print(f"[susfs-tracepoint] setresuid hook enabled for Tracepoint: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
