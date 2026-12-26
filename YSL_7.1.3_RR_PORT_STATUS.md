# Historical audit: YSL Linux 7.1.3 on RR Android 17 / 4.19 vendor

> **Retired target (2026-12-26).** The RR + vendor 4.19 route is no longer the project direction. Keep this file as historical evidence only. The active mainline plan is in [YSL_MAINLINE_713_PLATFORM_STATUS.md](YSL_MAINLINE_713_PLATFORM_STATUS.md). Do not use the RR-specific ABI gates to build the mainline kernel.

## Safety state

- No kernel compilation was started for this port revision.
- No flashable ZIP or boot image was produced.
- The golden 4.19 kernel ZIP/boot image and the phone's RR vendor/system partitions were not modified.
- `.github/workflows/build-ysl-7.1.3.yml` is manual-dispatch only and contains a hard pre-build ABI gate. It must not be changed to compile automatically until all required interfaces below are implemented and verified.
- Workflow YAML and embedded shell blocks are syntax-checked by `.github/workflows/validate-branch-workflows.yml`.

## Audited source baselines

- Target source archive: `linux-7.1.3-main.zip`, SHA-256 `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`.
- Golden 4.19 source: `Mika-Room/mi8953-kernel`, commit `1d8096f7bdf225da6bce5bece7020f1ee350060e`.
- RR vendor audit reconstructed the exact vendor EROFS from the RR release assets.

## Confirmed LineageOS boot/recovery payload identity

The release assets `boot.img` (SHA-256 `9409db3dbfa8649eaa27741f6d2ee2dba0aa5b1d66b19f7dfdfdd1eb03a76b8a`) and `recovery.img` (SHA-256 `43c735fdd58d6ac8964da548453106b8e12419fc1d3ee00ac651bc619c8b034e`) were inspected separately from the RR port target.

Both contain the same 353,336-byte LK2nd payload in the Android header's kernel field. The header DTB is 8,192-byte QCDT data. The earlier audit stopped at those header fields and missed an appended gzip payload at offset 526,336.

The appended gzip stream decompresses to 35,199,488 bytes and contains an ARM64 Linux Image with version `7.1.3-msm8953+`. The same appended Linux payload is present in recovery. The header QCDT strings include `msm8953-motorola-potter`; YSL DTB handoff still requires proof.

**Corrected conclusion:** the release images are chained LK2nd + Linux 7.1.3 images. Seeing `lk2nd-msm8953` on screen proves only that the first-stage LK2nd ran; it does not prove that Linux started. The earlier statement that these images do not contain Linux 7.1.3 was wrong. Do not flash the release boot image alone until the exact YSL DTB handoff is established.

## Corrected configuration and device-tree items

The no-compile Kconfig resolution now promotes parent frameworks as well as leaf drivers to built-in. It checks, among other items:

- Dynamic partitions and first-stage filesystems: `BLK_DEV_DM`, `DM_VERITY`, `EROFS_FS`, `EXT4_FS`, `F2FS_FS`, encryption, Binder and FunctionFS/ADB.
- Display: `DRM_MSM`, `QCOM_OCMEM`, `QCOM_LLCC`, generated MSM8953 panel support and the YSL ILI9881C panel driver.
- Camera sensor: `VIDEO_QCOM_CAMSS` and `VIDEO_S5K2XX`.
- Audio: QDSP6, MSM8953 APQ8016 SBC machine driver, LPASS, Q6 voice, and AW8738 codec/amp.
- Bluetooth, WCNSS, touchscreen, BMI160, AW2013 LED.
- PMI8950 charger, PMI8996 fuel gauge, SPMI, ADC and thermal governors.

The target DTS used the generic compatible `xiaomi,ysl-panel`, which did not match the YSL panel driver. The build workflow now applies a checked, single-occurrence replacement to `xiaomi,ysl-ili9881c`. This is based on the golden 4.19 primary panel selection: Shenchao ILI9881C HD720.

Stale config symbols with no target Kconfig definition are filtered out before merge: `BLK_CMDLINE_PARSER`, `PSTORE_DEFLATE_COMPRESS`, `SND_SOC_MSM8916_QDSP6`, misspelled `THERMAP_GOV_FAIR_SHARE`, and legacy `BATTERY_QCOM_FG`. The corresponding target-native drivers/options are enabled explicitly where they exist.

## Confirmed RR vendor ABI blockers

The RR proprietary userspace is not using generic DRM/V4L2/DMA-BUF interfaces alone. Vendor binaries explicitly reference:

