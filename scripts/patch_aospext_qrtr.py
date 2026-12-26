#!/usr/bin/env python3
from pathlib import Path

root = Path("external-aospext")

def replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact match, found {count}")
    path.write_text(text.replace(old, new, 1))

libqmi = root / "meson_libqmi.mk"
modemmanager = root / "meson_modemmanager.mk"

replace_once(
    libqmi,
    "LOCAL_SHARED_LIBRARIES := libc libglib-2.0 libgio-2.0 libgobject-2.0",
    "LOCAL_SHARED_LIBRARIES := libc libglib-2.0 libgio-2.0 libgobject-2.0 libqrtr-glib",
    "libqmi shared-library dependency",
)
replace_once(
    libqmi,
    "MESON_GEN_PKGCONFIGS := glib-2.0:2.75.1 gio-2.0:2.75.1 gio-unix-2.0:2.75.1 gobject-2.0:2.75.1",
    "MESON_GEN_PKGCONFIGS := glib-2.0:2.75.1 gio-2.0:2.75.1 gio-unix-2.0:2.75.1 gobject-2.0:2.75.1 qrtr-glib:1.5.0",
    "libqmi pkg-config dependency",
)
replace_once(libqmi, "-Dqrtr=false", "-Dqrtr=true", "libqmi QRTR option")

replace_once(
    modemmanager,
    "LOCAL_SHARED_LIBRARIES := libc libexpat libglib-2.0 libgio-2.0 libgobject-2.0 libgmodule-2.0 libdbus-1 libqmi-glib libgudev-1.0",
    "LOCAL_SHARED_LIBRARIES := libc libexpat libglib-2.0 libgio-2.0 libgobject-2.0 libgmodule-2.0 libdbus-1 libqmi-glib libgudev-1.0 libqrtr-glib",
    "ModemManager shared-library dependency",
)
replace_once(
    modemmanager,
    "MESON_GEN_PKGCONFIGS := glib-2.0:2.75.1 gmodule-2.0:2.75.1 gobject-2.0:2.75.1 gio-2.0:2.75.1 gio-unix-2.0:2.75.1 dbus-1 qmi-glib:1.33.2 gudev-1.0:232",
    "MESON_GEN_PKGCONFIGS := glib-2.0:2.75.1 gmodule-2.0:2.75.1 gobject-2.0:2.75.1 gio-2.0:2.75.1 gio-unix-2.0:2.75.1 dbus-1 qmi-glib:1.33.2 gudev-1.0:232 qrtr-glib:1.5.0",
    "ModemManager pkg-config dependency",
)
replace_once(modemmanager, "-Dqrtr=false", "-Dqrtr=true", "ModemManager QRTR option")

for path in (libqmi, modemmanager):
    data = path.read_text()
    if "-Dqrtr=true" not in data or "qrtr-glib:1.5.0" not in data or "libqrtr-glib" not in data:
        raise SystemExit(f"QRTR integration incomplete in {path}")
    if "-Dqrtr=false" in data:
        raise SystemExit(f"QRTR remains disabled in {path}")

print("AOSPExt libqmi and ModemManager now build with QRTR enabled via libqrtr-glib 1.5.0")
