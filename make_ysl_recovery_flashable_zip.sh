#!/usr/bin/env bash
set -euo pipefail
BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE"
BUILD_ZIP="${1:-$BASE_DIR/ysl-4.19.325-build-output.zip}"
OUT="$BASE_DIR/YSL_Kaite_4.19.325_Recovery_Flashable.zip"

if [[ ! -s "$BUILD_ZIP" ]]; then
  echo "ERROR: compiled build package not found: $BUILD_ZIP" >&2
  echo "No flashable ZIP was created. Build the patched kernel first." >&2
  exit 2
fi
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
unzip -q "$BUILD_ZIP" -d "$TMP/build"
IMAGE="$TMP/build/Image.gz-dtb"
if [[ ! -s "$IMAGE" ]]; then
  echo "ERROR: Image.gz-dtb missing from $BUILD_ZIP" >&2
  exit 3
fi
rm -f "$TEMPLATE/Image.gz-dtb"
cp "$IMAGE" "$TEMPLATE/Image.gz-dtb"

# Remove stale template-only wording from the final flashable package.
sed -i \
  -e 's/^# Kernel payload is intentionally omitted.*$/# Kernel payload: patched YSL 4.19 Image.gz-dtb./' \
  -e 's;abort "NO KERNEL IMAGE INCLUDED".*;abort "NO KERNEL IMAGE INCLUDED" "This Recovery ZIP is incomplete." "Rebuild it with a valid Image.gz-dtb payload.";' \
  "$TEMPLATE/anykernel.sh"

rm -f "$OUT"
(cd "$TEMPLATE" && zip -qr "$OUT" . -x 'BUILD_REQUIRED.txt')
unzip -tq "$OUT"
echo "Created: $OUT"
echo "Package type: AnyKernel3 Recovery-flashable ZIP (not a Magisk Manager module)."
