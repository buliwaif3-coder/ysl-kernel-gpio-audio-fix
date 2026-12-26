# YSL Android 17 / Linux 7.1.3 — RIL and modem-stack audit

## Scope and safety

This document began as a source/image audit. The later radio integration adds source patches and static CI checks, but no complete Android radio image or daemon has been built and no device partition has been written. A separate LK2nd boot candidate and guarded TWRP test/restore ZIP are documented in `YSL_MAINLINE_713_PLATFORM_STATUS.md`. The golden 4.19 setup remains untouched.

Audited inputs:
- Exact LineageOS 24 mainline vendor image reconstructed from the release payload and included in the CI artifact `Lineage-24-vendor-audit.zip`.
- Exact kernel source: release asset `linux-7.1.3-main.zip`, SHA-256 `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`. The earlier public `6.15/android` branch was only a reference and is not the source used for the exact-source conclusion.
- Modern AIDL radio reference implementation: `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`, branch `lineage-24.0`.
- GloDroid modem integration example: `GloDroid/glodroid_device`, `common/modem_manager`, using manifest commit `a12ae690942c9c5bb7ffc2c2d4790300373f26ac`.
- Legacy YSL proprietary vendor: `peaktogooo/android_vendor_xiaomi_ysl`, branch `lineage-15.1`.

## Findings from the actual LineageOS 24 vendor image

The vendor build identifies itself as Android 17 / SDK 37, device family `msm8953`, product `mi8953_a`, 64-bit-only userspace.

Radio-related files found:
- `/vendor/lib64/libreference-ril.so`
- `/vendor/lib64/android.hardware.radio@1.0.so`
- `/vendor/lib64/android.hardware.radio@1.1.so`
- Kernel modules `qmi_helpers.ko`, `qrtr.ko`, `qrtr-smd.ko`, `qrtr-tun.ko`, `rmnet.ko`, and `ipa2-lite.ko`.
- `/vendor/bin/qrtr-cfg`.

ELF inspection of `libreference-ril.so`:
- AArch64 ELF shared object, Android API 37.
- Exports `RIL_Init`.
- Depends on `liblog.so`, `libcutils.so`, `libutils.so`, `libril.so`, `librilutils.so`, `libc++.so`, `libc.so`, `libm.so`, and `libdl.so`.
- Embedded strings explicitly reference `/dev/qmi`, including open/read/write error paths. This is a userspace RIL that expects a QMI character-device endpoint; it is not evidence of a complete working radio stack by itself.

Vendor init does modem transport setup:
- For `MSM8953`, `init.mainline.qcom.msm8953.rc` sets `ro.vendor.qcom.soc.enable_modem_services=1`; the MSM8953 product fragment also defaults `vendor.qcom.soc.enable_modem_services` to 1.
- The qcom-common `init.mainline.qcom.rc` runs the `start_modem_services` action after the remoteproc sequence. Its generic action loads `rmnet.ko`, runs `qrtr-cfg 1`, and starts the generic modem services.
- The audited prebuilt vendor image includes the QRTR/QMI/RMNET modules and `qrtr-cfg`; the userspace providers are supplied by the mainline qcom-common/hardware source projects during the full Android build, not by that vendor blob alone.

Important gaps in the audited LineageOS 24 mainline vendor partition:
- Its `etc/vintf/manifest.xml` contains only the manifest header, target level and sepolicy version; it declares no radio HAL.
- The mainline vendor init files inspected do not start `rild`, `libreference-ril`, an Android Radio AIDL service, ModemManager, or mm-radio.
- The vendor artifact inventory did not contain `ModemManager`, `libqmi-glib`, `libqrtr-glib`, `android.hardware.mm-radio-service`, or their init/VINTF integration. These could still exist in system/system_ext; that partition must be checked before concluding they are absent from the complete ROM.
- The extracted LineageOS 24 mainline vendor partition alone did not contain the modem service binaries/RCs. The base mainline source tree supplies qcom-common init/sepolicy and `hardware/mainline/qcom` QRTR/RMTFS modules. The YSL radio integration suppresses the generic property-1 start action and starts only rmnet, QRTR configuration and RMTFS on the property-0 action; ModemManager is started later, after UIM selection.

## Kernel transport compatibility

The public mainline kernel branch inspected for transport architecture contains the Qualcomm QMI core (`drivers/soc/qcom/qmi_interface.c`) implemented over QRTR sockets, plus QRTR and Qualcomm RMNET networking support. The vendor image packages the corresponding QRTR/QMI/RMNET modules. The user's exact 7.1.3 source archive is a separate release asset; its contents have not yet been extracted in this audit. Therefore, the absence of a `/dev/qmi` character-device driver has **not** been conclusively proven for that exact archive.

