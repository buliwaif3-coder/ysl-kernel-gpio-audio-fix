#!/usr/bin/env python3
from pathlib import Path
import struct, hashlib

FILES = ["p54-head.bin", "p54-tail.bin", "p56-head.bin", "p56-tail.bin"]
MAGICS = {
    "EXT4 superblock magic": b"\x53\xef",
    "EROFS": b"\xe2\xe1\xf5\xe0",
    "F2FS": b"\x10\x20\xf5\xf2",
    "SquashFS": b"hsqs",
    "Android sparse": b"\x3a\xff\x26\xed",
    "LUKS": b"LUKS\xba\xbe",
}
def u32(b, off): return struct.unpack_from("<I", b, off)[0]
def report_file(name):
    p = Path(name)
    if not p.exists():
        return [f"{name}: MISSING"]
    b = p.read_bytes()
    nz = [i for i, x in enumerate(b) if x]
    lines = [f"{name}: size={len(b)} bytes sha256={hashlib.sha256(b).hexdigest()}",
             f"  nonzero_bytes={len(nz)} first_nonzero={nz[0] if nz else 'none'} last_nonzero={nz[-1] if nz else 'none'}"]
    if name == "p54-head.bin" and len(b) >= 2048 and b[1080:1082] == b"\x53\xef":
        blocks = u32(b, 1028)
        log_block = u32(b, 1048)
        block_size = 1024 << log_block
        lines += ["  filesystem=EXT4 (superblock at byte 1024)",
                  f"  blocks={blocks} block_size={block_size} filesystem_bytes={blocks * block_size}",
                  f"  blocks_per_group={u32(b,1056)} inodes_per_group={u32(b,1064)}",
                  f"  uuid={b[1128:1144].hex()}"]
    for label, magic in MAGICS.items():
        offsets=[]; start=0
        while True:
            pos=b.find(magic,start)
            if pos<0: break
            offsets.append(pos); start=pos+1
            if len(offsets)>=20: break
        if offsets: lines.append(f"  signature {label}: offsets={offsets}")
    if name == "p56-head.bin":
        lines.append("  first_64_bytes_at_4096=" + b[4096:4160].hex(" "))
        if b[1024:1026] != b"\x53\xef":
            lines.append("  note=no EXT4 superblock at the standard byte-1024 location in this sample")
    return lines

out=["YSL partition sample forensic report", "Read-only analysis of 1 MiB head/tail samples.", ""]
for f in FILES: out += report_file(f) + [""]
Path("partition-sample-report.txt").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
