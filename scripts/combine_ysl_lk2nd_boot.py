#!/usr/bin/env python3
import hashlib
import re
import struct
import zlib
from pathlib import Path

SECTOR = 512 * 1024
RELEASE_BOOT_SHA = "9409db3dbfa8649eaa27741f6d2ee2dba0aa5b1d66b19f7dfdfdd1eb03a76b8a"
RELEASE_RECOVERY_SHA = "43c735fdd58d6ac8964da548453106b8e12419fc1d3ee00ac651bc619c8b034e"
LINUX_VERSION = b"Linux version 7.1.3-msm8953+"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]

def align(value, page):
    return (value + page - 1) // page * page

def parse_lk2nd_qcdt(image):
    if image[:8] != b"ANDROID!":
        raise SystemExit("Built LK2nd image has no Android boot magic")
    kernel_size = u32(image, 8)
    ramdisk_size = u32(image, 16)
    second_size = u32(image, 24)
    page = u32(image, 36)
    dt_size = u32(image, 40)  # LK2nd's outer header stores QCDT size here.
    if page not in (2048, 4096, 8192, 16384):
        raise SystemExit(f"Unexpected LK2nd page size {page}")
    dt_off = page + align(kernel_size, page) + align(ramdisk_size, page) + align(second_size, page)
    dtb = image[dt_off:dt_off + dt_size]
    if len(dtb) != dt_size or dtb[:4] != b"QCDT":
        raise SystemExit("Built LK2nd image has no valid QCDT table")
    magic, version, count = struct.unpack_from("<4sII", dtb, 0)
    if version != 2:
        raise SystemExit(f"Unsupported QCDT version {version}")
    records = []
    for i in range(count):
        soc, platform, board, soc_rev, off, size = struct.unpack_from("<6I", dtb, 12 + 24 * i)
        blob = dtb[off:off + size]
        records.append((soc, platform, board, soc_rev, off, size, blob))
    ysl = [
        r for r in records
        if r[0] == 0x125 and r[1] == 0x8 and r[2] == 0 and b"xiaomi,ysl" in r[6].lower()
    ]
    if not ysl:
        raise SystemExit("FAIL: built LK2nd QCDT has no MSM8953 / YSL board-id 8 entry")
    return {
        "kernel_size": kernel_size,
        "page_size": page,
        "qcdt_size": dt_size,
        "qcdt_version": version,
        "qcdt_records": count,
        "ysl_record_count": len(ysl),
        "qcdt_sha256": sha(dtb),
        "ysl_records": [
            f"soc=0x{r[0]:x},platform=0x{r[1]:x},board=0x{r[2]:x},soc_rev=0x{r[3]:x},offset=0x{r[4]:x},size=0x{r[5]:x}"
            for r in ysl
        ],
    }

def inspect_inner_boot(image, label):
    if len(image) < SECTOR + 1660 or image[SECTOR:SECTOR + 8] != b"ANDROID!":
        raise SystemExit(f"{label}: missing inner Android boot image at 512 KiB")
    off = SECTOR
    kernel_size = u32(image, off + 8)
    ramdisk_size = u32(image, off + 16)
    second_size = u32(image, off + 24)
    page = u32(image, off + 36)
    version = u32(image, off + 40)
    if version != 2:
        raise SystemExit(f"{label}: expected inner Android boot header v2, got {version}")
    recovery_dtbo_size = u32(image, off + 1632)
    header_size = u32(image, off + 1644)
    dtb_size = u32(image, off + 1648)
    dtb_addr = struct.unpack_from("<Q", image, off + 1652)[0]
    if page not in (2048, 4096, 8192, 16384):
        raise SystemExit(f"{label}: invalid inner page size {page}")
    kernel_off = off + page
    ramdisk_off = kernel_off + align(kernel_size, page)
    second_off = ramdisk_off + align(ramdisk_size, page)
    recovery_dtbo_off = second_off + align(second_size, page)
    dtb_off = recovery_dtbo_off + align(recovery_dtbo_size, page)
    kernel = image[kernel_off:kernel_off + kernel_size]
    ramdisk = image[ramdisk_off:ramdisk_off + ramdisk_size]
    dtb = image[dtb_off:dtb_off + dtb_size]
    if len(kernel) != kernel_size or len(ramdisk) != ramdisk_size or len(dtb) != dtb_size:
        raise SystemExit(f"{label}: inner boot components exceed image bounds")
    if not dtb_size or b"xiaomi,ysl" not in dtb.lower():
        raise SystemExit(f"{label}: inner DTB payload does not contain xiaomi,ysl")
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        expanded = dec.decompress(kernel) + dec.flush()
    except zlib.error as e:
        raise SystemExit(f"{label}: inner kernel is not a valid gzip stream: {e}")
    if LINUX_VERSION not in expanded:
        found = re.search(rb"Linux version [^\x00\n]{1,160}", expanded)
        version_string = found.group(0).decode(errors="replace") if found else "not found"
        raise SystemExit(f"{label}: expected Linux 7.1.3-msm8953+, found {version_string}")
    return {
        "header_version": version,
        "header_size": header_size,
        "kernel_size": kernel_size,
        "ramdisk_size": ramdisk_size,
        "page_size": page,
        "recovery_dtbo_size": recovery_dtbo_size,
        "dtb_size": dtb_size,
        "dtb_addr": f"0x{dtb_addr:x}",
        "kernel_sha256": sha(kernel),
        "ramdisk_sha256": sha(ramdisk),
        "dtb_sha256": sha(dtb),
        "expanded_kernel_sha256": sha(expanded),
        "linux_version": LINUX_VERSION.decode(),
        "ysl_dtb_found": True,
    }

