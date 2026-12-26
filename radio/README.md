# YSL mainline radio stack

This is the radio/telephony stage for Android 17 with Linux 7.1.3 on Redmi
S2/YSL. It does **not** reuse the old 4.19 vendor RIL.

## MSM8953-specific modem path

The exact YSL DTB inside the current boot candidate has already been
inspected: model `Xiaomi Redmi S2/Y2`, compatible `xiaomi,ysl` /
`qcom,msm8953`, and MPSS remoteproc
`qcom,msm8953-mss-pil` at `/soc@0/remoteproc@4080000` is
`status = okay`. The DTB also has MPSS/MBA reserved memory and the RMTFS
memory region with client-id 1. CI now audits these exact properties in both
boot and recovery candidates. This confirms DTB configuration, not runtime
modem firmware startup.

The mainline vendor image contains `qrtr-cfg`, `rmtfs_mem.ko`, and the
normal module list requests `qrtr_smd`, `qrtr`, `qmi_helpers`, and the
Q6 voice modules. MSM8953-specific postmarketOS support uses the smaller
`qrtr + rmtfs + msm-modem-uim-selection + q6voiced` stack. It does not
include `pd-mapper` or `tqftpserv` in the MSM8953 device package.

The generic GloDroid `init.mainline.qcom.rc` starts `pd-mapper`,
`tqftpserv`, and `rmtfs` together when
`ro.vendor.qcom.soc.enable_modem_services=1`. For YSL, the product fragment
sets that property to `0`. The patch modifies the native
`mi8953_a/init/init.mi8953_a.rc`: after loading kernel modules it configures
QRTR, creates the firmware/RMTFS directories, starts `vendor.rmtfs`, and
only then triggers `start_all_remoteproc`. This avoids starting generic
services that are not part of the MSM8953 reference package and guarantees
RMTFS is ready before the modem remoteproc. This init override is
source-audited, not device-tested.

The modem partition is mounted read-only at `/vendor/firmware_mnt` by
`fstab.mi8953_a`; the RMTFS firmware-class path is set to that exact mount.
The RMTFS service is declared disabled and explicitly started by the patched
MSM8953 device init, after module loading and before remoteproc. It keeps
the upstream `-r` read-only EFS mode for the first flight: modem writes to
`modemst1/modemst2/fsg/fsc` are not persisted. Do not remove `-r` until a
verified EFS backup exists and a separate write-enabled test is approved.

## QRTR and Android userspace

- `libqrtr`: low-level QRTR C library used by the RMTFS daemon.
- `libqrtr-glib`: GLib QRTR transport used by libqmi and ModemManager.
- The pinned AOSPExt `libqmi` and `ModemManager` recipes explicitly set
  `-Dqrtr=false`; the patch enables QRTR and adds the
  `libqrtr-glib` dependency.
- The AIDL `android.hardware.mm-radio-service` frontend talks to
  ModemManager over the system D-Bus. It is not itself the modem transport.
- ModemManager is held until the QRTR UIM-selection one-shot finishes; the
  AIDL radio HAL starts only after ModemManager reports running.

## SIM/UIM selection

The Android `msm-modem-uim-selection` helper probes `qrtr://0`, waits for
the UIM service and a present SIM, then selects the first USIM application.
It is deliberately non-fatal: if no SIM or UIM endpoint appears, it exits
and allows ModemManager to start. This follows the MSM8953 postmarketOS
approach but still needs testing against YSL modem firmware.

## Q6DSP voice-call audio

The mainline YSL vendor image includes `q6voice`, `q6voice-dai`, and
`q6voice-common`; `modules.load.normal` requests all three. MSM8953's
postmarketOS device package uses `q6voiced` with card 0/device 4. The daemon
listens for ModemManager call-state signals and opens/closes the Q6 voice PCM
streams. The Android integration pins the MIT-licensed
`alexander-pav/q6voiced` fork, builds it through AOSPExt/Meson against D-Bus
and tinyalsa, and starts it after the system D-Bus socket is ready. PCM
card/device `0,4` is a source-backed starting value, not yet confirmed on
the YSL phone.

## Legacy 4.19 vendor branch (diagnostic only)

The separate `inspect-yls-ril-vendor` branch extracts the RR vendor payload
as EROFS. Its file inventory shows the old Qualcomm stack: `qcrild`,
`libqmi_cci`, `libril`, `libreference-ril`, legacy IMS daemons, and init
rules for `/dev/socket/qmux_radio` and SMD control nodes. This branch is
retained as a comparison/audit only. None of those legacy QCRIL services are
part of the Linux 7.1.3 mainline integration path.

## Pinned source projects

See `ysl-radio-manifest.xml`. It pins the QRTR C library, RMTFS, QRTR GLib
transport, the mainline AIDL radio HAL, and q6voiced. The base mainline
manifest already supplies `device/xiaomi/mi89xx-mainline`; the patch script
updates its `mi8953_a/init/init.mi8953_a.rc` in place, avoiding a duplicate
repo project. The base GloDroid/AOSPExt source set supplies D-Bus, GLib,
libgudev, libqmi, and ModemManager.

## Integration sequence

1. Apply `scripts/patch_aospext_qrtr.py` to the pinned AOSPExt checkout. It
   enables QRTR in libqmi/ModemManager and adds the q6voiced Meson recipe.
2. Apply `scripts/patch_ysl_radio_sources.py` to RMTFS, the shared
   `mi89xx-mainline` device tree, and mm-radio. It sets the YSL
   firmware-class path, starts RMTFS before the MSM8953 remoteproc trigger,
   gates ModemManager on UIM selection, gates the AIDL HAL on ModemManager,
   copies the board/product fragments and Android.bp packages into the
   `mi8953_a` device tree, and wires them into BoardConfig/device.mk.
3. Build the Android vendor image; validate SELinux labels, EFS partition
   names, QRTR endpoint discovery, UIM selection, ALSA card/device, and
   actual calls/SMS/data on the phone.

## Not yet proven

This branch has static preflight coverage only. No complete Android vendor
image or radio daemon has been built/tested on YSL. SIM detection, SMS, mobile
data, incoming/outgoing calls, and call audio are not claimed to work yet.
SELinux policy, the YSL EFS partition mapping, modem firmware paths, and
voice PCM routing still require device-level verification.
