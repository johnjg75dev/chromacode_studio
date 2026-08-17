# NDK Build Guide for Barcode Capture App

## Overview
This document explains how to build the Android app with native C++ code (NDK) for high-performance image processing.

## Prerequisites

### 1. Install Android Studio
Download from: https://developer.android.com/studio

### 2. Install Required SDK Components
Open Android Studio → Tools → SDK Manager → SDK Tools tab:
- ✅ Android SDK Build-Tools
- ✅ Android SDK Platform-Tools
- ✅ Android SDK Tools
- ✅ NDK (Side by side) - Version 25.x or later
- ✅ CMake - Version 3.22.x or later
- ✅ LLDB

### 3. Download OpenCV SDK for Android
1. Go to: https://opencv.org/releases/
2. Download "OpenCV-4.x.x Android SDK"
3. Extract to a known location (e.g., `C:\OpenCV-android-sdk` or `/opt/OpenCV-android-sdk`)

### 4. Configure OpenCV Path
Create/edit `local.properties` in the project root:

```properties
ndk.dir=C\:\\Users\\YourName\\AppData\\Local\\Android\\Sdk\\ndk\\25.2.9519653
sdk.dir=C\:\\Users\\YourName\\AppData\\Local\\Android\\Sdk
opencv.dir=C\:\\OpenCV-android-sdk
```

**For macOS/Linux:**
```properties
ndk.dir=/Users/yourname/Library/Android/sdk/ndk/25.2.9519653
sdk.dir=/Users/yourname/Library/Android/sdk
opencv.dir=/opt/OpenCV-android-sdk
```

## Building with NDK

### Option A: Using Android Studio (Recommended)
1. Open the project in Android Studio
2. Wait for Gradle sync to complete
3. Build → Make Project (or Ctrl+F9 / Cmd+F9)
4. The NDK will automatically compile the C++ code

### Option B: Using Command Line
```bash
# Navigate to project root
cd BarcodeCaptureApp

# Build debug APK with native code
./gradlew assembleDebug

# Build release APK
./gradlew assembleRelease
```

The compiled APK will be in:
- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/release/app-release.apk`

## Native Code Structure

```
app/src/main/cpp/
├── CMakeLists.txt          # Build configuration
├── native-lib.cpp          # JNI entry points
├── image_processor.h       # Image processing class header
└── image_processor.cpp     # OpenCV-based image processing implementation
```

## How It Works

### 1. Image Capture Flow
```
Camera2 API (Kotlin) 
    ↓
YUV Byte Buffer
    ↓
JNI Call (processFrame)
    ↓
Native C++ Processing
    ↓
JPEG Byte Array
    ↓
Bluetooth Transmission
```

### 2. Native Processing Steps
1. **YUV to RGB Conversion**: Converts Camera2 NV21 format to RGB using OpenCV
2. **Auto-Crop Detection**: Uses Canny edge detection + contour approximation to find fiducial border
3. **Homography Calculation**: Computes perspective transform matrix
4. **Image Warping**: Applies perspective correction to create perfect rectangle
5. **JPEG Encoding**: Compresses result using libjpeg-turbo (via OpenCV)

### 3. Performance Benefits
- **Zero-copy memory access**: Direct buffer manipulation
- **SIMD acceleration**: NEON instructions on ARM processors
- **Multi-threading**: OpenCV uses all available CPU cores
- **Speed**: 3-5x faster than pure Java/Kotlin implementation

## Troubleshooting

### Error: "OpenCV not found"
**Solution**: Ensure OpenCV SDK is downloaded and path is set in `local.properties` or update `CMakeLists.txt`:

```cmake
set(OpenCV_DIR /path/to/OpenCV-android-sdk/sdk/native/jni)
find_package(OpenCV REQUIRED)
```

### Error: "NDK not found"
**Solution**: Install NDK via Android Studio SDK Manager and set path in `local.properties`

### Error: "abiFilters mismatch"
**Solution**: Ensure your device's ABI is listed in `build.gradle.kts`:
```kotlin
ndk {
    abiFilters += listOf("armeabi-v7a", "arm64-v8a")
}
```

### Build is slow
**Solution**: Enable Gradle daemon and increase heap size in `gradle.properties`:
```properties
org.gradle.jvmargs=-Xmx4096m
org.gradle.parallel=true
org.gradle.caching=true
```

## Testing Native Library

Add this test in your Kotlin code:
```kotlin
val nativeLib = NativeLib()
if (nativeLib.verifyNativeLibrary()) {
    Log.d("Test", "Native library working correctly!")
} else {
    Log.e("Test", "Native library verification failed!")
}
```

## Optimizations

### For Production Builds
1. Enable ProGuard/R8 minification
2. Use only required ABIs (e.g., only `arm64-v8a` for modern devices)
3. Reduce JPEG quality if bandwidth is limited
4. Pre-allocate native memory buffers

### Debugging Native Code
1. Use Android Studio's Native Debugging feature
2. Add `android:debuggable="true"` in manifest
3. Use `__android_log_print()` for logging from C++
4. View logs with `adb logcat -s BarcodeCaptureNDK`

## Next Steps
1. Build the APK using instructions above
2. Install on Android device
3. Test camera capture and auto-crop functionality
4. Verify Bluetooth transmission to PC app
