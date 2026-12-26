#!/usr/bin/env python3
import hashlib
import stat
import zipfile
from pathlib import Path

boot_path = Path("YSL-mainline-boot-candidate.img")
audit_path = Path("YSL-mainline-boot-candidate-audit.txt")
if not boot_path.is_file() or not audit_path.is_file():
    raise SystemExit("Missing verified boot candidate or audit report")

boot = boot_path.read_bytes()
boot_sha = hashlib.sha256(boot).hexdigest()
audit = audit_path.read_text()
if "STATUS=BUILT_AND_STRUCTURALLY_VERIFIED_NOT_FLASHED" not in audit:
    raise SystemExit("Audit status is not a verified, unflashed candidate")
if "boot_inner_boot_unchanged=True" not in audit or "boot_inner_ysl_dtb_found=True" not in audit:
    raise SystemExit("Inner boot image verification did not pass")
if len(boot) != 17180672:
    raise SystemExit(f"Unexpected candidate boot size: {len(boot)}")
if f"boot_candidate_sha256={boot_sha}" not in audit:
    raise SystemExit("Candidate image SHA-256 does not match the audit report")

flash_binary = f'''#!/sbin/sh
OUTFD="$2"
ZIPFILE="$3"
BOOT_BACKUP="/sdcard/ysl-original-boot.img"
EXPECTED_SHA="{boot_sha}"
EXPECTED_IMAGE_SIZE="{len(boot)}"
PARTITION_SIZE="67108864"

ui_print() {{
  echo "ui_print $1" >&$OUTFD
  echo "ui_print" >&$OUTFD
}}
abort() {{
  ui_print "ERROR: $1"
  exit 1
}}
sha256_file() {{
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{{print $1}}'
  elif command -v toybox >/dev/null 2>&1; then
    toybox sha256sum "$1" | awk '{{print $1}}'
  elif command -v busybox >/dev/null 2>&1; then
    busybox sha256sum "$1" | awk '{{print $1}}'
  else
    return 1
  fi
}}
unzip_boot() {{
  if command -v unzip >/dev/null 2>&1; then
    unzip -p "$ZIPFILE" boot.img > "$1"
  elif command -v busybox >/dev/null 2>&1; then
    busybox unzip -p "$ZIPFILE" boot.img > "$1"
  else
    return 1
  fi
}}

DEVICE="$(getprop ro.product.device)"
VENDOR_DEVICE="$(getprop ro.product.vendor.device)"
[ "$DEVICE" = "ysl" ] || [ "$VENDOR_DEVICE" = "ysl" ] || abort "This package is only for Redmi S2/Y2 (ysl). Detected: $DEVICE / $VENDOR_DEVICE"

if [ -b /dev/block/bootdevice/by-name/boot ]; then
  BOOT_DEV="/dev/block/bootdevice/by-name/boot"
elif [ -b /dev/block/by-name/boot ]; then
  BOOT_DEV="/dev/block/by-name/boot"
else
  abort "Cannot locate the boot partition"
fi

TMP="/tmp/ysl-713-boot-test"
mkdir -p "$TMP" || abort "Cannot create temporary directory"
unzip_boot "$TMP/boot.img" || abort "Cannot extract boot.img from ZIP"
IMAGE_SIZE="$(wc -c < "$TMP/boot.img" | tr -d ' ')"
[ "$IMAGE_SIZE" = "$EXPECTED_IMAGE_SIZE" ] || abort "Candidate image size mismatch"
IMAGE_SHA="$(sha256_file "$TMP/boot.img")" || abort "No SHA-256 utility available"
[ "$IMAGE_SHA" = "$EXPECTED_SHA" ] || abort "Candidate image SHA-256 mismatch"

if [ -f "$BOOT_BACKUP" ]; then
  BACKUP_SIZE="$(wc -c < "$BOOT_BACKUP" | tr -d ' ')"
  [ "$BACKUP_SIZE" = "$PARTITION_SIZE" ] || abort "Existing boot backup has the wrong size; refusing to overwrite it"
  ui_print "Existing original boot backup preserved."
else
  ui_print "Backing up the full 64 MiB boot partition..."
  dd if="$BOOT_DEV" of="$BOOT_BACKUP" bs=2048 count=32768 || abort "Boot backup failed"
  sync
  BACKUP_SIZE="$(wc -c < "$BOOT_BACKUP" | tr -d ' ')"
  [ "$BACKUP_SIZE" = "$PARTITION_SIZE" ] || abort "Boot backup size mismatch; nothing was flashed"
fi

ui_print "Writing YSL-aware LK2nd + Linux 7.1.3 boot image..."
dd if="$TMP/boot.img" of="$BOOT_DEV" bs=2048 count=8389 || abort "Boot partition write failed"
sync

dd if="$BOOT_DEV" of="$TMP/readback.img" bs=2048 count=8389 || abort "Boot readback failed"
READBACK_SHA="$(sha256_file "$TMP/readback.img")" || abort "Cannot hash boot readback"
[ "$READBACK_SHA" = "$EXPECTED_SHA" ] || abort "Boot readback hash mismatch; use the restore ZIP"

ui_print "Boot image written and readback verified."
ui_print "Recovery, system, vendor, modem and EFS partitions were not touched."
ui_print "If Android does not boot, return to TWRP and flash the restore ZIP."
exit 0
'''

