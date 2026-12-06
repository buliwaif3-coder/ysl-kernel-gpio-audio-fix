#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: make_ysl_recovery_flashable_zip.sh /path/to/ysl-4.19.325-build-output.zip" >&2
  exit 64
fi

BASE_DIR="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
TEMPLATE_SRC="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE"
BUILD_INPUT="$1"
EXPECTED="4.19.325-cip136-st20-perf-g1d8096f7bdf2"
OUT="$BASE_DIR/YSL_Kaite_4.19.325_Recovery_Flashable.zip"

fail() {
  echo "ERROR: $1" >&2
  exit 1
}

# A flashable ZIP may only be produced from the complete build output created
# after Image.gz-dtb, modules, modules_install, and BUILD_INFO all succeeded.
[[ -s "$BUILD_INPUT" ]] || fail "complete kernel build-output ZIP not found: $BUILD_INPUT"
[[ "$BUILD_INPUT" == *.zip ]] || fail "refusing raw Image.gz-dtb input; only the complete build-output ZIP is accepted"
[[ -d "$TEMPLATE_SRC" ]] || fail "extracted AnyKernel3 template missing: $TEMPLATE_SRC"
unzip -tq "$BUILD_INPUT" || fail "kernel build-output ZIP is corrupt"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
BUILD="$TMP/build"
WORK="$TMP/AnyKernel3"
mkdir -p "$BUILD" "$WORK"
unzip -q "$BUILD_INPUT" -d "$BUILD"

IMAGE="$BUILD/Image.gz-dtb"
[[ -s "$IMAGE" ]] || fail "Image.gz-dtb missing from complete build output"
[[ "$(stat -c %s "$IMAGE")" -gt 10000000 ]] || fail "Image.gz-dtb is unexpectedly small"
[[ -s "$BUILD/System.map" ]] || fail "System.map missing from complete build output"
[[ -s "$BUILD/kernel.config" ]] || fail "kernel.config missing from complete build output"
[[ -s "$BUILD/BUILD_INFO.txt" ]] || fail "BUILD_INFO.txt missing from complete build output"
[[ -d "$BUILD/lib/modules/$EXPECTED" ]] || fail "modules_install output missing for $EXPECTED"
grep -Fq "Kernel release: $EXPECTED" "$BUILD/BUILD_INFO.txt" || fail "kernel release mismatch in BUILD_INFO.txt"

for sym in CONFIG_ARCH_MSM8953 CONFIG_ARCH_SDM450 CONFIG_MACH_XIAOMI_MSM8953 CONFIG_MACH_XIAOMI_YSL CONFIG_BTFM_SLIM CONFIG_BTFM_SLIM_WCN3990; do
  grep -qx "$sym=y" "$BUILD/kernel.config" || fail "required built-in kernel option missing: $sym=y"
done

# Confirm that the audio/Bluetooth fixes are built into this kernel image.
# AnyKernel deliberately leaves the ROM's module partition untouched.
for required in anykernel.sh tools/ak3-core.sh tools/magiskboot tools/magiskpolicy tools/busybox META-INF/com/google/android/update-binary; do
  [[ -s "$TEMPLATE_SRC/$required" ]] || fail "AnyKernel template entry missing: $required"
done
grep -Fq 'do.devicecheck=1' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel device check is not enabled"
grep -Fq 'device.name1=ysl' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel template is not restricted to YSL"
grep -Fq 'do.modules=0' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel must leave the ROM's module partition untouched"
grep -Fq 'block=/dev/block/bootdevice/by-name/boot' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel target is not the YSL boot partition"
grep -Fq 'is_slot_device=0' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel does not declare the YSL non-slot layout"
grep -Fq 'dump_boot' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel does not dump the existing boot image"
grep -Fq 'write_boot' "$TEMPLATE_SRC/anykernel.sh" || fail "AnyKernel does not repack/write the existing boot image"
grep -Fq 'extract .backup/.magisk' "$TEMPLATE_SRC/tools/ak3-core.sh" || fail "AnyKernel lacks Magisk backup metadata handling"
unzip -Z1 "$TEMPLATE_SRC/../YSL_Kaite_4.19_AnyKernel3_TEMPLATE_NOT_FLASHABLE.zip" | grep -Fxq 'tools/magiskboot' || fail "Magisk-compatible magiskboot missing from source template archive"