- `libgsl.so`: `/dev/kgsl-3d0` and `/dev/ion`.
- `libion.so`: opens `/dev/ion`.
- `libmmcamera2_*` and `camera.msm8953.so`: ION allocation and Qualcomm `mm_camera` buffer structures.
- `libsdmcore.so` and audio HAL: `/sys/class/graphics/fb*/msm_fb_type`.

The target 7.1.3 source has mainline DRM MSM, V4L2 CAMSS and DMA-BUF heaps, but does not define the legacy Qualcomm ABI expected by this RR vendor. The 4.19 source has these legacy implementations; the target source does not.

The build workflow therefore blocks before compilation until all of these are present and built-in:

- `ION` and `ION_LEGACY`
- `QCOM_KGSL` and `QCOM_KGSL_IOMMU`
- `MSM_CAMERA` and `MSM_CAMERA_SENSOR`
- `FB_MSM`, `FB_MSM_MDSS`, `FB_MSM_MDSS_COMMON`

This is intentional. A successful kernel compile without these interfaces would not establish RR vendor compatibility and could produce another black-screen/nonfunctional build.

## Remaining audit items

- The target YSL DTS had `constant-charge-current-max-microamp = <1000000>`. The PMI8950 driver's FCC table starts at 1,550,000 uA and `smbchg_charging_set_ilim()` returns `-EINVAL` below that, so the 1 A setting prevents charger probe. The build workflow now changes it to 2,000,000 uA: an exact supported table entry matching the golden 4.19 YSL charger configuration. The driver also has a hardware thermal-emergency IRQ that disables charging; staged thermal-throttling parity with the 4.19 `qcom,thermal-mitigation` table still needs runtime verification.
- The exact RR audio mixer-control comparison found that the target source contains only the generic `SPK` and `Speaker Boost` strings from the critical list; legacy controls for the external amp, QDSP6 voice routing and Bluetooth SCO/HFP are absent as exact ASoC control names. The build workflow now gates on the critical controls `Speaker PA Open`, `SpkrMono WSA_RDAC`, `INTERNAL_BT_SCO_RX_Voice Mixer VoiceMMode1`, `VoiceMMode1_Tx Mixer INTERNAL_BT_SCO_TX_MMode1`, `Internal BTSCO SampleRate`, and `HFP_INT_UL_HL Switch`. A compatible alias/route layer or the legacy audio stack must be ported before claiming speaker and two-way Bluetooth call parity.
- Audit the vendor's Qualcomm USB diagnostic/GSI functions and RMNET/netmgr expectations. ADB FunctionFS is covered, but vendor init also asks for Qualcomm-specific USB functions.
- Port or otherwise supply the four legacy ABI groups above, then run compile-only validation, package verification, and only later consider a device test.

## Paired LineageOS 24 mainline vendor alternative

The LineageOS 24 vendor asset is a different, mainline-oriented stack:

- Its kernel modules report vermagic `7.1.3-msm8953+` (including YSL ILI9881C panel, S5K2XX camera sensor, AW2013, QDSP6/voice, AW8738, WCNSS and IPA modules). The vermagic also requires `SMP`, `PREEMPT`, `MODULE_UNLOAD` and `MODVERSIONS`; the merged native config initially left `MODVERSIONS` disabled. The pre-build workflow now forces and verifies these flags.
- It uses generic `audio.primary.default.so`, `gralloc.default.so` and `mapper.minigbm_upstream.so`, not RR's proprietary MSM8953 audio/gralloc/HWC/camera HAL set.
- Its vendor build API and first API level are 37.
- The YSL UCM profile exists at `etc/alsa/ucm2/conf.d/xiaomi-ysl/xiaomi-ysl.conf` and selects the Xiaomi/mido HiFi profile, which includes speaker and QDSP6 voice routing controls.
- The original vendor image is a 512 MiB ext4 filesystem. A CI-only shrink test successfully reduced a copy to exactly 240,046,080 bytes and passed `e2fsck -fn`; this is useful only if writing to the 240 MB logical `vendor` target. The original Lineage updater instead targets `/dev/block/by-name/cust`, which matches the device's separate 512 MiB `cust` partition, so the original 512 MiB image already fits that physical target. The resized image is kept as a non-flashable audit artifact only.

This is an alternative stack, not a drop-in replacement proven for RR. RR's system-side VINTF/HAL expectations have not been checked against the mainline vendor, and the mainline vendor does not carry RR's proprietary camera/HWC/audio HALs. Do not flash it into RR until the system-side compatibility and the exact boot image/kernel release are verified. Its modules require the kernel release `7.1.3-msm8953+`; the RR-port workflow's diagnostic `-ysl-713-device` localversion is intentionally not suitable for this vendor.