restore_binary = '''#!/sbin/sh
OUTFD="$2"
BACKUP="/sdcard/ysl-original-boot.img"
PARTITION_SIZE="67108864"

ui_print() {
  echo "ui_print $1" >&$OUTFD
  echo "ui_print" >&$OUTFD
}
abort() {
  ui_print "ERROR: $1"
  exit 1
}
sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v toybox >/dev/null 2>&1; then
    toybox sha256sum "$1" | awk '{print $1}'
  elif command -v busybox >/dev/null 2>&1; then
    busybox sha256sum "$1" | awk '{print $1}'
  else
    return 1
  fi
}

DEVICE="$(getprop ro.product.device)"
VENDOR_DEVICE="$(getprop ro.product.vendor.device)"
[ "$DEVICE" = "ysl" ] || [ "$VENDOR_DEVICE" = "ysl" ] || abort "This restore is only for Redmi S2/Y2 (ysl)"
[ -f "$BACKUP" ] || abort "Backup not found: $BACKUP"
BACKUP_SIZE="$(wc -c < "$BACKUP" | tr -d ' ')"
[ "$BACKUP_SIZE" = "$PARTITION_SIZE" ] || abort "Backup is not a 64 MiB boot partition image"

if [ -b /dev/block/bootdevice/by-name/boot ]; then
  BOOT_DEV="/dev/block/bootdevice/by-name/boot"
elif [ -b /dev/block/by-name/boot ]; then
  BOOT_DEV="/dev/block/by-name/boot"
else
  abort "Cannot locate the boot partition"
fi

TMP="/tmp/ysl-713-boot-restore"
mkdir -p "$TMP" || abort "Cannot create temporary directory"
BACKUP_SHA="$(sha256_file "$BACKUP")" || abort "No SHA-256 utility available"
ui_print "Restoring saved original boot partition..."
dd if="$BACKUP" of="$BOOT_DEV" bs=2048 count=32768 || abort "Restore write failed"
sync
dd if="$BOOT_DEV" of="$TMP/readback.img" bs=2048 count=32768 || abort "Restore readback failed"
READBACK_SHA="$(sha256_file "$TMP/readback.img")" || abort "Cannot hash restored partition"
[ "$READBACK_SHA" = "$BACKUP_SHA" ] || abort "Restore readback hash mismatch"
ui_print "Original boot partition restored and verified."
exit 0
'''

readme = f"""YSL Linux 7.1.3 LK2nd QCDT test package

STATUS: structurally verified in CI; NOT tested on a physical phone.

Target: Xiaomi Redmi S2 / Redmi Y2 (ysl) only.
This ZIP writes only the boot partition. It does NOT write recovery, system,
vendor, modem, modemst1/modemst2, fsg, or fsc.

Before writing, the installer saves the full 64 MiB boot partition to:
  /sdcard/ysl-original-boot.img

The installer refuses to overwrite an existing backup and verifies the
candidate SHA-256 before writing, then verifies the written bytes.

Candidate boot image:
  bytes: {len(boot)}
  sha256: {boot_sha}

If the phone does not boot:
1. Boot back into TWRP.
2. Flash YSL-RESTORE-ORIGINAL-BOOT-TWRP.zip.
3. The restore ZIP reads /sdcard/ysl-original-boot.img and verifies the
   restored partition.

Do not flash the recovery candidate; it is provided for diagnostics only.
"""

def add_file(zf, name, data, mode=0o644):
    info = zipfile.ZipInfo(name)
    info.compress_type = zipfile.ZIP_STORED
    info.external_attr = (stat.S_IFREG | mode) << 16
    zf.writestr(info, data)

meta = "META-INF/com/google/android/"
flash_zip = Path("YSL-Linux-7.1.3-LK2nd-YSL-QCDT-FIX-TWRP-TEST.zip")
with zipfile.ZipFile(flash_zip, "w") as z:
    add_file(z, meta + "update-binary", flash_binary.encode(), 0o755)
    add_file(z, meta + "updater-script", b"# update-binary performs all installation steps\n")
    add_file(z, "boot.img", boot)
    add_file(z, "README.txt", readme.encode())

restore_zip = Path("YSL-RESTORE-ORIGINAL-BOOT-TWRP.zip")
restore_readme = """Restore package for the YSL 7.1.3 boot test.

This ZIP restores only /boot from /sdcard/ysl-original-boot.img.
It requires the 64 MiB backup created by the test installer.
It does not modify recovery, system, vendor, modem or EFS partitions.
"""
with zipfile.ZipFile(restore_zip, "w") as z:
    add_file(z, meta + "update-binary", restore_binary.encode(), 0o755)
    add_file(z, meta + "updater-script", b"# update-binary performs all restore steps\n")
    add_file(z, "README.txt", restore_readme.encode())

print(f"{flash_zip}: {flash_zip.stat().st_size} bytes sha256={hashlib.sha256(flash_zip.read_bytes()).hexdigest()}")
print(f"{restore_zip}: {restore_zip.stat().st_size} bytes sha256={hashlib.sha256(restore_zip.read_bytes()).hexdigest()}")
