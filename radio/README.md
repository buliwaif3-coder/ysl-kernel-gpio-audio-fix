# YSL mainline radio stack

This is the radio/telephony stage for Android 17 with Linux 7.1.3 on Redmi
S2/YSL. It does **not** reuse the old 4.19 vendor RIL.

## MSM8953-specific modem path

The exact YSL DTB inside the current boot candidate has already been
inspected: model `Xiaomi Redmi S2/Y2`, compatible `xiaomi,ysl` /
`qcom,msm8953`, and MPSS remoteproc
`qcom,msm8953-mss-pil` at `/soc@0/remoteproc@4080000` is
`status = okay`. The DTB also has MPSS/MBA reserved memory and the RMTFS
memory region with client-id 1. CI audits these exact properties in both
boot and recovery candidates. This confirms DTB configuration, not runtime
modem firmware startup.

The base mainline manifest supplies `device/mainline/qcom-common` and
`hardware/mainline/qcom`, including the QRTR C library, RMTFS daemon,
`rmtfs.rc`, and their SELinux policy. The MSM8953 postmarketOS reference
package uses the smaller `qrtr + rmtfs + msm-modem-uim-selection + q6voiced`
stack; it does not need the generic PDR/TFTP service path.

The generic qcom-common init sequence runs `start_all_remoteproc` first and
then triggers `start_modem_services`. Its default property-1 action starts
generic PDR/TFTP services, RMTFS, and ModemManager together. The YSL product
sets both `ro.vendor.qcom.soc.enable_modem_services=0` and
`vendor.qcom.soc.enable_modem_services=0`, suppressing that default action.
A YSL-only action on the same `start_modem_services` event loads
`rmnet.ko`, runs `qrtr-cfg 1`, and starts only RMTFS. This preserves the
qcom-common remoteproc ordering and avoids launching PDR/TFTP services.

The qcom-common RMTFS service uses
`rmtfs -o /dev/block/by-name -P -r -s`: `-s` synchronizes with the modem
remoteproc, while `-r` keeps EFS read-only for the first flight. Its
firmware-class path is set during `early-init` to
`/vendor/firmware_mnt`, matching `fstab.mi8953_a`. Do not remove `-r`
until a verified EFS backup exists and a separate write-enabled test is
approved.

YSL also needs the EFS partition names exposed in that directory. The device
overlay creates `modemst1`, `modemst2`, `fsc`, and `fsg` symlinks from
`/dev/block/platform/soc/7824900.sdhci/by-name` into
`/dev/block/bootdevice/by-name` during `post-fs`, before the
`start_all_remoteproc` action. qcom-common aliases
`/dev/block/bootdevice/by-name` to `/dev/block/by-name`, which is the path
RMTFS opens. The partition mapping is based on the Xiaomi MSM8953
`init.xiaomi.rc` reference in
[mithorium-common](https://github.com/nei-yume/android_device_xiaomi_mithorium-common/blob/lineage-23.0/rootdir/etc/init.xiaomi.rc);
actual node presence still requires handset validation.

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
- The upstream HAL creates multiple logical slots and originally stores them in a `HashMap`; that makes the first free slot nondeterministic. The YSL patch changes this to `BTreeMap`, so the first modem binds to `slot1`, which is the slot declared in this target's VINTF and init interface list.
The target also patches the upstream HAL's frontend count from two to one: only `slot1` is registered, avoiding an undeclared `slot2` service that is absent from this target's VINTF manifest.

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
and tinyalsa, and starts it after the system D-Bus socket is ready. The YSL
patch tracks active-call state and retries PCM setup once per second while a
call remains active if the initial open fails; call end closes both streams.
PCM card/device `0,4` is a source-backed starting value, not yet confirmed
on the YSL phone.

## Legacy 4.19 vendor branch (diagnostic only)

The separate `inspect-yls-ril-vendor` branch extracts the RR vendor payload
as EROFS. Its file inventory shows the old Qualcomm stack: `qcrild`,
`libqmi_cci`, `libril`, `libreference-ril`, legacy IMS daemons, and init
rules for `/dev/socket/qmux_radio` and SMD control nodes. This branch is
retained as a comparison/audit only. None of those legacy QCRIL services are
part of the Linux 7.1.3 mainline integration path.

## Pinned source projects

See `ysl-radio-manifest.xml`. It pins only the three additional projects:
QRTR GLib transport, the mainline AIDL radio HAL, and q6voiced. The base
mainline manifest already supplies `device/mainline/qcom-common`,
`hardware/mainline/qcom`, and `device/xiaomi/mi89xx-mainline`, including
QRTR C, RMTFS, and their policy. The base AOSPExt source set supplies D-Bus,
GLib, libgudev, libqmi, and ModemManager.

## Integration sequence

1. Apply `scripts/patch_aospext_qrtr.py` to the pinned AOSPExt checkout. It
   enables QRTR in libqmi/ModemManager and adds the q6voiced Meson recipe.
2. Apply `scripts/patch_ysl_radio_sources.py` to qcom-common, the shared
   `mi89xx-mainline` device tree, and mm-radio. It sets the YSL
   firmware-class path, adds a YSL-only post-remoteproc action to load rmnet,
   configure QRTR and start RMTFS, gates ModemManager on UIM selection, gates
   the AIDL HAL on ModemManager, copies the board/product fragments and
   Android.bp packages into the `mi8953_a` device tree, and wires them into
   BoardConfig/device.mk.
3. Build the Android vendor image; validate SELinux labels, EFS partition
   names, QRTR endpoint discovery, UIM selection, ALSA card/device, and
   actual calls/SMS/data on the phone.

## Not yet proven

This branch has static preflight coverage only. No complete Android vendor
image or radio daemon has been built/tested on YSL. SIM detection, SMS, mobile
data, incoming/outgoing calls, and call audio are not claimed to work yet.
SELinux policy, the YSL EFS partition mapping, modem firmware paths, and
voice PCM routing still require device-level verification.

The latest static preflight
[51992981909](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51992981909)
passed. Its artifact explicitly says `NOT_BUILT_OR_DEVICE_TESTED`; it checks
the source integration and init/module ordering only.


### rmnet module-load correction (2026-12-26)

The YSL-only init action must load `rmnet.ko` using the upstream
`vendor_modprobe` SELinux domain and the explicit vendor module directory:

```rc
exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules rmnet.ko
exec - root -- /vendor/bin/qrtr-cfg 1
start vendor.rmtfs
```

This matches the pinned qcom-common modem action's module-loading contract.
A previous root-domain invocation without `-d /vendor/lib/modules` was
incorrect and is no longer generated. The preflight now checks the exact
command, not merely the presence of the word `modprobe`.
