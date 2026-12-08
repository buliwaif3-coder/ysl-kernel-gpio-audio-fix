#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: verify_ysl_audio_wiring.sh /path/to/kernel-source" >&2
  exit 64
fi
ROOT="$1"
BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

contains() {
  local label="$1" file="$2" needle="$3"
  [[ -f "$file" ]] || fail "$label: file missing: $file"
  grep -Fq -- "$needle" "$file" || fail "$label: expected marker missing in $file: $needle"
  echo "OK: $label"
}

count_is() {
  local label="$1" file="$2" needle="$3" expected="$4" actual
  actual="$(grep -Fc -- "$needle" "$file" || true)"
  [[ "$actual" == "$expected" ]] || fail "$label: expected $expected occurrence(s), found $actual"
  echo "OK: $label"
}

function_contains() {
  local label="$1" file="$2" signature="$3" needle="$4"
  awk -v sig="$signature" -v needle="$needle" '
    index($0, sig) { active = 1 }
    active && index($0, needle) { found = 1 }
    active && /return 0;/ { if (found) exit 0; else exit 1 }
    END { if (!active || !found) exit 1 }
  ' "$file" || fail "$label: expected marker not found inside $signature"
  echo "OK: $label"
}


dapm_speaker_ignore_suspend_context() {
  local label="$1" file="$2"
  awk '
    /dapm = snd_soc_component_get_dapm\(ana_cdc\)/ { context = "analog" }
    /dapm = snd_soc_component_get_dapm\(dig_cdc\)/ { context = "digital" }
    context == "analog" && index($0, "snd_soc_dapm_ignore_suspend(dapm, \"LINEOUT\")") { analog_lineout = 1 }
    context == "analog" && index($0, "snd_soc_dapm_ignore_suspend(dapm, \"Ext Spk\")") { analog_extspk = 1 }
    context == "digital" && (index($0, "snd_soc_dapm_ignore_suspend(dapm, \"LINEOUT\")") || index($0, "snd_soc_dapm_ignore_suspend(dapm, \"Ext Spk\")")) { misplaced = 1 }
    END { exit !(analog_lineout && analog_extspk && !misplaced) }
  ' "$file" || fail "$label: LINEOUT and Ext Spk must be ignore_suspend in ana_cdc, not dig_cdc"
  echo "OK: $label"
}

[[ -d "$ROOT" ]] || fail "kernel source directory missing: $ROOT"

# When running in GitHub Actions, pin the source to the exact audited commit.
if [[ -d "$ROOT/.git" ]]; then
  actual_commit="$(git -C "$ROOT" rev-parse HEAD)"
  expected_commit="1d8096f7bdf225da6bce5bece7020f1ee350060e"
  [[ "$actual_commit" == "$expected_commit" ]] || fail "wrong kernel source commit: $actual_commit"
  echo "OK: exact pinned kernel source commit"
fi

ROUTING="$ROOT/techpack/audio-legacy/asoc/msm-pcm-routing-v2.c"
ANALOG="$ROOT/techpack/audio-legacy/asoc/codecs/sdm660_cdc/msm-analog-cdc.c"
MACH="$ROOT/techpack/audio-legacy/asoc/msm8952.c"
HELPER="$ROOT/techpack/audio-legacy/asoc/spk_ext_pa_mtp.c"
KBUILD="$ROOT/techpack/audio-legacy/asoc/Kbuild"
AUDIO_MAKE="$ROOT/techpack/audio-legacy/Makefile"
BT="$ROOT/drivers/bluetooth/btfm_slim.c"
BT_MAKE="$ROOT/drivers/bluetooth/Makefile"
SLIM_HEADER="$ROOT/include/linux/slimbus/slimbus.h"
AUDIO_AUTO="$ROOT/techpack/audio-legacy/config/sdm450auto.conf"
YSL_AUDIO="$ROOT/arch/arm64/boot/dts/vendor/qcom/mi8953/ysl/audio.dtsi"
YSL_PINCTRL="$ROOT/arch/arm64/boot/dts/vendor/qcom/mi8953/ysl/pinctrl.dtsi"
CONFIG="$BASE_DIR/running-4.19.config"

# Confirm that the code being checked is the audio-legacy tree actually selected
# for MSM8953/SDM450, not the inactive newer techpack/audio tree.
contains "MSM8953 selects SDM450 audio config" "$AUDIO_MAKE" 'include $(srctree)/techpack/audio-legacy/config/sdm450auto.conf'
contains "MSM8953 audio Makefile builds the legacy ASoC tree" "$AUDIO_MAKE" "obj-y += asoc/"
contains "legacy routing file is linked into the platform object" "$KBUILD" "PLATFORM_OBJS += msm-pcm-routing-v2.o"
contains "legacy machine driver is built in" "$KBUILD" 'obj-$(CONFIG_SND_SOC_SDM450) += machine_dlkm.o'
contains "legacy platform driver is built in" "$KBUILD" 'obj-$(CONFIG_SND_SOC_QDSP6V2) += platform_dlkm.o'

