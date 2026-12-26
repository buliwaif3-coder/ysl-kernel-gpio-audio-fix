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
require(len(projects) == 3, "radio local manifest has three pinned extra source projects")
for project in projects:
    require(bool(re.fullmatch(r"[0-9a-f]{40}", project.attrib.get("revision", ""))),
            f"{project.attrib.get('path')} is pinned to a full commit")

product = Path("radio/ysl-radio-product.mk").read_text()

device_root = Path("device/xiaomi/mi89xx-mainline/mi8953_a")
shared_device_root = Path("device/xiaomi/mi89xx-mainline")
products = (shared_device_root / "AndroidProducts.mk").read_text()
lineage_product = (device_root / "lineage_mi8953_a.mk").read_text()
target_device = (device_root / "device.mk").read_text()
target_board = (device_root / "BoardConfig.mk").read_text()
require("lineage_mi8953_a:$(LOCAL_DIR)/mi8953_a/lineage_mi8953_a.mk" in products,
        "Lineage 24 lunch product lineage_mi8953_a is declared")
require("PRODUCT_NAME := lineage_mi8953_a" in lineage_product and
        "PRODUCT_DEVICE := mi8953_a" in lineage_product and
        "full_base_telephony.mk" in lineage_product,
        "Lineage product is a phone target with telephony enabled")
require("TARGET_RADIO_HAL := mm-radio" in target_device,
        "mi8953_a selects the mm-radio HAL implementation")
require("kernel/mainline/msm8953-mainline" in target_board and
        "qcom/msm8953-xiaomi-ysl" in target_board,
        "mi8953_a target uses the MSM8953 mainline kernel and includes YSL DTB")
board_config = (device_root / "BoardConfig.mk").read_text()
device_product = (device_root / "device.mk").read_text()
require("include $(DEVICE_PATH)/mi8953_a/ysl-radio-board.mk" in board_config,
        "mi8953_a BoardConfig includes the YSL radio build fragment")
require("$(call inherit-product, $(TARGET_DEVICE_PATH)/ysl-radio-product.mk)" in device_product,
        "mi8953_a device product inherits the YSL radio package fragment")
for relpath in (
    "ysl-radio-board.mk",
    "ysl-radio-product.mk",
    "radio/uim/Android.bp",
    "radio/uim/msm-modem-uim-selection.rc",
    "radio/uim/msm-modem-uim-selection.sh",
    "radio/q6voiced/Android.bp",
    "radio/q6voiced/q6voiced.rc",
):
    require((device_root / relpath).is_file(),
            f"YSL radio build input is installed in device tree: {relpath}")
for package in (
    "libqrtr-glib", "libtinyalsa", "q6voiced", "q6voiced.rc",
    "msm-modem-uim-selection", "msm-modem-uim-selection.rc",
    "android.hardware.mm-radio-service", "modem_manager.rc", "dbus-daemon",
    "libqmi-glib", "qmicli-ysl", "ModemManager", "libmm-glib",
):
    require(package in product, f"product fragment includes {package}")

aospext_qmi = Path("glodroid/vendor/aospext/meson_libqmi.mk").read_text()
aospext_mm = Path("glodroid/vendor/aospext/meson_modemmanager.mk").read_text()
for name, data in (("libqmi", aospext_qmi), ("ModemManager", aospext_mm)):
    require("MESON_GEN_PKGCONFIGS :=" in data,
            f"{name} uses the pinned AOSPExt pkg-config variable")
    require("AOSPEXT_GEN_PKGCONFIGS" not in data,
            f"{name} does not use the unsupported pkg-config variable")
    require("meson_cross.mk" in data,
            f"{name} uses the pinned AOSPExt Meson cross-build pipeline")
    require("-Dqrtr=true" in data and "-Dqrtr=false" not in data,
            f"{name} Meson build enables QRTR")
    require("libqrtr-glib" in data and "qrtr-glib:1.5.0" in data,
            f"{name} links the QRTR GLib transport")
