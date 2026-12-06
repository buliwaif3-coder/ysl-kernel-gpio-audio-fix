#!/usr/bin/env bash
set -euo pipefail

ROOT="${1:?Usage: verify_ysl_audio_wiring.sh /path/to/kernel-source}"
BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

contains() {
  local label="$1" file="$2" needle="$3"
  [[ -f "$file" ]] || fail "$label: file missing: $file"
  grep -Fq -- "$needle" "$file" || fail "$label: expected source marker not found in $file"
  echo "OK: $label"
}

count_is() {
  local label="$1" file="$2" needle="$3" expected="$4" actual
  actual="$(grep -Fc -- "$needle" "$file" || true)"
  [[ "$actual" == "$expected" ]] || fail "$label: expected $expected occurrence(s), found $actual"
  echo "OK: $label"
}

ROUTING="$ROOT/techpack/audio-legacy/asoc/msm-pcm-routing-v2.c"
ANALOG="$ROOT/techpack/audio-legacy/asoc/codecs/sdm660_cdc/msm-analog-cdc.c"
MACH="$ROOT/techpack/audio-legacy/asoc/msm8952.c"
HELPER="$ROOT/techpack/audio-legacy/asoc/spk_ext_pa_mtp.c"
KBUILD="$ROOT/techpack/audio-legacy/asoc/Kbuild"
BT="$ROOT/drivers/bluetooth/btfm_slim.c"
SLIM_HEADER="$ROOT/include/linux/slimbus/slimbus.h"
YSL_AUDIO="$ROOT/arch/arm64/boot/dts/vendor/qcom/mi8953/ysl/audio.dtsi"
YSL_PINCTRL="$ROOT/arch/arm64/boot/dts/vendor/qcom/mi8953/ysl/pinctrl.dtsi"

# Bluetooth SLIMbus format and the enum must both exist.
contains "SCO uses LPCM in BTFM SLIM" "$BT" "SLIM_CH_DATAF_LPCM_AUDIO"
contains "A2DP high-rate formats remain undefined" "$BT" "rates == 48000"
contains "feedback channel keeps undefined format" "$BT" "prop.dataf = SLIM_CH_DATAF_NOT_DEFINED;"
contains "SLIMbus LPCM enum exists" "$SLIM_HEADER" "SLIM_CH_DATAF_LPCM_AUDIO"

# The target kernel already has the Kaite-compatible voice controls. Verify
# them instead of adding a second Voice_Tx Mixer or duplicate controls.
contains "SCO RX voice mixer exists" "$ROUTING" "bt_sco_rx_voice_mixer_controls[]"
contains "SCO RX CSVoice control exists" "$ROUTING" 'SOC_DOUBLE_EXT("CSVoice"'
contains "SCO RX CSVoice route uses CS-VOICE_DL1" "$ROUTING" '{"INTERNAL_BT_SCO_RX_Voice Mixer", "CSVoice", "CS-VOICE_DL1"},'
contains "Voice_Tx Mixer control array has BT SCO TX" "$ROUTING" 'SOC_DOUBLE_EXT("INTERNAL_BT_SCO_TX_Voice"'
contains "Voice_Tx Mixer widget exists" "$ROUTING" 'SND_SOC_DAPM_MIXER("Voice_Tx Mixer"'
contains "Voice_Tx Mixer routes to INT_BT_SCO_TX" "$ROUTING" '{"Voice_Tx Mixer", "INTERNAL_BT_SCO_TX_Voice", "INT_BT_SCO_TX"},'
count_is "no duplicate Voice_Tx Mixer widget" "$ROUTING" 'SND_SOC_DAPM_MIXER("Voice_Tx Mixer"' 1
count_is "no duplicate BT SCO TX voice control" "$ROUTING" 'SOC_DOUBLE_EXT("INTERNAL_BT_SCO_TX_Voice"' 1

# YSL-specific GPIO139 PA path: DT, pinctrl, helper, init, DAPM and build link.
contains "YSL machine config enabled" "$BASE_DIR/running-4.19.config" "CONFIG_MACH_XIAOMI_YSL=y"
contains "SDM450 audio machine config enabled" "$ROOT/techpack/audio-legacy/config/sdm450auto.conf" "CONFIG_SND_SOC_SDM450=y"
contains "GPIO139 declared in YSL audio DT" "$YSL_AUDIO" 'qcom,spk_ext_pa = <&tlmm 139 0x0>;'
contains "GPIO139 pinctrl active state" "$YSL_PINCTRL" "spk_ext_pa_active"
contains "GPIO139 pinctrl suspend state" "$YSL_PINCTRL" "spk_ext_pa_suspend"
contains "GPIO139 pinctrl pin assignment" "$YSL_PINCTRL" 'pins = "gpio139";'
contains "YSL PA helper linked by Kbuild" "$KBUILD" "MACHINE_OBJS += spk_ext_pa_mtp.o"
contains "GPIO139 setup function exists" "$HELPER" "msm_setup_spk_ext_pa"
contains "GPIO139 pulse sequence exists" "$HELPER" "gpio_set_value(pdata->spk_ext_pa_gpio_lc, 1);"
contains "YSL PA delayed work initialized" "$MACH" "INIT_DELAYED_WORK(&pdata->pa_gpio_work, msm_spk_ext_pa_delayed);"
contains "YSL PA setup called by machine driver" "$MACH" "msm_setup_spk_ext_pa(pdev, pdata)"
contains "SPK PA uses the speaker driver register" "$ANALOG" 'SND_SOC_DAPM_PGA_E("SPK PA", MSM89XX_PMIC_ANALOG_SPKR_DRV_CTL,'
contains "speaker PA work scheduled from DAPM" "$ANALOG" "schedule_delayed_work(&pdata->pa_gpio_work"
contains "speaker PA work cancelled on teardown" "$ANALOG" "cancel_delayed_work_sync(&pdata->pa_gpio_work);"

# Verify the actual AnyKernel3 template, not just the helper script's filename.
TEMPLATE="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE_NOT_FLASHABLE.zip"
[[ -s "$TEMPLATE" ]] || fail "AnyKernel3 template ZIP is missing"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unzip -p "$TEMPLATE" anykernel.sh > "$TMP/anykernel.sh" || fail "cannot read anykernel.sh from template"
unzip -p "$TEMPLATE" tools/ak3-core.sh > "$TMP/ak3-core.sh" || fail "cannot read ak3-core.sh from template"
unzip -Z1 "$TEMPLATE" | grep -Fxq "tools/magiskboot" || fail "Magisk-compatible magiskboot binary missing from template"
contains "AnyKernel targets YSL boot partition" "$TMP/anykernel.sh" "block=/dev/block/bootdevice/by-name/boot"
contains "AnyKernel matches non-slot YSL layout" "$TMP/anykernel.sh" "is_slot_device=0"
contains "AnyKernel dumps and rewrites existing boot image" "$TMP/anykernel.sh" "dump_boot"
contains "AnyKernel repacks existing ramdisk" "$TMP/anykernel.sh" "write_boot"
contains "AnyKernel preserves Magisk backup metadata" "$TMP/ak3-core.sh" 'extract .backup/.magisk'

echo "YSL audio and Recovery/Magisk ramdisk preflight passed. No duplicate voice mixer controls detected."
