#!/usr/bin/env python3
import shutil
from pathlib import Path

repo_root = Path(".")
device_root = Path("device/xiaomi/mi89xx-mainline/mi8953_a")
qcom_common_root = Path("device/mainline/qcom-common")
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


def insert_after_once(path: Path, marker: str, addition: str, label: str) -> None:
    data = read(path)
    if addition in data:
        return
    if data.count(marker) != 1:
        raise SystemExit(f"{label}: expected one insertion point in {path}")
    path.write_text(data.replace(marker, marker + addition, 1))


def insert_before_once(path: Path, marker: str, addition: str, label: str) -> None:
    data = read(path)
    if addition in data:
        return
    if data.count(marker) != 1:
        raise SystemExit(f"{label}: expected one insertion point in {path}")
    path.write_text(data.replace(marker, addition + marker, 1))


# Install the radio fragments into the real MSM8953 device tree and wire them
# into its normal BoardConfig/product build.
shutil.copy2(repo_root / "radio/ysl-radio-board.mk", device_root / "ysl-radio-board.mk")
shutil.copy2(repo_root / "radio/ysl-radio-product.mk", device_root / "ysl-radio-product.mk")
for folder in ("uim", "q6voiced"):
    shutil.copytree(
        repo_root / "radio" / folder,
        device_root / "radio" / folder,
        dirs_exist_ok=True,
    )

board_config = device_root / "BoardConfig.mk"
insert_after_once(
    board_config,
    "include device/xiaomi/mi89xx-mainline/BoardConfig.mk\n",
    "include $(DEVICE_PATH)/mi8953_a/ysl-radio-board.mk\n",
    "include YSL AOSPExt BoardConfig fragment",
)

device_mk = device_root / "device.mk"
insert_after_once(
    device_mk,
    "$(call inherit-product, device/xiaomi/mi89xx-mainline/device.mk)\n",
    "$(call inherit-product, $(TARGET_DEVICE_PATH)/ysl-radio-product.mk)\n",
    "include YSL radio product packages",
)


# The legacy Xiaomi YSL init explicitly publishes EFS partitions from the
# SDHCI by-name tree. Add them before the post-fs action triggers remoteproc.
device_init = device_root / "init/init.mi8953_a.rc"
efs_symlink_action = (
    "on post-fs && property:ro.boot.bootdevice=7864900.sdhci\n"
    "    wait /dev/block/platform/soc/7824900.sdhci/by-name/modem 10\n"
    "    symlink /dev/block/platform/soc/7824900.sdhci/by-name/modemst1 /dev/block/bootdevice/by-name/modemst1\n"
    "    symlink /dev/block/platform/soc/7824900.sdhci/by-name/modemst2 /dev/block/bootdevice/by-name/modemst2\n"
    "    symlink /dev/block/platform/soc/7824900.sdhci/by-name/fsc /dev/block/bootdevice/by-name/fsc\n"
    "    symlink /dev/block/platform/soc/7824900.sdhci/by-name/fsg /dev/block/bootdevice/by-name/fsg\n"
)
insert_before_once(
    device_init,
    "on post-fs\n",
    efs_symlink_action,
    "create YSL EFS by-name links before remoteproc",
)


# Set the firmware-class path before any remoteproc firmware request.
rmtfs_rc = qcom_common_root / "init/rmtfs.rc"
rmtfs_data = read(rmtfs_rc)
firmware_action = (
    "on early-init\n"
    "    write /sys/module/firmware_class/parameters/path /vendor/firmware_mnt\n"
)
if firmware_action not in rmtfs_data:
    if "/sys/module/firmware_class/parameters/path" in rmtfs_data:
        raise SystemExit("qcom-common RMTFS rc already has a different firmware-class path")
    rmtfs_rc.write_text(firmware_action + "\n" + rmtfs_data)