require("TMP_OUT_BIN := qmi-firmware-update qmi-network" in aospext_qmi and
        "bin:qmicli::qmicli-ysl:" in aospext_qmi,
        "QRTR-enabled qmicli is installed under collision-free qmicli-ysl name")
uim_script = Path("radio/uim/msm-modem-uim-selection.sh").read_text()
require("/vendor/bin/qmicli-ysl" in uim_script,
        "UIM helper uses the QRTR-enabled YSL qmicli binary")

q6voiced_recipe = Path("glodroid/vendor/aospext/meson_q6voiced.mk").read_text()
q6voiced_meson = Path("external/q6voiced/meson.build").read_text()
aospext_android_mk = Path("glodroid/vendor/aospext/Android.mk").read_text()
require("include $(LOCAL_PATH)/meson_q6voiced.mk" in aospext_android_mk,
        "pinned AOSPExt Android.mk includes the q6voiced recipe")
for token in (
    "AOSPEXT_PROJECT_NAME := Q6VOICED",
    "BOARD_BUILD_AOSPEXT_Q6VOICED",
    "LOCAL_SHARED_LIBRARIES := libc libdbus-1 libtinyalsa",
    "MESON_GEN_PKGCONFIGS := dbus-1 tinyalsa",
    "bin:q6voiced::q6voiced:",
    "include $(LOCAL_PATH)/meson_cross.mk",
    "include $(LOCAL_PATH)/aospext_gen_targets.mk",
):
    require(token in q6voiced_recipe, f"q6voiced AOSPExt recipe contains {token}")
for token in (
    "project('q6voiced', 'c'",
    "dependency('dbus-1')",
    "dependency('tinyalsa')",
    "'src/q6voiced.c'",
    "dependencies: [dbus_dep, tinyalsa_dep]",
):
    require(token in q6voiced_meson, f"q6voiced Meson project contains {token}")
q6board = Path("radio/ysl-radio-board.mk").read_text()
require("BOARD_BUILD_AOSPEXT_Q6VOICED := true" in q6board and
        "BOARD_Q6VOICED_SRC_DIR := external/q6voiced" in q6board,
        "YSL BoardConfig enables q6voiced and points to its pinned source")

# Audit the actual pinned AOSPExt cross-build contract. The generated .pc
# files are intentionally metadata-only: AOSP supplies headers and linker
# inputs through LOCAL_SHARED_LIBRARIES and the aospext_cc wrapper.
aospext_root = Path("glodroid/vendor/aospext")
meson_cross = (aospext_root / "meson_cross.mk").read_text()
aospext_flags = (aospext_root / "aospext_get_buildflags.mk").read_text()
aospext_cross_cfg = (aospext_root / "tools/meson_aosp_cross.cfg").read_text()
aospext_cc = (aospext_root / "tools/aospext_cc").read_text()
aospext_dbus = (aospext_root / "meson_dbus.mk").read_text()
tinyalsa_bp = Path("external/tinyalsa/Android.bp").read_text()
require("MESON_GEN_PKGCONFIGS := dbus-1 tinyalsa" in q6voiced_recipe and
        "LOCAL_SHARED_LIBRARIES := libc libdbus-1 libtinyalsa" in q6voiced_recipe,
        "q6voiced dependencies are declared in AOSP modules and matching Meson pkg-config names")
require("pkg_config_libdir = base_dir + '/gen'" in aospext_cross_cfg and
        "create-pkgconfig" in meson_cross and
        "MESON_GEN_PKGCONFIGS:=$(MESON_GEN_PKGCONFIGS)" in meson_cross,
        "AOSPExt generates metadata-only pkg-config stubs in the isolated Meson cross sysroot")
require("system = 'android'" in aospext_cross_cfg and
        "cpu_family = '$(MESON_CPU_FAMILY)'" in aospext_cross_cfg and
        "subst arm64,aarch64" in meson_cross,
        "AOSPExt Meson cross-file targets Android and maps arm64 to aarch64")
