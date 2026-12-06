#!/usr/bin/env bash
set -euo pipefail
BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="$BASE_DIR/YSL_Kaite_4.19_AnyKernel3_TEMPLATE"
BUILD_ZIP="${1:-$BASE_DIR/ysl-4.19.325-build-output.zip}"
OUT="$BASE_DIR/YSL_Kaite_4.19.325_Magisk_Recovery_Flashable.zip"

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
rm -f "$OUT"
(cd "$TEMPLATE" && zip -qr "$OUT" . -x 'BUILD_REQUIRED.txt')
unzip -tq "$OUT"
echo "Created: $OUT"
echo "This is an AnyKernel3 recovery-flashable ZIP, not a Magisk Manager module."
