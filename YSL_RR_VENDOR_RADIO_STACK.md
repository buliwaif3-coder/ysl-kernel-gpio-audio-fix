# Redmi S2/YSL RR vendor radio stack inspection

Inspection workflow:
[51986495215](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/actions/runs/51986495215)
completed successfully on 2026-12-26. It reconstructed the RR vendor EROFS
image from the release transfer-list and Brotli payload and uploaded the
`ysl-vendor-radio-inspection` artifact. This is static image inspection, not
a live modem test.

## What the RR vendor actually contains

The extracted vendor payload contains the legacy Qualcomm radio stack:

- `/vendor/bin/hw/qcrild` and `qcrild.rc`, with qcrild/qcrild2/qcrild3
  service declarations.
- `/vendor/lib64/libril-qc-hal-qmi.so`, `libreference-ril.so`,
  `libqmi.so`, `libqmi_cci.so`, `libqmi_client_qmux.so`,
  `libqmiservices.so`, and related QCRIL libraries.
- IMS daemons including `imsdatadaemon`, `imsqmidaemon`,
  `imsrcsd`, and `ims_rtp_daemon`.
- `init.qcom.rc` creates `/dev/socket/qmux_radio`; vendor file contexts
  label that socket as `qmuxd_socket`.
- `init.xiaomi.rc` enables the YSL qcrild services for the
  `ro.boot.bootdevice=7864900.sdhci` device path.
- `init.qcom.rc` also declares `vendor.qrtr-ns`. Its presence does not
  convert the qcrild/QMUX stack into a mainline QRTR-native Android radio
  implementation.

The payload also contains `libreference-ril.so` with strings referencing
`/dev/qmi`. That is a separate legacy RIL interface clue; the active YSL
init path in this image enables qcrild and creates the QMUX socket. Neither
interface is a drop-in provider for the mainline Linux 7.1.3 QRTR socket
transport.

## Decision

Treat this RR vendor radio stack as a legacy 4.19/QCRIL reference only.
Do not try to carry `qcrild`, `libreference-ril.so`, QMUX sockets, or the
legacy IMS daemons into the Linux 7.1.3 mainline port.

The mainline port is being developed separately on branch
[`port-ysl-419-to-713-radio`](https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix/tree/port-ysl-419-to-713-radio).
That branch uses the mainline qcom-common QRTR/RMTFS support, QRTR-enabled
libqmi/ModemManager, the AIDL `mm-radio` frontend, and q6voiced for call audio.

No modem firmware or EFS partition was modified by this inspection. No
calls, SMS, mobile data, or radio registration were tested.
