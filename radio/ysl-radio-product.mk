# Include from the YSL device/product makefile.
# AOSPExt's libqmi and ModemManager recipes are patched by
# scripts/patch_aospext_qrtr.py to enable QRTR transport.

PRODUCT_PACKAGES += \
    libqrtr \
    libtinyalsa \
    q6voiced \
    q6voiced.rc \
    msm-modem-uim-selection \
    msm-modem-uim-selection.rc \
    ysl-modem-services.rc \
    libqrtr-glib \
    rmtfs \
    android.hardware.mm-radio-service \
    modem_manager.rc \
    dbus-daemon \
    libdbus-1 \
    libglib-2.0 \
    libgio-2.0 \
    libgobject-2.0 \
    libgmodule-2.0 \
    libgudev-1.0 \
    libqmi-glib \
    qmicli \
    qmi-proxy \
    qmi-network \
    ModemManager \
    mmcli \
    libmm-glib

# Override the generic GloDroid modem service switch for MSM8953. The YSL
# init fragment starts only QRTR configuration and RMTFS (no pd-mapper/tqftpserv).
PRODUCT_VENDOR_PROPERTIES += ro.vendor.qcom.soc.enable_modem_services=0
