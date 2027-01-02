#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
src=app/src/main/java/ai/gms/fitcoach/preview
java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -d "$out" \
    "$src/Session.java" "$src/History.java" "$src/WorkoutBackup.java" \
    checks/SessionTest.java checks/HistoryTest.java checks/BackupTest.java
java -cp "$out" SessionTest
java -cp "$out" HistoryTest
java -cp "$out" BackupTest
