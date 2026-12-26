# YSL Android 17 / Linux 7.1.3 — mainline platform status

## Project direction

**The RR Android 17 + proprietary vendor 4.19 port is retired as the target.** Keep its findings as historical research only. The active direction is the paired LineageOS 24 mainline platform for MSM8953/YSL: Linux 7.1.3 + its matching vendor stack, then a QRTR-native Android radio HAL.

Do not modify the golden 4.19 kernel or use the RR-specific ABI gates to drive this project.

## Verified release identity

Release: `lineage-24-kernel-713`

- Kernel source archive: `linux-7.1.3-main.zip`, SHA-256 `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`.
- `boot.img`: SHA-256 `9409db3dbfa8649eaa27741f6d2ee2dba0aa5b1d66b19f7dfdfdd1eb03a76b8a`.
- Android system: Android 17 / SDK 37 / arm64.
- Vendor properties: `ro.vendor.build.version.sdk=37`, `ro.product.first_api_level=37`, product family `mi8953_a`.
- Original vendor image: 512 MiB ext4. The release updater writes it to `/dev/block/by-name/cust`; on the user's YSL layout this corresponds to the separate 512 MiB cust partition, but the updater's `mi8953_a` assertion and device mapping must be reconciled before any installation.

## Boot chain — important correction

The release boot image is a chained LK2nd + Linux image, not a conventional boot image with Linux in the Android header's kernel field:

- Android legacy boot header's kernel field: 353,336-byte LK2nd payload.
- Header DTB: 8,192-byte QCDT data; its strings include `msm8953-motorola-potter`.
- Appended gzip stream begins at byte offset 526,336.
- Decompression yields 35,199,488 bytes containing an ARM64 Linux Image whose embedded version is `7.1.3-msm8953+`.
- The same appended Linux payload is present in the release recovery image.

Therefore, seeing `lk2nd-msm8953 next-7dc1bdb6` is evidence that the first-stage LK2nd ran; it does **not** prove that Linux started. Conversely, the boot image does contain Linux 7.1.3, contrary to the earlier audit conclusion.

**Concrete QCDT mismatch:** the header table is QCDT v2 with 9 records. Eight records use SoC 0x125 and Potter board IDs (0x44/0x80a0, 0x44/0x81a0, 0x44/0x81b0, 0x44/0x82a0, 0x45/0x82a0, 0x45/0x82a2, 0x45/0x82b2, 0x46/0x83a0); the ninth is SoC 0x152 / Samsung J8. There is no YSL record for SoC 0x125 / board ID 0x8 / subtype 0. The source repository `msm8953-mainline/lk2nd` does contain `dts/msm8953-xiaomi-ysl.dts` and includes it in `dts/rules.mk`, so the shipped LK2nd DTB table does not match the source tree's full supported-device list.

This is a strong candidate boot blocker if LK2nd relies on this embedded QCDT table. The primary bootloader may still pass an external DTB, so the runtime handoff path must be confirmed before calling this the proven root cause. A separate CI workflow has now built the pinned LK2nd source successfully: the new image has 50 QCDT records and a YSL entry `soc=0x125/platform=0x8/board=0`, with the `xiaomi,ysl` compatible string. Diagnostic artifact SHA-256: `b8333a2a06bcf3a86d46a165b83f7241ef8825cab983ea7561a1e5bd91438219` (321,552 bytes). This artifact is **only the LK2nd stage**; it does not contain the Linux 7.1.3 kernel and is not a flashable ZIP.

The inner Android boot image is at the documented **512 KiB** offset (not 1 MiB). The updated parser found headers at offsets 0 and 524,288; the hit at 269,920 is an incidental string inside the LK2nd binary. The inner header is Android boot v2 and contains a 14,274,876-byte gzip kernel, a 1,787,041-byte ramdisk, and a 589,476-byte DTB payload. That inner DTB contains `xiaomi,ysl`, and the inner kernel decompresses to Linux `7.1.3-msm8953+`.

This confirms the important split: the **inner Linux boot image is YSL-specific**, but the **outer LK2nd QCDT is not**. The release image is correctly laid out as LK2nd at offset 0 plus the second Android boot image at 512 KiB. The intended fix is to rebuild only the outer LK2nd stage with the missing YSL QCDT record, then preserve the inner boot image byte-for-byte. A CI workflow now does exactly that as a candidate build; it is not flashed or device-tested yet.

## Matching kernel and vendor ABI

The vendor image contains 736 kernel modules. The inspected modules report:

`7.1.3-msm8953+ SMP preempt mod_unload modversions aarch64`

The YSL-specific payload is present:

- Panel modules: `panel-xiaomi-ysl-hx8394f`, `panel-xiaomi-ysl-ili7807d`, `panel-xiaomi-ysl-ili9881c`.
- Camera-related modules include `qcom_camss` and `s5k2xx`.
- Audio modules include QDSP6/voice and `snd-soc-aw8738`.
- AW2013 LED module.
- YSL firmware directory: `/odm/firmware/qcom/msm8953/xiaomi/ysl/` (A506 ZAP files).

