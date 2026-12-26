#!/usr/bin/env python3
from pathlib import Path

root = Path("glodroid/vendor/aospext")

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
    libqmi,
    "TMP_OUT_BIN := qmicli qmi-firmware-update qmi-network qmi-proxy",
    "TMP_OUT_BIN := qmi-firmware-update qmi-network",
    "avoid qmicli/qmi-proxy module collisions with qcom-common vendor variants",
)
replace_once(
    libqmi,
    "    $(foreach bin,$(TMP_OUT_BIN), bin:$(bin)::$(bin):)",
    "    $(foreach bin,$(TMP_OUT_BIN), bin:$(bin)::$(bin):) \\\n    bin:qmicli::qmicli-ysl:",
    "install QRTR-enabled qmicli under a YSL-specific module name",
)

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

# Add the MSM8953 Q6DSP voice-call helper to the same AOSPExt Meson pipeline.
android_mk = root / "Android.mk"
android_data = android_mk.read_text()
include_line = "include $(LOCAL_PATH)/meson_q6voiced.mk\n"
if include_line not in android_data:
    android_mk.write_text(android_data.rstrip() + "\n" + include_line)

q6voiced_recipe = root / "meson_q6voiced.mk"
recipe = """# YSL/MSM8953 Q6DSP voice-call PCM activation helper.
AOSPEXT_PROJECT_NAME := Q6VOICED


ifneq ($(filter true, $(BOARD_BUILD_AOSPEXT_Q6VOICED)),)

LOCAL_PATH := $(call my-dir)
include $(CLEAR_VARS)

LOCAL_SHARED_LIBRARIES := libc libdbus-1 libtinyalsa
MESON_GEN_PKGCONFIGS := dbus-1 tinyalsa

AOSPEXT_GEN_TARGETS := \\
    bin:q6voiced::q6voiced:

LOCAL_MULTILIB := first
include $(LOCAL_PATH)/meson_cross.mk
AOSPEXT_TARGETS_DEP:=$(MESON_GEN_FILES_TARGET)
AOSPEXT_PROJECT_INSTALL_DIR:=$(dir $(AOSPEXT_TARGETS_DEP))/install
AOSPEXT_PROJECT_OUT_INCLUDE_DIR:=
include $(LOCAL_PATH)/aospext_gen_targets.mk

endif # BOARD_BUILD_AOSPEXT_Q6VOICED
"""
if q6voiced_recipe.exists() and q6voiced_recipe.read_text() != recipe:
    raise SystemExit("Refusing to overwrite unexpected meson_q6voiced.mk")
if not q6voiced_recipe.exists():
    q6voiced_recipe.write_text(recipe)
print("AOSPExt includes the YSL Q6DSP voice-call helper recipe")

q6voiced_source = Path("external/q6voiced")
if not q6voiced_source.is_dir():
    raise SystemExit("Pinned external/q6voiced checkout is missing")

# ModemManager Call.StateChanged has signature (i old, i new, u reason).
# Consume all three arguments rather than relying on libdbus ignoring extras.
q6voiced_c = q6voiced_source / "src/q6voiced.c"
old_signal_args = """\t\tint old_state, new_state;

\t\tif (!dbus_message_get_args(msg, err,
\t\t\t\t\t   DBUS_TYPE_INT32, &old_state,
\t\t\t\t\t   DBUS_TYPE_INT32, &new_state,
\t\t\t\t\t   DBUS_TYPE_INVALID))
\t\t\treturn;
"""
new_signal_args = """\t\tint old_state, new_state;
\t\tunsigned int reason;

\t\tif (!dbus_message_get_args(msg, err,
\t\t\t\t\t   DBUS_TYPE_INT32, &old_state,
\t\t\t\t\t   DBUS_TYPE_INT32, &new_state,
\t\t\t\t\t   DBUS_TYPE_UINT32, &reason,
\t\t\t\t\t   DBUS_TYPE_INVALID))
\t\t\treturn;
\t\t(void)reason;
"""
q6voiced_data = q6voiced_c.read_text()
# tinyalsa/asoundlib.h exposes struct timespec in its public prototypes;
# include the defining libc header before tinyalsa rather than suppressing
# the warning or weakening the -Werror host/target build.
if "#include <time.h>" not in q6voiced_data:
    tinyalsa_include = "#include <tinyalsa/asoundlib.h>"
    if q6voiced_data.count(tinyalsa_include) != 1:
        raise SystemExit("q6voiced tinyalsa include did not match pinned source")
    q6voiced_data = q6voiced_data.replace(
        tinyalsa_include, "#include <time.h>\\n" + tinyalsa_include, 1
    )
    q6voiced_c.write_text(q6voiced_data)
