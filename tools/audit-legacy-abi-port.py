#!/usr/bin/env python3
"""Read-only source inventory for the legacy RR 4.19 kernel ABI port."""
from pathlib import Path
import re, sys

gold = Path(sys.argv[1]).resolve()
target = Path(sys.argv[2]).resolve()
roots = ("drivers", "include", "sound")
needles = {
    "ION legacy userspace ABI": (b"ION_IOC_ALLOC", b"ION_IOC_FREE", b"/dev/ion"),
    "KGSL userspace ABI": (b"KGSL_IOC", b"/dev/kgsl-3d0", b"kgsl-3d0"),
    "MSM camera legacy ABI": (b"MSM_CAM_IOCTL", b"msm_camera", b"MSM_CAMERA"),
    "MSM framebuffer ABI": (b"msm_fb_type", b"FBIOGET_FSCREENINFO", b"mdss_fb"),
    "QDSP6 legacy audio": (b"Q6VOICE", b"msm-pcm-routing", b"AFE_PORT_ID"),
}
legacy_paths = (
    "drivers/staging/android/ion",
    "drivers/gpu/msm",
    "drivers/media/platform/msm/camera_v2",
    "drivers/video/fbdev/msm",
    "sound/soc/msm",
)

def files(root):
    for base in roots:
        p = root / base
        if p.exists():
            yield from (x for x in p.rglob("*") if x.is_file() and x.suffix in
                        (".c", ".h", ".S", ".dtsi", ".dts", ".Kconfig", ".config", ".mk"))

def scan(root):
    result = {k: [] for k in needles}
    for p in files(root):
        try:
            data = p.read_bytes()
        except OSError:
            continue
        rel = str(p.relative_to(root))
        for label, tokens in needles.items():
            hits = [t.decode() for t in tokens if t in data]
            if hits:
                result[label].append((rel, hits))
    return result

def path_inventory(root):
    out = {}
    for rel in legacy_paths:
        p = root / rel
        out[rel] = sum(1 for x in p.rglob("*") if x.is_file()) if p.exists() else 0
    return out

print("=== SOURCE IDENTITIES ===")
for name, root in (("golden-4.19", gold), ("target-7.1.3", target)):
    print(f"{name}: {root}")
    for path, count in path_inventory(root).items():
        print(f"  {path}: {count} files")
    print()
gs, ts = scan(gold), scan(target)
print("=== LEGACY ABI TOKEN LOCATIONS ===")
for label in needles:
    print(f"\n[{label}]")
    for name, result in (("4.19", gs), ("7.1.3", ts)):
        hits = result[label]
        print(f"  {name}: {len(hits)} source files")
        for path, tokens in hits[:30]:
            print(f"    {path}: {', '.join(tokens)}")
        if len(hits) > 30:
            print(f"    ... {len(hits)-30} more")
print("\n=== INTERPRETATION ===")
print("This is a source-presence inventory, not proof of ABI equivalence or a successful port.")
print("A target-side token hit may be documentation or a partial compatibility shim.")
print("Each missing legacy ABI must be ported with its dependencies, Kconfig, Makefiles, headers,")
print("device-tree bindings, memory/IOMMU integration, and runtime ioctl behavior audited.")