The exact kernel config was recovered from the Linux Image's embedded `IKCFG_ST` / `IKCFG_ED` block (CONFIG_IKCONFIG=y). It confirms `CONFIG_LOCALVERSION="-msm8953"`, `CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, `CONFIG_QCOM_QMI_HELPERS=m`, `CONFIG_QCOM_RMTFS_MEM=m`, `CONFIG_QCOM_Q6V5_MSS=m`, `CONFIG_QCOM_PDR_HELPERS=m`, and `CONFIG_QCOM_PDR_MSG=m`. Importantly, `CONFIG_QCOM_PD_MAPPER` is **not set**.

The vendor's `modules.load.normal` explicitly includes `qrtr_smd`, `qrtr`, `qmi_helpers`, `qcom_q6v5_mss`, `qcom_q6v5_pas`, `pdr_interface`, `qcom_pdr_msg`, `rmtfs_mem` and the Qualcomm remoteproc/audio stack. `init.mi8953_a.rc` loads this module list and triggers `start_all_remoteproc`. The MSM8953 init fragment enables modem services. The exact config is a much stronger basis for reproducing the kernel than the old RR-specific generated config.

The vendor `fstab.mi8953_a` mounts `/dev/block/by-name/modem` read-only at `/vendor/firmware_mnt`. The modem firmware therefore comes from the device's separate `modem` partition, not from `vendor.new.dat.br`. The YSL directory under `/odm/firmware/qcom/msm8953/xiaomi/ysl/` contains Adreno A506 ZAP firmware, not the modem image. The radio port sets the firmware-class path to `/vendor/firmware_mnt`; do not erase or replace the modem partition when preparing the ROM.

Do not reuse the old RR build workflow's `-ysl-713-device` localversion or its legacy ION/KGSL/FB_MSM hard gates. The mainline vendor expects the `7.1.3-msm8953+` module ABI and mainline DRM/V4L2/QRTR interfaces. A new kernel build must first reproduce the paired release's config and kernel release, then compare module symbol CRCs before it can replace the release kernel.

## HAL inventory correction

The earlier system-only HAL audit did not inspect vendor APEX payloads. The vendor image contains at least:

- `com.android.hardware.audio.mainline.apex`
- `com.android.hardware.graphics.allocator.minigbm_upstream.apex`
- `com.android.hardware.graphics.composer.drm_hwcomposer_upstream.apex`
- `com.android.hardware.sensors.mainline.apex`
- `com.android.hardware.power.apex`

Thus the mainline graphics/audio stack is not absent merely because its services were not found under `/vendor/bin/hw`. The vendor VINTF manifest is generic and has no radio HAL declaration. No camera-provider APEX was found in the vendor APEX inventory; camera remains a separate compatibility item, not a reason to restore the RR 4.19 ABI path.

## Radio: MSM8953 QRTR path

The mainline kernel uses Qualcomm QMI over QRTR sockets (`AF_QIPCRTR`), not
a `/dev/qmi` character device. The legacy `libreference-ril.so` expects
`/dev/qmi`; do not launch the old RR/4.19 QCRIL stack on the mainline path.

The paired vendor image supplies the kernel transport pieces:
`qrtr_smd`, `qrtr`, `qmi_helpers`, `rmtfs_mem`, and Q6 voice modules.
Its generic `init.mainline.qcom.rc` starts `pd-mapper`, `tqftpserv`, and
`rmtfs` together when `ro.vendor.qcom.soc.enable_modem_services=1`.
However, MSM8953-specific postmarketOS support uses the smaller
`qrtr + rmtfs + msm-modem-uim-selection + q6voiced` stack and does not
package `pd-mapper` or `tqftpserv`.

The YSL product fragment sets both
`ro.vendor.qcom.soc.enable_modem_services=0` and
`vendor.qcom.soc.enable_modem_services=0` to suppress the generic
GloDroid/qcom-common modem startup. The native qcom-common init sequence runs
`start_all_remoteproc` first and then triggers `start_modem_services`.
A YSL-only action on that event loads `rmnet.ko`, runs `qrtr-cfg 1`, and
starts RMTFS only. This preserves the upstream ordering and avoids launching
generic PDR/TFTP services or ModemManager before SIM selection.

The qcom-common RMTFS init definition is patched to set the firmware-class
path to `/vendor/firmware_mnt`, matching `fstab.mi8953_a`. Its command is
`rmtfs -o /dev/block/by-name -P -r -s`: `-s` synchronizes with the modem
remoteproc, while `-r` keeps EFS read-only for the first test. The EFS
partitions are resolved by name; no EFS writes are permitted in this
first-flight package. The actual YSL by-name nodes and runtime SELinux access
still need device validation.