elif q6voiced_data.count("#include <time.h>") != 1:
    raise SystemExit("q6voiced has unexpected duplicate time.h includes")
if new_signal_args not in q6voiced_data:
    if q6voiced_data.count(old_signal_args) != 1:
        raise SystemExit("q6voiced ModemManager StateChanged argument block did not match pinned source")
    q6voiced_c.write_text(q6voiced_data.replace(old_signal_args, new_signal_args, 1))
# Make PCM startup transactional: failed TX/RX opens are cleaned up and can be retried.
old_pcm_functions = ["static void q6voiced_open(struct q6voiced *v)","{","\tif (v->tx)","\t\treturn; /* Already active */","","\t/*","\t * Opening the PCM devices starts the stream.","\t * This should be replaced by a codec2codec link probably.","\t */","\tv->tx = pcm_open(v->card, v->device, PCM_IN, &pcm_config_voice_call);","\tv->rx = pcm_open(v->card, v->device, PCM_OUT, &pcm_config_voice_call);","\tif (!pcm_is_ready(v->tx) || pcm_prepare(v->tx))","\t\tperror(\"Failed to open tx\");","\tif (!pcm_is_ready(v->rx) || pcm_prepare(v->rx))","\t\tperror(\"Failed to open rx\");","","\tprintf(\"PCM devices were opened.\\n\");","}","","static void q6voiced_close(struct q6voiced *v)","{","\tif (!v->tx)","\t\treturn; /* Not active */","","\tpcm_close(v->rx);","\tpcm_close(v->tx);","\tv->rx = v->tx = NULL;","","\tprintf(\"PCM devices were closed.\\n\");","}",""]
new_pcm_functions = ["static void q6voiced_close(struct q6voiced *v)","{","\tif (v->rx) {","\t\tpcm_close(v->rx);","\t\tv->rx = NULL;","\t}","\tif (v->tx) {","\t\tpcm_close(v->tx);","\t\tv->tx = NULL;","\t}","}","","static void q6voiced_open(struct q6voiced *v)","{","\tif (v->tx && v->rx)","\t\treturn; /* Already active */","","\t/* Recover cleanly from an earlier partial/failed open. */","\tq6voiced_close(v);","","\t/*","\t * Opening the PCM devices starts the stream.","\t * This should be replaced by a codec2codec link probably.","\t */","\tv->tx = pcm_open(v->card, v->device, PCM_IN, &pcm_config_voice_call);","\tif (!v->tx || !pcm_is_ready(v->tx) || pcm_prepare(v->tx)) {","\t\tfprintf(stderr, \"Failed to prepare tx PCM\\n\");","\t\tgoto fail;","\t}","\tv->rx = pcm_open(v->card, v->device, PCM_OUT, &pcm_config_voice_call);","\tif (!v->rx || !pcm_is_ready(v->rx) || pcm_prepare(v->rx)) {","\t\tfprintf(stderr, \"Failed to prepare rx PCM\\n\");","\t\tgoto fail;","\t}","","\tprintf(\"PCM devices were opened.\\n\");","\treturn;","","fail:","\tq6voiced_close(v);","}",""]
old_pcm_functions = "\n".join(old_pcm_functions)
new_pcm_functions = "\n".join(new_pcm_functions)
q6voiced_data = q6voiced_c.read_text()
if new_pcm_functions not in q6voiced_data:
    if q6voiced_data.count(old_pcm_functions) != 1:
        raise SystemExit("q6voiced PCM open/close block did not match pinned source")
    q6voiced_data = q6voiced_data.replace(old_pcm_functions, new_pcm_functions, 1)
    q6voiced_c.write_text(q6voiced_data)
# Keep retrying a failed PCM open while a call remains active. A single
# StateChanged event is not guaranteed to be followed by another transition.
q6voiced_data = q6voiced_c.read_text()
old_struct = """struct q6voiced {
\tunsigned int card, device;
\tstruct pcm *tx, *rx;
};"""
new_struct = """struct q6voiced {
\tunsigned int card, device;
\tstruct pcm *tx, *rx;
\tbool call_active;
};"""
if new_struct not in q6voiced_data:
    if q6voiced_data.count(old_struct) != 1:
        raise SystemExit("q6voiced state structure did not match pinned source")
    q6voiced_data = q6voiced_data.replace(old_struct, new_struct, 1)

