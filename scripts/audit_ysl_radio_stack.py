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
require(len(projects) == 7, "radio local manifest has seven pinned source projects")
for project in projects:
    require(bool(re.fullmatch(r"[0-9a-f]{40}", project.attrib.get("revision", ""))),
            f"{project.attrib.get('path')} is pinned to a full commit")

product = Path("radio/ysl-radio-product.mk").read_text()
for package in (
    "libqrtr", "libqrtr-glib", "libtinyalsa", "q6voiced", "q6voiced.rc",
    "msm-modem-uim-selection", "msm-modem-uim-selection.rc",
    "pd-mapper", "rmtfs", "tqftpserv",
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


uim_root = Path("radio/uim")
uim_bp = (uim_root / "Android.bp").read_text()
uim_rc = (uim_root / "msm-modem-uim-selection.rc").read_text()
uim_sh = (uim_root / "msm-modem-uim-selection.sh").read_text()
require('name: "msm-modem-uim-selection"' in uim_bp and
        'name: "msm-modem-uim-selection.rc"' in uim_bp,
        "UIM selection binary and init rc are packaged for vendor")
require("qrtr://0" in uim_sh and "--uim-get-card-status" in uim_sh and
        "--uim-change-provisioning-session" in uim_sh,
        "UIM helper probes the QRTR modem and selects the USIM application")
require("init.svc.vendor.rmtfs=running" in uim_rc,
        "UIM selection starts after RMTFS is available")
require("on property:init.svc.vendor.modem-uim-selection=stopped" in modem_rc and
        "    disabled" in modem_rc[modem_rc.find("service vendor.modemmanager "):],
        "ModemManager waits until the UIM selection helper completes")
report = [
    "YSL mainline QRTR radio integration preflight",
    "STATUS=PATCHED_AND_STATICALLY_VERIFIED_NOT_BUILT_OR_DEVICE_TESTED",
    "This check validates pinned sources, Soong module names, AOSPExt QRTR flags, and init ordering.",
    "It does not build the complete Android vendor image or prove radio operation.",
]
Path("YSL-radio-integration-preflight.txt").write_text("\n".join(report) + "\n")

q6voiced_mk = Path("external-aospext/meson_q6voiced.mk").read_text()
q6voiced_source = Path("external/q6voiced")
q6voiced_meson = (q6voiced_source / "meson.build").read_text()
q6voiced_c = (q6voiced_source / "src/q6voiced.c").read_text()
q6voiced_rc = Path("radio/q6voiced/q6voiced.rc").read_text()
q6voiced_bp = Path("radio/q6voiced/Android.bp").read_text()
aospext_android_mk = Path("external-aospext/Android.mk").read_text()
require("meson_q6voiced.mk" in aospext_android_mk,
        "AOSPExt includes the q6voiced Meson recipe")
require(r"\\ninclude $(LOCAL_PATH)/meson_q6voiced.mk" not in aospext_android_mk,
        "AOSPExt q6voiced include uses a real Makefile line break")
require("libdbus-1 libtinyalsa" in q6voiced_mk and
        "dbus-1 tinyalsa" in q6voiced_mk,
        "q6voiced Meson recipe links D-Bus and tinyalsa")
require("dependency('dbus-1')" in q6voiced_meson and
        "dependency('tinyalsa')" in q6voiced_meson and
        "src/q6voiced.c" in q6voiced_meson,
        "q6voiced Meson source builds the pinned ModemManager-aware daemon")
require("org.freedesktop.ModemManager1.Call" in q6voiced_c and
        "pcm_open" in q6voiced_c,
        "q6voiced reacts to ModemManager calls and opens Q6 voice PCM")
require('name: "q6voiced.rc"' in q6voiced_bp,
        "q6voiced init rc is installed in vendor/etc/init")
require("/vendor/bin/q6voiced hw:0,4" in q6voiced_rc and
        "DBUS_SYSTEM_BUS_ADDRESS unix:path=/data/vendor/dbus/system_bus_socket" in q6voiced_rc and
        "init.svc.vendor.dbus-daemon=running" in q6voiced_rc,
        "q6voiced waits for D-Bus and uses MSM8953 voice PCM 0,4")
print("\n".join(report))
