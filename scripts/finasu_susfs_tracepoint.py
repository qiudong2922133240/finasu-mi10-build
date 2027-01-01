#!/usr/bin/env python3
"""Fix FinaSU v2.3.0 Tracepoint + SUSFS startup on legacy SELinux kernels.

Four independent defects prevent the Manager's root shell from working on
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
4. The 4.19 seccomp implementation has no action cache, so FinaSU's
   ksu_seccomp_allow_cache() compiles to a no-op.  The Manager itself gets a
   driver fd, but its ksud child (started after exec with the Manager's
   seccomp filter and without the CLOEXEC fd) cannot call reboot() to install
   its own fd unless seccomp already permits that syscall.  Allow exactly
   __NR_reboot for the Manager UID in seccomp.c; FinaSU's reboot kprobe then
   installs the fd, while the magic syscall itself still returns -EINVAL.
5. The non-GKI SUSFS 4.19 patch does not call ksu_handle_sys_reboot() from
   kernel/reboot.c, and FinaSU's reboot kprobe handles only the FD-install
   magic.  Consequently every ksud SUSFS query reaches the stock reboot
   syscall and fails with -EINVAL, so Manager reports SUSFS as not detected.
   Add the same reboot-entry dispatch that the GKI SUSFS patches provide.

All edits are narrow, idempotent, and fail closed if the expected anchors are
not found exactly once.

Usage:
    python3 finasu_susfs_tracepoint.py /path/to/FinaSU /path/to/kernel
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


def patch_legacy_seccomp_reboot(kernel: Path) -> Path:
    path = kernel / "kernel" / "seccomp.c"
    data = path.read_text(encoding="utf-8")

    include_old = (
        "#include <linux/seccomp.h>\n"
        "#include <linux/slab.h>\n"
    )
    include_new = (
        "#include <linux/seccomp.h>\n"
        "#ifdef CONFIG_KSU\n"
        '#include "../drivers/kernelsu/manager/manager_identity.h"\n'
        "#endif\n"
        "#include <linux/slab.h>\n"
    )
    if include_new not in data:
        if data.count(include_old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected one seccomp include anchor in {path}, "
                f"found {data.count(include_old)}"
            )
        data = data.replace(include_old, include_new, 1)

    old = (
        "\tint data;\n"
        "\n"
        "\t/*\n"
        "\t * Make sure that any changes to mode from another thread have\n"
        "\t * been seen after TIF_SECCOMP was seen.\n"
        "\t */\n"
        "\trmb();\n"
    )
    new = (
        "\tint data;\n"
        "\n"
        "#ifdef CONFIG_KSU\n"
        "\tif (unlikely(this_syscall == __NR_reboot &&\n"
        "\t\t     is_uid_manager(current_uid().val)))\n"
        "\t\treturn 0;\n"
        "#endif\n"
        "\n"
        "\t/*\n"
        "\t * Make sure that any changes to mode from another thread have\n"
        "\t * been seen after TIF_SECCOMP was seen.\n"
        "\t */\n"
        "\trmb();\n"
    )
    if new not in data:
        if data.count(old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected one seccomp filter anchor in {path}, "
                f"found {data.count(old)}"
            )
        data = data.replace(old, new, 1)

    path.write_text(data, encoding="utf-8")

    if data.count("is_uid_manager(current_uid().val)") != 1:
        raise SystemExit(
            f"[susfs-tracepoint] seccomp Manager reboot guard verification failed in {path}"
        )
    if data.count("../drivers/kernelsu/manager/manager_identity.h") != 1:
        raise SystemExit(
            f"[susfs-tracepoint] seccomp Manager identity include verification failed in {path}"
        )
    print(f"[susfs-tracepoint] legacy seccomp Manager reboot guard installed: {path}")
    return path


def patch_kernel_reboot_susfs_hook(kernel: Path) -> Path:
    path = kernel / "kernel" / "reboot.c"
    data = path.read_text(encoding="utf-8")

    extern = (
        "#ifdef CONFIG_KSU_SUSFS\n"
        "extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd,\n"
        "                                 void __user **arg);\n"
        "#endif\n"
    )
    header_old = (
        "/*\n"
        " * Reboot system call: for obvious reasons only root may call it,"
    )
    if extern not in data:
        if data.count(header_old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected one reboot declaration anchor in {path}, "
                f"found {data.count(header_old)}"
            )
        data = data.replace(header_old, extern + header_old, 1)

    old = (
        "\tchar buffer[256];\n"
        "\tint ret = 0;\n"
        "\n"
        "\t/* We only trust the superuser with rebooting the system. */"
    )
    new = (
        "\tchar buffer[256];\n"
        "\tint ret = 0;\n"
        "\n"
        "#ifdef CONFIG_KSU_SUSFS\n"
        "\tret = ksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n"
        "\tif (ret)\n"
        "\t\tgoto ksu_susfs_orig_flow;\n"
        "\treturn ret;\n"
        "ksu_susfs_orig_flow:\n"
        "#endif\n"
        "\n"
        "\t/* We only trust the superuser with rebooting the system. */"
    )
    if new not in data:
        if data.count(old) != 1:
            raise SystemExit(
                f"[susfs-tracepoint] expected one reboot body anchor in {path}, "
                f"found {data.count(old)}"
            )
        data = data.replace(old, new, 1)

    path.write_text(data, encoding="utf-8")

    if data.count("ksu_handle_sys_reboot(magic1, magic2, cmd, &arg);") != 1:
        raise SystemExit(f"[susfs-tracepoint] reboot SUSFS dispatch verification failed in {path}")
    if data.count("ksu_susfs_orig_flow:") != 1:
        raise SystemExit(f"[susfs-tracepoint] reboot SUSFS flow label verification failed in {path}")
    print(f"[susfs-tracepoint] reboot SUSFS command dispatch installed: {path}")
    return path


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {Path(sys.argv[0]).name} FINASU_DIR KERNEL_DIR", file=sys.stderr)
        return 2

    finasu = Path(sys.argv[1])
    kernel = Path(sys.argv[2])
    patch_hook_guards(finasu)
    patch_legacy_sid_cache(finasu)
    patch_tracepoint_arg_roles(finasu)
    patch_legacy_seccomp_reboot(kernel)
    patch_kernel_reboot_susfs_hook(kernel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
