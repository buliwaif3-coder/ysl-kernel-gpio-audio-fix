# YSL Android 17 / Linux 7.1.3 — RIL and modem-stack audit

## Scope and safety

This is a source/image audit only. No kernel build, flashable ZIP, boot image, or device write was performed. The working RR + golden 4.19 setup remains untouched.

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

Vendor init does some modem transport setup:
- For `MSM8953`, `init.mainline.qcom.msm8953.rc` sets `ro.vendor.qcom.soc.enable_modem_services=1`.
- `init.mainline.qcom.rc` then runs `qrtr-cfg 1`, and attempts to start `vendor.pd-mapper`, `vendor.tqftpserv`, and `vendor.rmtfs`.
- The audited vendor image includes the QRTR/QMI modules and the `qrtr-cfg` binary.

Important gaps in the audited vendor partition:
- Its `etc/vintf/manifest.xml` contains only the manifest header, target level and sepolicy version; it declares no radio HAL.
- The vendor init files inspected do not declare/start `rild`, `libreference-ril`, an Android Radio AIDL service, ModemManager, or mm-radio.
- The vendor artifact inventory did not contain `ModemManager`, `libqmi-glib`, `libqrtr-glib`, `android.hardware.mm-radio-service`, or their init/VINTF integration. These could still exist in system/system_ext; that partition must be checked before concluding they are absent from the complete ROM.
- The vendor init references `vendor.pd-mapper`, `vendor.tqftpserv`, and `vendor.rmtfs`, but their service declarations/binaries were not present in the audited vendor artifact listing. Their actual providers and runtime availability remain to be traced across all partitions.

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

## Legacy YSL QCRIL is a separate stack

The older YSL vendor tree contains Qualcomm's proprietary QCRIL family:
- `libril-qc-qmi-1.so`, `librilqmiservices.so`
- `libqmi.so`, `libqmi_cci.so`, `libqmi_client_qmux.so`, `libqmiservices.so`
- Qualcomm Radio HAL libraries and IMS services/daemons
- `netmgrd` and related Qualcomm network configuration.

That is a legacy Qualcomm userspace built around QCRIL/QMUX-era integration. It must not be blindly mixed with the mainline QRTR/ModemManager design or treated as a drop-in replacement for the Android 17 AIDL HAL.

## Current decision

1. Do not copy the old QCRIL blobs into the Android 17 mainline vendor.
2. Do not assume the shipped `libreference-ril.so` works: it expects `/dev/qmi`; the exact 7.1.3 source archive still needs a definitive search for a matching character-device provider.
3. Continue with a system/system_ext audit to locate any existing ModemManager, libqmi/libqrtr and mm-radio components, and inspect the exact AIDL VINTF/init declarations.
4. If absent, prepare a controlled build-time integration of the GloDroid-style libqrtr + libqmi + ModemManager + mm-radio stack, then validate MSM8953 QRTR service discovery and modem operation before producing a flashable package.
5. Do not claim SIM, SMS, voice calls, IMS or mobile data work until each has been demonstrated on device.

## Status

The radio port is not complete. The strongest current route is QRTR + libqmi + ModemManager + mm-radio. No ZIP has been built and nothing has been flashed.


## Exact-source follow-up automation

Added `.github/workflows/audit-ysl-713-radio-abi.yml`. It downloads the exact pinned `linux-7.1.3-main.zip`, verifies SHA-256 `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`, and searches that exact source archive for `/dev/qmi`, QMI character-device registration, QRTR socket transport and the MSM8953/YSL radio config. The result is a non-flashable audit artifact. It does not compile or modify a kernel.

This follow-up was added because the earlier source-level transport inspection used a public mainline reference branch rather than the exact pinned 7.1.3 archive. The exact-source workflow must complete before making a definitive statement that the 7.1.3 kernel lacks a `/dev/qmi` provider.


## Exact pinned Linux 7.1.3 source audit — completed 2026-12-26

The exact release asset `linux-7.1.3-main.zip` was downloaded in GitHub Actions and its SHA-256 matched the pinned value `e917c0051859692ef4e2148501ead0dcec75dec6f9fb66bcc1b639ab44db819d`. This closes the earlier gap where only a public reference branch had been inspected.

