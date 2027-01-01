# FinaSU 2.3 Built-In 内核构建工程（小米 10 / umi / MIUI 14）

这套工程解决一件事：**把 FinaSU 2.3 以内核内置（Built-In）方式编进小米 10 的 4.19 内核，同时把 SUSFS v2.4.0 一起编进去，并生成可刷入的内核/AnyKernel3 包和配套的 Manager APK。**

构建组合固定为 **FinaSU 2.3.0 + SUSFS v2.4.0 + Tracepoint 后端**。SUSFS 的 4.19 内核侧补丁已经放在 `patches/susfs-4.19-v2.4.0.patch`，由 workflow 在编译前校验 SHA256 并应用；不启用 SUSFS Inline 后端。

> **真机状态**：这套流程已在小米 10（`umi`，Android 13 / MIUI 14 `V14.0.4.0.TJBCNXM`）上实际构建、刷入并验证。刷入内核为 `4.19.325-perf+`，FinaSU Manager 首页显示 **“工作中 / Built-In / 版本 33493-7”**，内核完整版本 `v2.3.0-34e9932b@HEAD`，钩子类型 `Tracepoint Syscall Redirect`，且不再出现“获取 Root 失败!”。已验证的 boot 镜像为 `boot-finasu-v4.img`（SHA256 `F802B73C6173D26B7046668FFAE899AA2009DF5760192A51F969268006E2CCF1`），仅适用于同一固件底包。SUSFS 内核已初始化，但完整隐藏功能尚未逐项实测。

FinaSU 2.3 官方更新说明写得很明确：ARM64 4.19 / 5.4 的 Built-In 是实验性支持，需要用**与设备固件匹配的源码和配置**，并以 Tracepoint 后端编译进内核；预构建 LKM 仍只覆盖列出的 GKI KMI。与 LKM 可在管理器里点更新不同，Built-In 需要自己编译并刷入内核镜像。

## 你的设备和已确认的信息

- 机型代号：`umi`（小米 10）
- ROM 指纹：`Xiaomi/umi/umi:13/RKQ1.211001.001/V14.0.4.0.TJBCNXM:user/release-keys`
- 原内核：`Linux version 4.19.157-perf-g35fcd5da188a ... clang 10.0.7`
- 目录里的 `boot.img`：Android boot header v2，page 4096，kernel 54,837,264 字节，ramdisk 1,330,716 字节，DTB 1,613,904 字节，文件总大小 134,217,728 字节（128 MiB）
- 用 `tools/repack_boot.py` 把原 kernel/dtb 换回 `boot.img` 验证过：带 `--keep-tail` 输出与原文件逐字节一致；不带 tail 时前缀一致，说明重打包工具和布局解析正确。

小米没有公开 Android 13 / MIUI 14 对应的 4.19.157 内核源码。本工程采用一个已经在小米 10 上维护 stock MIUI 支持的 4.19 内核树作为基座：

- 内核源码：`liyafe1997/kernel_xiaomi_sm8250_mod`，固定使用 `android15-lineage22-mod` 分支加入旧版 SUSFS 之前的提交 `2b79d7cc37945a825c30d6427e5b92a1610b5cdb`，Linux 4.19.325，带 `umi_defconfig` 和 stock MIUI 配置；项目 README 明确写了支持 stock MIUI 与 AOSP Android 11–15。
- SUSFS：使用 `patches/susfs-4.19-v2.4.0.patch`（SUSFS `v2.4.0`，4.19 版本，来自 XiaoMoDian/Susfs_and_Nomount-patch 镜像），SHA256 为 `341ff4051c895475e58c7997c703ec9aad3ac6176b2ca43e8055fe0d50df82f4`。基座选在旧版 SUSFS 引入之前，避免和新版补丁的文件/函数冲突。
- FinaSU 源码：`LyraVoid/FinaSU` 的 `v2.3.0` 标签，其 4.19 兼容脚本补了 `pud_sect()/pmd_sect()` 的 4.19 分支。SUSFS 功能层通过 `CONFIG_KSU_SUSFS=y` 启用，系统调用入口仍使用 Tracepoint，不启用 Inline 后端。
- 因此产物是 **4.19.325 的第三方 MIUI 内核 + FinaSU 2.3 内置 + SUSFS v2.4.0**，不是原厂 4.19.157 内核的字节级重建。FinaSU 对 4.19 的 Built-In 本身仍是实验支持，首次刷入有启动失败的可能，所以下面必须先保留原厂 boot 镜像和回退方法。