# Work on a disposable copy. Never mutate the checked-in template between builds.
cp -a "$TEMPLATE_SRC/." "$WORK/"
cp "$IMAGE" "$WORK/Image.gz-dtb"
sed -i \
  -e 's/^# Kernel payload is intentionally omitted.*$/# Kernel payload: compiled patched YSL 4.19 Image.gz-dtb./' \
  -e 's/This is a packaging template, not a flashable build./This Recovery ZIP is incomplete./' \
  -e 's/Compile the patched YSL 4.19 kernel and rebuild this ZIP first./Rebuild it with a valid Image.gz-dtb payload./' \
  "$WORK/anykernel.sh"

PATCH_SHA="$(sha256sum "$BASE_DIR/patches/YSL_4.19_Kaite_active_branch_candidate.patch" | awk '{print $1}')"
IMAGE_SHA="$(sha256sum "$IMAGE" | awk '{print $1}')"
cat > "$WORK/YSL_BUILD_INFO.txt" <<INFO
Device: Xiaomi Redmi S2 / YSL
Kernel release: $EXPECTED
Kernel source: Mika-Room/mi8953-kernel
Kernel source commit: 1d8096f7bdf225da6bce5bece7020f1ee350060e
Audio patch: patches/YSL_4.19_Kaite_active_branch_candidate.patch
Audio patch SHA-256: $PATCH_SHA
Image.gz-dtb SHA-256: $IMAGE_SHA
Installer: AnyKernel3; preserves/repackages the existing boot ramdisk.
Magisk: bundled magiskboot and ak3-core Magisk metadata handling.
Modules: left untouched; Bluetooth SLIM and SDM450 audio paths are built in.
INFO

rm -f "$OUT"
(cd "$WORK" && zip -qr "$OUT" . -x 'BUILD_REQUIRED.txt')
unzip -tq "$OUT" || fail "final Recovery ZIP failed archive integrity check"

unzip -p "$OUT" Image.gz-dtb > "$TMP/zip-Image.gz-dtb"
cmp -s "$IMAGE" "$TMP/zip-Image.gz-dtb" || fail "kernel image inside Recovery ZIP differs from the complete build output"
unzip -p "$OUT" anykernel.sh > "$TMP/final-anykernel.sh"
unzip -p "$OUT" tools/ak3-core.sh > "$TMP/final-ak3-core.sh"
unzip -Z1 "$OUT" | grep -Fxq 'Image.gz-dtb' || fail "final ZIP does not contain Image.gz-dtb"
unzip -Z1 "$OUT" | grep -Fxq 'tools/magiskboot' || fail "final ZIP does not contain magiskboot"
unzip -Z1 "$OUT" | grep -Fxq 'META-INF/com/google/android/update-binary' || fail "final ZIP lacks the Recovery installer"
grep -Fq 'device.name1=ysl' "$TMP/final-anykernel.sh" || fail "final ZIP is not restricted to YSL"
grep -Fq 'block=/dev/block/bootdevice/by-name/boot' "$TMP/final-anykernel.sh" || fail "final ZIP targets the wrong partition"
grep -Fq 'is_slot_device=0' "$TMP/final-anykernel.sh" || fail "final ZIP has the wrong slot layout"
grep -Fq 'extract .backup/.magisk' "$TMP/final-ak3-core.sh" || fail "final ZIP lost Magisk metadata handling"

sha256sum "$OUT" > "$BASE_DIR/SHA256SUMS.txt"
echo "Created and verified: $OUT"
echo "Input: complete build-output ZIP (Image.gz-dtb + config + System.map + modules_install)"
echo "Output: YSL Recovery-flashable AnyKernel3 ZIP"
echo "Magisk ramdisk handling: included; physical-device root preservation still requires on-device verification."
