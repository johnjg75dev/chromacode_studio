@echo off
echo ========================================
echo Android Capture App Build Script
echo ========================================

cd android-capture-app

echo [1/3] Checking Java installation...
java -version
if %errorlevel% neq 0 (
    echo ERROR: Java not found. Please install JDK 17
    pause
    exit /b 1
)

echo [2/3] Building Debug APK...
call gradlew.bat assembleDebug
if %errorlevel% neq 0 (
    echo ERROR: Debug build failed
    pause
    exit /b 1
)

echo [3/3] Building Release APK...
call gradlew.bat assembleRelease
if %errorlevel% neq 0 (
    echo WARNING: Release build failed (may need signing configuration)
)

echo.
echo ========================================
echo BUILD COMPLETE!
echo ========================================
echo Debug APK: android-capture-app\app\build\outputs\apk\debug\app-debug.apk
echo Release APK: android-capture-app\app\build\outputs\apk\release\app-release.apk
echo.
pause