## 你需要做的步骤

> 如果这台手机已经刷入了本工程验证过的 `boot-finasu-v4.img`，可以直接跳到第 5 节做开机验证，不必重新刷机。

### 1. 把本目录上传到你的 GitHub 仓库

只需要 `finasu-mi10` 这个目录。关键文件是：

- `.github/workflows/build-umi-finasu.yml`
- `patches/susfs-4.19-v2.4.0.patch`
- `patches/SHA256SUMS`
- `scripts/extract_manager_cert.py`
- `scripts/finasu_419_compat.py`
- `README.md`
- `tools/repack_boot.py`
- `tools/extract_boot_dtb.py`
- `零基础教程.md`

**第一次操作请直接照 [`零基础教程.md`](零基础教程.md) 一节一节做**，里面把 GitHub 登录、上传、运行、下载、刷机和救砖拆成了可直接复制的命令。手机阅读或打印可以用 [`零基础教程.pdf`](零基础教程.pdf)，网页版是 [`零基础教程.html`](零基础教程.html)。

`.github/workflows/` 的目录结构必须在仓库里保持原样，否则 GitHub 不会识别工作流。

交叉编译在 GitHub 的云端 Ubuntu 机器上进行。本机用 `git`/`gh` 上传并触发构建，或者用浏览器上传；具体步骤见 `零基础教程.md`。

### 2. 在 GitHub Actions 里运行构建

1. 打开仓库 → **Actions**。
2. 选择 **Build FinaSU 2.3 for Xiaomi Mi 10 (umi)**。
3. 点 **Run workflow**，分支选默认分支（`main` 即可）。
4. 等待约 30–60 分钟。第一次运行会下载 Clang r416183b 工具链（数 GB）并编译 Linux 4.19 内核。

完成后在本次运行页面的 **Artifacts** 下载 `FinaSU-2.3-umi-MIUI-SUSFS-built`，解压后会得到：

- `FinaSU-2.3-umi-MIUI-SUSFS-AnyKernel3.zip`：推荐用这个刷入（recovery 可用时）
- `Image`：内核镜像；没有 recovery 时用下面的 Windows 重打包路线
- `FinaSU-manager.apk`：与源码/签名匹配的 FinaSU 2.3 管理器
- `kernel.config`、`kernel.release`、`build-info.json`
- `SHA256SUMS`

`build-info.json` 会记录实际使用的 kernel commit、FinaSU commit、Manager APK 的 SHA256、签名证书摘要、SUSFS 版本与补丁 SHA256，便于核对或排错。

### 3. 先恢复原厂 boot（从 APatch 切换时尤其重要）

本工程构建的是 FinaSU 内置内核。APatch 使用的是它自己的 KernelPatch；两套内核补丁不要叠加。建议顺序：

1. 确认你手上有一份**当前固件 V14.0.4.0.TJBCNXM 的原厂 `boot.img`**。目录根部的 `boot.img` 如果是你在装 APatch 之前备份的原厂镜像，可以直接用它；如果不确定，就从同版本 ROM 包中提取 `boot.img`。
2. 解开 bootloader 锁是前提（你之前用 APatch，通常已经解锁）。
3. 手机进入 fastboot：
   ```powershell
   adb reboot bootloader
   fastboot devices
   fastboot flash boot boot.img
   fastboot reboot
   ```
   如果 `fastboot flash boot` 报分区不存在，再试 `boot_a`（小米 10 通常是 A-only 的 `boot`）。
