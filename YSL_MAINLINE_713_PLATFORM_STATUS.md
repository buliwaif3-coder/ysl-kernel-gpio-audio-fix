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

The vendor `fstab.mi8953_a` mounts `/dev/block/by-name/modem` read-only at `/vendor/firmware_mnt`. The modem firmware therefore comes from the device's separate `modem` partition, not from `vendor.new.dat.br`. The YSL directory under `/odm/firmware/qcom/msm8953/xiaomi/ysl/` contains Adreno A506 ZAP firmware, not the modem image. The `tqftpserv` Android port's path translator explicitly supports `/readonly/vendor/firmware_mnt/image/`, matching this fstab. Do not erase or replace the modem partition when preparing the ROM.

Do not reuse the old RR build workflow's `-ysl-713-device` localversion or its legacy ION/KGSL/FB_MSM hard gates. The mainline vendor expects the `7.1.3-msm8953+` module ABI and mainline DRM/V4L2/QRTR interfaces. A new kernel build must first reproduce the paired release's config and kernel release, then compare module symbol CRCs before it can replace the release kernel.

## HAL inventory correction

The earlier system-only HAL audit did not inspect vendor APEX payloads. The vendor image contains at least:

- `com.android.hardware.audio.mainline.apex`
- `com.android.hardware.graphics.allocator.minigbm_upstream.apex`
- `com.android.hardware.graphics.composer.drm_hwcomposer_upstream.apex`
- `com.android.hardware.sensors.mainline.apex`
- `com.android.hardware.power.apex`

Thus the mainline graphics/audio stack is not absent merely because its services were not found under `/vendor/bin/hw`. The vendor VINTF manifest is generic and has no radio HAL declaration. No camera-provider APEX was found in the vendor APEX inventory; camera remains a separate compatibility item, not a reason to restore the RR 4.19 ABI path.

## Radio: the actual next engineering target

The mainline kernel uses Qualcomm QMI over QRTR sockets (`AF_QIPCRTR`), not a `/dev/qmi` character device. The shipped `libreference-ril.so` explicitly expects `/dev/qmi`; do not launch it as-is.

The vendor does provide the kernel transport prerequisites:

- `qrtr_smd`, `qrtr`, `qmi_helpers` are in `modules.load.normal`.
- `init.mainline.qcom.msm8953.rc` enables modem services for MSM8953.
- `init.mainline.qcom.rc` runs `qrtr-cfg 1` and requests `vendor.pd-mapper`, `vendor.tqftpserv`, and `vendor.rmtfs`.

The full vendor and system/system_ext/product audits found no providers for these services: no `pd-mapper`, `tqftpserv`, or `rmtfs` executable and no corresponding service declarations. The vendor contains only `qrtr-cfg` and the `rmtfs_mem.ko` kernel module. The system APEX inventory contains no modem daemon package. The fstab does provide the modem firmware partition at `/vendor/firmware_mnt`, so the missing piece is the userspace QRTR/TFTP/EFS service layer, not necessarily the firmware image itself.

Because the exact kernel config has `CONFIG_QCOM_PD_MAPPER` disabled, the userspace `pd-mapper` daemon is required; the kernel's PDR helper modules do not replace that daemon. The upstream `linux-msm/pd-mapper` repository provides an Android.bp but no init_rc, so a `vendor.pd-mapper` service file must be supplied. Android.bp + init_rc ports for `tqftpserv` and `rmtfs` are available in `sm4250-bengal/android_external_linux_msm_tqftpserv` and `sm4250-bengal/android_external_linux_msm_rmtfs`, branch `bengal-24.0`; both depend on userspace `libqrtr`. These are porting candidates, not yet integrated or tested on MSM8953.

This is a confirmed missing userspace layer in the paired release, not merely an absent Android Radio HAL. Without it, the generic init file's `start vendor.pd-mapper`, `start vendor.tqftpserv`, and `start vendor.rmtfs` commands have no service providers. The SM4250 Android port's `rmtfs.rc` uses `-r -P -o /dev/block/by-name -v`, which opens EFS partitions read-only for the first test; `tqftpserv.rc` starts the QRTR TFTP server and creates its writable staging directory. Before using that rmtfs command on YSL, verify the by-name nodes `modemst1`, `modemst2`, `fsg`, and `fsc` exist.

### Candidate Android radio stack

The user's `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio` branch `lineage-24.0` (commit `b432d06d718c2a441465eb6f42299f9773c16a75`) is an Android AIDL Radio HAL implementation backed by ModemManager over D-Bus. Its Android.bp defines the service and AIDL v3 interfaces for radio config, data, messaging, modem, network, SIM and voice, plus init and VINTF fragments.

GloDroid's integration pattern provides the required userspace components and Android packaging:

