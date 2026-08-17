#!/bin/bash
echo ========================================
echo Android Capture App Build Script
echo ========================================

cd android-capture-app

echo "[1/3] Checking Java installation..."
java -version
if [ $? -ne 0 ]; then
    echo "ERROR: Java not found. Please install JDK 17"
    exit 1
fi

echo "[2/3] Building Debug APK..."
./gradlew assembleDebug
if [ $? -ne 0 ]; then
    echo "ERROR: Debug build failed"
    exit 1
fi

echo "[3/3] Building Release APK..."
./gradlew assembleRelease
if [ $? -ne 0 ]; then
    echo "WARNING: Release build failed (may need signing configuration)"
fi

echo ""
echo ========================================
echo BUILD COMPLETE!
echo ========================================
echo "Debug APK: android-capture-app/app/build/outputs/apk/debug/app-debug.apk"
echo "Release APK: android-capture-app/app/build/outputs/apk/release/app-release.apk"
echo ""