4. 开机确认已回到未 root 状态，卸载 APatch（FinaSU Manager 之后单独安装）。`/data/adb/modules` 里旧 APatch 模块是否保留由你决定，建议先逐个确认兼容性，不要在首次测试时一次性加载全部旧模块。

> 本步骤只是把 boot 分区的 kernel 恢复原厂，数据分区不会因此被擦除。不要执行 `fastboot erase` 或 `fastboot -w`。

### 4. 刷入 FinaSU 内置内核

#### 路线 A：有 TWRP / OrangeFox recovery（推荐）

1. 把 `FinaSU-2.3-umi-MIUI-SUSFS-AnyKernel3.zip` 放到手机存储。
2. 进 recovery → Install → 选择这个 zip → 滑动刷入。
3. 重启系统。AnyKernel3 会保留你设备上现有的原厂 DTB 和 ramdisk，只替换 kernel；本工程没有修改 DTB。

#### 路线 B：只有 fastboot（Windows 本地重打包 boot）

把下载的 artifact 解压，把其中的 `dist` 文件夹放到本工程目录 `finasu-mi10` 下。然后在 `finasu-mi10` 目录里用脚本把生成的 `Image` 塞回原厂 `boot.img`，保留原厂 DTB 与 ramdisk：

```powershell
cd finasu-mi10
python tools\extract_boot_dtb.py ..\boot.img ..\dtb-stock.bin
python tools\repack_boot.py ..\boot.img dist\Image ..\dtb-stock.bin dist\boot-finasu.img
```

然后：

```powershell
adb reboot bootloader
fastboot flash boot dist\boot-finasu.img
fastboot reboot
```

如果 `python` 不在 PATH，把命令里的 `python` 换成 `D:\Tools\Python313\python.exe`。`repack_boot.py` 默认不复制旧镜像尾部的 AVB 签名，因为签名已经不对应新的 kernel；bootloader 解锁状态下这不会妨碍启动。刷入前再次确认 `..\boot.img` 是原厂镜像，而不是某个已经打过补丁的镜像。

### 5. 开机验证

首次开机可能比平时慢，耐心等几分钟。进系统后：

1. 安装 `FinaSU-manager.apk`（`adb install -r dist\FinaSU-manager.apk` 或直接拷贝到手机安装）。
2. 打开 FinaSU Manager，首页应显示 **“工作中”**、**“Built-In”** 和版本 `33493-7`，不应再出现红色 **“获取 Root 失败!”**。如果顶部出现 **“发现新版本 2.3.1，点击升级!”**，本工程验证的是 2.3.0，先不要点击升级。
3. 看内核信息区：内核版本应为 `4.19.325-perf+`，内核完整版本为 `v2.3.0-34e9932b@HEAD`，钩子类型为 `Tracepoint Syscall Redirect`。内核日志应出现 SUSFS v2.4.0 初始化；SUSFS 的隐藏/挂载效果需要按具体功能逐项验证，不能只凭首页是否显示开关判断。
4. 不要用 `adb shell su -c id` 作为唯一判断标准。已实测这台手机上该命令会返回 `su: inaccessible or not found`，但 Manager 已经可以正常执行 Root shell 命令（首页能显示驱动版本、内核版本和 `Susfs Status` 等结果，且“获取 Root 失败!”提示消失）。要测试授权，请在 Manager 的“超级用户”页添加一个测试 App 并授权，或直接观察首页是否还报 Root 失败。
5. 如果手机能正常开机但 Manager 仍显示“不支持”或“驱动不可用”，回到 Actions 日志确认 `Verify and collect build outputs` 步骤通过（里面会检查 `KernelSU version` 字符串、`susfs_add_sus_type` 符号、FinaSU/SUSFS 配置、legacy SELinux 路径中的 SUSFS SID 初始化、Tracepoint 后端下 setresuid 的参数顺序，以及 legacy seccomp 的 Manager 判断）。已确认并修复四个会共同导致异常的问题：一是启用 SUSFS 后 setresuid dispatcher 钩子没有注册，二是 legacy SELinux 的 `kernel/selinux/rules.c` 分支漏调 `susfs_set_batch_sid()`，导致 `susfs_zygote_sid` 为 0，三是 `kernel/hook/setuid_hook.c` 的 SUSFS 分支按 Inline 后端的调用约定把第一个参数当新 UID，但 Tracepoint 桥是在 `setresuid` 之后以 `(old_uid, new_uid, new_uid)` 调用它，导致新旧 UID 颠倒、Manager UID 永远识别不到，四是 FinaSU 2.3.0 的 seccomp 缓存层在非 GKI 4.19 内核上退化为空实现，Manager 启动的子进程 `ksud` 没有继承 `[ksu_driver]` fd，又无法通过 `__NR_reboot` magic 安装 fd，导致 Root shell 失败。最新 workflow 已对 Manager UID 的 `__NR_reboot` 做定向 seccomp 放行，四项修复都需要重新构建并刷入新内核才会生效。另查 Manager 包名是否为 `me.yuki.fina`，以及是否安装的 `FinaSU-manager.apk` 与内核证书匹配。
6. 如果 root 正常但找不到 SUSFS 开关，核对 `kernel.config` 里 `CONFIG_KSU_SUSFS=y` 和 `CONFIG_THREAD_INFO_IN_TASK=y`，并确认 `build-info.json` 的 `susfs_version` 为 `v2.4.0`、`finasu_legacy_seccomp_manager_reboot` 为 `true`。