require("aospext_cc" in aospext_cross_cfg and
        "c_ld = 'lld'" in aospext_cross_cfg and
        "PRIVATE_ALL_SHARED_LIBRARIES := $(built_shared_libraries)" in aospext_flags and
        "$(PRIVATE_ALL_SHARED_LIBRARIES)" in aospext_flags and
        "LINK_ARGS" in aospext_cc,
        "AOSPExt routes compilation through AOSP clang and injects resolved shared-library link inputs")
require('name: "libtinyalsa"' in tinyalsa_bp and
        "vendor_available: true" in tinyalsa_bp and
        'export_include_dirs: ["include"]' in tinyalsa_bp and
        all(source in tinyalsa_bp for source in (
            "mixer.c", "mixer_hw.c", "mixer_plugin.c", "pcm.c",
            "pcm_hw.c", "pcm_plugin.c", "snd_utils.c",
        )),
        "pinned TinyALSA exports vendor headers and the libtinyalsa module required by q6voiced")
require("libdbus-1" in aospext_dbus and
        "LOCAL_SHARED_LIBRARIES :=" in aospext_dbus and
        "include $(LOCAL_PATH)/meson_cross.mk" in aospext_dbus,
        "pinned AOSPExt builds D-Bus as a vendor library for q6voiced")
require("LOCAL_MULTILIB := first" in q6voiced_recipe and
        "LOCAL_VENDOR_MODULE := true" in (aospext_root / "aospext_gen_targets.mk").read_text(),
        "q6voiced AOSPExt output is a first-architecture vendor executable")

modules = {
    "libqrtr": Path("hardware/mainline/qcom/qrtr/Android.bp"),
    "libqrtr-glib": Path("external/libqrtr-glib/Android.bp"),
    "rmtfs": Path("hardware/mainline/qcom/rmtfs/Android.bp"),
    "android.hardware.mm-radio-service": Path("hardware/mainline/mm-radio/Android.bp"),
    "modem_manager.rc": Path("hardware/mainline/mm-radio/Android.bp"),
}
for name, path in modules.items():
    data = path.read_text()
    require(f'name: "{name}"' in data, f"Soong module {name} exists in {path}")

rmtfs_rc = Path("device/mainline/qcom-common/init/rmtfs.rc").read_text()
require("write /sys/module/firmware_class/parameters/path /vendor/firmware_mnt" in rmtfs_rc,
        "rmtfs sets the mainline firmware-class root")
fstab = Path("device/xiaomi/mi89xx-mainline/mi8953_a/fstab/fstab.mi8953_a").read_text()
require("/dev/block/by-name/modem /vendor/firmware_mnt vfat ro" in fstab,
        "MSM8953 fstab mounts the modem partition read-only at firmware_mnt")
device_init = Path("device/xiaomi/mi89xx-mainline/mi8953_a/init/init.mi8953_a.rc").read_text()
for partition in ("modemst1", "modemst2", "fsc", "fsg"):
    require(f"/by-name/{partition} /dev/block/bootdevice/by-name/{partition}" in device_init,
            f"YSL init publishes EFS partition {partition} before remoteproc")
require(device_init.find("on post-fs && property:ro.boot.bootdevice=7864900.sdhci") <
        device_init.find("on post-fs\n"),
        "YSL EFS symlinks are declared before the remoteproc post-fs action")
module_list = Path("device/xiaomi/mi89xx-mainline/mi8953_a/modprobe/mainline/modules.load.normal").read_text().splitlines()
for module in ("qrtr_smd", "qrtr", "qmi_helpers", "qcom_q6v5_mss", "rmtfs_mem"):
    require(module in module_list, f"YSL normal module list includes {module}")
require("modules.load.normal" in device_init and "trigger start_all_remoteproc" in device_init,
        "YSL init loads the radio modules before the remoteproc event")