The exact kernel config has `CONFIG_QCOM_PD_MAPPER` unset while the PDR
helper modules are enabled. The MSM8953 reference package does not rely on a
userspace `pd-mapper`. The base qcom-common build may still contain generic
PDR/TFTP binaries, but the YSL property override prevents their generic
startup. Revisit this only if YSL modem logs demonstrate that the firmware
requests those services.

### Candidate Android radio stack

The user's `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`
branch `lineage-24.0` (commit
`b432d06d718c2a441465eb6f42299f9773c16a75`) is an Android AIDL Radio HAL
implementation backed by ModemManager over D-Bus. The pinned AOSPExt recipes
for libqmi and ModemManager explicitly disable QRTR; the patch enables QRTR
and links `libqrtr-glib`.

The radio source integration now includes:
- `libqrtr` and `rmtfs` for the low-level QRTR/EFS path.
- `libqrtr-glib`, QRTR-enabled libqmi, and ModemManager.
- The user's `android.hardware.mm-radio-service` AIDL radio HAL.
- A one-shot `msm-modem-uim-selection` helper that probes `qrtr://0` and
  selects the first present USIM application before ModemManager starts.
- `q6voiced`, which listens for ModemManager call-state changes and opens
  the Q6 voice PCM stream. The initial ALSA selection is card 0/device 4,
  matching the MSM8953 reference package but not yet verified on YSL.

These are source-level integration changes and static preflight checks only.
No complete Android vendor image or radio daemon has been built or tested.
The latest radio preflight workflow
[51992981909](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51992981909)
passed and produced `STATUS=PATCHED_AND_STATICALLY_VERIFIED_NOT_BUILT_OR_DEVICE_TESTED`.
It checks qcom-common RMTFS `-r -s`, the YSL EFS by-name symlinks, the
QRTR/QMI/MPSS/RMTFS module load list, rmnet loading through
`vendor_modprobe`, QRTR-enabled `qmicli-ysl`, UIM selection, and the
ModemManager/AIDL HAL startup order.

## Work order

1. **MPSS DTB check: structurally passed.** The exact inner DTB bundle in the
   boot candidate contains model `Xiaomi Redmi S2/Y2`, compatible
   `xiaomi,ysl` / `qcom,msm8953`, and
   `/soc@0/remoteproc@4080000` compatible `qcom,msm8953-mss-pil` with
   `status = okay`. It also contains MPSS/MBA reserved memory and
   `qcom,rmtfs-mem` with client-id 1. The upstream DTSI defaults MPSS off,
   but the actual candidate YSL DTB already enables it. A new CI audit script
   now checks both boot and recovery candidates; runtime MPSS startup remains
   untested.
2. **Build the radio userspace** from the pinned manifest and run the static
   integration preflight. No source-level success substitutes for a complete
   Android vendor image build.
3. **Runtime validation in order:** QRTR node discovery → modem remoteproc
   ready → RMTFS EFS open → UIM/SIM ready → ModemManager modem enumeration →
   network registration → SMS → mobile data → voice call and Q6 audio.
4. Keep EFS read-only for the first flight. Enable writes only after a verified
   EFS backup and a separate explicit decision.
5. Only after boot and radio checks pass, prepare a TWRP-flashable package
   with exact partition assertions and rollback protection.

## Safety / completion state

- No new Linux 7.1.3 kernel or complete Android vendor image was compiled in
  this radio integration work.
- Radio daemons have source-level build recipes but have not been built for
  Android or tested on YSL.
- No device partition was written; no modem/EFS partition was touched.
- The golden 4.19 ZIP/boot image and the working RR installation remain
  untouched.
- The separate LK2nd YSL boot/recovery test ZIP exists but is not
  device-tested; it does not contain the radio userspace stack.
- The exact YSL DTB handoff and MPSS state are structurally verified in the
  candidate, but the boot/recovery pair and modem startup remain untested on
  the handset.

Primary supporting audit: `radio/README.md`.

## Exact kernel config and modem service scope (2026-12-26)