- D-Bus, GLib and libgudev.
- libqmi and libqrtr (AOSPExt board config enables both).
- ModemManager.
- `android.hardware.mm-radio-service`.
- Product package, init, VINTF and SELinux integration.

The pinned GloDroid manifest includes D-Bus 1.15.2, libqmi 1.33.2, ModemManager commit `aa28fc7a9ea67df99229a4d72ff2294d5bbbe456`, GLib commit `5218765de210fe3f873af2d12bb605cf235031c5`, and libgudev 237. The user's mm-radio fork already has an Android 17-era AIDL v3 build definition.

This is the best-supported RIL architecture candidate, not a working YSL RIL yet. MSM8953 QRTR modem discovery and QMI service support must be demonstrated on the device.

## Work order

1. **Boot handoff audit:** identify the YSL DTB actually passed by LK2nd to the appended Linux 7.1.3 Image; resolve why the user's previous attempt stopped at the LK2nd screen.
2. **Restore modem firmware services:** package userspace `pd-mapper`, `tqftpserv`, and `rmtfs` with init definitions; verify YSL firmware paths, EFS partition names and remoteproc startup ordering. Keep EFS read-only for the first test if that mode permits modem initialization.
3. **Reproduce paired kernel ABI:** use the extracted embedded config, reproduce `7.1.3-msm8953+`, and compare vendor module symbol CRCs. No arbitrary localversion.
4. **Integrate QRTR radio userspace:** build libqrtr/libqmi/ModemManager/mm-radio for Android 17; add product packages, init, VINTF and SELinux rules.
5. **Runtime radio validation:** QRTR node discovery → modem firmware ready → ModemManager modem enumeration → SIM ready → network registration → SMS → mobile data → voice call. Do not mark any stage complete without device logs.
6. Only after boot and radio checks pass, prepare a TWRP-flashable package with exact partition assertions and rollback protection.

## Safety / completion state

- No new kernel was compiled in this pivot.
- No flashable ZIP was produced.
- No device partition was written.
- The golden 4.19 ZIP/boot image and the working RR installation remain untouched.
- The release boot image is not approved for flashing until YSL DTB handoff and installer identity are verified.

Primary supporting audit: `YSL_7.1.3_RIL_PORT_AUDIT.md`.


## Exact kernel config and modem daemon gap (2026-12-26)

The boot-handoff CI now extracts the release kernel's embedded `kernel.config`. This established the critical distinction between kernel QRTR/PDR helper modules and the missing userspace modem services:

- `CONFIG_QCOM_PD_MAPPER` is not set, so the userspace PD mapper is required for this kernel build.
- `CONFIG_QCOM_PDR_HELPERS=m` and `CONFIG_QCOM_PDR_MSG=m` are present and the vendor packages their modules; these do not provide the missing PD mapper daemon.
- `CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, `CONFIG_QCOM_QMI_HELPERS=m`, and `CONFIG_QCOM_RMTFS_MEM=m` are enabled and corresponding modules are present.
- `tqftpserv` and `rmtfs` Android.bp/init_rc ports exist in the SM4250 Bengal Android 17 tree. Their source is QRTR-generic, but their firmware paths, SELinux access and partition mapping still need YSL-specific review.
- The upstream userspace `pd-mapper` source is deprecated only when the in-kernel `CONFIG_QCOM_PD_MAPPER` implementation is enabled; that option is disabled in this exact kernel config, so the userspace daemon is the correct candidate.

No daemon packages have been copied into the Android tree or built yet.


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

Both ZIPs passed shell syntax checks and archive inspection. They are **not device-tested**. The boot ZIP addresses only LK2nd YSL board detection; the missing `pd-mapper`, `tqftpserv`, and `rmtfs` userspace services remain a separate radio/telephony task.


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
  manifest. AOSPExt now builds it against D-Bus and tinyalsa; the vendor init
  service waits for `vendor.dbus-daemon` before starting. The initial PCM
  selection is card 0/device 4, matching the MSM8953 postmarketOS device
  package. This value still needs verification on YSL.
- MSM8953 postmarketOS support also identifies `msm-modem-uim-selection`
  alongside QRTR, RMTFS, and q6voiced. Added a YSL Android one-shot UIM
  selector that probes `qrtr://0`, selects the first present USIM application,
  and gates ModemManager startup until the selector exits. It is source-audited
  but not yet tested against YSL modem firmware.
- `pd-mapper` now reads plain `.jsn` service-registry maps only. The
  Android platform module named `liblzma` is the 7-Zip SDK API, not the XZ
  Utils API required by upstream `lzma_decomp.c`; using it would be a
  link/API error. Compressed `.jsn.xz` maps remain unsupported until a
  compatible XZ decoder is added.

The radio branch has static preflight coverage only. No full Android image,
radio daemon, SIM, SMS, data session, or voice call has been built/tested on
the handset yet.
