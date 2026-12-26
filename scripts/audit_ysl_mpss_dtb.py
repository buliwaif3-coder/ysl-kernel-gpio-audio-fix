#!/usr/bin/env python3
"""Audit the embedded YSL FDT in an Android boot v2 image."""

import argparse
import struct
from pathlib import Path

ANDROID_MAGIC = b"ANDROID!"
FDT_MAGIC = b"\xd0\x0d\xfe\xed"
PAGE_FIELDS = {
    "recovery_dtbo_size": 1632,
    "header_size": 1644,
    "dtb_size": 1648,
}


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def align(value: int, alignment: int) -> int:
    return (value + alignment - 1) // alignment * alignment


def inner_boot_dtb_region(image: bytes):
    candidates = []
    cursor = 0
    while True:
        offset = image.find(ANDROID_MAGIC, cursor)
        if offset < 0:
            break
        cursor = offset + 1
        if offset + 1660 > len(image):
            continue
        kernel_size = u32(image, offset + 8)
        ramdisk_size = u32(image, offset + 16)
        second_size = u32(image, offset + 24)
        page_size = u32(image, offset + 36)
        header_version = u32(image, offset + 40)
        if (
            header_version != 2
            or page_size not in (2048, 4096)
            or kernel_size < 5 * 1024 * 1024
            or ramdisk_size < 512 * 1024
        ):
            continue

        dtb_size = u32(image, offset + PAGE_FIELDS["dtb_size"])
        recovery_dtbo_size = u32(image, offset + PAGE_FIELDS["recovery_dtbo_size"])
        kernel_start = offset + page_size
        ramdisk_start = align(kernel_start + kernel_size, page_size)
        second_start = align(ramdisk_start + ramdisk_size, page_size)
        after_second = align(second_start + second_size, page_size)
        dtb_start = align(after_second + recovery_dtbo_size, page_size)
        if not dtb_size or dtb_start + dtb_size > len(image):
            continue
        candidates.append((offset, dtb_start, dtb_size, kernel_size, ramdisk_size))

    if not candidates:
        raise ValueError("No inner Android boot v2 image with a valid DTB region found")
    # The outer LK2nd wrapper is small; the inner Linux boot image has the large kernel.
    return max(candidates, key=lambda item: item[3])


def parse_fdt(blob: bytes):
    if len(blob) < 40 or blob[:4] != FDT_MAGIC:
        raise ValueError("invalid FDT magic")
    (
        _magic,
        total_size,
        off_struct,
        off_strings,
        _off_mem_rsvmap,
        _version,
        _last_comp_version,
        _boot_cpuid_phys,
        size_strings,
        size_struct,
    ) = struct.unpack_from(">10I", blob, 0)
    if total_size > len(blob) or off_struct + size_struct > total_size:
        raise ValueError("invalid FDT section bounds")

    strings = blob[off_strings : off_strings + size_strings]
    structure = blob[off_struct : off_struct + size_struct]
    pos = 0
    stack = []
    nodes = {}

    def read_string(buf: bytes, start: int):
        end = buf.find(b"\0", start)
        if end < 0:
            raise ValueError("unterminated FDT string")
        return buf[start:end].decode("ascii", "replace"), end + 1

    while pos + 4 <= len(structure):
        token = struct.unpack_from(">I", structure, pos)[0]
        pos += 4
        if token == 1:  # FDT_BEGIN_NODE
            name, pos = read_string(structure, pos)
            pos = align(pos, 4)
            stack.append(name)
            path = "/" + "/".join(part for part in stack if part)
            nodes.setdefault(path, {})
        elif token == 2:  # FDT_END_NODE
            if stack:
                stack.pop()
        elif token == 3:  # FDT_PROP
            length, name_offset = struct.unpack_from(">II", structure, pos)
            pos += 8
            prop_name, _ = read_string(strings, name_offset)
            value = structure[pos : pos + length]
            pos = align(pos + length, 4)
            path = "/" + "/".join(part for part in stack if part)
            nodes.setdefault(path, {})[prop_name] = value
        elif token == 4:  # FDT_NOP
            continue
        elif token == 9:  # FDT_END
            break
        else:
            raise ValueError(f"unknown FDT token {token}")
    return nodes, total_size