# The relevant Bluetooth/audio paths must be built in, not omitted modules.
contains "MSM8953 architecture enabled" "$CONFIG" "CONFIG_ARCH_MSM8953=y"
contains "SDM450 architecture enabled" "$CONFIG" "CONFIG_ARCH_SDM450=y"
contains "YSL machine enabled" "$CONFIG" "CONFIG_MACH_XIAOMI_YSL=y"
contains "BTFM SLIM driver built in" "$CONFIG" "CONFIG_BTFM_SLIM=y"
contains "WCN3990 SLIM support built in" "$CONFIG" "CONFIG_BTFM_SLIM_WCN3990=y"
contains "Bluetooth SLIM driver is wired into Kbuild" "$BT_MAKE" 'obj-$(CONFIG_BTFM_SLIM)'
contains "SDM450 machine audio built in" "$AUDIO_AUTO" "CONFIG_SND_SOC_SDM450=y"
contains "QDSP6 audio platform built in" "$AUDIO_AUTO" "CONFIG_SND_SOC_QDSP6V2=y"
contains "YSL speaker helper linked into machine driver" "$KBUILD" "MACHINE_OBJS += spk_ext_pa_mtp.o"

# Bluetooth: exact Kaite rate-based SLIMbus data format. The 4.19 chipset reset
# and feedback-channel override are intentionally retained.
contains "SCO data format selects LPCM for non-A2DP rates" "$BT" "SLIM_CH_DATAF_NOT_DEFINED : SLIM_CH_DATAF_LPCM_AUDIO;"
contains "44.1 kHz A2DP stays undefined" "$BT" "rates == 44100"
contains "48 kHz A2DP stays undefined" "$BT" "rates == 48000"
contains "88.2 kHz A2DP stays undefined" "$BT" "rates == 88200"
contains "96 kHz A2DP stays undefined" "$BT" "rates == 96000"
contains "feedback channel retains undefined format override" "$BT" "prop.dataf = SLIM_CH_DATAF_NOT_DEFINED;"
contains "SLIMbus LPCM enum exists" "$SLIM_HEADER" "SLIM_CH_DATAF_LPCM_AUDIO"

# The Kaite voice routing is already present in the active 4.19 tree. Check the
# real controls/routes and reject duplicate controls instead of adding aliases.
contains "SCO RX CSVoice control maps to CS_VOICE" "$ROUTING" 'SOC_DOUBLE_EXT("CSVoice", SND_SOC_NOPM, MSM_BACKEND_DAI_INT_BT_SCO_RX,'
contains "SCO RX CSVoice frontend is CS_VOICE" "$ROUTING" "MSM_FRONTEND_DAI_CS_VOICE, 1, 0, msm_routing_get_voice_mixer,"
contains "SCO RX route reaches CS-VOICE_DL1" "$ROUTING" '"INTERNAL_BT_SCO_RX_Voice Mixer", "CSVoice", "CS-VOICE_DL1"'
contains "Voice_Tx Mixer has the BT SCO TX control" "$ROUTING" 'SOC_DOUBLE_EXT("INTERNAL_BT_SCO_TX_Voice", SND_SOC_NOPM,'
contains "BT SCO TX control uses the CS_VOICE frontend" "$ROUTING" "MSM_BACKEND_DAI_INT_BT_SCO_TX, MSM_FRONTEND_DAI_CS_VOICE, 1, 0,"
contains "Voice_Tx Mixer widget exists" "$ROUTING" 'SND_SOC_DAPM_MIXER("Voice_Tx Mixer"'
contains "Voice_Tx Mixer routes to INT_BT_SCO_TX" "$ROUTING" '"Voice_Tx Mixer", "INTERNAL_BT_SCO_TX_Voice", "INT_BT_SCO_TX"'
contains "Voice_Tx Mixer feeds CS-VOICE_UL1" "$ROUTING" '"CS-VOICE_UL1", NULL, "Voice_Tx Mixer"'
count_is "exactly one Voice_Tx Mixer widget" "$ROUTING" 'SND_SOC_DAPM_MIXER("Voice_Tx Mixer"' 1
count_is "exactly one BT SCO TX voice control" "$ROUTING" 'SOC_DOUBLE_EXT("INTERNAL_BT_SCO_TX_Voice"' 1
count_is "exactly one BT SCO RX CSVoice control" "$ROUTING" 'SOC_DOUBLE_EXT("CSVoice", SND_SOC_NOPM, MSM_BACKEND_DAI_INT_BT_SCO_RX,' 1