Findings in that exact source archive:
- No `/dev/qmi` reference was found in kernel driver/include/arm64 source paths.
- No QMI/QRTR/modem-related character-device registration candidate was found by scanning `misc_register`, `register_chrdev`, `cdev_add`, `device_create` and `alloc_chrdev_region` candidates in the relevant driver trees.
- The kernel QMI helper implementation in `drivers/soc/qcom/qmi_interface.c` creates an `AF_QIPCRTR` socket and uses QRTR control messages; it is a QRTR-socket transport, not a `/dev/qmi` character device.
- The source contains QRTR Kconfig entries (`QRTR`, `QRTR_SMD`, `QRTR_TUN`) and Qualcomm RMNET/IPA QMI code. These provide transport/network and in-kernel modem-control support; they do not establish a userspace `/dev/qmi` endpoint.
- The audit archive was produced successfully from the exact pinned source. The CI run completed successfully; this was a source audit only, not a kernel build.

**Updated compatibility decision:** the shipped vendor `libreference-ril.so` expects `/dev/qmi`, while the exact 7.1.3 source implements QMI over QRTR sockets and has no matching character-device provider in the audited source. Do not try to launch that reference RIL as-is with this kernel. A compatibility shim would be a separate engineering project and is not the preferred route. Continue evaluating the QRTR-native `libqrtr + libqmi + ModemManager + mm-radio` stack instead.

The complete system/system_ext audit is now recorded below; it found no ModemManager, libqmi/libqrtr or mm-radio in the system payload. No RIL integration, build, ZIP or device flash has been performed.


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

The next concrete blockers are: verify the missing MSM8953 firmware service providers in system/APEX; reproduce the paired kernel config and module ABI; then build and integrate the QRTR-native userspace/HAL and test modem discovery on device. No RIL integration, kernel compile, flashable ZIP or device write has been performed.


## Exact mainline modem service gap and firmware path (2026-12-26)

The paired vendor's `fstab.mi8953_a` mounts `/dev/block/by-name/modem` read-only at `/vendor/firmware_mnt`. This is where the modem firmware is expected to come from; it is separate from the vendor image and must not be erased by a ROM installer. The YSL directory in the vendor image contains Adreno A506 ZAP firmware, not the modem firmware itself.

The exact Linux 7.1.3 config was extracted from the embedded IKCONFIG block in the boot payload. Relevant values:

- `CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, `CONFIG_QCOM_QMI_HELPERS=m`.
- `CONFIG_QCOM_RMTFS_MEM=m`, `CONFIG_QCOM_Q6V5_MSS=m`.
- `CONFIG_QCOM_PDR_HELPERS=m`, `CONFIG_QCOM_PDR_MSG=m`.
- `CONFIG_QCOM_PD_MAPPER` is not set. The userspace `pd-mapper` daemon is therefore required for this exact kernel configuration; the kernel's PDR helper modules do not replace it.

The vendor init calls `start vendor.pd-mapper`, `start vendor.tqftpserv`, and `start vendor.rmtfs`, but the full vendor and system/system_ext/product inventories contain none of those binaries or service definitions. The vendor contains `qrtr-cfg` and `rmtfs_mem.ko`, but not the userspace daemons. This is a confirmed missing layer in the paired release.

Android packaging candidates inspected:

- `linux-msm/pd-mapper`: upstream Android.bp exists; no init_rc is supplied. Add a `vendor.pd-mapper` service definition in the device overlay.
- `sm4250-bengal/android_external_linux_msm_tqftpserv`, branch `bengal-24.0`: Android.bp and `tqftpserv.rc`; its path translator supports `/readonly/vendor/firmware_mnt/image/`, matching the paired vendor fstab.
- `sm4250-bengal/android_external_linux_msm_rmtfs`, branch `bengal-24.0`: Android.bp and `rmtfs.rc`; its first-test service uses read-only EFS mode `-r`, partition lookup by name and `libqrtr`.
- The user's `me-cafebabe-aosp-mainline/android_hardware_mainline_mm-radio`, branch `lineage-24.0`: Android AIDL Radio v3 service. It still requires the full ModemManager/D-Bus/libqmi/libqrtr userspace and product/VINTF/SELinux integration.

No modem daemon has been built or integrated and no YSL runtime test has been performed. Before using the rmtfs service, verify that YSL exposes `modemst1`, `modemst2`, `fsg`, and `fsc` under `/dev/block/by-name`.
