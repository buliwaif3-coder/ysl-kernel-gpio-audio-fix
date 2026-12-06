#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE"
BUILD_INPUT="${1:-$BASE_DIR/ysl-4.19.325-build-output.zip}"
OUT="$BASE_DIR/YSL_Kaite_4.19.325_Recovery_Flashable.zip"

if [[ ! -s "$BUILD_INPUT" ]]; then
  echo "ERROR: kernel build ZIP or Image.gz-dtb not found: $BUILD_INPUT" >&2
  exit 2
fi
if [[ ! -d "$TEMPLATE" ]]; then
  echo "ERROR: extracted AnyKernel3 template missing: $TEMPLATE" >&2
  exit 2
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Accept either the full build-output ZIP or an already compiled kernel image.
if [[ "$BUILD_INPUT" == *.zip ]]; then
  unzip -q "$BUILD_INPUT" -d "$TMP/build"
  IMAGE="$TMP/build/Image.gz-dtb"
else
  IMAGE="$BUILD_INPUT"
fi
if [[ ! -s "$IMAGE" ]]; then
  echo "ERROR: Image.gz-dtb missing from input: $BUILD_INPUT" >&2
  exit 3
fi

# Refuse to create a flashable archive from an incomplete AnyKernel template.
for required in anykernel.sh tools/ak3-core.sh tools/magiskboot META-INF/com/google/android/update-binary; do
  [[ -s "$TEMPLATE/$required" ]] || {
    echo "ERROR: AnyKernel template entry missing: $required" >&2
    exit 4
  }
done
grep -Fq 'block=/dev/block/bootdevice/by-name/boot' "$TEMPLATE/anykernel.sh" || {
  echo "ERROR: AnyKernel target is not the YSL boot partition." >&2; exit 4;
}
grep -Fq 'is_slot_device=0' "$TEMPLATE/anykernel.sh" || {
  echo "ERROR: AnyKernel template does not declare the YSL non-slot layout." >&2; exit 4;
}
grep -Fq 'dump_boot' "$TEMPLATE/anykernel.sh" || {
  echo "ERROR: AnyKernel template does not preserve/repack the installed boot ramdisk." >&2; exit 4;
}
grep -Fq 'write_boot' "$TEMPLATE/anykernel.sh" || {
  echo "ERROR: AnyKernel template does not write the repacked boot image." >&2; exit 4;
}
grep -Fq 'extract .backup/.magisk' "$TEMPLATE/tools/ak3-core.sh" || {
  echo "ERROR: AnyKernel template lacks Magisk backup metadata handling." >&2; exit 4;
}

cp "$IMAGE" "$TEMPLATE/Image.gz-dtb"

# Remove stale template-only wording from the final flashable package.
sed -i \
  -e 's/^# Kernel payload is intentionally omitted.*$/# Kernel payload: patched YSL 4.19 Image.gz-dtb./' \
  -e 's;abort "NO KERNEL IMAGE INCLUDED".*;abort "NO KERNEL IMAGE INCLUDED" "This Recovery ZIP is incomplete." "Rebuild it with a valid Image.gz-dtb payload.";' \
  "$TEMPLATE/anykernel.sh"

rm -f "$OUT"
(cd "$TEMPLATE" && zip -qr "$OUT" . -x 'BUILD_REQUIRED.txt')
unzip -tq "$OUT"

# Verify that the final archive contains the payload and Magisk-compatible installer.
unzip -Z1 "$OUT" | grep -Fxq 'Image.gz-dtb'
unzip -Z1 "$OUT" | grep -Fxq 'tools/magiskboot'
unzip -Z1 "$OUT" | grep -Fxq 'META-INF/com/google/android/update-binary'
unzip -p "$OUT" anykernel.sh | grep -Fq 'block=/dev/block/bootdevice/by-name/boot'
sha256sum "$OUT" > "$BASE_DIR/SHA256SUMS.txt"

echo "Created and verified: $OUT"
echo "Package type: YSL AnyKernel3 Recovery-flashable ZIP."
echo "The installed boot ramdisk is retained/repacked; Magisk compatibility is provided by the bundled magiskboot/ak3-core path."
