#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC="$BASE_DIR/msm-4.19-mi8953-latest"
OUT="$BASE_DIR/out-ysl-4.19"
PKG="$BASE_DIR/ysl-4.19.325-build-output"
LLVM_VER="${LLVM_VER:-13}"
JOBS="${JOBS:-4}"
LOCALVERSION="-g1d8096f7bdf2"

if [[ ! -d "$SRC" || ! -f "$BASE_DIR/running-4.19.config" ]]; then
  echo "ERROR: Extract the complete source archive; expected msm-4.19-mi8953-latest/ and running-4.19.config beside this script." >&2
  exit 1
fi

need=(bison flex bc m4 pahole python3 make rsync zip depmod \
      "clang-${LLVM_VER}" "clang++-${LLVM_VER}" "ld.lld-${LLVM_VER}" \
      "llvm-ar-${LLVM_VER}" "llvm-nm-${LLVM_VER}" \
      "llvm-objcopy-${LLVM_VER}" "llvm-objdump-${LLVM_VER}" \
      "llvm-readelf-${LLVM_VER}" "llvm-size-${LLVM_VER}" \
      "llvm-strip-${LLVM_VER}" aarch64-linux-gnu-gcc aarch64-linux-gnu-ld \
      pkg-config openssl)
missing=()
for tool in "${need[@]}"; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if ((${#missing[@]})); then
  printf 'Missing build tools:\n' >&2
  printf '  %s\n' "${missing[@]}" >&2
  echo "Install them first; no source files have been changed." >&2
  exit 2
fi

MAKE_VARS=(ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- \
  "CC=clang-${LLVM_VER}" "LD=ld.lld-${LLVM_VER}" \
  "AR=llvm-ar-${LLVM_VER}" "NM=llvm-nm-${LLVM_VER}" \
  "OBJCOPY=llvm-objcopy-${LLVM_VER}" "OBJDUMP=llvm-objdump-${LLVM_VER}" \
  "READELF=llvm-readelf-${LLVM_VER}" "OBJSIZE=llvm-size-${LLVM_VER}" \
  "STRIP=llvm-strip-${LLVM_VER}" "HOSTCC=clang-${LLVM_VER}" \
  "HOSTCXX=clang++-${LLVM_VER}" PYTHON=python3 PYTHON3=python3 \
  "LOCALVERSION=${LOCALVERSION}")

mkdir -p "$OUT"
cp "$BASE_DIR/running-4.19.config" "$OUT/.config"

make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" olddefconfig

for sym in CONFIG_ARCH_MSM8953 CONFIG_ARCH_SDM450 CONFIG_MACH_XIAOMI_MSM8953 \
           CONFIG_MACH_XIAOMI_YSL CONFIG_BTFM_SLIM CONFIG_BTFM_SLIM_WCN3990; do
  if ! grep -qx "${sym}=y" "$OUT/.config"; then
    echo "ERROR: required config ${sym}=y is missing after olddefconfig." >&2
    exit 3
  fi
done

REL="$(make -s -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" kernelrelease)"
EXPECTED="4.19.325-cip136-st20-perf-g1d8096f7bdf2"
echo "Kernel release: $REL"
if [[ "$REL" != "$EXPECTED" ]]; then
  echo "ERROR: release mismatch; expected $EXPECTED so existing module vermagic remains compatible." >&2
  exit 4
fi

echo "Building Image.gz-dtb and all configured modules with -j${JOBS}..."
make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" -j"$JOBS" Image.gz-dtb modules

rm -rf "$OUT/mod_install" "$PKG"
make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" \
  INSTALL_MOD_PATH="$OUT/mod_install" modules_install

IMAGE="$OUT/arch/arm64/boot/Image.gz-dtb"
MODDIR="$OUT/mod_install/lib/modules/$REL"
[[ -s "$IMAGE" ]] || { echo "ERROR: Image.gz-dtb was not produced." >&2; exit 5; }
[[ -d "$MODDIR" ]] || { echo "ERROR: modules_install output is missing." >&2; exit 6; }

mkdir -p "$PKG/lib/modules"
cp "$IMAGE" "$PKG/Image.gz-dtb"
cp "$OUT/System.map" "$PKG/System.map"
cp "$OUT/.config" "$PKG/kernel.config"
cp -a "$MODDIR" "$PKG/lib/modules/"
cat > "$PKG/BUILD_INFO.txt" <<INFO
Kernel release: $REL
Architecture: arm64 / Qualcomm MSM8953 (Redmi S2 / YSL)
Toolchain: LLVM/Clang $LLVM_VER
Jobs: $JOBS
Contents: Image.gz-dtb, System.map, kernel.config, installed kernel modules.
This is not a boot.img or flashable recovery ZIP. Repack with the device's
matching boot ramdisk and install the matching modules in the ROM's module path.
INFO

OUTZIP="$BASE_DIR/ysl-4.19.325-build-output.zip"
rm -f "$OUTZIP"
(cd "$PKG" && zip -qr "$OUTZIP" .)
echo
echo "BUILD SUCCESS"
echo "Image: $IMAGE"
echo "Modules: $MODDIR"
echo "Package: $OUTZIP"