内置版的后续更新方式：**重新运行本 workflow，重新刷入新内核**。不要在内置版上使用管理器的 LKM“更新驱动”功能来替换内核驱动；官方更新说明也要求 Built-In 用户重新编译并刷入内核镜像。

## 变砖/不开机的恢复

1. 长按电源 + 音量下进入 fastboot。
2. 刷回原厂 boot：
   ```powershell
   fastboot flash boot boot.img
   fastboot reboot
   ```
3. 如果 fastboot 仍有响应，这样即可恢复原来的内核；恢复后可正常进系统并重新安装 APatch 或继续调试 FinaSU。
4. 如果 fastboot 也进不去，再尝试长按电源 10 秒强制重启、或进 recovery 清除导致冲突的模块目录；不要先清数据分区。

请保留原厂 `boot.img` 的副本，不要把它覆盖成 `boot-finasu.img`。

## 这个 workflow 具体做了什么

1. 在 Ubuntu 22.04 runner 上安装 4.19 内核构建依赖和 ARM64/ARM32 交叉汇编工具。
2. 下载 LineageOS 的 Clang r416183b 工具链，使用其中的 `clang`、`ld.lld`、`llvm-nm`、`llvm-ar` 等。
3. 拉取 liyafe 的 4.19 小米 10 内核树（固定到 commit `2b79d7cc...`）和 FinaSU 2.3.0 源码。
4. 先运行 `strip_legacy_ksu_hooks.py`，把基座内核树里遗留的手动 KernelSU 钩子（`CONFIG_KSU` 裸标记）停用；再运行 `FinaSU/kernel/setup.sh` 把 `drivers/kernelsu` 接入内核树，并运行 `finasu_419_compat.py` 修补 4.19 的 `pud_sect()/pmd_sect()` 兼容问题。最后运行 `finasu_susfs_tracepoint.py`：把 setresuid 钩子的跳过条件从“只要启用 SUSFS 就跳过”收窄为“只有 SUSFS Inline 才跳过”；在 `kernel/selinux/rules.c` 的两个 `KSU_LEGACY_SELINUX` 分支补调 `susfs_set_batch_sid()`，让 4.19 legacy SELinux 路径也会初始化 zygote/Manager 相关 SID 缓存；并修正 `kernel/hook/setuid_hook.c`：Tracepoint 后端在 syscall 之后传入 `(old_uid, new_uid, new_uid)`，而 SUSFS 分支误按 Inline 的 syscall 之前约定把 `ruid` 当新 UID，脚本为 Tracepoint 构建把 old/new 角色改正确，同时保留 Inline 原逻辑。最后，脚本向内核 `kernel/seccomp.c` 的 `__seccomp_filter()` 插入定向放行：仅当系统调用为 `__NR_reboot` 且调用者 UID 属于 Manager 时返回 `SECCOMP_RET_ALLOW`，让 Manager 启动的 `ksud` 能通过 KernelSU magic reboot 安装 `[ksu_driver]` fd；其他系统调用和其他 UID 仍走原本的 seccomp 过滤。脚本对锚点做精确校验并且可重复执行。
5. 校验并应用项目内的 `patches/susfs-4.19-v2.4.0.patch`（SUSFS v2.4.0 的 4.19 内核补丁）。
6. 下载官方 FinaSU 2.3.0 APK，校验 SHA256，提取其 V2/V3 签名证书的 DER 大小与 SHA256。
7. 用 `umi_defconfig`，打开 `CONFIG_KSU=y`、`CONFIG_KSU_HOOK_TRACEPOINT=y`、`CONFIG_KSU_SUSFS=y` 及其所有功能子项，同时保持 `CONFIG_KSU_HOOK_SUSFS_INLINE` 关闭；另外打开 `CONFIG_KPROBES=y`、`CONFIG_FTRACE=y`、`CONFIG_FTRACE_SYSCALLS=y`、`CONFIG_KALLSYMS_ALL=y`、`CONFIG_EXT4_FS=y`、`CONFIG_TMPFS=y`，并应用 liyafe 的 MIUI 配置项。
8. 执行 `headers_install`，生成 FinaSU preinit runner 需要的 `linux/unistd.h`。
9. 用 `LLVM=1`、`ld.lld` 编译 `Image`，传入：
   - `KSU_REQUIRE_PREINIT=1`
   - `KSU_EXPECTED_SIZE2` / `KSU_EXPECTED_HASH2`（来自 Manager APK 证书）
   - `KSU_SECOND_SIGNATURE_RELEASE=1`