The boot-handoff CI extracted the release kernel's embedded `kernel.config`.
It confirms `CONFIG_QCOM_PD_MAPPER` is unset, while
`CONFIG_QCOM_PDR_HELPERS=m`, `CONFIG_QCOM_PDR_MSG=m`,
`CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, `CONFIG_QCOM_QMI_HELPERS=m`,
and `CONFIG_QCOM_RMTFS_MEM=m` are enabled. The MSM8953 reference package
uses QRTR/RMTFS/UIM/q6voiced without a userspace PD mapper; this port follows
that SoC-specific service set and will revisit PDR only if modem logs require it.

## CI results added 2026-12-26

- `Build YSL-aware LK2nd diagnostic (NO FLASH)` passed using `msm8953-mainline/lk2nd` commit `97e15454b9aac5b48ba8bc106db66035c14106c9`. The resulting QCDT table contains the YSL record and 50 total records. [GitHub Actions run](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51980858807).
- `Audit YSL mainline LK2nd to Linux 7.1.3 handoff (NO FLASH)` passed and extracted the exact embedded kernel config (224,722 bytes; SHA-256 `8aafa7fd6463b9804b7efc2eb24bd5a5c8d0b873f6434566701ea48633b2dbed`). It confirms `CONFIG_QCOM_PD_MAPPER` is not set, while QRTR/QMI/RMTFS/PDR helper modules are enabled. [GitHub Actions run](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51981473629).
- Both workflows are diagnostic only. No image has been flashed and no device test has been performed.


## Exact AOSP LK2nd source mismatch (2026-12-26)

The actual LineageOS 24 build dependency is `me-cafebabe-aosp-mainline/android_external_lk2nd`, branch `lineage-24.0`, commit `a7857f16c4079fd9d7d68c088be03e3be68cf287`. Its `lk2nd/device/dts/msm8953/rules.mk` includes Xiaomi Daisy/Markw/Oxygen/Uter/Vince in ADTBS, but its QCDTBS contains only Motorola Potter and Samsung J8. It has no `msm8953-xiaomi-ysl.dts`, despite the device documentation listing YSL as supported.

This matches the shipped outer QCDT exactly: the LK2nd QCDT has only Potter/Samsung records. The inner boot v2 DTB already contains YSL. The new patch script `scripts/patch_aosp_lk2nd_ysl.py` adds a YSL board DTS with MSM8953 ID 293 / board ID 8, all three YSL panel variants, and adds the DTB to both ADTBS and QCDTBS.

The new workflow `build-ysl-mainline-boot-candidate.yml` checks out that exact AOSP LK2nd source, applies the patch, builds `lk2nd-msm8953`, verifies the YSL QCDT record, then combines the new first stage with the original 512 KiB second-stage boot/recovery images. It verifies the inner Linux kernel and YSL DTB and confirms the inner bytes are unchanged. No direct write access to the external `android_external_lk2nd` repository was available, so the patch is applied reproducibly in CI rather than pushed into that source repository.


## First successful YSL-aware combined boot build (2026-12-26)

GitHub Actions run [51983590732](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51983590732) built the exact AOSP external LK2nd source with the YSL patch and passed structural verification:

- Built LK2nd: 374,800 bytes; SHA-256 `b8453dcc647d374fadea050d33e9a7d74120100956832adb410fb566c3247f47`.
- QCDT v2: 10 records; exactly one YSL record `soc=0x125/platform=0x8/board=0`.
- Combined boot candidate: 17,180,672 bytes; SHA-256 `26cc662ad1ab1a0a6ac88dfb8c9f45a6ab825e0c153e0df0f3f23ec7dd33265c`.
- Combined recovery candidate: 34,324,480 bytes; SHA-256 `1f861cacacdc14b2aa72b27c7942ed11f0f2a9a54b9d1f8876b05bc563f0f3a0`.
- Both second-stage Android boot images are preserved byte-for-byte; both contain Linux `7.1.3-msm8953+` and a YSL DTB.

This is the first structurally verified boot/recovery pair with the missing YSL LK2nd QCDT entry. It is still **not flashed or device-tested**. A separate CI run is packaging a TWRP test ZIP with an automatic full-boot backup and a matching restore ZIP; it will leave the TWRP recovery partition untouched.


## TWRP test package (2026-12-26)

GitHub Actions run [51983937083](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51983937083) passed the full build, structural verification, and TWRP ZIP packaging steps.

- `YSL-Linux-7.1.3-LK2nd-YSL-QCDT-FIX-TWRP-TEST.zip` SHA-256: `6a15329d1f312d2112efbee7677527e91c5ea0431205dbefc3cccc4e75652545`.
- `YSL-RESTORE-ORIGINAL-BOOT-TWRP.zip` SHA-256: `e3cc95527004307dedd37b4107a4c27045bf7ddfeb23d938579a5024ab15ffb7`.
- The test ZIP asserts YSL, backs up the full 64 MiB boot partition to `/sdcard/ysl-original-boot.img` (preserving an existing correctly sized backup), writes only `boot`, and verifies readback SHA-256.
- The restore ZIP writes that saved 64 MiB backup back to `boot` and verifies readback. Neither ZIP writes `recovery`, `system`, `vendor`, `modem`, or EFS partitions.

Both ZIPs passed shell syntax checks and archive inspection. They are **not device-tested**. The boot ZIP addresses only LK2nd YSL board detection; it does not install or modify the Android modem userspace stack.


## Mainline modem/call-audio integration update (2026-12-26)

- The mainline YSL vendor image's `modules.load.normal` includes `qrtr`,
  `qrtr_smd`, `qmi_helpers`, `rmtfs_mem`, `q6voice`,
  `q6voice_dai`, and `q6voice_common`. These are the expected kernel
  building blocks for the MSM8953 QRTR/Q6 voice path.
- The RR/4.19 vendor audit branch is diagnostic only. It extracted the RR
  EROFS payload and found legacy `qcrild`, `libqmi_cci`, `libril`,
  `libreference-ril`, IMS daemons, QMUX socket setup, and SMD device-node
  permissions. That is a different downstream QCRIL stack and is not reused
  by the mainline integration.
- Added pinned MIT-licensed `alexander-pav/q6voiced` to the mainline radio
  manifest. An AOSPExt Meson recipe is defined to build it against D-Bus and
  tinyalsa; the vendor init service waits for `vendor.dbus-daemon` before
  starting. The initial PCM
  selection is card 0/device 4, matching the MSM8953 postmarketOS device
  package. This value still needs verification on YSL.
- MSM8953 postmarketOS support also identifies `msm-modem-uim-selection`
  alongside QRTR, RMTFS, and q6voiced. Added a YSL Android one-shot UIM
  selector that probes `qrtr://0`, selects the first present USIM application,
  and gates ModemManager startup until the selector exits. It is source-audited
  but not yet tested against YSL modem firmware.
