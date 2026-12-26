#!/vendor/bin/sh
# MSM8953 QRTR UIM selection helper, adapted from postmarketOS pmaports.
# Non-fatal: ModemManager still starts if the modem or SIM is unavailable.

TAG="YSL-UIM"
QMICLI="/vendor/bin/qmicli-ysl"
setprop vendor.modem.uim_selection.status starting

qmi() {
    "$QMICLI" --silent -pd qrtr://0 "$@"
}

if [ ! -x "$QMICLI" ]; then
    log -t "$TAG" "qmicli-ysl is missing; skip UIM selection"
    setprop vendor.modem.uim_selection.status no-qmicli
    exit 0
fi

# Wait up to 45 seconds for the QRTR UIM service.
count=0
while [ "$count" -lt 45 ]; do
    if qmi --uim-noop >/dev/null 2>&1; then
        break
    fi
    sleep 1
    count=$((count + 1))
done

if [ "$count" -ge 45 ]; then
    log -t "$TAG" "QRTR modem/UIM service did not appear"
    setprop vendor.modem.uim_selection.status no-modem
    exit 0
fi

# Wait briefly for a SIM to become present.
cards=""
count=0
while [ "$count" -lt 4 ]; do
    cards="$(qmi --uim-get-card-status 2>/dev/null || true)"
    if printf '%s' "$cards" | grep -Fq "Card state: 'present'"; then
        break
    fi
    sleep 1
    count=$((count + 1))
done

if ! printf '%s' "$cards" | grep -Fq "Card state: 'present'"; then
    log -t "$TAG" "No SIM detected; ModemManager will still start"
    setprop vendor.modem.uim_selection.status no-sim
    exit 0
fi

# Clear an existing primary session before selecting the present USIM.
if ! printf '%s' "$cards" | grep -Fq "Primary GW:   session doesn't exist"; then
    qmi --uim-change-provisioning-session='activate=no,session-type=primary-gw-provisioning' \
        >/dev/null 2>&1 || true
fi

slot="$(printf '%s' "$cards" | grep "Card state: 'present'" -m1 -B1 | head -n1 | cut -c7-7)"
aid="$(printf '%s' "$cards" | grep "usim (2)" -m1 -A3 | tail -n1 | awk '{print $1}')"

if [ -z "$slot" ] || [ -z "$aid" ]; then
    log -t "$TAG" "No USIM application found on a present SIM"
    setprop vendor.modem.uim_selection.status no-usim
    exit 0
fi

log -t "$TAG" "Selecting USIM AID on slot $slot"
if qmi --uim-change-provisioning-session="slot=$slot,activate=yes,session-type=primary-gw-provisioning,aid=$aid" \
    >/dev/null 2>&1; then
    setprop vendor.modem.uim_selection.status selected
    log -t "$TAG" "USIM primary GW provisioning session selected"
else
    setprop vendor.modem.uim_selection.status failed
    log -t "$TAG" "USIM selection failed; ModemManager will still start"
fi

exit 0