The release boot/recovery assets are not ordinary Linux-kernel boot images: the Android header's kernel field contains a small LK2nd payload (~353 KiB) and a QCDT DTB table, rather than the expected Linux Image. The DTB table includes an `msm8953-motorola-potter` string; whether it also contains a YSL entry and where the appended Linux kernel payload is located are still under investigation. **Do not flash the release `boot.img` alone.**

The release `updater-script` asserts `mi8953_a` and targets `/dev/block/by-name/system`, `/dev/block/by-name/cust` and `/dev/block/by-name/boot`. The paired update-binary is an ARM64 ELF with dynamic-partition support. The device assertion and the exact mapping of those paths on YSL must be checked before adapting any installer.

## Radio/RIL audit update

A separate source/image audit is recorded in `YSL_7.1.3_RIL_PORT_AUDIT.md`. The Android 17 mainline vendor ships a 64-bit `libreference-ril.so` that explicitly opens `/dev/qmi`. Vendor init enables QRTR for MSM8953, and the vendor VINTF manifest has no radio HAL declaration. The public mainline kernel branch inspected uses QMI over QRTR, but the exact 7.1.3 source archive still needs a definitive search for a `/dev/qmi` character-device provider. The audited vendor partition does not include ModemManager/mm-radio; the system/system_ext audit is still required. Preferred candidate is libqrtr + libqmi + ModemManager + mm-radio AIDL, following the GloDroid integration pattern, subject to MSM8953 modem discovery testing. Do not mix the legacy YSL QCRIL blobs into this stack. No RIL port, ZIP, or device test is complete.

An exact-source follow-up workflow, `.github/workflows/audit-ysl-713-radio-abi.yml`, now downloads and SHA-verifies the pinned `linux-7.1.3-main.zip` and audits `/dev/qmi`/QRTR implementation and Kconfig in that exact archive. It is audit-only; it does not compile or flash. Its result is still pending.

## Current decision

**Do not compile or flash the full RR/4.19-vendor target yet.** The device-specific panel, sensor, audio machine, AW8738 and charger/fuel-gauge options have been corrected in the planned config, but the proprietary graphics/camera ABI blockers remain real and are guarded against.


## Exact 7.1.3 RIL transport audit result (2026-12-26)

The pinned `linux-7.1.3-main.zip` was downloaded and SHA-256 verified in CI. The exact source contains the Qualcomm QMI helper over `AF_QIPCRTR`/QRTR sockets, QRTR Kconfig support, and RMNET/IPA QMI code. The audit found no `/dev/qmi` kernel source reference and no matching QMI/QRTR character-device registration candidate. Therefore the vendor's `libreference-ril.so`, which explicitly expects `/dev/qmi`, is not compatible as-is with this exact kernel source. This does not prove the modem cannot work: it means the RIL must use the QRTR-native userspace stack (candidate: libqrtr + libqmi + ModemManager + mm-radio), subject to MSM8953 modem discovery and full radio-function testing.

The exact-source audit workflow completed successfully and uploaded `YSL-7.1.3-exact-source-radio-transport-audit`. The system/system_ext audit has since completed successfully; its findings are recorded below. No kernel build, flashable ZIP or device write has been performed. Golden 4.19 and the working RR installation remain untouched.


## Exact system/system_ext radio audit result (2026-12-26)

The exact LineageOS 24 system payload was reconstructed and audited successfully (GitHub Actions run 51977720172). It is Android 17 / SDK 37 / arm64. No system-side RIL, radio HAL service, QCRIL, ModemManager, libqmi/libqrtr, mm-radio, qmicli, qmi-proxy or D-Bus modem integration was found. Android framework compatibility matrices request the radio HAL families, but the extracted system manifest does not declare a radio provider; the audited vendor VINTF also has no radio HAL declaration.

This closes the earlier system/system_ext inventory gap. The candidate QRTR-native stack is absent from both audited partitions and must be integrated as a coordinated system-side userspace/HAL change, not enabled by a property. Required work includes libqrtr + libqmi + ModemManager + mm-radio AIDL, init/VINTF/SELinux/product integration, and MSM8953 modem discovery tests. No kernel compile, flashable ZIP or device write has been performed. Golden 4.19 and the working RR installation remain untouched.


## Project pivot (2026-12-26)

The paired LineageOS 24 mainline vendor is now the target platform, not RR's proprietary vendor 4.19. The mainline vendor's modules use `7.1.3-msm8953+`, and its init/module list enables QRTR/QMI and MSM8953 remoteproc. The old RR-specific Kconfig gates (ION/KGSL/MSM_CAMERA/FB_MSM) are not requirements for this mainline vendor. See `YSL_MAINLINE_713_PLATFORM_STATUS.md` for the verified boot-chain, APEX, module and RIL findings.