- The MSM8953-specific product override sets both
  `ro.vendor.qcom.soc.enable_modem_services=0` and
  `vendor.qcom.soc.enable_modem_services=0`. A YSL-only
  `start_modem_services` action loads `rmnet.ko`, configures QRTR, and
  starts the qcom-common RMTFS daemon after the common remoteproc sequence.
  RMTFS uses `/vendor/firmware_mnt`, `-s` remoteproc synchronization, and
  `-r` read-only EFS for the first flight. This is source-audited and still
  needs device validation.

The radio branch has static preflight coverage only. No full Android image,
radio daemon, SIM, SMS, data session, or voice call has been built/tested on
the handset yet.

## Radio integration wiring update (2026-12-26)

The radio preflight is now wired into the actual pinned `mi8953_a` device tree instead of remaining as loose helper fragments:

- `scripts/patch_ysl_radio_sources.py` installs `ysl-radio-board.mk` and `ysl-radio-product.mk` under `mi8953_a`, and includes them from `BoardConfig.mk` and `device.mk`.
- The UIM selector and q6voiced Android.bp/init package files are copied under `mi8953_a/radio/`, where the device tree's existing Soong namespace can discover them.
- Fixed a shell bug in the UIM helper: slot/AID extraction now expands `slot_aid` instead of preserving literal escaped parameter expressions.
- The static audit now verifies the product wiring, installed Android.bp/init inputs, and UIM shell expansion.

GitHub Actions run [51989274665](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51989274665) completed successfully. It remains a **static preflight only**: no Soong/Android image build, no modem service runtime, and no YSL handset test has been performed.

### Next gate

Run a real Android 17 build using the pinned mainline manifest and YSL `mi8953_a` product. Resolve compile/package/SELinux errors before any flashable ZIP is considered. Separately verify the YSL `/dev/block/by-name` EFS nodes and modem QRTR discovery on-device; keep RMTFS in read-only EFS mode for the first runtime test.



## Exact YSL DTB MPSS inspection (2026-12-26)

The inner boot v2 image contains a nine-entry FDT bundle. The YSL entry is
index 6 and reports:

- `model = "Xiaomi Redmi S2/Y2"`
- `compatible = "xiaomi,ysl", "qcom,msm8953"`
- `/soc@0/remoteproc@4080000` compatible `qcom,msm8953-mss-pil`,
  `status = "okay"`
- Reserved memory `mpss@86c00000`, `mba@92000000`, and
  `rmtfs@f2d00000` with `qcom,client-id = 1`

This confirms that the exact boot candidate DTB already enables the modem
remoteproc and provides its MPSS/MBA/RMTFS memory reservations. It removes
the need to invent a new YSL modem DTS. The new
`scripts/audit_ysl_mpss_dtb.py` checks the same properties in both boot and
recovery candidates in CI. Workflow run
[51989714078](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51989714078)
passed; its artifact reports `STATUS=YSL_MPSS_ENABLED_AND_RMTFS_MEMORY_PRESENT`
for both images. This is structural evidence only; it does not prove that
firmware loads or the modem registers on the network.


## AOSPExt build-contract correction (2026-12-26)

A deeper comparison against the actual upstream `GloDroid/aospext` makefiles found that the earlier static preflight had not validated the build-system contract. The original radio patch used the nonexistent `MESON_GEN_PKGCONFIGS` variable and a nonexistent `meson_cross.mk` include. Upstream uses `AOSPEXT_GEN_PKGCONFIGS` and `aospext_cross_compile.mk`. ModemManager also derives GLib and libqmi pkg-config versions dynamically, rather than using the hard-coded versions assumed by the earlier patch.

The radio branch has now been corrected:

- libqmi and ModemManager QRTR dependencies use the actual AOSPExt variables and cross-build include.
- ModemManager preserves upstream `$(GLIB_VERSION)` and `$(LIBQMI_VERSION)` references while adding `qrtr-glib:1.5.0`.
- The q6voiced Meson recipe now follows the same AOSPExt build contract and declares its Meson build system explicitly.
- The static audit now rejects the unsupported variable/include names and checks the q6voiced recipe against the upstream pipeline.

