#!/bin/bash
set -euo pipefail
mode=${1:---check}
[[ "$mode" == --check || "$mode" == --apk ]] || exit 2
export JAVA_HOME="${JAVA_HOME_17_X64:?JDK 17 required}"
export PATH="$JAVA_HOME/bin:$PATH"
bash checks/run.sh
dist="$RUNNER_TEMP/gradle.zip"
curl --proto '=https' --proto-redir '=https' --retry 3 -fsSL https://services.gradle.org/distributions/gradle-8.11.1-bin.zip -o "$dist"
echo "f397b287023acdba1e9f6fc5ea72d22dd63669d59ed4a289a29b1a76eee151c6  $dist" | sha256sum --check
unzip -q "$dist" -d "$RUNNER_TEMP"
if [[ "$mode" == --check ]]; then
  "$RUNNER_TEMP/gradle-8.11.1/bin/gradle" --no-daemon --console=plain :app:compileReleaseKotlin :app:compileReleaseJavaWithJavac
  if find app/build -type f -name '*.apk' -print -quit | grep -q .; then
    echo "Unexpected APK in compile-only run" >&2
    exit 1
  fi
  echo "Source checks passed without APK"
  exit 0
fi
"$RUNNER_TEMP/gradle-8.11.1/bin/gradle" --no-daemon --console=plain :app:assembleRelease
apk=app/build/outputs/apk/release/app-release-unsigned.apk
bt="$ANDROID_HOME/build-tools/35.0.0"
"$bt/aapt" dump badging "$apk" > "$RUNNER_TEMP/apk.txt"
grep -F "package: name='ai.gms.fitcoach.preview' versionCode='$BUILD_NUMBER'" "$RUNNER_TEMP/apk.txt"
"$bt/aapt" dump permissions "$apk" > "$RUNNER_TEMP/permissions.txt"
if grep -E 'android.permission.(INTERNET|ACCESS_NETWORK_STATE)' "$RUNNER_TEMP/permissions.txt"; then
  echo 'Unexpected network permission' >&2
  exit 1
fi
