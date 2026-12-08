
#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC="$BASE_DIR/msm-4.19-mi8953-latest"
OUT="$BASE_DIR/out-ysl-4.19"
PKG="$BASE_DIR/ysl-4.19.325-build-output"
EARLY="$BASE_DIR/early-artifact"
LLVM_VER="${LLVM_VER:-13}"
JOBS="${JOBS:-4}"
STAGE="${1:-all}"
LOCALVERSION="-g1d8096f7bdf2"
EXPECTED="4.19.325-cip136-st20-perf-g1d8096f7bdf2"

case "$STAGE" in
  kernel-only|modules-only|all) ;;
  *) echo "Usage: $0 [kernel-only|modules-only|all]" >&2; exit 64 ;;
esac

if [[ ! -d "$SRC" ]]; then
  echo "ERROR: kernel source directory missing: $SRC" >&2
  exit 1
fi

need=(bison flex bc m4 pahole python3 make rsync zip depmod
      "clang-${LLVM_VER}" "clang++-${LLVM_VER}" "ld.lld-${LLVM_VER}"
      "llvm-ar-${LLVM_VER}" "llvm-nm-${LLVM_VER}"
      "llvm-objcopy-${LLVM_VER}" "llvm-objdump-${LLVM_VER}"
      "llvm-readelf-${LLVM_VER}" "llvm-size-${LLVM_VER}"
      "llvm-strip-${LLVM_VER}" aarch64-linux-gnu-gcc aarch64-linux-gnu-ld
      pkg-config openssl)
missing=()
for tool in "${need[@]}"; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if (("${#missing[@]}")); then
  printf 'Missing build tools:\n' >&2
  printf '  %s\n' "${missing[@]}" >&2
  exit 2
fi

MAKE_VARS=(ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu-
  "CC=clang-${LLVM_VER}" "LD=ld.lld-${LLVM_VER}"
  "AR=llvm-ar-${LLVM_VER}" "NM=llvm-nm-${LLVM_VER}"
  "OBJCOPY=llvm-objcopy-${LLVM_VER}" "OBJDUMP=llvm-objdump-${LLVM_VER}"
  "READELF=llvm-readelf-${LLVM_VER}" "OBJSIZE=llvm-size-${LLVM_VER}"
  "STRIP=llvm-strip-${LLVM_VER}" "HOSTCC=clang-${LLVM_VER}"
  "HOSTCXX=clang++-${LLVM_VER}" PYTHON=python3 PYTHON3=python3
  "LOCALVERSION=${LOCALVERSION}")

prepare_config() {
  mkdir -p "$OUT"
  [[ -s "$BASE_DIR/running-4.19.config" ]] || { echo "ERROR: running-4.19.config is missing." >&2; exit 1; }
  [[ -s "$BASE_DIR/patches/YSL_4.19_Kaite_active_branch_candidate.patch" ]] || { echo "ERROR: YSL kernel patch is missing." >&2; exit 1; }

  # Keep the restored Kbuild tree intact when the inputs have not changed.
  # Reset .config only when the source config, patch, or build script changes.
  local input_hash saved_hash
  input_hash="$(
    {
      sha256sum "$BASE_DIR/running-4.19.config" | awk '{print $1}'
      sha256sum "$BASE_DIR/patches/YSL_4.19_Kaite_active_branch_candidate.patch" | awk '{print $1}'
      sha256sum "$BASE_DIR/build_ysl_4.19.sh" | awk '{print $1}'
      printf 'LLVM_VER=%s\nLOCALVERSION=%s\nEXPECTED=%s\n' \
        "$LLVM_VER" "$LOCALVERSION" "$EXPECTED"
    } | sha256sum | awk '{print $1}'
  )"
  saved_hash=""
  [[ -s "$OUT/.ysl-build-input.sha256" ]] && saved_hash="$(cat "$OUT/.ysl-build-input.sha256")"
  if [[ ! -s "$OUT/.config" || "$saved_hash" != "$input_hash" ]]; then
    echo "Build inputs changed or no cached config marker; refreshing .config."
    cp "$BASE_DIR/running-4.19.config" "$OUT/.config"
    printf '%s\n' "$input_hash" > "$OUT/.ysl-build-input.sha256"
  else
    echo "Build inputs unchanged; preserving cached .config and Kbuild objects."
  fi

  # The source checkout is intentionally modified by the camera patches.
  # Disable Kbuild's automatic SCM suffix so a patched/dirty tree does not
  # append a second -g<sha>-dirty to the explicitly pinned LOCALVERSION.
  "$SRC/scripts/config" --file "$OUT/.config" --disable LOCALVERSION_AUTO
  make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" olddefconfig
  grep -qx '# CONFIG_LOCALVERSION_AUTO is not set' "$OUT/.config" || {
    echo "ERROR: CONFIG_LOCALVERSION_AUTO could not be disabled." >&2
    exit 3
  }

  local required_symbols=(CONFIG_ARCH_MSM8953 CONFIG_ARCH_SDM450 CONFIG_MACH_XIAOMI_MSM8953 CONFIG_MACH_XIAOMI_YSL CONFIG_BTFM_SLIM CONFIG_BTFM_SLIM_WCN3990)
  for sym in "${required_symbols[@]}"; do
    grep -qx "${sym}=y" "$OUT/.config" || { echo "ERROR: required config ${sym}=y is missing." >&2; exit 3; }
  done

  local rel
  rel="$(make -s -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" kernelrelease)"
  echo "Kernel release: $rel"
  [[ "$rel" == "$EXPECTED" ]] || { echo "ERROR: expected kernel release $EXPECTED." >&2; exit 4; }
}

