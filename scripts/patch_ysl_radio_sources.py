#!/usr/bin/env python3
from pathlib import Path

rmtfs_root = Path("external/linux-msm/rmtfs")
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


def add_service_options(path: Path, service_name: str, class_line: str) -> None:
    data = read(path)
    start = data.find(f"service {service_name} ")
    if start < 0:
        raise SystemExit(f"Service {service_name} missing from {path}")
    end = data.find("\nservice ", start + 1)
    if end < 0:
        end = len(data)
    block = data[start:end]
    if "    disabled\n" not in block:
        if block.count(class_line) != 1:
            raise SystemExit(f"Cannot locate class line for {service_name} in {path}")
        block = block.replace(class_line, class_line + "    disabled\n", 1)
    if "    restart_period 5\n" not in block:
        marker = "    disabled\n"
        if marker not in block:
            raise SystemExit(f"Disabled marker missing for {service_name}")
        block = block.replace(marker, marker + "    restart_period 5\n", 1)
    path.write_text(data[:start] + block + data[end:])


# MSM8953's mainline modem path uses QRTR + RMTFS. The YSL init fragment
# starts RMTFS explicitly after creating the writable/firmware directories.
rmtfs_rc = rmtfs_root / "rmtfs.rc"
write_once(
    rmtfs_rc,
    "write /sys/module/firmware_class/parameters/path /vendor/firmware",
    "write /sys/module/firmware_class/parameters/path /vendor/firmware_mnt",
    "YSL firmware-class path",
)
add_service_options(rmtfs_rc, "vendor.rmtfs", "    class late_start\n")


# Start RMTFS after vendor modules are loaded but before remoteproc is triggered.
device_init = Path("device/xiaomi/mi89xx-mainline/mi8953_a/init/init.mi8953_a.rc")
write_once(
    device_init,
    "    exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules --all=/vendor/etc/modules.load.normal\n    trigger start_all_remoteproc\n",
    "    exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules --all=/vendor/etc/modules.load.normal\n"
    "    exec - root -- /vendor/bin/qrtr-cfg 1\n"
    "    write /sys/class/firmware/timeout 1\n"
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


# Install the radio fragments into the actual mi8953_a device tree and wire
# them into the product/BoardConfig. Keeping these files only in this helper
# repository would make the static audit pass without adding them to a ROM build.
device_root = Path("device/xiaomi/mi89xx-mainline/mi8953_a")

def install_file(source: Path, destination: Path) -> None:
    payload = read(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.read_text() != payload:
            raise SystemExit(f"Refusing to overwrite modified device file: {destination}")
        return
    destination.write_text(payload)

for source, destination in (
    (Path("radio/ysl-radio-board.mk"), device_root / "ysl-radio-board.mk"),
    (Path("radio/ysl-radio-product.mk"), device_root / "ysl-radio-product.mk"),
    (Path("radio/uim/Android.bp"), device_root / "radio/uim/Android.bp"),
    (Path("radio/uim/msm-modem-uim-selection.rc"), device_root / "radio/uim/msm-modem-uim-selection.rc"),
    (Path("radio/uim/msm-modem-uim-selection.sh"), device_root / "radio/uim/msm-modem-uim-selection.sh"),
    (Path("radio/q6voiced/Android.bp"), device_root / "radio/q6voiced/Android.bp"),
    (Path("radio/q6voiced/q6voiced.rc"), device_root / "radio/q6voiced/q6voiced.rc"),
):
    install_file(source, destination)

board_config = device_root / "BoardConfig.mk"
board_include = "include device/xiaomi/mi89xx-mainline/mi8953_a/ysl-radio-board.mk"
board_data = read(board_config)
if board_include not in board_data:
    board_config.write_text(
        board_data.rstrip() + "\n\n# YSL Android 17 QRTR radio build configuration\n" +
        board_include + "\n"
    )

device_product = device_root / "device.mk"
product_include = "$(call inherit-product, $(TARGET_DEVICE_PATH)/ysl-radio-product.mk)"
product_data = read(device_product)
if product_include not in product_data:
    device_product.write_text(
        product_data.rstrip() + "\n\n# YSL Android 17 QRTR radio packages\n" +
        product_include + "\n"
    )

# Sanity checks after patching.
rmtfs_data = read(rmtfs_rc)
rmtfs_start = rmtfs_data.find("service vendor.rmtfs ")
if rmtfs_start < 0:
    raise SystemExit("Missing vendor.rmtfs service declaration")
rmtfs_block = rmtfs_data[rmtfs_start:]
if "    disabled\n" not in rmtfs_block or "    restart_period 5\n" not in rmtfs_block:
    raise SystemExit("RMTFS service is not disabled/retry-enabled for explicit start")
if "/vendor/firmware_mnt" not in rmtfs_data:
    raise SystemExit("YSL firmware-class path was not installed")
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

print("Patched YSL modem services: RMTFS, UIM-gated ModemManager and AIDL radio HAL")