require("service vendor.rmtfs /vendor/bin/rmtfs -o /dev/block/by-name -P -r -s" in rmtfs_rc,
        "qcom-common RMTFS uses read-only EFS and remoteproc synchronization")
require("    disabled" in rmtfs_rc,
        "qcom-common RMTFS remains disabled for the YSL-only post-remoteproc start")

mainline_rc = Path("device/mainline/qcom-common/init/init.mainline.qcom.rc").read_text()
require("symlink /dev/block/by-name /dev/block/bootdevice/by-name" in mainline_rc,
        "qcom-common bootdevice alias exposes YSL EFS links under /dev/block/by-name")
require("on start_modem_services && property:vendor.qcom.soc.enable_modem_services=0" in mainline_rc,
        "YSL-only modem action runs after the common remoteproc sequence")
ysl_action = mainline_rc.split(
    "on start_modem_services && property:vendor.qcom.soc.enable_modem_services=0", 1
)[1].split("\non ", 1)[0]
require("exec u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -s -d /vendor/lib/modules rmnet.ko" in ysl_action and
        "exec - root -- /vendor/bin/qrtr-cfg 1" in ysl_action and
        "start vendor.rmtfs" in ysl_action,
        "YSL action loads rmnet with the upstream SELinux domain/module path, configures QRTR and starts RMTFS")
require("start vendor.pd-mapper" not in ysl_action and
        "start vendor.tqftpserv" not in ysl_action,
        "YSL action skips generic PDR/TFTP services")
require("ro.vendor.qcom.soc.enable_modem_services=0" in product and
        "vendor.qcom.soc.enable_modem_services=0" in product,
        "generic qcom-common modem start triggers are disabled for MSM8953")
soc_product = Path("device/mainline/qcom-common/soc/msm8953/product.mk").read_text()
require("rmtfs" in soc_product and "rmtfs.rc" in soc_product and "qrtr-cfg" in soc_product,
        "base MSM8953 product supplies qcom-common QRTR and RMTFS packages")
common_product = Path("device/mainline/qcom-common/mainline_qcom-common.mk").read_text()
radio_product = Path("device/mainline/qcom-common/optional/radio-hal_mm-radio/product.mk").read_text()
require("qmi-network" in common_product and "qmicli.vendor" in common_product and
        "qmi-proxy.vendor" in radio_product,
        "base qcom-common supplies qmicli, qmi-network and qmi-proxy vendor modules")

mm_root = Path("hardware/mainline/mm-radio")
radio_rc = (mm_root / "android.hardware.radio.rc").read_text()
modem_rc = (mm_root / "modem_manager.rc").read_text()
require("on property:init.svc.vendor.modemmanager=running" in radio_rc,
        "AIDL radio HAL waits for ModemManager")
require("restart_period 5" in modem_rc,
        "ModemManager retries if it exits during modem bring-up")

manager_rs = (mm_root / "src/radio_hal_manager.rs").read_text()
require("collections::BTreeMap" in manager_rs and
        "Mutex<BTreeMap<String /*slot*/, FrontendBinding>>" in manager_rs and
        "frontends: Mutex::new(BTreeMap::new())" in manager_rs and
        "HashMap" not in manager_rs,
        "mm-radio binds the first modem deterministically to slot1 before any later slot")
require(manager_rs.find("ModemProxy::builder(connection)") <
        manager_rs.find("let frontends = rhm.frontends.lock()") and
        "let bind_result: Result<(), Error> = (|| {" in manager_rs and
        all(f"let _ = Radio{name}Shared::unbind" in manager_rs for name in (
            "Data", "Messaging", "Modem", "Network", "Sim", "Voice"
        )) and
        "feb.modem_path.swap(&RefCell::new(None));" in manager_rs and
        "return Err(error);" in manager_rs,
        "mm-radio resolves D-Bus before slot reservation and rolls back every partial AIDL bind on failure")