The exact replacement anchors were checked against the current upstream `GloDroid/aospext` `meson_libqmi.mk`, `meson_modemmanager.mk`, and `Android.mk`; each expected source line matched exactly once. The correction commits are `6d0afa4`, `3eb6355`, and `243043f`.

**Verification status:** source-anchor compatibility has been checked, but the updated GitHub Actions preflight has not yet been observed running on these commits. No AOSPExt/Soong build or device test has occurred. Do not proceed to flashing on the basis of this correction alone.


## Pinned AOSPExt source correction (2026-12-26, follow-up)

The first attempt to correct the AOSPExt build contract used the current upstream makefile layout, but CI run #67 showed that the workflow checks out the older pinned AOSPExt commit `44a971c1f4c0a1100ec7a7fdfc4159387675f01e`. Inspection of that exact commit confirmed it still uses `MESON_GEN_PKGCONFIGS` and `meson_cross.mk`; it does not contain the newer `AOSPEXT_GEN_PKGCONFIGS` / `aospext_cross_compile.mk` contract. The patcher and audit have therefore been realigned to the actual pinned revision, including its exact GLib/libqmi pkg-config versions. The latest patcher commit is `bf0fb9a33d740eefeab0f6c0caa046e01e7df826`; its CI run #70 is pending at the time of this update.

This correction supersedes the previous section's claim that the newer upstream makefile contract applied to the pinned checkout. The previous static CI pass was not a valid check of the AOSPExt patch application. Run #70 must complete before treating the static preflight as green.


## Pinned AOSPExt preflight result (2026-12-26)

GitHub Actions run #70 (`51990112272`) completed successfully on commit `bf0fb9a33d740eefeab0f6c0caa046e01e7df826`. The workflow checked out the exact pinned AOSPExt revision, applied the QRTR and q6voiced patches, passed the static radio integration audit, passed `sh -n` for the UIM helper, passed `git diff --check` for all checked-out source repositories, and uploaded the preflight report and source-commit list.

This restores a valid **static preflight pass against the pinned AOSPExt checkout**. It is still not an Android/Soong/AOSPExt compilation, not a vendor image build, and not a handset test. Next gate remains a real Android 17 build with this pinned manifest and YSL device target; no flashable ZIP should be made until compile and package integration errors are resolved.


## Android 17 target and real source-tree wiring audit (2026-12-26)

The actual device tree was inspected at pinned commit `9841cebbcba93b6188ac2f392d5070c4cdb0d2e1`. The correct Lineage product is `lineage_mi8953_a` (lunch target `lineage_mi8953_a-userdebug`), product device `mi8953_a`. Its device makefile selects `TARGET_RADIO_HAL := mm-radio`; its BoardConfig points to `kernel/mainline/msm8953-mainline` and includes the YSL DTB `qcom/msm8953-xiaomi-ysl`. The target product includes `full_base_telephony.mk`.

A deeper review also reconciled the current branch's RMTFS/QRTR design: the active implementation uses the already-pinned `device/mainline/qcom-common` and `hardware/mainline/qcom` sources for `rmtfs`, `qrtr-cfg`, and the `libqrtr` Soong modules. They are not duplicated as extra local-manifest projects. The local radio manifest therefore correctly contains three additional projects: `libqrtr-glib`, `mm-radio`, and `q6voiced`. The RMTFS init patch is applied to qcom-common's `init/rmtfs.rc`, not to a second standalone RMTFS daemon tree.

The AOSPExt checkout and patcher now use the real manifest path `glodroid/vendor/aospext`, matching `BOARD_*_SRC_DIR` resolution in upstream `meson_cross.mk`. The static audit now checks the actual Lineage product declaration, telephony product inheritance, mm-radio selection, MSM8953 kernel source, and YSL DTB inclusion.

A previous temporary change that re-added separate QRTR/RMTFS manifest projects was reverted; it duplicated modules already provided by the pinned qcom-common/qcom repositories. The current local manifest has three extra projects, as expected by the audit.

**Build status remains unchanged:** static integration checks only; no complete Android 17 build, vendor image, or handset test has been performed. The confirmed build target is `lineage_mi8953_a-userdebug`; next build gate is a real product build with the pinned Lineage 24.0/mainline manifest.


### Latest static CI result

GitHub Actions run #`51990766276` completed with `success` on commit `89f8ff7f737987b421fce1ba2794e182766b4917`. This run used the corrected three-project manifest, the real `glodroid/vendor/aospext` checkout path, the qcom-common/qcom RMTFS and QRTR providers, and the expanded Lineage target audit. All checkout, patch-application, static audit, shell syntax, whitespace checks, and artifact-upload steps passed. This remains a static preflight and does not represent a successful Android compile or device RIL test.


## rmnet init SELinux correction and CI revalidation (2026-12-26)

