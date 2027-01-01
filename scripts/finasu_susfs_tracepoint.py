#!/usr/bin/env python3
"""Fix FinaSU v2.3.0 Tracepoint + SUSFS startup on legacy SELinux kernels.

Three independent defects prevent the Manager from receiving its driver fd on
the 4.19 / legacy-SELinux build:

1. With CONFIG_KSU_SUSFS enabled, FinaSU registers the setresuid dispatcher
   only for non-SUSFS or Inline builds.  The 4.19 SUSFS kernel patch has no
   inline call to ksu_handle_setresuid(), so the hook must stay registered in
   a Tracepoint build.
2. The SUSFS SID cache is initialized by susfs_set_batch_sid() only in the
   non-legacy SELinux branches of kernel/selinux/rules.c.  KSU_LEGACY_SELINUX
   (selected for this 4.19 tree) skips that call, leaving susfs_zygote_sid at
   zero.  ksu_handle_setresuid() then returns before granting seccomp access
   or installing [ksu_driver].
3. The SUSFS branch of ksu_handle_setresuid() was written for a pre-syscall
   Inline call: its first parameter is the new uid and old uid is read from
   current_uid().  The Tracepoint bridge calls it *after* setresuid with
   (old_uid, new_uid, new_uid), so the SUSFS helper receives the two uids
   reversed and never recognizes the Manager uid.  Correct the argument roles
   only for the Tracepoint build; keep the original Inline semantics.

All edits are narrow, idempotent, and fail closed if the expected anchors are
not found exactly once.

Usage:
    python3 finasu_susfs_tracepoint.py /path/to/FinaSU
"""

from pathlib import Path
import sys


def patch_hook_guards(finasu: Path) -> Path:
    path = finasu / "kernel" / "hook" / "syscall_hook_manager.c"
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
    return path


def patch_legacy_sid_cache(finasu: Path) -> Path:
    path = finasu / "kernel" / "selinux" / "rules.c"
    data = path.read_text(encoding="utf-8")

    replacements = [
        (
            "#ifdef KSU_LEGACY_SELINUX\n"
            "    if (!ret)\n"
            "        reset_avc_cache(ksu_legacy_policy_install(&transaction));\n"
            "    ksu_legacy_policy_end(&transaction);\n"
            "#else\n",
            "#ifdef KSU_LEGACY_SELINUX\n"
            "    if (!ret)\n"
            "        reset_avc_cache(ksu_legacy_policy_install(&transaction));\n"
            "    ksu_legacy_policy_end(&transaction);\n"
            "#ifdef CONFIG_KSU_SUSFS\n"
            "    if (!ret)\n"
            "        susfs_set_batch_sid();\n"
            "#endif\n"
            "#else\n",
        ),
        (
            "#ifdef KSU_LEGACY_SELINUX\n"
            "    reset_avc_cache(ksu_legacy_policy_install(&transaction));\n"
            "#else\n",
            "#ifdef KSU_LEGACY_SELINUX\n"
            "    reset_avc_cache(ksu_legacy_policy_install(&transaction));\n"
            "#ifdef CONFIG_KSU_SUSFS\n"
            "    susfs_set_batch_sid();\n"
            "#endif\n"
            "#else\n",
        ),
    ]

    for old, new in replacements:
        if new in data:
            continue
        if data.count(old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected exactly one legacy anchor in {path}, "
                f"found {data.count(old)}: {old.splitlines()[-1]!r}"
            )
        data = data.replace(old, new, 1)

    path.write_text(data, encoding="utf-8")

    if data.count("susfs_set_batch_sid();") != 4:
        raise SystemExit(
            f"[susfs-tracepoint] expected 4 batch-SID calls (2 legacy, 2 original) in {path}, "
            f"found {data.count('susfs_set_batch_sid();')}"
        )
    print(f"[susfs-tracepoint] legacy SELinux SID cache initialized: {path}")
    return path


def patch_tracepoint_arg_roles(finasu: Path) -> Path:
    path = finasu / "kernel" / "hook" / "setuid_hook.c"
    data = path.read_text(encoding="utf-8")

    old = (
        "#ifdef CONFIG_KSU_SUSFS\n"
        "    uid_t old_uid = current_uid().val;\n"
        "\n"
        "    if (susfs_is_current_zygote_domain())\n"
        "        ksu_handle_susfs_setresuid(old_uid, ruid, false);\n"
        "    else if (susfs_is_current_zygote_next_domain())\n"
        "        ksu_handle_susfs_setresuid(old_uid, ruid, true);\n"
        "    else\n"
        "        return 0;\n"
        "\n"
        "    ksu_uts_view_on_setresuid(old_uid, ruid);\n"
        "    return 0;\n"
        "#else\n"
    )
    new = (
        "#ifdef CONFIG_KSU_SUSFS\n"
        "#ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
        "    uid_t old_uid = current_uid().val;\n"
        "    uid_t new_uid = ruid;\n"
        "#else\n"
        "    /* Tracepoint bridge invokes us after setresuid: ruid=old, euid=new. */\n"
        "    uid_t old_uid = ruid;\n"
        "    uid_t new_uid = euid;\n"
        "#endif\n"
        "\n"
        "    if (susfs_is_current_zygote_domain())\n"
        "        ksu_handle_susfs_setresuid(old_uid, new_uid, false);\n"
        "    else if (susfs_is_current_zygote_next_domain())\n"
        "        ksu_handle_susfs_setresuid(old_uid, new_uid, true);\n"
        "    else\n"
        "        return 0;\n"
        "\n"
        "    ksu_uts_view_on_setresuid(old_uid, new_uid);\n"
        "    return 0;\n"
        "#else\n"
    )

    if new not in data:
        if data.count(old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected one SUSFS setresuid anchor in {path}, "
                f"found {data.count(old)}"
            )
        data = data.replace(old, new, 1)
        path.write_text(data, encoding="utf-8")

    if data.count("ksu_handle_susfs_setresuid(old_uid, new_uid, false);") != 1:
        raise SystemExit(f"[susfs-tracepoint] setresuid argument fix verification failed in {path}")
    print(f"[susfs-tracepoint] Tracepoint setresuid argument roles fixed: {path}")
    return path


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} FINASU_DIR", file=sys.stderr)
        return 2

    finasu = Path(sys.argv[1])
    patch_hook_guards(finasu)
    patch_legacy_sid_cache(finasu)
    patch_tracepoint_arg_roles(finasu)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