10. 检查 `Image`/`System.map`/配置：包含 `KernelSU version` 字符串、`susfs_add_sus_type` 符号、`CONFIG_KSU_SUSFS=y`、`CONFIG_SECCOMP_FILTER=y` 和 Tracepoint 后端；同时确认 `kernel/seccomp.c` 中存在面向 Manager UID 的 `__NR_reboot` 定向放行，且 preinit runner 已生成。
11. 打包 AnyKernel3（只放 `Image`，不使用自定义 DTB），上传产物。

工作流的关键点说明：

- **为什么需要 `headers_install`**：FinaSU 2.3 的 preinit runner 编译时包含 `linux/unistd.h`，并链接成静态 ELF。缺少该头文件时 Kbuild 会直接报错，或者在没有 `KSU_REQUIRE_PREINIT=1` 时静默跳过 preinit。
- **为什么用 `ld.lld`**：preinit runner 的链接参数里有 `-z noseparate-code`，GNU ld 不识别；liyafe 原始 `build.sh` 用 GNU ld，直接照搬会在 preinit 步骤失败，所以这里使用 LLVM 工具链。
- **为什么传证书摘要**：FinaSU 内核会校验 Manager APK 的签名。默认槽位里是上游 KernelSU 的签名，本工程把 FinaSU 官方 APK 的证书放进第二签名槽位，管理器才能被内核识别。
- **为什么只放 `Image`**：AnyKernel3 在目标设备上会解出当前 boot 的原厂 DTB，并在没有自带 dtb 时保留它；这样 MIUI 14 的显示、触控等设备树配置继续沿用原厂数据。工作流不修改 DTB，也不修改 ramdisk。
- **SUSFS 是怎么进来的**：SUSFS 的功能层（`CONFIG_KSU_SUSFS`）和系统调用入口（Hook 后端）是两件事。这里源码里已有 SUSFS v2.4.0 的内核实现和 FinaSU 的 SUSFS 接口，入口仍用 Tracepoint，因此开 `KSU_SUSFS` 的同时保持 `KSU_HOOK_SUSFS_INLINE` 关闭。基座固定在加入旧版 SUSFS 之前的提交，避免两套 `fs/susfs.c` 冲突。
- **为什么不用 SUSFS Inline**：Inline 依赖一套固定版本的 SUSFS 补丁里额外提供的 `ksu_handle_*` 入口，FinaSU 2.3 对 4.19 Built-In 的文档和选项以 Tracepoint 为默认兼容路径；本工程选择官方文档明确支持的 Tracepoint + SUSFS 组合。
- **为什么额外修 setresuid 钩子、legacy SID 缓存、参数顺序和 seccomp**：FinaSU 2.3.0 源码在 `CONFIG_KSU_SUSFS=y` 时会跳过 `__NR_setresuid` 的 dispatcher 注册，默认假设 SUSFS 内核补丁会在 `kernel/sys.c` 直接调用 `ksu_handle_setresuid()`。本工程使用的 4.19 SUSFS v2.4.0 内核补丁没有这个调用，而构建又是 Tracepoint 后端、不是 SUSFS Inline，所以必须保留 dispatcher 注册。另一个问题是 `kernel/selinux/rules.c` 只在非 legacy 的 `#else` 分支调用 `susfs_set_batch_sid()`；4.19 这颗内核走 `KSU_LEGACY_SELINUX`，导致 `susfs_zygote_sid` 一直为 0，`ksu_handle_setresuid()` 会在识别 zygote 域时提前返回，zygote 切换到 Manager UID 时既不会放开 `__NR_reboot` 的 seccomp 缓存，也不会安装 `[ksu_driver]` fd。最后，SUSFS 版 `ksu_handle_setresuid()` 原实现假设调用发生在 syscall 之前且第一个参数是新 UID（Inline 约定），而 Tracepoint 桥接实际在 syscall 之后以 `(old_uid, new_uid, new_uid)` 调用；脚本为 Tracepoint 构建改为 `old_uid = ruid`、`new_uid = euid`，使 Manager UID 能被正确识别。`finasu_susfs_tracepoint.py` 同时修复这三处。第四处是 Manager Root shell 的 seccomp 问题：FinaSU 2.3.0 的 `kernel/infra/seccomp_cache.c` 以 `SECCOMP_ARCH_NATIVE_NR` 为编译条件，在 4.19 基座上退化为空函数；Manager 进程虽然拿到了 `[ksu_driver]` fd，但 fd 带 `O_CLOEXEC`，它启动的 `ksud` 子进程拿不到 fd，又会被 Android 13 的 seccomp 拦截 `__NR_reboot` magic 安装请求，表现为“获取 Root 失败!”。脚本改为在 `kernel/seccomp.c` 的 `__seccomp_filter()` 中仅对 Manager UID 的 `__NR_reboot` 返回 `SECCOMP_RET_ALLOW`，其他系统调用和其他 UID 仍按原 seccomp 过滤执行。脚本构建前校验所有锚点和调用次数，避免再次出现“内核已启动但 Manager 无法获取 Root”。

