#!/usr/bin/env bash
# Disposable trial only. Changing the signer requires uninstalling the previous trial.
set +x
set -euo pipefail
umask 077
player=${1:?Usage: sign_once.sh ANDROID_PLAYER INPUT_UNSIGNED_APK NEW_OUTPUT_APK}
input=${2:?Missing unsigned APK}
output=${3:?Missing output APK}
export JAVA_HOME="$player/OpenJDK"
export PATH="$JAVA_HOME/bin:$PATH"
tools="$player/SDK/build-tools/36.0.0"
[[ -s "$input" && ! -e "$output" && ! -e "$output.cert-sha256" ]]
[[ "$(stat -f -c %T /dev/shm)" == tmpfs ]]
private=$(mktemp -d /dev/shm/larry-sign.XXXXXXXX)
stage=$(mktemp -d "$(dirname "$output")/.g4a.XXXXXXXX")
trap 'rm -rf -- "$private" "$stage"' EXIT

# Require the observed unsigned Gradle format. Never replace an existing signer.
if "$tools/apksigner" verify --verbose "$input" >"$stage/check" 2>&1 ||
   ! grep -Fxq 'ERROR: Missing META-INF/MANIFEST.MF' "$stage/check" ||
   LC_ALL=C grep -aFq 'APK Sig Block 42' "$input"; then
    echo 'Expected an unsigned Gradle APK' >&2
    exit 1
fi
"$tools/zipalign" -P 16 4 "$input" "$stage/aligned.apk"
key="$private/trial.p12"
password=$(openssl rand -hex 32)
TRIAL_PASS="$password" keytool -genkeypair -storetype PKCS12 -keystore "$key" \
    -alias trial -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=Larry Local Trial" \
    -storepass:env TRIAL_PASS -keypass:env TRIAL_PASS
TRIAL_PASS="$password" keytool -exportcert -keystore "$key" -alias trial -storepass:env TRIAL_PASS \
    | sha256sum | cut -d' ' -f1 >"$stage/fingerprint"
TRIAL_PASS="$password" "$tools/apksigner" sign --ks "$key" --ks-key-alias trial \
    --ks-pass env:TRIAL_PASS --key-pass env:TRIAL_PASS --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled true --v4-signing-enabled false \
    --out "$stage/signed.apk" "$stage/aligned.apk"
unset password
"$tools/apksigner" verify --verbose --print-certs "$stage/signed.apk" >"$stage/signer"
grep -Fxq "Signer #1 certificate SHA-256 digest: $(cat "$stage/fingerprint")" "$stage/signer"
grep -Fxq "Number of signers: 1" "$stage/signer"
"$tools/zipalign" -c -P 16 4 "$stage/signed.apk"
mv "$stage/fingerprint" "$output.cert-sha256"
mv "$stage/signed.apk" "$output"
