# Android Barcode Capture Application

An Android application that captures photos of barcode images displayed on a PC screen and transfers them over Bluetooth.

## Requirements

- Android 8.0 (API 26) or higher
- Camera2 API support
- Bluetooth SPP support
- OpenCV for Android (for auto-crop detection)

## Project Structure

```
app/
├── src/main/java/com/barcodecapture/
│   ├── MainActivity.kt          # Main UI and connection management
│   ├── BluetoothService.kt       # Bluetooth SPP client
│   ├── CameraManager.kt          # Camera2 API wrapper
│   ├── CropProcessor.kt          # Auto-crop and homography
│   └── MetadataManager.kt        # Sticky metadata handling
├── src/main/res/                 # Layouts, strings, colors
└── build.gradle.kts
```

## Features

### 1. Bluetooth Connection
- Scans for paired Bluetooth devices
- Connects to PC using custom SPP UUID
- Auto-reconnects to last connected device

### 2. Camera Controls
Full manual control over Camera2 parameters:
- ISO sensitivity
- Exposure time
- Focus distance
- White balance mode and color temperature
- Noise reduction strength
- Edge enhancement
- Flash mode
- Lens stabilization

### 3. Sticky Metadata
- Persistent JSON metadata field
- Automatically attached to every capture
- Examples: `{"distance_cm": 50, "light": "LED"}`

### 4. ID Management
- Auto-incrementing capture ID
- Manual override capability
- Syncs with PC's expected ID
- Persists across app restarts

### 5. Auto-Crop Detection
- Detects fiducial border around displayed image
- Finds quadrilateral contours
- Computes homography for perspective correction

### 6. Manual Crop Adjustment
- Draggable corner handles
- Real-time homography preview
- Aspect ratio preservation

### 7. Image Processing
- JPEG compression (quality 85-95)
- SHA-256 checksum generation
- Chunked transmission for large images

## Building

### Prerequisites
1. Install Android Studio
2. Install OpenCV for Android SDK
3. Set up NDK for native code (if using JavaCV)

### Build Steps
```bash
# Clone or copy project to Android Studio
# Open build.gradle.kts
# Sync Gradle
# Build → Build APK
```

## Usage

### First-Time Setup
1. Pair your Android phone with the PC via Bluetooth
2. Grant camera and location permissions when prompted
3. Enable Bluetooth on both devices

### Capture Workflow
1. **Connect**: Select the PC from the device list and tap "Connect"
2. **Configure**: Set camera parameters (ISO, exposure, etc.)
3. **Set Metadata**: Enter sticky metadata in JSON format
4. **Verify ID**: Ensure the displayed ID matches the first ground truth image
5. **Wait for Signal**: App automatically captures when PC sends DISPLAY_IMAGE
6. **Review**: Check auto-crop result or adjust manually
7. **Send**: Image is automatically transmitted after capture
8. **Next**: ID increments automatically after PC acknowledgment

### Camera Settings Tips
- **ISO**: Lower values (100-400) reduce noise but require more light
- **Exposure**: Adjust to avoid screen flicker (try 1/60s or faster)
- **Focus**: Use manual focus at infinity for screen capture
- **White Balance**: Match the screen's color temperature (~6500K)

## Bluetooth Protocol

The app implements the specification protocol:
- Magic bytes: `0xBE 0xEF`
- Length-prefixed frames
- Message types: HELLO, DISPLAY_IMAGE, CAPTURE_DONE, IMAGE_DATA, etc.

## Permissions Required

```xml
<uses-permission android:name="android.permission.BLUETOOTH" />
<uses-permission android:name="android.permission.BLUETOOTH_ADMIN" />
<uses-permission android:name="android.permission.BLUETOOTH_CONNECT" />
<uses-permission android:name="android.permission.BLUETOOTH_SCAN" />
<uses-permission android:name="android.permission.CAMERA" />
<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
<uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" />
```

## Troubleshooting

### Cannot find PC
- Ensure PC Bluetooth server is running
- Verify devices are paired
- Check that location permission is granted (required for Bluetooth scanning)

### Capture fails
- Check camera permissions
- Ensure Camera2 API is supported (not legacy)
- Try different camera settings

### Transmission slow
- Reduce JPEG quality in settings
- Downscale image resolution
- Consider WiFi alternative for large datasets

### Auto-crop fails
- Ensure fiducial border is visible and high-contrast
- Improve lighting conditions
- Use manual crop adjustment as fallback
