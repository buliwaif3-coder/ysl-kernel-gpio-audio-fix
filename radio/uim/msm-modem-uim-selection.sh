#!/vendor/bin/sh
# MSM8953 QRTR UIM selection helper.
# Based on the msm-modem-uim-selection approach in postmarketOS pmaports.
# The helper is intentionally non-fatal: ModemManager must still start if no
# SIM is inserted or the modem firmware does not expose the UIM service.

TAG="YSL-UIM"
setprop vendor.modem.uim_selection.status starting

qmi() {
    /vendor/bin/qmicli-ysl --silent -pd qrtr://0 "$@"
}

if [ ! -x /vendor/bin/qmicli-ysl ]; then
    log -t "$TAG" "qmicli is missing; skip UIM selection"
    setprop vendor.modem.uim_selection.status no-qmicli
    exit 0
fi

# Wait up to 45 seconds for the QRTR UIM service to appear.
attempt=0
while [ "$attempt" -lt 45 ]; do
    if qmi --uim-noop >/dev/null 2>&1; then
        break
    fi
    sleep 1
    attempt=$((attempt + 1))
done

if [ "$attempt" -ge 45 ]; then
    log -t "$TAG" "QRTR UIM service did not appear; continue without slot selection"
    setprop vendor.modem.uim_selection.status no-modem
    exit 0
fi

# Wait up to 4 seconds for a SIM to become visible.
attempt=0
cards=""
while [ "$attempt" -lt 4 ]; do
    cards="$(qmi --uim-get-card-status 2>/dev/null)"
    if printf '%s\n' "$cards" | grep -Fq "Card state: 'present'"; then
        break
    fi
    sleep 1
    attempt=$((attempt + 1))
done

if ! printf '%s\n' "$cards" | grep -Fq "Card state: 'present'"; then
    log -t "$TAG" "No SIM detected; continue without slot selection"
    setprop vendor.modem.uim_selection.status no-sim
    exit 0
fi

# Select the first present slot that exposes a USIM application.
slot_aid="$(printf '%s\n' "$cards" | awk '
    /^Slot \[[0-9]+\]:/ {
        slot = $0
        sub(/^Slot \[/, "", slot)
        sub(/\].*$/, "", slot)
        present = 0
        usim = 0
    }
    /Card state: '\''present'\''/ { present = 1 }
    /Application type: '\''usim \(2\)'\''/ { usim = 1 }
    /AID:/ && present && usim {
        aid = $0
        sub(/^.*AID:[[:space:]]*/, "", aid)
        gsub(/'\''/, "", aid)
        if (slot != "" && aid != "") {
            print slot "|" aid
            exit
        }
    }
')"

slot="${slot_aid%%|*}"
aid="${slot_aid#*|}"
if [ -z "$slot" ] || [ -z "$aid" ] || [ "$slot_aid" = "$aid" ]; then
    log -t "$TAG" "No USIM application AID found; continue without slot selection"
    setprop vendor.modem.uim_selection.status no-usim
    exit 0
fi

log -t "$TAG" "Selecting USIM application on slot $slot"
if qmi --uim-change-provisioning-session="slot=$slot,activate=yes,session-type=primary-gw-provisioning,aid=$aid" >/dev/null 2>&1; then
    setprop vendor.modem.uim_selection.status selected
    log -t "$TAG" "UIM application selected"
else
    setprop vendor.modem.uim_selection.status failed
    log -t "$TAG" "UIM application selection failed; ModemManager will still start"
fi

exit 0