## 构建失败时看哪里

在 Actions 运行页面展开失败的步骤。常见的定位点：

- `Configure the kernel`：看是否有 `CONFIG_KSU` / `CONFIG_KSU_HOOK_TRACEPOINT` / `CONFIG_KSU_SUSFS*` 的断言失败，或 `olddefconfig` 把某些 MIUI 配置项丢掉。
- `Apply SUSFS v2.4.0 kernel patch`：先看是不是停在 `sha256sum -c`（`patches` 没上传完整），或 `git apply` 报文件已存在/上下文冲突（说明 `KERNEL_REF` 不是预 SUSFS 的提交）。
- `Install UAPI headers`：检查 `out/usr/include/linux/unistd.h` 是否生成。
- `Build the kernel Image`：4.19 老代码配新 Clang 时容易出现 `-Werror` 警告；当前已通过 `KCFLAGS="-Wno-error=unknown-warning-option"` 放开了未知警告选项，如果还有具体警告导致失败，根据日志里的 `-Werror=...` 改成对应的 `-Wno-error=...` 再重跑。
- `ld.lld: error: undefined symbol: ksu_handle_faccessat`、`ksu_vfs_read_hook`、`ksu_handle_stat`、`ksu_handle_execveat*`、`ksu_handle_devpts`、`ksu_input_hook`：这是基座内核自带的旧 manual-hook 调用，FinaSU 2.3 的 Tracepoint 后端不定义这些符号。确认 workflow 的 `Integrate FinaSU into the kernel tree` 步骤在 `setup.sh` 之前执行了 `python3 "$GITHUB_WORKSPACE/scripts/strip_legacy_ksu_hooks.py" "$PWD"`。
- `Verify and collect build outputs`：这里的 `strings Image | grep "KernelSU version"` 如果失败，说明内核里没有编进 FinaSU 或走到 LKM 分支；先核对配置断言和 `setup.sh` 的输出。