A source-level comparison against the exact pinned
`device/mainline/qcom-common` init action found that the YSL-specific
`rmnet.ko` load must run in the `u:r:vendor_modprobe:s0` SELinux domain
and pass `-d /vendor/lib/modules`. The earlier generated command used the
root domain and omitted the module directory, so it was not equivalent to
the upstream loader contract. Updated
`scripts/patch_ysl_radio_sources.py` to emit the exact upstream-style
command and strengthened `scripts/audit_ysl_radio_stack.py` to assert the
full invocation. The QRTR configuration and read-only RMTFS start remain
unchanged.

The corrected patch and audit passed GitHub Actions run
[51992089853](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51992089853)
(run #99, commit `9fe4d032f144b95d2bceb86c6a9df2a78a945510`). This is still
static preflight only: no Soong/AOSPExt build, vendor image, or handset RIL
test has run.


## YSL radio kernel module and init ordering

The shared YSL `modules.load.normal` includes `qrtr_smd`, `qrtr`,
`qmi_helpers`, `qcom_q6v5_mss`, and `rmtfs_mem`. The device init loads
this list before triggering `start_all_remoteproc`. `rmnet.ko` is not in
that list, so the YSL-only `start_modem_services` action loads it explicitly,
then runs `qrtr-cfg 1` and starts qcom-common RMTFS. The RMTFS daemon uses
`-s` to synchronize with the MPSS remoteproc and `-r` to keep EFS read-only.

The UIM helper now follows the MSM8953 postmarketOS selection flow and uses a
separate `qmicli-ysl` module built from QRTR-enabled libqmi, avoiding a
collision with the base qcom-common `qmicli.vendor` module. ModemManager is
started only after UIM selection exits; the AIDL radio HAL waits for
ModemManager to reach running state.

The YSL device init also publishes `modemst1`, `modemst2`, `fsc`, and
`fsg` under `/dev/block/bootdevice/by-name` from the MSM8953 SDHCI
by-name tree during `post-fs`, before the normal remoteproc trigger.
qcom-common aliases that directory to `/dev/block/by-name`, which RMTFS
uses. This mapping is based on Xiaomi's MSM8953 init reference; the actual
block nodes still need verification on the handset.


## UIM selector aligned with MSM8953 reference (2026-12-26)

The UIM one-shot was simplified to follow the actual postmarketOS MSM8953
selector sequence more closely: wait for `qmicli --uim-noop` on
`qrtr://0`, poll card status, clear an existing primary-GW provisioning
session when needed, then derive the first present slot and USIM AID using
the reference output parsing before selecting it. The helper remains
non-fatal so ModemManager still starts if no SIM/UIM service is available.
The static audit was updated to test this exact reference-based flow rather
than the superseded custom awk parser.

Corrected radio preflight passed run #102:
[51992225683](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51992225683),
commit `040cfe5dc47556aef57c99f7c6a494dae74e81b3`. The run successfully
checked out every pinned source, applied both patchers, passed the expanded
radio integration audit and shell syntax checks, and uploaded its report.
This still is not a Soong/AOSPExt compile or a device RIL test.


## rmnet modprobe self-check correction (2026-12-26)

A later cleanup changed the YSL rmnet invocation to the exact silent form
used by the device tree's normal module loader:

```rc
exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules rmnet.ko
```

The generated action and top-level audit already expected this form, but
the patcher's own post-patch self-check still expected the older command
without `-s`. This caused preflight runs #110 and #111 to stop during patch
application, before the integration audit. Fixed the self-check to require
the exact emitted command. Run #112
[51992981909](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51992981909)
passed: patch application, full static audit, shell syntax and artifact upload.
No Soong/AOSPExt build or handset test was performed.



## q6voiced AOSPExt integration audit (2026-12-26)

The pinned `q6voiced` source repository provides a standalone C source and
Makefile, but no Meson project. The YSL AOSPExt patcher therefore generates
the Meson project and a matching `meson_q6voiced.mk` recipe during source
preparation. The expanded preflight now verifies that generated recipe,
the AOSPExt `Android.mk` include, D-Bus/tinyalsa dependencies, the Meson
target, vendor init packaging, and the YSL BoardConfig source/build flags.

GitHub Actions run #113
[51993111811](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51993111811)
passed on commit `52d7e9d38a143111b01c57f5d7374b3884079500`.
All checkout, patch-application, static audit and artifact-upload steps
completed successfully.

**Remaining gate:** q6voiced has not yet been compiled through Soong/AOSPExt.
No complete Android vendor image or handset RIL/call-audio test has been
performed. The current result verifies integration wiring only.


## ModemManager call signal signature correction (2026-12-26)

The ModemManager `org.freedesktop.ModemManager1.Call.StateChanged` D-Bus
signal is defined as `(i old, i new, u reason)`. The pinned q6voiced source
only read the two state integers. The YSL source-preparation patch now
updates the pinned source to consume the third `uint32` reason argument as
well, and the static audit asserts all three argument types. The reason is
currently informational and does not alter PCM state handling.

The updated patch and expanded audit passed GitHub Actions run #116:
[51993616210](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51993616210),
commit `32835dabe0dfe271027254827bd06c7e0389742f`. The run completed
successfully, including source checkout, patch application, the full static
radio audit and artifact upload.

This corrects the D-Bus contract in the q6voiced source; it does not verify
the YSL PCM device number, call audio routing, or real modem calls on-device.
The complete Android vendor build and handset RIL test remain outstanding.



## YSL Q6DSP voice PCM mapping audit (2026-12-26)

The q6voiced init command uses `hw:0,4`. This is no longer accepted as
an assumption copied from another MSM8953 device: the static audit now reads
the pinned MSM8953 sound-card DTS and verifies that MultiMedia1 through
MultiMedia4 precede VoiceMMode1, that VoiceMMode1 is connected to
`q6voicedai`, and that the YSL sound-card node is enabled. This supports
PCM device index 4 from the source DTS ordering.

GitHub Actions run #118
[51993910549](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51993910549)
passed on commit `27810c5a53bd34c1f5c9ed0f8c8b9eebcd9b8f04`.
The latest static audit therefore covers the q6voiced AOSPExt recipe,
ModemManager D-Bus signal signature, YSL D-Bus socket configuration, and
the source-DTS VoiceMMode1 PCM mapping.

**Limit:** DTS ordering is source-level evidence, not runtime ALSA
enumeration. The real device must still confirm card 0/device 4 and actual
Q6DSP call audio. No full Android build, vendor image, RIL registration,
or handset call test has been completed.


## q6voiced PCM partial-open recovery (2026-12-26)

The pinned q6voiced source preparation now makes PCM startup transactional.
It treats TX and RX handles independently, checks each `pcm_open()` result
before readiness checks, and routes any failed readiness/prepare operation
through cleanup. Cleanup closes whichever handles were actually opened and
nulls each pointer, allowing a later call-state event to retry instead of
leaving a half-open stream behind.

The patcher normalizes the expected source blocks before matching/replacing
them. This fixes the earlier preflight failure where the expected block was
represented as a Python list rather than a string.

GitHub Actions run #121
[51994641479](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51994641479)
passed on commit `a0bebe0e81e40ed073c7964abc401851772e0ca0`.
Both the source patch-application step and the complete static radio
integration audit succeeded.

**Limit:** this is a source-level failure-recovery improvement verified by
static CI. It does not prove the PCM device works at runtime, that the
ModemManager call-state lifecycle retries as expected on the handset, or
that call audio works. A full Android build and device test remain outstanding.


## q6voiced init supervision audit (2026-12-26)

The static audit now also checks the installed q6voiced init service contract:
late_start class, audio user/group, D-Bus-running start trigger, and
`restart_period 5`. This guards against packaging a call-audio daemon that
starts before its system bus or is left without init restart supervision.

GitHub Actions run #122
[51994852752](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51994852752)
passed on commit `0e09a1c2685c60a494116698f23ee41e0e56ea4c`.
This is a static init-configuration check only; it does not demonstrate
that init actually starts/restarts q6voiced on a running YSL device.


## Persistent Q6DSP PCM retry during active calls (2026-12-26)

A deeper lifecycle review found that cleanup alone was insufficient: if the
initial PCM open failed and ModemManager emitted no further call-state
transition, the daemon could remain alive without ever retrying. The source
patch now tracks `call_active`, uses a one-second D-Bus read timeout, and
retries PCM setup on each timeout for as long as the call remains active.
Call removal / transition to a non-active state clears the flag and closes
both streams. This avoids blocking the D-Bus thread with a long retry loop.

The updated patch application passed GitHub Actions run #124
[51995157489](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51995157489).
The expanded static audit, including assertions for the persistent retry
loop, passed run #125
[51995169921](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51995169921)
on commit `558f9e65d52be2a10ca9c44451ffb84eb3a134d0`.

**Limit:** this proves that the pinned source is transformed as intended
and that the retry structure is present. It does not compile the C daemon,
confirm D-Bus signal delivery, validate ALSA/Q6DSP readiness, or test a
real call on the YSL handset.

## AIDL radio HAL single-slot registration correction (2026-12-26)

A further review of the pinned `mm-radio` entry point found that upstream `src/main.rs` registers two logical modem frontends (`slot1` and `slot2`), while this YSL target's init rc and VINTF manifest declare only `slot1`. The source patch now limits `MAX_SLOT` to 2 (Rust's exclusive range end), so only the declared `slot1` frontend is registered. The manager's frontend map is also changed from `HashMap` to `BTreeMap`, making first-free-slot selection deterministic.

The audit now checks the one-slot limit and verifies that all six AIDL frontend instances (`Data`, `Messaging`, `Modem`, `Network`, `Sim`, `Voice`) are declared in both init and VINTF, with no `slot2` declaration.

Preceding CI runs #128 and #129 passed the deterministic map change. The single-slot correction is being validated by the next preflight run. This remains source patching/static validation only: no Rust/Soong compilation, vendor image build, or handset modem test has been performed.