# qcom-common starts modem services after start_all_remoteproc. Keep that
# ordering, but for YSL start only rmnet + QRTR + RMTFS (not PDR/TFTP/MM).
mainline_rc = qcom_common_root / "init/init.mainline.qcom.rc"
generic_start = "    start vendor.modemmanager\n"
ysl_start = (
    "\n"
    "on start_modem_services && property:vendor.qcom.soc.enable_modem_services=0\n"
    "    exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules rmnet.ko\n"
    "    exec - root -- /vendor/bin/qrtr-cfg 1\n"
    "    start vendor.rmtfs\n"
)
insert_after_once(
    mainline_rc,
    generic_start,
    ysl_start,
    "add MSM8953 YSL-only modem service action",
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


# The upstream HAL keeps its free frontends in a HashMap. With one modem,
# iteration order is randomized, so it can bind the only modem to slot2 even
# though this YSL target declares only slot1 in VINTF. Use BTreeMap so slot1
# is always selected first.
manager_rs = mm_root / "src/radio_hal_manager.rs"
manager_data = read(manager_rs)
for old, new, label in (
    ("collections::HashMap,", "collections::BTreeMap,", "ordered frontend map import"),
    ("Mutex<HashMap<String /*slot*/, FrontendBinding>>", "Mutex<BTreeMap<String /*slot*/, FrontendBinding>>", "ordered frontend map type"),
    ("frontends: Mutex::new(HashMap::new())", "frontends: Mutex::new(BTreeMap::new())", "ordered frontend map initializer"),
):
    if new not in manager_data:
        if manager_data.count(old) != 1:
            raise SystemExit(f"{label}: expected one exact match in {manager_rs}")
        manager_data = manager_data.replace(old, new, 1)
if "HashMap" in manager_data or manager_data.count("BTreeMap") != 3:
    raise SystemExit("mm-radio frontend slots are not deterministically ordered")
manager_rs.write_text(manager_data)

# Make modem-to-slot binding transactional. Build the D-Bus proxy before
# reserving a slot, then roll back all six AIDL frontends if any bind fails.
old_binding = """            let frontends = rhm.frontends.lock().map_err(|_| Error::poisoned())?;
            /* Search for free slot */
            let slot = frontends.iter().find(|(_, feb)| feb.modem_path.borrow().is_none());

            let (slot, feb) =
                slot.ok_or(Error::new(format!("No free slot for modem: {path}").as_str()))?;

            feb.modem_path.swap(&RefCell::new(Some(path.to_string())));

            let modem_proxy = {
                let builder = ModemProxy::builder(connection);
                block_on(builder.path(path.to_string()).build())?
            };

            RadioDataShared::bind(&feb.radio_data_shared, &modem_proxy)?;
            RadioMessagingShared::bind(&feb.radio_messaging_shared, &modem_proxy)?;
            RadioModemShared::bind(&feb.radio_modem_shared, &modem_proxy)?;
            RadioNetworkShared::bind(&feb.radio_network_shared, &modem_proxy)?;
            RadioSimShared::bind(&feb.radio_sim_shared, &modem_proxy)?;
            RadioVoiceShared::bind(&feb.radio_voice_shared, &modem_proxy)?;
            info!("Modem \"{}\" bound to slot \"{}\"", path, slot);
            Ok(())
"""
new_binding = """            // Resolve the D-Bus proxy before reserving a frontend slot.
            // A transient proxy-build failure must not strand slot1 as occupied.
            let modem_proxy = {
                let builder = ModemProxy::builder(connection);
                block_on(builder.path(path.to_string()).build())?
            };

            let frontends = rhm.frontends.lock().map_err(|_| Error::poisoned())?;
            /* Search for free slot */
            let slot = frontends.iter().find(|(_, feb)| feb.modem_path.borrow().is_none());

            let (slot, feb) =
                slot.ok_or(Error::new(format!("No free slot for modem: {path}").as_str()))?;

            feb.modem_path.swap(&RefCell::new(Some(path.to_string())));

            let bind_result: Result<(), Error> = (|| {
                RadioDataShared::bind(&feb.radio_data_shared, &modem_proxy)?;
                RadioMessagingShared::bind(&feb.radio_messaging_shared, &modem_proxy)?;
                RadioModemShared::bind(&feb.radio_modem_shared, &modem_proxy)?;
                RadioNetworkShared::bind(&feb.radio_network_shared, &modem_proxy)?;
                RadioSimShared::bind(&feb.radio_sim_shared, &modem_proxy)?;
                RadioVoiceShared::bind(&feb.radio_voice_shared, &modem_proxy)?;
                Ok(())
            })();

            if let Err(error) = bind_result {
                let _ = RadioDataShared::unbind(&feb.radio_data_shared);
                let _ = RadioMessagingShared::unbind(&feb.radio_messaging_shared);
                let _ = RadioModemShared::unbind(&feb.radio_modem_shared);
                let _ = RadioNetworkShared::unbind(&feb.radio_network_shared);
                let _ = RadioSimShared::unbind(&feb.radio_sim_shared);
                let _ = RadioVoiceShared::unbind(&feb.radio_voice_shared);
                feb.modem_path.swap(&RefCell::new(None));
                return Err(error);
            }

            info!("Modem \"{}\" bound to slot \"{}\"", path, slot);
            Ok(())
"""
old_binding = old_binding.rstrip("\\n")
new_binding = new_binding.rstrip("\\n")
if old_binding not in manager_data:
    if new_binding not in manager_data:
        raise SystemExit("Expected original or already-patched mm-radio binding block exactly")
else:
    manager_data = manager_data.replace(old_binding, new_binding, 1)
manager_rs.write_text(manager_data)

voice_rs = mm_root / "src/radio/radio_voice.rs"
write_once(
    voice_rs,
    "        shared.voice_proxy = None;\n        Ok(())",
    "        shared.voice_proxy = None;\n        shared.calls.clear();\n        Ok(())",
    "clear stale calls when a modem frontend is unbound",
)


# This target exposes one physical modem through slot1. Upstream main.rs
# registers slot1 and slot2 by default, but slot2 is absent from this target's
# VINTF and init interface declarations. Register only the declared instance.
radio_main = mm_root / "src/main.rs"
write_once(
    radio_main,
    "const MAX_SLOT: usize = 3;",
    "const MAX_SLOT: usize = 2;",
    "limit YSL AIDL radio HAL to its declared slot1 instance",
)


# Sanity checks after patching.
rmtfs_data = read(rmtfs_rc)
if firmware_action not in rmtfs_data:
    raise SystemExit("YSL firmware-class path was not installed")
device_init_data = read(device_init)
for partition in ("modemst1", "modemst2", "fsc", "fsg"):
    if f"/by-name/{partition} /dev/block/bootdevice/by-name/{partition}" not in device_init_data:
        raise SystemExit(f"YSL EFS symlink missing for {partition}")
if device_init_data.find("on post-fs && property:ro.boot.bootdevice=7864900.sdhci") > device_init_data.find("on post-fs\n"):
    raise SystemExit("YSL EFS symlinks must be declared before remoteproc post-fs action")
if "service vendor.rmtfs /vendor/bin/rmtfs -o /dev/block/by-name -P -r -s" not in rmtfs_data:
    raise SystemExit("qcom-common RMTFS command must retain read-only EFS and remoteproc sync")
if "    disabled\n" not in rmtfs_data[rmtfs_data.find("service vendor.rmtfs "):]:
    raise SystemExit("qcom-common RMTFS service must remain disabled for explicit start")

mainline_data = read(mainline_rc)
if "on start_modem_services && property:vendor.qcom.soc.enable_modem_services=0" not in mainline_data:
    raise SystemExit("YSL modem service action was not installed")
ysl_action = mainline_data.split(
    "on start_modem_services && property:vendor.qcom.soc.enable_modem_services=0", 1
)[1].split("\non ", 1)[0]
for required in ("exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules rmnet.ko", "exec - root -- /vendor/bin/qrtr-cfg 1", "start vendor.rmtfs"):
    if required not in ysl_action:
        raise SystemExit(f"YSL modem service action is missing: {required}")
if "start vendor.pd-mapper" in ysl_action or "start vendor.tqftpserv" in ysl_action:
    raise SystemExit("YSL modem action must not start generic PDR/TFTP services")

if "include $(DEVICE_PATH)/mi8953_a/ysl-radio-board.mk" not in read(board_config):
    raise SystemExit("YSL BoardConfig fragment was not included")
if "$(call inherit-product, $(TARGET_DEVICE_PATH)/ysl-radio-product.mk)" not in read(device_mk):
    raise SystemExit("YSL radio product fragment was not included")
if not (device_root / "radio/uim/msm-modem-uim-selection.sh").is_file():
    raise SystemExit("YSL UIM helper was not copied into the device tree")
if not (device_root / "radio/q6voiced/q6voiced.rc").is_file():
    raise SystemExit("YSL q6voiced init rc was not copied into the device tree")

if "on property:init.svc.vendor.modem-uim-selection=stopped" not in read(modem_rc):
    raise SystemExit("ModemManager is not gated on UIM selection completion")
if "    disabled\n" not in read(modem_rc)[read(modem_rc).find("service vendor.modemmanager "):]:
    raise SystemExit("ModemManager is not disabled until UIM selection completes")
if "on property:init.svc.vendor.modemmanager=running" not in read(radio_rc):
    raise SystemExit("Radio HAL start ordering was not installed")

print("Patched qcom-common firmware path and MSM8953 YSL modem action, device fragments, UIM-gated ModemManager and AIDL radio HAL")