如果构建成功、刷入后开机失败，按上面的恢复步骤回退，并保留 Actions 的 `build-info.json` 和日志，便于判断是 FinaSU 兼容问题、内核配置问题还是基座内核与 MIUI 14 的适配问题。

## 已知限制

- FinaSU 2.3 的 ARM64 4.19 Built-In 被官方标为**实验性**，兼容性取决于具体内核树；本工程已在一台小米 10 / MIUI 14 `V14.0.4.0.TJBCNXM` 上验证，其他 MIUI 版本、AOSP 或其他小米 10 分支仍应自行测试并保留原厂 boot。
- 内核基座是第三方维护的 `4.19.325` MIUI 分支，不是从小米未公开的 `4.19.157` 源码树编译；基座本身的 MIUI 适配质量会影响结果。
- 工作流使用官方 FinaSU 2.3.0 APK 的签名做校验。如果官方随后替换了同版本 APK 文件（签名或 SHA256 变化），需要同步更新 `MANAGER_URL`/`MANAGER_SHA256`，或重新运行 `extract_manager_cert.py` 核对证书。
- SUSFS 内核实现使用的是 v2.4.0 的 4.19 补丁，已编译进内核并在内核日志中初始化，Manager 也能执行 `Susfs Status` 等 Root 命令；但 SUSFS 的路径隐藏、挂载隐藏等完整功能并未逐项做过专项验证，需按实际需求测试。
- 已在一台小米 10（`umi`、Android 13 / MIUI 14 `V14.0.4.0.TJBCNXM`、原厂 `4.19.157` 基座）上实际完成构建、刷入和验证：内核启动并显示 `4.19.325-perf+`，Manager 首页显示“工作中 / Built-In / 33493-7”，内核完整版本 `v2.3.0-34e9932b@HEAD`，钩子类型 `Tracepoint Syscall Redirect`，“获取 Root 失败!”提示消失。此前定位并修复了四个兼容问题：SUSFS 下 setresuid dispatcher 钩子被跳过、legacy SELinux 缺 `susfs_set_batch_sid()`、Tracepoint syscall 后 old/new UID 参数颠倒，以及 4.19 上 FinaSU seccomp 缓存为空导致 Manager 子进程 `ksud` 无法安装 `[ksu_driver]` fd。该结果不等同于所有 MIUI 14 版本或所有模块/隐藏场景都完全兼容。
- 该工程启用内置 root 与 SUSFS v2.4.0（Tracepoint 后端），未包含 SUSFS Inline、KernelSU 的 LKM 更新、自定义 DTB 修改或 MIUI 专属调参；需要这些能力时应先在当前基座上另行验证。