voice_rs = (mm_root / "src/radio/radio_voice.rs").read_text()
require("shared.voice_proxy = None;" in voice_rs and
        "shared.calls.clear();" in voice_rs,
        "mm-radio drops stale call objects when a modem is unbound or a partial bind is rolled back")
for frontend in ("data", "messaging", "modem", "network", "sim", "voice"):
    frontend_rs = (mm_root / "src/radio" / f"radio_{frontend}.rs").read_text()
    unbind_body = frontend_rs.split("fn unbind(", 1)[1].split("\\n    }", 1)[0]
    require("modem_bound = false" in unbind_body and "modem_proxy = None" in unbind_body,
            f"mm-radio {frontend} unbind clears its modem binding state")
require('IRadioSim/slot1' in radio_rc and
        'IRadioVoice/slot1' in radio_rc and
        'IRadioSim/slot1' in (mm_root / "android.hardware.radio.xml").read_text(),
        "YSL's first modem slot is consistently declared in init and VINTF")

radio_main = (mm_root / "src/main.rs").read_text()
radio_vintf = (mm_root / "android.hardware.radio.xml").read_text()
radio_interfaces = (
    "IRadioData/slot1", "IRadioMessaging/slot1", "IRadioModem/slot1",
    "IRadioNetwork/slot1", "IRadioSim/slot1", "IRadioVoice/slot1",
)
require("const MAX_SLOT: usize = 2;" in radio_main,
        "YSL registers exactly one logical modem frontend (slot1)")
require(all(name in radio_rc and name in radio_vintf for name in radio_interfaces) and
        "slot2" not in radio_rc and "slot2" not in radio_vintf,
        "every registered YSL AIDL instance is declared consistently in init and VINTF")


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
require('QMICLI="/vendor/bin/qmicli-ysl"' in uim_sh and
        "qmi --uim-noop" in uim_sh and
        "grep \"Card state: 'present'\" -m1 -B1" in uim_sh and
        'grep "usim (2)" -m1 -A3' in uim_sh and
        "activate=no,session-type=primary-gw-provisioning" in uim_sh,
        "UIM helper follows the MSM8953 reference probe, session reset and first-present-USIM selection flow")
require((device_root / "radio/uim/msm-modem-uim-selection.sh").read_text() == uim_sh,
        "installed UIM helper matches the audited source")
require("init.svc.vendor.rmtfs=running" in uim_rc,
        "UIM selection starts after RMTFS is available")
require("on property:init.svc.vendor.modem-uim-selection=stopped" in modem_rc and
        "    disabled" in modem_rc[modem_rc.find("service vendor.modemmanager "):],
        "ModemManager waits until the UIM selection helper completes")
report = [
    "YSL mainline QRTR radio integration preflight",
    "STATUS=PATCHED_AND_STATICALLY_VERIFIED_NOT_BUILT_OR_DEVICE_TESTED",
    "This check validates pinned sources, Soong module names, AOSPExt QRTR flags, MSM8953 RMTFS-only init, UIM and call-audio ordering.",
    "It does not build the complete Android vendor image or prove radio operation.",
]
Path("YSL-radio-integration-preflight.txt").write_text("\n".join(report) + "\n")

q6voiced_mk = Path("glodroid/vendor/aospext/meson_q6voiced.mk").read_text()
q6voiced_source = Path("external/q6voiced")
q6voiced_meson = (q6voiced_source / "meson.build").read_text()
q6voiced_c = (q6voiced_source / "src/q6voiced.c").read_text()
q6voiced_rc = Path("radio/q6voiced/q6voiced.rc").read_text()
q6voiced_bp = Path("radio/q6voiced/Android.bp").read_text()
aospext_android_mk = Path("glodroid/vendor/aospext/Android.mk").read_text()
require("meson_q6voiced.mk" in aospext_android_mk,
        "AOSPExt includes the q6voiced Meson recipe")
require(r"\ninclude $(LOCAL_PATH)/meson_q6voiced.mk" not in aospext_android_mk,
        "AOSPExt q6voiced include uses a real Makefile line break")