What is proven is that the shipped `libreference-ril.so` explicitly opens `/dev/qmi`, while the vendor init/configuration also enables QRTR. Those are different interfaces. Until the exact 7.1.3 source archive is inspected for a `/dev/qmi` provider (and the full system image is checked for a matching userspace service), pairing this reference-RIL with the kernel remains unproven. The QMI core over QRTR is not automatically interchangeable with a QMI character node.

## Better-supported architecture candidate: ModemManager + mm-radio

The mainline Android radio project `android_hardware_mainline_mm-radio` is an AIDL Radio HAL for Android 13+ that forwards Android radio requests to ModemManager over D-Bus. Its Android 17-era branch declares AIDL Radio Config, Data, Messaging, Modem, Network, SIM and Voice instances.

GloDroid's integration example supplies the missing software stack as a set:
- libqrtr
- libqmi
- ModemManager
- D-Bus / GLib / libgudev
- mm-radio AIDL HAL
- matching init service files, VINTF declarations, product packages and SELinux file contexts.

This architecture matches the QRTR-oriented kernel transport much better than assuming that `libreference-ril.so` can use `/dev/qmi`. It is a port candidate, not yet proven on YSL: modem enumeration and QMI service discovery on the MSM8953 modem must be verified.

## RR vendor payload cross-check: legacy QCRIL/QMUX

A separate inspection of the RR vendor payload completed successfully in
[workflow 51986495215](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51986495215).
That image contains `qcrild`, `qcrild.rc`, `libqmi_client_qmux.so`,
`libril-qc-hal-qmi.so`, and IMS daemons. Its `init.qcom.rc` creates
`/dev/socket/qmux_radio`, and its YSL `init.xiaomi.rc` enables the
qcrild services. It also contains a `vendor.qrtr-ns` service, but that does
not make the active QCRIL/QMUX path a mainline QRTR-native radio stack.

The same RR payload contains `libreference-ril.so` with `/dev/qmi` strings,
but the active YSL init path inspected enables qcrild/QMUX. These are legacy
vendor interfaces and neither is used by the Linux 7.1.3 mainline port. The
full RR vendor findings are recorded in
[`YSL_RR_VENDOR_RADIO_STACK.md`](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/blob/inspect-yls-ril-vendor/YSL_RR_VENDOR_RADIO_STACK.md).

## Legacy YSL QCRIL is a separate stack

The RR/older YSL vendor stack contains Qualcomm's proprietary QCRIL family:
- `libril-qc-qmi-1.so`, `librilqmiservices.so`
- `libqmi.so`, `libqmi_cci.so`, `libqmi_client_qmux.so`, `libqmiservices.so`
- Qualcomm Radio HAL libraries and IMS services/daemons
- `netmgrd` and related Qualcomm network configuration.

That is a legacy Qualcomm userspace built around QCRIL/QMUX-era integration. It must not be blindly mixed with the mainline QRTR/ModemManager design or treated as a drop-in replacement for the Android 17 AIDL HAL.

## Current decision

1. Do not copy the old QCRIL blobs into the Android 17 mainline vendor.
2. Do not launch the legacy `libreference-ril.so` or qcrild/QMUX services as-is: the exact 7.1.3 source uses QMI over QRTR sockets and has no matching `/dev/qmi` character-device provider.
3. The QRTR-native integration is now staged on branch `port-ysl-419-to-713-radio`: qcom-common RMTFS, QRTR-enabled libqmi/ModemManager, a separate `qmicli-ysl`, UIM selection, mm-radio AIDL HAL and q6voiced.
4. Its static preflight passed, but the complete Android vendor image and daemons still need to be built; then validate MSM8953 QRTR service discovery and modem operation on device.
5. Do not claim SIM, SMS, voice calls, IMS or mobile data work until each has been demonstrated on device.

## Status

The radio port is not complete. The strongest current route is QRTR + libqmi + ModemManager + mm-radio. A separate LK2nd boot test/restore ZIP exists, but no complete radio image or radio ZIP has been built and nothing has been flashed to the handset.


## Exact-source follow-up automation

Added `.github/workflows/audit-ysl-713-radio-abi.yml`. It downloads the exact pinned `linux-7.1.3-main.zip`, verifies SHA-256 `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`, and searches that exact source archive for `/dev/qmi`, QMI character-device registration, QRTR socket transport and the MSM8953/YSL radio config. The result is a non-flashable audit artifact. It does not compile or modify a kernel.

This follow-up was added because the earlier source-level transport inspection used a public mainline reference branch rather than the exact pinned 7.1.3 archive. The exact-source workflow completed successfully and closes that gap for the audited source paths.


## Exact pinned Linux 7.1.3 source audit — completed 2026-12-26

The exact release asset `linux-7.1.3-main.zip` was downloaded in GitHub Actions and its SHA-256 matched the pinned value `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`. This closes the earlier gap where only a public reference branch had been inspected.

