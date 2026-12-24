#!/bin/sh
# Gera dist/maestro_<versão>.apk (precisa de internet na primeira vez, para as bibliotecas).
set -eu
cd "$(dirname "$0")"
VERSION=$(sed -n 's/.*versionName = "\(.*\)"/\1/p' android/app/build.gradle.kts)
[ -f android/local.properties ] || echo "sdk.dir=${ANDROID_HOME:-$HOME/Android/Sdk}" > android/local.properties
(cd android && ./gradlew assembleRelease --console=plain)
mkdir -p dist
cp android/app/build/outputs/apk/release/app-release.apk "dist/maestro_$VERSION.apk"
echo "dist/maestro_$VERSION.apk"
