#!/usr/bin/env bash
# Signs the finished APK: bash ci/sign_apk.sh APKSIGNER APK
#   OLD_KS          the debug keystore every Srboli up to 6.1 was signed with
#   NEW_KS          the release keystore (optional), password in SRBOLI_KEY_PASS
#   LINEAGE         where to write the proof that the new key follows the old one
# With both keys, Android 9+ sees the release key and accepts it as the same app;
# Android 7 and 8 keep seeing the old one, so it is still needed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
set -euo pipefail
APKSIGNER="$1"; APK="$2"
LINEAGE="${LINEAGE:-srboli.lineage}"

fingerprint() {  # keystore, password variable
    keytool -list -keystore "$1" -storepass:env "$2" | grep -i 'SHA-256\|SHA256' \
        | head -1 | sed 's/.*): //' | tr -d ': ' | tr 'A-F' 'a-f'
}
signers() {  # min SDK, max SDK: the certificates such a phone sees
    "$APKSIGNER" verify --print-certs --min-sdk-version "$1" --max-sdk-version "$2" "$APK" \
        | grep -i 'certificate SHA-256 digest' | sed 's/.*: //'
}
expect() {  # min SDK, max SDK, fingerprint
    if ! signers "$1" "$2" | grep -qx "$3"; then
        echo "::error::Android $1-$2 would not see the expected signing key; this APK would not install as an update"
        signers "$1" "$2" || true
        exit 1
    fi
}

export OLD_PASS=android
old=(--ks "$OLD_KS" --ks-pass env:OLD_PASS --ks-key-alias androiddebugkey)
if [ -z "${NEW_KS:-}" ]; then
    "$APKSIGNER" sign "${old[@]}" "$APK"
    want=$(fingerprint "$OLD_KS" OLD_PASS)
    expect 24 27 "$want"; expect 28 35 "$want"
    echo "signed with the debug key $want"
else
    new=(--ks "$NEW_KS" --ks-pass env:SRBOLI_KEY_PASS --ks-key-alias srboli)
    rm -f "$LINEAGE"
    "$APKSIGNER" rotate --out "$LINEAGE" --old-signer "${old[@]}" --new-signer "${new[@]}"
    "$APKSIGNER" sign "${old[@]}" --next-signer "${new[@]}" \
        --lineage "$LINEAGE" --rotation-min-sdk-version 28 "$APK"
    was=$(fingerprint "$OLD_KS" OLD_PASS); now=$(fingerprint "$NEW_KS" SRBOLI_KEY_PASS)
    expect 24 27 "$was"; expect 28 35 "$now"
    echo "signed with the release key $now (Android 7-8: $was)"
fi
