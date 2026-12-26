#!/usr/bin/env python3
import re
import xml.etree.ElementTree as ET
from pathlib import Path

def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)
    print("PASS: " + message)

manifest = ET.parse("radio/ysl-radio-manifest.xml").getroot()
projects = manifest.findall("project")
require(len(projects) == 6, "radio local manifest has six pinned source projects")
for project in projects:
    require(bool(re.fullmatch(r"[0-9a-f]{40}", project.attrib.get("revision", ""))),
            f"{project.attrib.get('path')} is pinned to a full commit")

product = Path("radio/ysl-radio-product.mk").read_text()
for package in (
    "libqrtr", "libqrtr-glib", "pd-mapper", "rmtfs", "tqftpserv",
    "android.hardware.mm-radio-service", "modem_manager.rc", "dbus-daemon",
    "libqmi-glib", "ModemManager", "libmm-glib",
):
    require(package in product, f"product fragment includes {package}")

aospext_qmi = Path("external-aospext/meson_libqmi.mk").read_text()
aospext_mm = Path("external-aospext/meson_modemmanager.mk").read_text()
for name, data in (("libqmi", aospext_qmi), ("ModemManager", aospext_mm)):
    require("-Dqrtr=true" in data and "-Dqrtr=false" not in data,
            f"{name} Meson build enables QRTR")
    require("libqrtr-glib" in data and "qrtr-glib:1.5.0" in data,
            f"{name} links the QRTR GLib transport")

modules = {
    "libqrtr": Path("external/linux-msm/qrtr/Android.bp"),
    "libqrtr-glib": Path("external/libqrtr-glib/Android.bp"),
    "pd-mapper": Path("external/linux-msm/pd-mapper/Android.bp"),
    "rmtfs": Path("external/linux-msm/rmtfs/Android.bp"),
    "tqftpserv": Path("external/linux-msm/tqftpserv/Android.bp"),
    "android.hardware.mm-radio-service": Path("hardware/mainline/mm-radio/Android.bp"),
    "modem_manager.rc": Path("hardware/mainline/mm-radio/Android.bp"),
}
for name, path in modules.items():
    data = path.read_text()
    require(f'name: "{name}"' in data, f"Soong module {name} exists in {path}")

pd_bp = Path("external/linux-msm/pd-mapper/Android.bp").read_text()
require('init_rc: ["pd-mapper.rc"]' in pd_bp, "pd-mapper installs its init service")
pd_c = Path("external/linux-msm/pd-mapper/pd-mapper.c").read_text()
json_c = Path("external/linux-msm/pd-mapper/json.c").read_text()
require('".jsn"' in pd_c and '".jsn.xz"' not in pd_c,
        "pd-mapper only enumerates plain .jsn maps on YSL")
require("lzma_decomp" not in json_c and "<lzma.h>" not in json_c and
        '"lzma_decomp.c"' not in pd_bp and '"liblzma"' not in pd_bp,
        "pd-mapper avoids incompatible Android 7-Zip liblzma ABI")
pd_rc = Path("external/linux-msm/pd-mapper/pd-mapper.rc").read_text()
require("service vendor.pd-mapper /vendor/bin/pd-mapper" in pd_rc and
        "restart_period 5" in pd_rc, "pd-mapper service retries after early boot race")

rmtfs_rc = Path("external/linux-msm/rmtfs/rmtfs.rc").read_text()
require("/data/vendor/readonly/firmware" in rmtfs_rc,
        "rmtfs sets the mainline firmware-class root")
require("service vendor.rmtfs" in rmtfs_rc and "restart_period 5" in rmtfs_rc,
        "rmtfs service is declared and retry-enabled")

tqftp_rc = Path("external/linux-msm/tqftpserv/tqftpserv.rc").read_text()
require("service vendor.tqftpserv" in tqftp_rc and "restart_period 5" in tqftp_rc,
        "tqftpserv service is declared and retry-enabled")

mm_root = Path("hardware/mainline/mm-radio")
radio_rc = (mm_root / "android.hardware.radio.rc").read_text()
modem_rc = (mm_root / "modem_manager.rc").read_text()
require("on property:init.svc.vendor.modemmanager=running" in radio_rc,
        "AIDL radio HAL waits for ModemManager")
require("restart_period 5" in modem_rc,
        "ModemManager retries if it exits during modem bring-up")

report = [
    "YSL mainline QRTR radio integration preflight",
    "STATUS=PATCHED_AND_STATICALLY_VERIFIED_NOT_BUILT_OR_DEVICE_TESTED",
    "This check validates pinned sources, Soong module names, AOSPExt QRTR flags, and init ordering.",
    "It does not build the complete Android vendor image or prove radio operation.",
]
Path("YSL-radio-integration-preflight.txt").write_text("\n".join(report) + "\n")
print("\n".join(report))
