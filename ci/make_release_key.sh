#!/usr/bin/env bash
# Creates Srboli's Android release key and hands it to GitHub Actions.
# Run it once, yourself:  bash ci/make_release_key.sh
# The key stays in ~/srboli-release-key/. Back that folder up and remember the
# password: without both, later updates cannot be signed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
set -euo pipefail
REPO="${SRBOLI_REPO:-somore100/Srboli}"
DIR="${SRBOLI_KEY_DIR:-$HOME/srboli-release-key}"
KS="$DIR/srboli-release.p12"

command -v keytool >/dev/null || { echo "keytool not found (install a Java JDK)"; exit 1; }
command -v gh >/dev/null || { echo "gh (GitHub CLI) not found"; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "Run 'gh auth login' first"; exit 1; }
if [ -e "$KS" ]; then
    echo "A key already exists: $KS"
    echo "Using it again (it is never overwritten)."
    read -rsp "Its password: " SRBOLI_KEY_PASS; echo
    export SRBOLI_KEY_PASS
    keytool -list -keystore "$KS" -storepass:env SRBOLI_KEY_PASS >/dev/null || { echo "Wrong password"; exit 1; }
else
    read -rsp "New password for the key (8 characters or more): " SRBOLI_KEY_PASS; echo
    read -rsp "The same password again: " again; echo
    [ "$SRBOLI_KEY_PASS" = "$again" ] || { echo "The two passwords differ"; exit 1; }
    [ "${#SRBOLI_KEY_PASS}" -ge 8 ] || { echo "Too short"; exit 1; }
    export SRBOLI_KEY_PASS
    mkdir -p "$DIR"; chmod 700 "$DIR"
    keytool -genkeypair -keystore "$KS" -storetype PKCS12 -alias srboli \
        -keyalg RSA -keysize 4096 -validity 10950 -dname "CN=somore100, OU=Srboli" \
        -storepass:env SRBOLI_KEY_PASS
    chmod 600 "$KS"
fi

base64 "$KS" | tr -d '\n' | gh secret set ANDROID_RELEASE_KEYSTORE_B64 -R "$REPO"
printf '%s' "$SRBOLI_KEY_PASS" | gh secret set ANDROID_RELEASE_KEY_PASSWORD -R "$REPO"
echo
keytool -list -keystore "$KS" -storepass:env SRBOLI_KEY_PASS | grep -i fingerprint
echo "Done. Back up $DIR (a USB stick, or a password manager) and keep the password."