check_existing_build() {
  [[ -s "$OUT/.config" ]] || { echo "ERROR: .config missing; run kernel-only first." >&2; exit 5; }
  [[ -s "$OUT/arch/arm64/boot/Image.gz-dtb" ]] || { echo "ERROR: Image.gz-dtb missing; run kernel-only first." >&2; exit 5; }
  [[ -s "$OUT/System.map" ]] || { echo "ERROR: System.map missing; run kernel-only first." >&2; exit 5; }

  local rel
  rel="$(make -s -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" kernelrelease)"
  [[ "$rel" == "$EXPECTED" ]] || { echo "ERROR: kernel release mismatch: $rel" >&2; exit 4; }
}

build_kernel() {
  prepare_config
  echo "Building Image.gz-dtb with -j${JOBS}..."
  make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" -j"$JOBS" Image.gz-dtb

  local image="$OUT/arch/arm64/boot/Image.gz-dtb"
  [[ -s "$image" ]] || { echo "ERROR: Image.gz-dtb was not produced." >&2; exit 6; }

  mkdir -p "$EARLY"
  cp "$image" "$EARLY/Image.gz-dtb"
  echo "KERNEL BUILD SUCCESS: $EARLY/Image.gz-dtb"
}

build_modules_and_package() {
  check_existing_build
  echo "Building modules with -j${JOBS}..."
  make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" -j"$JOBS" modules

  rm -rf "$OUT/mod_install" "$PKG"
  make -C "$SRC" O="$OUT" "${MAKE_VARS[@]}" INSTALL_MOD_PATH="$OUT/mod_install" modules_install

  local moddir="$OUT/mod_install/lib/modules/$EXPECTED"
  [[ -d "$moddir" ]] || { echo "ERROR: modules_install output missing: $moddir" >&2; exit 7; }

  mkdir -p "$PKG/lib/modules"
  cp "$OUT/arch/arm64/boot/Image.gz-dtb" "$PKG/Image.gz-dtb"
  cp "$OUT/System.map" "$PKG/System.map"
  cp "$OUT/.config" "$PKG/kernel.config"
  cp -a "$moddir" "$PKG/lib/modules/"

  cat > "$PKG/BUILD_INFO.txt" <<INFO
Kernel release: $EXPECTED
Architecture: arm64 / Qualcomm MSM8953 (Redmi S2 / YSL)
Toolchain: LLVM/Clang $LLVM_VER
Jobs: $JOBS
Contents: Image.gz-dtb, System.map, kernel.config, installed kernel modules.
INFO

  echo "Build output directory prepared:"
  du -sh "$PKG"
  echo "Largest build output files:"
  find "$PKG" -type f -printf "%s %p\\n" | sort -nr | head -20
  [[ -s "$PKG/Image.gz-dtb" && -s "$PKG/System.map" && -s "$PKG/kernel.config" && -s "$PKG/BUILD_INFO.txt" ]] || {
    echo "ERROR: build output is incomplete." >&2
    exit 8
  }
  echo "MODULES BUILD SUCCESS: $PKG"
}

case "$STAGE" in
  kernel-only) build_kernel ;;
  modules-only) build_modules_and_package ;;
  all) build_kernel; build_modules_and_package ;;
esac
