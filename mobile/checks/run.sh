#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -d "$out" app/src/main/java/ai/gms/fitcoach/preview/Session.java checks/SessionTest.java
java -cp "$out" SessionTest
