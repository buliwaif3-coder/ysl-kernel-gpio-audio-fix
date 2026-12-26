#!/usr/bin/env python3
from pathlib import Path

qrtr_root = Path("external/linux-msm/qrtr")
tqftp_root = Path("external/linux-msm/tqftpserv")
rmtfs_root = Path("external/linux-msm/rmtfs")
pd_root = Path("external/linux-msm/pd-mapper")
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

# Keep the mainline vendor's expected firmware-class root. The vendor init
# creates its /image child and starts the services by their existing names.
rmtfs_rc = rmtfs_root / "rmtfs.rc"
write_once(
    rmtfs_rc,
    "write /sys/module/firmware_class/parameters/path /vendor/firmware",
    "write /sys/module/firmware_class/parameters/path /data/vendor/readonly/firmware",
    "YSL firmware-class path",
)
add_service_options(rmtfs_rc, "vendor.rmtfs", "    class late_start\n")

tqftp_rc = tqftp_root / "tqftpserv.rc"
add_service_options(tqftp_rc, "vendor.tqftpserv", "    class late_start\n")

# The in-kernel PD mapper has no MSM8953 domain table. Build the userspace
# mapper and make it retry while the vendor init creates/populates firmware.
pd_bp = pd_root / "Android.bp"
write_once(
    pd_bp,
    '    name: "pd-mapper",\n',
    '    name: "pd-mapper",\n    init_rc: ["pd-mapper.rc"],\n',
    "pd-mapper init_rc property",
)
json_c = pd_root / "json.c"
write_once(
    json_c,
    '#include <lzma.h>\n',
    '',
    "remove incompatible platform liblzma header",
)
write_once(
    json_c,
    'extern int lzma_decomp(const char *file);\n\n',
    '',
    "remove XZ-only decompressor declaration",
)
write_once(
    json_c,
    '''\tif ((strlen(file) > 3) && !strcmp(&file[strlen(file)-3], ".xz"))
\t        fd = lzma_decomp(file);
\telse
\t        fd = open(file, O_RDONLY);
''',
    '\tfd = open(file, O_RDONLY);\n',
    "read plain JSON maps without incompatible XZ decoder",
)
pd_c = pd_root / "pd-mapper.c"
write_once(
    pd_c,
    '  ".jsn.xz",\n',
    '',
    "disable unsupported compressed PD map extension",
)
pd_rc = pd_root / "pd-mapper.rc"
if pd_rc.exists():
    raise SystemExit(f"Refusing to overwrite existing {pd_rc}")
pd_rc.write_text('''service vendor.pd-mapper /vendor/bin/pd-mapper
    class late_start
    user root
    group root radio
    disabled
    restart_period 5
    stdio_to_kmsg
''')

# ModemManager must be running before the AIDL radio HAL starts.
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
uim_trigger = "on property:init.svc.vendor.modem-uim-selection=stopped\\n    start vendor.modemmanager\\n"
if uim_trigger not in modem_data:
    modem_data = modem_data.rstrip() + "\\n\\n" + uim_trigger
modem_rc.write_text(modem_data)

radio_rc = mm_root / "android.hardware.radio.rc"
write_once(
    radio_rc,
    "    class main\n",
    "    class late_start\n    disabled\n    restart_period 5\n",
    "defer radio HAL until ModemManager is ready",
)
radio_data = read(radio_rc)
trigger = "on property:init.svc.vendor.modemmanager=running\n    start vendor.radio-hal\n"
if trigger not in radio_data:
    radio_rc.write_text(radio_data.rstrip() + "\n\n" + trigger)

# Sanity checks after patching.
for path, service in (
    (rmtfs_rc, "vendor.rmtfs"),
    (tqftp_rc, "vendor.tqftpserv"),
    (pd_rc, "vendor.pd-mapper"),
):
    block_start = read(path).find(f"service {service} ")
    if block_start < 0:
        raise SystemExit(f"Missing patched service {service}")
    if "    disabled\n" not in read(path)[block_start:]:
        raise SystemExit(f"{service} is not disabled for explicit vendor-init start")
    if "    restart_period 5\n" not in read(path)[block_start:]:
        raise SystemExit(f"{service} has no restart retry")

if "/data/vendor/readonly/firmware" not in read(rmtfs_rc):
    raise SystemExit("YSL firmware-class path was not installed")
if "on property:init.svc.vendor.modemmanager=running" not in read(radio_rc):
    raise SystemExit("Radio HAL start ordering was not installed")
if "on property:init.svc.vendor.modem-uim-selection=stopped" not in read(modem_rc):
    raise SystemExit("ModemManager is not gated on UIM selection completion")
if "    disabled\\n" not in read(modem_rc)[read(modem_rc).find("service vendor.modemmanager "):]:
    raise SystemExit("ModemManager is not disabled until UIM selection completes")

print("Patched YSL modem services: pd-mapper, tqftpserv, rmtfs, ModemManager and AIDL radio HAL")