Findings in that exact source archive:
- No `/dev/qmi` reference was found in kernel driver/include/arm64 source paths.
- No QMI/QRTR/modem-related character-device registration candidate was found by scanning `misc_register`, `register_chrdev`, `cdev_add`, `device_create` and `alloc_chrdev_region` candidates in the relevant driver trees.
- The kernel QMI helper implementation in `drivers/soc/qcom/qmi_interface.c` creates an `AF_QIPCRTR` socket and uses QRTR control messages; it is a QRTR-socket transport, not a `/dev/qmi` character device.
- The source contains QRTR Kconfig entries (`QRTR`, `QRTR_SMD`, `QRTR_TUN`) and Qualcomm RMNET/IPA QMI code. These provide transport/network and in-kernel modem-control support; they do not establish a userspace `/dev/qmi` endpoint.
- The audit archive was produced successfully from the exact pinned source. The CI run completed successfully; this was a source audit only, not a kernel build.

**Updated compatibility decision:** the LineageOS 24 mainline vendor's `libreference-ril.so` contains `/dev/qmi` open-path references, while the exact 7.1.3 source implements QMI over QRTR sockets and has no matching character-device provider in the audited source. Separately, the RR vendor's active YSL init path starts qcrild/QMUX services through `/dev/socket/qmux_radio`. Do not launch either legacy RIL path as-is with this mainline kernel. Use the QRTR-native `libqrtr + libqmi + ModemManager + mm-radio` architecture.

The complete system/system_ext audit below found no ModemManager, libqmi/libqrtr or mm-radio in the system payload. Source-level QRTR radio integration and static preflight checks have since been added on `port-ysl-419-to-713-radio`; the complete Android radio image and daemons have not been built or device-tested. A separate guarded LK2nd boot test ZIP exists, but no radio ZIP has been built and no device partition has been written.


## Exact LineageOS 24 system/system_ext radio audit — completed 2026-12-26

The system payload was reconstructed from the exact release transfer-list and Brotli payload in GitHub Actions. The extracted filesystem is Android 17 / SDK 37, arm64-v8a. The audit searched the complete extracted system tree for radio/RIL executables, shared libraries, init rc declarations, VINTF declarations, ModemManager, qmicli, libqmi, libqrtr, mm-radio, D-Bus and QRTR integration.

Findings:
- No system-side rild, libreference-ril, android.hardware.radio service implementation, Qualcomm QCRIL, ModemManager, libqmi, libqrtr, mm-radio, qmicli, qmi-proxy or D-Bus modem service was found in the extracted system payload.
- The framework compatibility matrices do request the Android radio HAL families (config/data/messaging/modem/network/SIM/voice), but the system manifest does not provide a radio HAL declaration. The earlier vendor audit likewise found no radio HAL declaration in vendor VINTF.
- The vendor partition's libreference-ril.so is therefore not complemented by a matching system-side radio service, and in any case it expects /dev/qmi, which the exact 7.1.3 kernel source does not provide.

**Updated decision:** the QRTR-native stack is not already present to enable by toggling a property. This requires a real system-side integration (libqrtr + libqmi + ModemManager + Android AIDL mm-radio), plus matching init/VINTF/SELinux/product-package integration and MSM8953 modem discovery validation. The existing reference RIL cannot simply be started, and legacy QCRIL blobs must not be mixed into this architecture. No RIL integration, kernel build, flashable ZIP or device flash has been performed.

Artifact: GitHub Actions run 51977720172, artifact Lineage-24-system-HAL-VINTF-audit. Exact-source QRTR transport audit: run 51977674259, artifact YSL-7.1.3-exact-source-radio-transport-audit.


## Mainline vendor transport follow-up — completed 2026-12-26

The full 222 MiB vendor audit artifact was inspected, including init files, module-load configuration, APEX inventory and YSL firmware paths. This adds important detail beyond the earlier vendor HAL summary:

- `vendor/etc/modules.load.normal` explicitly loads `qrtr_smd`, `qrtr`, `qmi_helpers`, `qcom_q6v5_mss`, `qcom_q6v5_pas`, `rmnet`-related dependencies and the Qualcomm remoteproc stack.
- `init.mi8953_a.rc` runs the vendor modprobe list and triggers `start_all_remoteproc`.
- `init.mainline.qcom.msm8953.rc` enables modem services when the SoC machine is MSM8953.
- `init.mainline.qcom.rc` runs `qrtr-cfg 1`, then requests `vendor.pd-mapper`, `vendor.tqftpserv` and `vendor.rmtfs`.
- The three requested service definitions/binaries were not found in the vendor init directory or vendor/bin inventory. Their providers must still be checked in system/system_ext/APEX; do not assume firmware startup is complete until that search is done.
- YSL-specific firmware exists under `/odm/firmware/qcom/msm8953/xiaomi/ysl/`.