old_ofono = """\tif (dbus_message_is_signal(msg, "org.ofono.VoiceCallManager", "CallAdded")) {
\t\tq6voiced_open(v);
\t} else if (dbus_message_is_signal(msg, "org.ofono.VoiceCallManager", "CallRemoved")) {
\t\tq6voiced_close(v);"""
new_ofono = """\tif (dbus_message_is_signal(msg, "org.ofono.VoiceCallManager", "CallAdded")) {
\t\tv->call_active = true;
\t\tq6voiced_open(v);
\t} else if (dbus_message_is_signal(msg, "org.ofono.VoiceCallManager", "CallRemoved")) {
\t\tv->call_active = false;
\t\tq6voiced_close(v);"""
if new_ofono not in q6voiced_data:
    if q6voiced_data.count(old_ofono) != 1:
        raise SystemExit("q6voiced oFono call signal block did not match")
    q6voiced_data = q6voiced_data.replace(old_ofono, new_ofono, 1)

old_mm = """\t\tif (mm_state_is_active(new_state))
\t\t\tq6voiced_open(v);
\t\telse if (mm_state_is_active(old_state) && !mm_state_is_active(new_state))
\t\t\tq6voiced_close(v);"""
new_mm = """\t\tif (mm_state_is_active(new_state)) {
\t\t\tv->call_active = true;
\t\t\tq6voiced_open(v);
\t\t} else if (mm_state_is_active(old_state) && !mm_state_is_active(new_state)) {
\t\t\tv->call_active = false;
\t\t\tq6voiced_close(v);
\t\t}"""
if new_mm not in q6voiced_data:
    if q6voiced_data.count(old_mm) != 1:
        raise SystemExit("q6voiced ModemManager call-state block did not match")
    q6voiced_data = q6voiced_data.replace(old_mm, new_mm, 1)

old_loop = """\twhile (dbus_connection_read_write(conn, -1)) {
\t\t// We need to process all received messages
\t\twhile (msg = dbus_connection_pop_message(conn)) {
\t\t\thandle_signal(&v, msg, &err);
\t\t\tif (dbus_error_is_set(&err)) {
\t\t\t\tfprintf(stderr, "Failed to handle signal: %s\\n", err.message);
\t\t\t\tdbus_error_free(&err);
\t\t\t}

\t\t\tdbus_message_unref(msg);
\t\t}
\t}"""
new_loop = """\twhile (dbus_connection_read_write(conn, 1000)) {
\t\t// We need to process all received messages
\t\twhile ((msg = dbus_connection_pop_message(conn)) != NULL) {
\t\t\thandle_signal(&v, msg, &err);
\t\t\tif (dbus_error_is_set(&err)) {
\t\t\t\tfprintf(stderr, "Failed to handle signal: %s\\n", err.message);
\t\t\t\tdbus_error_free(&err);
\t\t\t}

\t\t\tdbus_message_unref(msg);
\t\t}

\t\t// Retry every second if the call is active but PCM setup failed.
\t\tif (v.call_active && (!v.tx || !v.rx))
\t\t\tq6voiced_open(&v);
\t}"""
if new_loop not in q6voiced_data:
    if q6voiced_data.count(old_loop) != 1:
        raise SystemExit("q6voiced D-Bus event loop did not match pinned source")
    q6voiced_data = q6voiced_data.replace(old_loop, new_loop, 1)

q6voiced_c.write_text(q6voiced_data)

meson_build = q6voiced_source / "meson.build"
meson_text = """project('q6voiced', 'c', version: '1.0.0',
        default_options: ['c_std=c11', 'warning_level=2'])

dbus_dep = dependency('dbus-1')
tinyalsa_dep = dependency('tinyalsa')

executable('q6voiced',
    'src/q6voiced.c',
    dependencies: [dbus_dep, tinyalsa_dep],
    install: true,
)
"""
if meson_build.exists() and meson_build.read_text() != meson_text:
    raise SystemExit("Refusing to overwrite unexpected external/q6voiced/meson.build")
if not meson_build.exists():
    meson_build.write_text(meson_text)
