# Bluetooth Synchronized Capture System

This repository contains two applications for creating paired training datasets for denoising models:

1. **PC Application** (C# Windows Forms) - Displays ground truth barcode images
2. **Android Application** (Kotlin) - Captures photos of the PC screen and transfers them via Bluetooth

## Overview

The system works as follows:

1. The PC application loads clean "ground truth" barcode images from a folder
2. The Android app connects to the PC via Bluetooth SPP
3. When synchronized, the PC displays each image full-screen
4. The Android phone automatically captures a photo when notified
5. The captured image is processed (auto-cropped with homography correction)
6. The image and metadata are sent back to the PC over Bluetooth
7. Both devices increment their ID counter, ensuring perfect pairing

## Directory Structure

```
/workspace/
├── pc-capture-app/           # C# Windows Forms application
│   ├── BarcodeCaptureApp.csproj
│   ├── Program.cs            # Main application code
│   └── README.md             # Build and usage instructions
│
├── android-capture-app/      # Android Kotlin application
│   ├── build.gradle.kts      # Gradle build configuration
│   ├── settings.gradle.kts   # Project settings
│   ├── app/
│   │   └── src/main/
│   │       ├── java/com/barcodecapture/
│   │       │   ├── MainActivity.kt      # Main UI and Bluetooth logic
│   │       │   └── CropProcessor.kt     # Auto-crop and homography
│   │       ├── res/
│   │       │   ├── layout/activity_main.xml
│   │       │   └── values/strings.xml
│   │       └── AndroidManifest.xml
│   └── README.md             # Build and usage instructions
│
└── BLUETOOTH_PROTOCOL.md     # This file - communication protocol specification
```

## Quick Start

### PC Setup

1. Ensure your PC has Bluetooth capability
2. Open the `pc-capture-app` folder in Visual Studio 2022 or run:
   ```bash
   dotnet restore
   dotnet build
   ```
3. Run the application
4. Click "Start Bluetooth Server"
5. Load your ground truth images folder
6. Select a save directory for captured images

### Android Setup

1. Open `android-capture-app` in Android Studio
2. Sync Gradle files
3. Build and install on your Android device (API 26+)
4. Pair your phone with the PC via Bluetooth
5. Open the app and select the PC from the device list
6. Tap "Connect"

### Capture Session

1. Verify both devices show "Connected"
2. Set sticky metadata on the phone (e.g., `{"distance_cm": 50, "light": "LED"}`)
3. On PC, click "Start Capture Session"
4. The phone will automatically capture each displayed image
5. Images are saved as `<ID>.jpg` on the PC

## Features

### PC Application
- Bluetooth SPP server using 32feet.NET
- Full-screen image display with fiducial border
- Automatic ID tracking
- Image and metadata saving
- Connection status logging

### Android Application
- Bluetooth SPP client
- Camera2 API with manual controls (ISO, exposure, focus, white balance)
- Sticky metadata that persists across captures
- Auto-incrementing ID with manual override
- OpenCV-based auto-crop detection
- Homography-based perspective correction
- Chunked image transfer with SHA-256 checksums

## Bluetooth Protocol

See `BLUETOOTH_PROTOCOL.md` for the complete protocol specification including:
- Message framing with magic bytes
- All message types (HELLO, DISPLAY_IMAGE, CAPTURE_DONE, IMAGE_DATA, etc.)
- Command workflow
- Error handling

## Requirements

### PC
- Windows 10/11 with Bluetooth adapter
- .NET 8.0 SDK
- 32feet.NET NuGet package

### Android
- Android 8.0 (API 26) or higher
- Camera2 API support
- OpenCV for Android
- Bluetooth SPP support

## Troubleshooting

### Cannot connect via Bluetooth
- Ensure devices are paired in system settings
- Grant location permission on Android (required for Bluetooth scanning)
- Check that no other app is using the Bluetooth SPP port

### Auto-crop fails
- Ensure the displayed image has a visible high-contrast border
- Improve lighting conditions
- Use manual adjustment (future feature) as fallback

### Slow transfer speeds
- Bluetooth RFCOMM throughput is typically 300-800 kbps
- Reduce JPEG quality in settings
- Downscale target resolution

## License

This project is provided as-is for research and educational purposes.
