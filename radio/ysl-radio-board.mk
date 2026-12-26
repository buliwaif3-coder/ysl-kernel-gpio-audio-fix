# Include from the YSL BoardConfig.mk.
# The base GloDroid manifest already supplies these source directories.

BOARD_BUILD_AOSPEXT_DBUS := true
BOARD_DBUS_SRC_DIR := glodroid/vendor/dbus

BOARD_BUILD_AOSPEXT_GLIB := true
BOARD_GLIB_SRC_DIR := glodroid/vendor/glib

BOARD_BUILD_AOSPEXT_LIBGUDEV := true
BOARD_LIBGUDEV_SRC_DIR := glodroid/vendor/libgudev

BOARD_BUILD_AOSPEXT_LIBQMI := true
BOARD_LIBQMI_SRC_DIR := glodroid/vendor/libqmi

BOARD_BUILD_AOSPEXT_MODEMMANAGER := true
BOARD_MODEMMANAGER_SRC_DIR := glodroid/vendor/modem_manager

# MSM8953 Q6DSP call-audio activation helper.
BOARD_BUILD_AOSPEXT_Q6VOICED := true
BOARD_Q6VOICED_SRC_DIR := external/q6voiced
