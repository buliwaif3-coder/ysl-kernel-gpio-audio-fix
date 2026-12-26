#!/usr/bin/env python3
from pathlib import Path

qcom_common_root = Path("device/mainline/qcom-common")
device_root = Path("device/xiaomi/mi89xx-mainline")
mm_root = Path("hardware/mainline/mm-radio")


def read(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"Missing expected source file: {path}")
    return path.read_text()


def write_once(path: Path, old: str, new: str, label: str) -> None:
    data = read(path)
    count = data.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact match in {path}, found {count}")
    path.write_text(data.replace(old, new, 1))


# Use the qcom-common RMTFS daemon and its tested -r/-s options. Add the YSL
# modem partition mount as the firmware-class root before remoteproc starts.
rmtfs_rc = qcom_common_root / "init/rmtfs.rc"
rmtfs_data = read(rmtfs_rc)
firmware_action = (
    "on early-init\n"
    "    write /sys/module/firmware_class/parameters/path /vendor/firmware_mnt\n"
)
if firmware_action not in rmtfs_data:
    rmtfs_rc.write_text(firmware_action + "\n" + rmtfs_data)


# Start RMTFS after vendor modules are loaded but before remoteproc is triggered.
device_init = device_root / "mi8953_a/init/init.mi8953_a.rc"
write_once(
    device_init,
    "    exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules --all=/vendor/etc/modules.load.normal\n    trigger start_all_remoteproc\n",
    "    exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules --all=/vendor/etc/modules.load.normal\n"
    "    exec - root -- /vendor/bin/qrtr-cfg 1\n"
    "    start vendor.rmtfs\n"
    "    trigger start_all_remoteproc\n",
    "start RMTFS before MSM8953 remoteproc",
)


# SIM/UIM selection is a one-shot gate before ModemManager.
modem_rc = mm_root / "modem_manager.rc"
modem_data = read(modem_rc)
svc_start = modem_data.find("service vendor.modemmanager ")
if svc_start < 0:
    raise SystemExit("vendor.modemmanager service missing")
svc_end = modem_data.find("\nservice ", svc_start + 1)
if svc_end < 0:
    svc_end = modem_data.find("\non ", svc_start + 1)
if svc_end < 0:
    svc_end = len(modem_data)
svc_block = modem_data[svc_start:svc_end]

if "    restart_period 5\n" not in svc_block:
    if svc_block.count("    class late_start\n") != 1:
        raise SystemExit("Cannot locate ModemManager class line")
    svc_block = svc_block.replace(
        "    class late_start\n",
        "    class late_start\n    restart_period 5\n",
        1,
    )
if "    disabled\n" not in svc_block:
    if svc_block.count("    class late_start\n") != 1:
        raise SystemExit("Cannot disable ModemManager automatic class start")
    svc_block = svc_block.replace(
        "    class late_start\n",
        "    class late_start\n    disabled\n",
        1,
    )
modem_data = modem_data[:svc_start] + svc_block + modem_data[svc_end:]
uim_trigger = "on property:init.svc.vendor.modem-uim-selection=stopped\n    start vendor.modemmanager\n"
if uim_trigger not in modem_data:
    modem_data = modem_data.rstrip() + "\n\n" + uim_trigger
modem_rc.write_text(modem_data)


# Start the AIDL radio HAL only after ModemManager has connected to the modem.
radio_rc = mm_root / "android.hardware.radio.rc"
write_once(
    radio_rc,
    "    class main\n",
    "    class late_start\n    disabled\n    restart_period 5\n",
    "defer radio HAL until ModemManager is ready",
)
radio_data = read(radio_rc)
radio_trigger = "on property:init.svc.vendor.modemmanager=running\n    start vendor.radio-hal\n"
if radio_trigger not in radio_data:
    radio_rc.write_text(radio_data.rstrip() + "\n\n" + radio_trigger)


# Sanity checks after patching.
rmtfs_data = read(rmtfs_rc)
if firmware_action not in rmtfs_data:
    raise SystemExit("YSL firmware-class path was not installed")
if "service vendor.rmtfs /vendor/bin/rmtfs -o /dev/block/by-name -P -r -s" not in rmtfs_data:
    raise SystemExit("qcom-common RMTFS command must retain read-only EFS and remoteproc sync")
rmtfs_start = rmtfs_data.find("service vendor.rmtfs ")
if rmtfs_start < 0 or "    disabled\n" not in rmtfs_data[rmtfs_start:]:
    raise SystemExit("qcom-common RMTFS service must remain disabled for explicit start")

device_init_data = read(device_init)
rmtfs_start_index = device_init_data.find("    start vendor.rmtfs")
remoteproc_start_index = device_init_data.find("    trigger start_all_remoteproc")
if rmtfs_start_index < 0 or remoteproc_start_index < 0 or rmtfs_start_index > remoteproc_start_index:
    raise SystemExit("RMTFS must start before the MSM8953 remoteproc trigger")
if "on property:init.svc.vendor.modem-uim-selection=stopped" not in read(modem_rc):
    raise SystemExit("ModemManager is not gated on UIM selection completion")
if "    disabled\n" not in read(modem_rc)[read(modem_rc).find("service vendor.modemmanager "):]:
    raise SystemExit("ModemManager is not disabled until UIM selection completes")
if "on property:init.svc.vendor.modemmanager=running" not in read(radio_rc):
    raise SystemExit("Radio HAL start ordering was not installed")

print("Patched qcom-common RMTFS, MSM8953 init ordering, UIM-gated ModemManager and AIDL radio HAL")
