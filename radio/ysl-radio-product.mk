# Include from the YSL device/product makefile.
# AOSPExt's libqmi and ModemManager recipes are patched by
# scripts/patch_aospext_qrtr.py to enable QRTR transport.

PRODUCT_PACKAGES += \
    libtinyalsa \
    q6voiced \
    q6voiced.rc \
    msm-modem-uim-selection \
    msm-modem-uim-selection.rc \
    libqrtr-glib \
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

# Suppress the generic qcom-common modem start action. YSL loads rmnet,
# configures QRTR and starts RMTFS after the common remoteproc sequence.
PRODUCT_VENDOR_PROPERTIES += \
    ro.vendor.qcom.soc.enable_modem_services=0 \
    vendor.qcom.soc.enable_modem_services=0