The vendor also contains mainline HAL APEX packages for audio, graphics allocator, DRM composer, sensors and power. The earlier system-only HAL audit did not inspect vendor APEX payloads; its negative result must not be read as proof that the complete platform lacks graphics/audio HALs. This correction does not change the radio finding: no radio HAL declaration or mm-radio/ModemManager stack was found in vendor VINTF/vendor files, and the exact system audit found no radio stack in system/system_ext.

## mm-radio fork and integration dependencies — inspected 2026-12-26

The user's fork `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`, branch `lineage-24.0`, commit `b432d06d718c2a441465eb6f42299f9773c16a75`, contains an Android.bp definition for `android.hardware.mm-radio-service`, AIDL radio v3 interfaces, an init service file and a VINTF fragment. It is an Android framework bridge to ModemManager over D-Bus; it is not itself ModemManager and does not supply the full modem userspace.

GloDroid's integration pattern enables D-Bus, GLib, libgudev, libqmi, libqrtr, libmbim, ModemManager and the mm-radio service through AOSPExt/product configuration. The manifest pins D-Bus 1.15.2, libqmi 1.33.2, ModemManager commit `aa28fc7a9ea67df99229a4d72ff2294d5bbbe456`, GLib commit `5218765de210fe3f873af2d12bb605cf235031c5` and libgudev 237. These are integration references, not yet built or validated on MSM8953/YSL.

The remaining concrete blockers are: build the QRTR-native userspace/HAL in the full Android tree; validate the modem firmware and EFS access at runtime; then test SIM discovery, network registration, SMS, mobile data and calls on YSL. Source-level radio integration and static CI checks now exist, but no complete radio image or daemon has been built and no device write has been performed.


## Exact mainline modem service gap and firmware path (2026-12-26)

The paired vendor's `fstab.mi8953_a` mounts `/dev/block/by-name/modem` read-only at `/vendor/firmware_mnt`. This is where the modem firmware is expected to come from; it is separate from the vendor image and must not be erased by a ROM installer. The YSL directory in the vendor image contains Adreno A506 ZAP firmware, not the modem firmware itself.

The exact Linux 7.1.3 config was extracted from the embedded IKCONFIG block in the boot payload. Relevant values:

- `CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, `CONFIG_QCOM_QMI_HELPERS=m`.
- `CONFIG_QCOM_RMTFS_MEM=m`, `CONFIG_QCOM_Q6V5_MSS=m`.
- `CONFIG_QCOM_PDR_HELPERS=m`, `CONFIG_QCOM_PDR_MSG=m`.
- `CONFIG_QCOM_PD_MAPPER` is not set, while the PDR helper modules are enabled. This alone does not prove that userspace `pd-mapper` is required by the MSM8953 modem firmware. The MSM8953-specific postmarketOS reference package uses QRTR, RMTFS, UIM selection and q6voiced without a userspace PD mapper or TFTP service. The YSL port therefore does not start generic PDR/TFTP daemons unless runtime logs show the modem requests them.

The qcom-common source tree supplies the `rmtfs` service and its SELinux policy; `hardware/mainline/qcom` supplies the QRTR and RMTFS Android modules. The YSL overlay sets both modem-service properties to 0 and adds a property-0 action after `start_all_remoteproc` that loads `rmnet.ko`, runs `qrtr-cfg 1`, and starts qcom-common RMTFS only. RMTFS uses `-o /dev/block/by-name -P -r -s`: read-only EFS plus synchronization with the modem remoteproc. Its firmware-class path is set to `/vendor/firmware_mnt`, matching the YSL fstab.

The exact YSL DTB in the boot candidate has also been inspected: the MPSS remoteproc node is `qcom,msm8953-mss-pil` with `status = "okay"`, and the MPSS/MBA/RMTFS reserved-memory regions are present. This confirms the DTB side structurally, not runtime modem startup.

Current Android integration sources:

- Base `device/mainline/qcom-common`: RMTFS init service, firmware-class path hook, and RMTFS/QRTR SELinux policy.
- Base `hardware/mainline/qcom`: QRTR C library and RMTFS Android.bp modules.
- `me-cafebabe-aosp-mainline/android_external_libqrtr-glib`: GLib QRTR transport for libqmi and ModemManager.
- `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`: AIDL Radio HAL backed by ModemManager.
- `alexander-pav/q6voiced`: Q6DSP voice-call PCM activation helper.
- The user's `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`, branch `lineage-24.0`: Android AIDL Radio v3 service. It still requires the full ModemManager/D-Bus/libqmi/libqrtr userspace and product/VINTF/SELinux integration.

No modem daemon has been built or integrated and no YSL runtime test has been performed. Before using the rmtfs service, verify that YSL exposes `modemst1`, `modemst2`, `fsg`, and `fsc` under `/dev/block/by-name`.