def strings_prop(props, name):
    raw = props.get(name, b"")
    return [part.decode("ascii", "replace") for part in raw.split(b"\0") if part]


def audit_image(path: Path):
    image = path.read_bytes()
    inner_offset, dtb_start, dtb_size, kernel_size, ramdisk_size = inner_boot_dtb_region(image)
    region = image[dtb_start : dtb_start + dtb_size]
    cursor = 0
    index = 0
    ysl_matches = []

    while cursor + 40 <= len(region):
        start = region.find(FDT_MAGIC, cursor)
        if start < 0:
            break
        try:
            nodes, total_size = parse_fdt(region[start:])
        except ValueError:
            cursor = start + 4
            continue

        root = nodes.get("/", {})
        model = strings_prop(root, "model")
        compatible = strings_prop(root, "compatible")
        if "xiaomi,ysl" in compatible or any("Redmi S2" in item for item in model):
            mpss = [
                (node_path, props)
                for node_path, props in nodes.items()
                if "qcom,msm8953-mss-pil" in strings_prop(props, "compatible")
            ]
            reserved_names = set(nodes)
            rmtfs_nodes = [
                (node_path, props)
                for node_path, props in nodes.items()
                if "qcom,rmtfs-mem" in strings_prop(props, "compatible")
            ]
            rmtfs_client_ids = []
            for _node_path, props in rmtfs_nodes:
                raw_id = props.get("qcom,client-id", b"")
                if len(raw_id) == 4:
                    rmtfs_client_ids.append(struct.unpack(">I", raw_id)[0])

            ysl_matches.append(
                {
                    "index": index,
                    "model": model,
                    "compatible": compatible,
                    "mpss": [
                        {
                            "path": node_path,
                            "status": strings_prop(props, "status"),
                        }
                        for node_path, props in mpss
                    ],
                    "mpss_reserved": any("/mpss@" in node for node in reserved_names),
                    "mba_reserved": any("/mba@" in node for node in reserved_names),
                    "rmtfs_nodes": [node for node, _props in rmtfs_nodes],
                    "rmtfs_client_ids": rmtfs_client_ids,
                }
            )

        cursor = start + total_size
        index += 1

    if not ysl_matches:
        raise ValueError("No FDT with model Xiaomi Redmi S2/Y2 and compatible xiaomi,ysl found")

    good = [
        item
        for item in ysl_matches
        if item["mpss"]
        and any("okay" in node["status"] for node in item["mpss"])
        and item["mpss_reserved"]
        and item["mba_reserved"]
        and item["rmtfs_nodes"]
        and 1 in item["rmtfs_client_ids"]
    ]
    if not good:
        raise ValueError("YSL DTB found, but MPSS/RMTFS status or reserved-memory checks failed")

    item = good[0]
    return [
        f"IMAGE={path}",
        f"INNER_BOOT_OFFSET=0x{inner_offset:x}",
        f"INNER_KERNEL_BYTES={kernel_size}",
        f"INNER_RAMDISK_BYTES={ramdisk_size}",
        f"DTB_REGION_OFFSET=0x{dtb_start:x}",
        f"DTB_REGION_BYTES={dtb_size}",
        f"YSL_DTB_INDEX={item['index']}",
        f"MODEL={' | '.join(item['model'])}",
        f"COMPATIBLE={' | '.join(item['compatible'])}",
        f"MPSS_NODE={item['mpss'][0]['path']}",
        f"MPSS_STATUS={' | '.join(item['mpss'][0]['status'])}",
        f"MPSS_RESERVED={item['mpss_reserved']}",
        f"MBA_RESERVED={item['mba_reserved']}",
        f"RMTFS_NODES={' | '.join(item['rmtfs_nodes'])}",
        f"RMTFS_CLIENT_IDS={','.join(str(x) for x in item['rmtfs_client_ids'])}",
        "STATUS=YSL_MPSS_ENABLED_AND_RMTFS_MEMORY_PRESENT",
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    for image in args.images:
        print("\n".join(audit_image(image)))
        print()


if __name__ == "__main__":
    main()