def combine(label, original, lk2nd):
    if len(lk2nd) > SECTOR:
        raise SystemExit(f"LK2nd stage is {len(lk2nd)} bytes; exceeds 512 KiB slot")
    if sha(original) != (RELEASE_BOOT_SHA if label == "boot" else RELEASE_RECOVERY_SHA):
        raise SystemExit(f"{label}: downloaded release image SHA-256 mismatch")
    original_inner = inspect_inner_boot(original, label + " original")
    combined = lk2nd.ljust(SECTOR, b"\x00") + original[SECTOR:]
    if combined[SECTOR:] != original[SECTOR:]:
        raise SystemExit(f"{label}: inner Android boot image was modified")
    combined_inner = inspect_inner_boot(combined, label + " combined")
    if combined_inner != original_inner:
        raise SystemExit(f"{label}: inner Android boot metadata changed unexpectedly")
    out = Path(f"YSL-mainline-{label}-candidate.img")
    out.write_bytes(combined)
    return {
        "source_sha256": sha(original),
        "candidate_sha256": sha(combined),
        "source_bytes": len(original),
        "candidate_bytes": len(combined),
        "lk2nd_bytes": len(lk2nd),
        "inner_boot_unchanged": True,
        "inner": combined_inner,
        "output": str(out),
    }

lk2nd_path = Path("external-lk2nd/build-lk2nd-msm8953/lk2nd.img")
if not lk2nd_path.is_file():
    raise SystemExit(f"Missing LK2nd build output: {lk2nd_path}")
lk2nd = lk2nd_path.read_bytes()
qcdt = parse_lk2nd_qcdt(lk2nd)
if len(lk2nd) > SECTOR:
    raise SystemExit("LK2nd output does not fit in the 512 KiB first-stage slot")

boot = Path("boot.img").read_bytes()
recovery = Path("recovery.img").read_bytes()
boot_result = combine("boot", boot, lk2nd)
recovery_result = combine("recovery", recovery, lk2nd)

lines = [
    "YSL Android 17 / Linux 7.1.3 combined boot candidate audit",
    "STATUS=BUILT_AND_STRUCTURALLY_VERIFIED_NOT_FLASHED",
    f"lk2nd_source_commit={Path('lk2nd-source-commit.txt').read_text().strip()}",
    f"lk2nd_bytes={len(lk2nd)}",
    f"lk2nd_sha256={sha(lk2nd)}",
    f"lk2nd_qcdt_version={qcdt['qcdt_version']}",
    f"lk2nd_qcdt_records={qcdt['qcdt_records']}",
    f"lk2nd_ysl_record_count={qcdt['ysl_record_count']}",
    f"lk2nd_qcdt_sha256={qcdt['qcdt_sha256']}",
    *[f"lk2nd_ysl_record={x}" for x in qcdt["ysl_records"]],
]
for label, result in (("boot", boot_result), ("recovery", recovery_result)):
    lines.extend([
        f"{label}_source_sha256={result['source_sha256']}",
        f"{label}_candidate_sha256={result['candidate_sha256']}",
        f"{label}_source_bytes={result['source_bytes']}",
        f"{label}_candidate_bytes={result['candidate_bytes']}",
        f"{label}_inner_boot_unchanged={result['inner_boot_unchanged']}",
        f"{label}_inner_header_version={result['inner']['header_version']}",
        f"{label}_inner_kernel_size={result['inner']['kernel_size']}",
        f"{label}_inner_ramdisk_size={result['inner']['ramdisk_size']}",
        f"{label}_inner_dtb_size={result['inner']['dtb_size']}",
        f"{label}_inner_linux_version={result['inner']['linux_version']}",
        f"{label}_inner_ysl_dtb_found={result['inner']['ysl_dtb_found']}",
    ])
Path("YSL-mainline-boot-candidate-audit.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
