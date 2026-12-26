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

**Still unresolved before flashing:** the exact YSL DTB selection/handoff. The small header QCDT visibly identifies Potter; the audit has not yet proved which YSL DTB is passed to the appended Linux Image. Do not flash the release boot image by itself or treat the LK2nd banner as a successful Linux boot.

## Matching kernel and vendor ABI

The vendor image contains 736 kernel modules. The inspected modules report:

`7.1.3-msm8953+ SMP preempt mod_unload modversions aarch64`

The YSL-specific payload is present:

- Panel modules: `panel-xiaomi-ysl-hx8394f`, `panel-xiaomi-ysl-ili7807d`, `panel-xiaomi-ysl-ili9881c`.
- Camera-related modules include `qcom_camss` and `s5k2xx`.
- Audio modules include QDSP6/voice and `snd-soc-aw8738`.
- AW2013 LED module.
- YSL firmware directory: `/odm/firmware/qcom/msm8953/xiaomi/ysl/` (A506 ZAP files).

The vendor's `modules.load.normal` explicitly includes `qrtr_smd`, `qrtr`, `qmi_helpers`, `qcom_q6v5_mss`, `qcom_q6v5_pas`, `rmnet` dependencies and the Qualcomm remoteproc/audio stack. `init.mi8953_a.rc` loads this module list and triggers `start_all_remoteproc`. The MSM8953 init fragment enables modem services.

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

However, those three service declarations/binaries were not found in the vendor image's init files or vendor/bin inventory. Their providers must be searched in the complete system/system_ext/APEX payload before assuming the modem firmware path is ready. This is a concrete unresolved boot/runtime dependency.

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
2. **Modem firmware services audit:** search system, system_ext and APEX for providers of `vendor.pd-mapper`, `vendor.tqftpserv`, and `vendor.rmtfs`; verify firmware/remoteproc startup requirements.
3. **Reproduce paired kernel ABI:** recover the exact release config, reproduce `7.1.3-msm8953+`, and compare vendor module symbol CRCs. No arbitrary localversion.
4. **Integrate QRTR radio userspace:** build libqrtr/libqmi/ModemManager/mm-radio for Android 17; add product packages, init, VINTF and SELinux rules.
5. **Runtime radio validation:** QRTR node discovery → ModemManager modem enumeration → SIM ready → network registration → SMS → mobile data → voice call. Do not mark any stage complete without device logs.
6. Only after boot and radio checks pass, prepare a TWRP-flashable package with exact partition assertions and rollback protection.

## Safety / completion state

- No new kernel was compiled in this pivot.
- No flashable ZIP was produced.
- No device partition was written.
- The golden 4.19 ZIP/boot image and the working RR installation remain untouched.
- The release boot image is not approved for flashing until YSL DTB handoff and installer identity are verified.

Primary supporting audit: `YSL_7.1.3_RIL_PORT_AUDIT.md`.
