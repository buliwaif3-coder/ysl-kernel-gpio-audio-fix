# YSL mainline radio stack

This is the next stage after the YSL-aware LK2nd boot candidate. It targets the
mainline Android 17 / Linux 7.1.3 stack; it does **not** reuse the old 4.19
vendor RIL.

## Findings verified from the source and vendor audit

- The mainline vendor init already enables the modem path for
  `ro.vendor.qcom.soc.enable_modem_services=1`. It runs `qrtr-cfg 1`, then
  starts `vendor.pd-mapper`, creates
  `/data/vendor/readonly/firmware/image` and `/data/vendor/readwrite`, then
  starts `vendor.tqftpserv` and `vendor.rmtfs`.
- The vendor image contains the `qrtr-cfg` tool and `rmtfs_mem.ko`, but the
  `pd-mapper`, `tqftpserv`, and `rmtfs` userspace service providers are
  absent. The init file therefore starts service names for which it has no
  declarations/binaries.
- The mainline kernel has QRTR and QMI helpers enabled. Its in-kernel
  `CONFIG_QCOM_PD_MAPPER` implementation does **not** list MSM8953 in its
  domain table (it has MSM8916, MSM8939, SDM630 and SDM636 entries). Do not
  blindly enable it for YSL. The userspace `pd-mapper` is needed unless a
  correct MSM8953 domain table is added.
- The userspace `pd-mapper` scans remoteproc firmware paths for PD map JSON.
  The YSL Android build deliberately supports plain `.jsn` maps only:
  Android's platform module named `liblzma` is the 7-Zip SDK library, not the
  XZ Utils API used by upstream `lzma_decomp.c`. Linking it would be an ABI
  mistake. `.jsn.xz` support remains disabled until an XZ-compatible decoder
  is added and built. The vendor init starts `pd-mapper` before creating the
  firmware directories, so its service gets a `restart_period 5` retry.
- The firmware-class base path for this image is
  `/data/vendor/readonly/firmware`; the vendor init creates its `image`
  child. Do not retain the Bengal3 example's `/vendor/firmware` path.
- `libqmi` and `ModemManager` in the pinned AOSPExt recipes explicitly set
  `-Dqrtr=false`. That makes them unsuitable for the MSM8953 QRTR transport.
  The patch enables QRTR and links the existing Soong `libqrtr-glib` module.
- Two QRTR libraries have different roles:
  - `libqrtr`: low-level Qualcomm QRTR C library used by pd-mapper, rmtfs and
    tqftpserv.
  - `libqrtr-glib`: GLib QRTR transport used by libqmi and ModemManager.
- The user's `android.hardware.mm-radio-service` is an AIDL radio HAL frontend
  which talks to ModemManager over the system D-Bus. It is not itself a modem
  transport; libqmi/ModemManager and the firmware services must work first.

## Pinned extra projects

See `ysl-radio-manifest.xml`. It adds the missing QRTR C library, QRTR GLib
library, modem firmware services, userspace pd-mapper, and the user's
mainline mm-radio HAL fork. The base GloDroid manifest already supplies
AOSPExt, D-Bus, GLib, libgudev, libqmi and ModemManager source trees.

## Patch/build sequence

1. Apply `scripts/patch_aospext_qrtr.py` to the pinned AOSPExt checkout. It
   changes both libqmi and ModemManager from `-Dqrtr=false` to
   `-Dqrtr=true`, and exports `qrtr-glib` through the AOSPExt dependency
   generator.
2. Apply `scripts/patch_ysl_radio_sources.py` to the pinned modem service
   sources. It adds init service declarations/retry behavior and points the
   firmware-class path at the YSL mainline data firmware tree.
3. Include `ysl-radio-board.mk` from BoardConfig and
   `ysl-radio-product.mk` from the YSL product/device makefile.
4. Build the Android vendor image and validate SELinux labels/permissions,
   EFS partition names, remoteproc firmware paths, and actual modem startup on
   the phone.

## Not yet proven

No radio package has been built into a complete Android image or tested on
YSL. Calls, SMS, and mobile data are not claimed to work yet. SELinux policy,
firmware path details, and the YSL EFS partition mapping still require
device-level verification.

## Q6DSP voice-call audio

The mainline YSL vendor image includes the `q6voice`, `q6voice-dai`, and
`q6voice-common` kernel modules, and `modules.load.normal` requests all
three. MSM8953's postmarketOS device package uses
`q6voiced` with `q6voice_card=0` and `q6voice_device=4`; the daemon listens
for ModemManager call-state signals and opens/closes the Q6 voice PCM streams.
The Android integration now pins the MIT-licensed `alexander-pav/q6voiced`
fork, builds it through AOSPExt/Meson against D-Bus and tinyalsa, and starts it
only after the system D-Bus socket is ready. PCM card/device `0,4` is a
source-backed starting value, not yet confirmed on the YSL phone.

The MSM8953 postmarketOS package also uses `qrtr`, `rmtfs`,
`msm-modem-uim-selection`, and `q6voiced`. A YSL Android UIM-selection
helper is now included: it waits for QRTR/UIM, selects the first present USIM
application, and exits non-fatally if no SIM is present. ModemManager is held
until this one-shot helper finishes. Its behavior still needs testing against
the YSL modem firmware.

## Legacy 4.19 vendor branch (diagnostic only)

The separate `inspect-yls-ril-vendor` branch now correctly extracts the RR
vendor payload as EROFS. Its file inventory shows the old Qualcomm stack:
`qcrild`, `libqmi_cci`, `libril`, `libreference-ril`, legacy IMS daemons,
and init rules for `/dev/socket/qmux_radio` and SMD control nodes. This branch
is retained as a comparison/audit only. None of those legacy QCRIL services
are part of the Linux 7.1.3 mainline integration path.
