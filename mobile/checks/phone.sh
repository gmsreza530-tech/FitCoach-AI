#!/usr/bin/env bash
# Runs only in a short-lived Linux CI VM, with no signing or publishing credentials.
set -euo pipefail
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
work="$RUNNER_TEMP/preview-phone"
mkdir -p "$work"
sdkmanager --list > "$work/packages"
image=''
for api in 34 33 30 35; do
    candidate="system-images;android-$api;default;x86_64"
    if grep -Fq "$candidate " "$work/packages"; then image="$candidate"; break; fi
done
test -n "$image" || { echo "No compatible AOSP image found"; exit 1; }
echo "Testing on $image"
sdkmanager "emulator" "$image" > "$work/install.log"
if [[ ! -w /dev/kvm ]]; then
    sudo chgrp "$(id -gn)" /dev/kvm
    sudo chmod g+rw /dev/kvm
fi
echo no | avdmanager create avd -n fitcheck -k "$image" --force > "$work/create.log"
adb start-server
emulator -avd fitcheck -port 5554 -no-window -no-snapshot -no-audio -no-boot-anim \
    -gpu swiftshader -accel on -cores 2 -memory 2048 -no-metrics > "$work/emulator.log" 2>&1 &
pid=$!
export ANDROID_SERIAL=emulator-5554
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 \
    https://github.com/gmsreza530-tech/FitCoach-AI/releases/download/android-0.1.6/FitCoach-preview.apk -o "$work/previous.apk"
echo "29dcade444de715727783bee5aaa2bbca9cc8fce8755913d1c5a7c31686d0ce4  $work/previous.apk" | sha256sum --check
for tick in {1..120}; do
    if ! kill -0 "$pid" 2>/dev/null; then
        grep -E 'ERROR|FATAL' "$work/emulator.log" | head -5
        exit 1
    fi
    if [[ $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') == 1 ]]; then break; fi
    sleep 2
done
[[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]]
adb shell input keyevent 82
adb shell wm size 1080x2400
adb shell wm density 420
adb shell settings put system font_scale 1.0
for setting in window_animation_scale transition_animation_scale animator_duration_scale; do
    adb shell settings put global "$setting" 0
done
adb shell cmd connectivity airplane-mode enable
adb shell svc wifi disable
adb shell svc data disable
[[ $(adb shell settings get global airplane_mode_on | tr -d '\r') == 1 ]]
python3 mobile/checks/phone.py "$work/previous.apk" incoming/FitCoach-preview.apk