require("MESON_GEN_PKGCONFIGS := dbus-1 tinyalsa" in q6voiced_mk and
        "meson_cross.mk" in q6voiced_mk and
        "aospext_cross_compile.mk" not in q6voiced_mk,
        "q6voiced uses the real AOSPExt Meson cross-build pipeline")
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
require("DBUS_TYPE_INT32, &old_state" in q6voiced_c and
        "DBUS_TYPE_INT32, &new_state" in q6voiced_c and
        "DBUS_TYPE_UINT32, &reason" in q6voiced_c,
        "q6voiced consumes all three ModemManager Call.StateChanged arguments (i,i,u)")
require("if (!v->tx || !pcm_is_ready(v->tx) || pcm_prepare(v->tx))" in q6voiced_c and
        "if (!v->rx || !pcm_is_ready(v->rx) || pcm_prepare(v->rx))" in q6voiced_c and
        "goto fail;" in q6voiced_c and "q6voiced_close(v);" in q6voiced_c,
        "q6voiced cleans up failed/partial PCM opens so later call events can retry")
require("if (v->rx)" in q6voiced_c and "if (v->tx)" in q6voiced_c,
        "q6voiced closes RX and TX handles independently")
require("bool call_active;" in q6voiced_c and
        "dbus_connection_read_write(conn, 1000)" in q6voiced_c and
        "if (v.call_active && (!v.tx || !v.rx))" in q6voiced_c and
        "q6voiced_open(&v);" in q6voiced_c,
        "q6voiced retries PCM setup every second for the full active-call lifetime")
require('name: "q6voiced.rc"' in q6voiced_bp,
        "q6voiced init rc is installed in vendor/etc/init")
require("/vendor/bin/q6voiced hw:0,4" in q6voiced_rc and
        "DBUS_SYSTEM_BUS_ADDRESS unix:path=/data/vendor/dbus/system_bus_socket" in q6voiced_rc and
        "init.svc.vendor.dbus-daemon=running" in q6voiced_rc,
        "q6voiced waits for D-Bus and uses MSM8953 voice PCM 0,4")
require("class late_start" in q6voiced_rc and "user audio" in q6voiced_rc and
        "group audio system" in q6voiced_rc and "restart_period 5" in q6voiced_rc,
        "q6voiced runs in the audio domain and is configured for supervised restart")

# Verify hw:0,4 against the pinned MSM8953 machine DTS rather than assuming
# the PCM index from another Qualcomm device.
kernel_dtsi = Path("kernel/mainline/msm8953-mainline/arch/arm64/boot/dts/qcom/msm8953.dtsi").read_text()
ysl_dts = Path("kernel/mainline/msm8953-mainline/arch/arm64/boot/dts/qcom/msm8953-xiaomi-ysl.dts").read_text()
voice_link_order = [
    kernel_dtsi.find("mm1-dai-link"),
    kernel_dtsi.find("mm2-dai-link"),
    kernel_dtsi.find("mm3-dai-link"),
    kernel_dtsi.find("mm4-dai-link"),
    kernel_dtsi.find("voicemmode1-dai-link"),
]
require(all(index >= 0 for index in voice_link_order) and
        voice_link_order == sorted(voice_link_order),
        "MSM8953 sound-card DTS orders MultiMedia1-4 before VoiceMMode1 (PCM 4)")
require("sound-dai = <&q6voicedai VOICEMMODE1>;" in kernel_dtsi and
        "compatible = \"qcom,q6voice-dais\";" in kernel_dtsi,
        "MSM8953 DTS defines the Q6DSP VoiceMMode1 DAI")
ysl_sound_card = ysl_dts.split("&sound_card {", 1)[1].split("\n};", 1)[0]
require('model = "xiaomi-ysl"' in ysl_sound_card and
        'status = "okay"' in ysl_sound_card,
        "YSL DTS enables the MSM8953 sound card containing VoiceMMode1")
print("\n".join(report))