# YSL GPIO139 external speaker path and its Kaite DAPM sequencing.
contains "YSL GPIO139 DT declaration" "$YSL_AUDIO" 'qcom,spk_ext_pa = <&tlmm 139 0x0>;'
contains "GPIO139 active pinctrl state" "$YSL_PINCTRL" "spk_ext_pa_active"
contains "GPIO139 suspend pinctrl state" "$YSL_PINCTRL" "spk_ext_pa_suspend"
contains "GPIO139 pinctrl assignment" "$YSL_PINCTRL" 'pins = "gpio139";'
contains "GPIO139 setup function exists" "$HELPER" "msm_setup_spk_ext_pa"
contains "GPIO139 pulse sequence exists" "$HELPER" "gpio_set_value(pdata->spk_ext_pa_gpio_lc, 1);"
contains "YSL PA setup called by machine driver" "$MACH" "msm_setup_spk_ext_pa(pdev, pdata)"
contains "YSL delayed PA work initialized" "$MACH" "INIT_DELAYED_WORK(&pdata->pa_gpio_work, msm_spk_ext_pa_delayed);"
contains "SPK PA widget uses speaker driver register" "$ANALOG" 'SND_SOC_DAPM_PGA_E("SPK PA", MSM89XX_PMIC_ANALOG_SPKR_DRV_CTL,'
contains "SPK PA widget uses bit 7" "$ANALOG" "7, 0, NULL, 0, msm_anlg_cdc_codec_enable_spk_pa,"
contains "LINEOUT PA widget uses RX_LO_EN_CTL" "$ANALOG" 'SND_SOC_DAPM_PGA_E("LINEOUT PA", MSM89XX_PMIC_ANALOG_RX_LO_EN_CTL,'
contains "LINEOUT PA widget uses bit 6" "$ANALOG" "6, 0, NULL, 0, msm_anlg_cdc_codec_enable_lo_pa,"
contains "LINEOUT PA powers down at PRE_PMD" "$ANALOG" "SND_SOC_DAPM_POST_PMU | SND_SOC_DAPM_PRE_PMD),"
function_contains "SPK PA schedules delayed GPIO enable" "$ANALOG" "static int msm_anlg_cdc_codec_enable_spk_pa(" "schedule_delayed_work(&pdata->pa_gpio_work"
function_contains "SPK PA cancels delayed work before powerdown" "$ANALOG" "static int msm_anlg_cdc_codec_enable_spk_pa(" "case SND_SOC_DAPM_PRE_PMD:"
function_contains "LINEOUT PA uses PRE_PMD shutdown" "$ANALOG" "static int msm_anlg_cdc_codec_enable_lo_pa(" "case SND_SOC_DAPM_PRE_PMD:"
function_contains "LINEOUT PA cancels delayed GPIO work" "$ANALOG" "static int msm_anlg_cdc_codec_enable_lo_pa(" "cancel_delayed_work_sync(&pdata->pa_gpio_work);"

dapm_speaker_ignore_suspend_context "LINEOUT/Ext Spk ignore_suspend uses analog DAPM context" "$MACH"

# Verify the actual AnyKernel3 template, including device guard and Magisk path.
TEMPLATE="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE_NOT_FLASHABLE.zip"
[[ -s "$TEMPLATE" ]] || fail "AnyKernel3 template ZIP is missing"
unzip -tq "$TEMPLATE" || fail "AnyKernel3 template ZIP is corrupt"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unzip -p "$TEMPLATE" anykernel.sh > "$TMP/anykernel.sh" || fail "cannot read anykernel.sh from template"
unzip -p "$TEMPLATE" tools/ak3-core.sh > "$TMP/ak3-core.sh" || fail "cannot read ak3-core.sh from template"
unzip -Z1 "$TEMPLATE" | grep -Fxq "tools/magiskboot" || fail "Magisk-compatible magiskboot binary missing"
contains "AnyKernel device guard enabled" "$TMP/anykernel.sh" "do.devicecheck=1"
contains "AnyKernel restricted to YSL" "$TMP/anykernel.sh" "device.name1=ysl"
contains "AnyKernel targets YSL boot partition" "$TMP/anykernel.sh" "block=/dev/block/bootdevice/by-name/boot"
contains "AnyKernel matches non-slot layout" "$TMP/anykernel.sh" "is_slot_device=0"
contains "AnyKernel dumps existing boot image" "$TMP/anykernel.sh" "dump_boot"
contains "AnyKernel repacks/writes existing boot image" "$TMP/anykernel.sh" "write_boot"
contains "AnyKernel leaves modules untouched" "$TMP/anykernel.sh" "do.modules=0"
contains "AnyKernel preserves Magisk backup metadata" "$TMP/ak3-core.sh" 'extract .backup/.magisk'

echo "YSL source preflight passed: Kaite SCO format, existing voice routes, GPIO139/DAPM parity, analog suspend context, built-in driver config, and YSL/Magisk Recovery template."
