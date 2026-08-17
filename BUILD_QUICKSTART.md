# Quick Start: Build Both Applications

This guide provides the fastest way to build both the PC and Android applications.

---

## Prerequisites Checklist

### For PC Application (Windows Only)
- [ ] Windows 10/11 computer
- [ ] .NET SDK 6.0+ installed ([Download](https://dotnet.microsoft.com/download))
- [ ] Verify: Open Command Prompt and run `dotnet --version`

### For Android Application (Windows/macOS/Linux)
- [ ] JDK 17 installed ([Download](https://adoptium.net/))
- [ ] Android Studio installed ([Download](https://developer.android.com/studio))
- [ ] Verify: Open terminal and run `java -version`

---

## Quick Build Commands

### Option A: Using Provided Scripts (Easiest)

#### Build PC Application (Windows)
```batch
build-pc.bat
```
**Output**: `pc-capture-app\publish\BarcodeCaptureApp.exe`

#### Build Android Application
**Windows:**
```batch
build-android.bat
```

**macOS/Linux:**
```bash
./build-android.sh
```

**Output**: 
- Debug: `android-capture-app\app\build\outputs\apk\debug\app-debug.apk`
- Release: `android-capture-app\app\build\outputs\apk\release\app-release.apk`

---

### Option B: Manual Commands

#### PC Application
```powershell
cd pc-capture-app
dotnet restore
dotnet build --configuration Release
dotnet publish --configuration Release --runtime win-x64 --self-contained true --output ./publish
```

#### Android Application
```bash
cd android-capture-app
# Windows:
gradlew.bat assembleDebug assembleRelease

# macOS/Linux:
./gradlew assembleDebug assembleRelease
```

---

## After Building

### PC Application
1. Navigate to `pc-capture-app\publish\`
2. Double-click `BarcodeCaptureApp.exe`
3. The app will launch with the main window

### Android Application
1. Copy APK to your Android phone
2. On phone: Settings → Security → Enable "Unknown Sources"
3. Use file manager to locate and tap the APK
4. Install the app
5. Launch "Barcode Capture" from app drawer

**Or use USB debugging:**
```bash
adb install android-capture-app/app/build/outputs/apk/debug/app-debug.apk
```

---

## First-Time Setup

### Pairing Devices
1. **On PC**: 
   - Run `BarcodeCaptureApp.exe`
   - Click "Start Bluetooth Server"
   - Note the Bluetooth device name

2. **On Windows**:
   - Open Settings → Devices → Bluetooth & other devices
   - Click "Add Bluetooth or other device"
   - Select your phone from the list
   - Complete pairing (may require PIN confirmation on both devices)

3. **On Android**:
   - Open "Barcode Capture" app
   - Grant camera and Bluetooth permissions
   - Tap "Scan for Devices"
   - Select your PC from the list
   - Tap "Connect"

4. **Verify Connection**:
   - PC should show "Connected: [Device Name]"
   - Android should show "Connected to PC"
   - Both devices are now ready for synchronized capture!

---

## Troubleshooting Quick Fixes

| Problem | Solution |
|---------|----------|
| **"dotnet" not found** | Install .NET SDK from https://dotnet.microsoft.com/download |
| **"java" not found** | Install JDK 17 and set JAVA_HOME environment variable |
| **Gradle sync failed** | Open project in Android Studio and let it sync |
| **SDK not found** | Create `local.properties` with `sdk.dir=/path/to/sdk` |
| **Build takes forever** | First build downloads dependencies; subsequent builds are faster |
| **APK won't install** | Enable "Install from Unknown Sources" in Android settings |
| **Bluetooth won't pair** | Ensure both devices are discoverable; restart Bluetooth on both |
| **PC app won't start** | Try the self-contained publish option or install .NET runtime |

---

## File Locations Summary

### PC Application
```
pc-capture-app/
├── bin/Debug/net6.0-windows/     # Debug build (requires .NET runtime)
├── bin/Release/net6.0-windows/   # Release build (requires .NET runtime)
└── publish/                      # Self-contained executable (recommended)
    └── BarcodeCaptureApp.exe     # Standalone EXE (~60-80 MB)
```

### Android Application
```
android-capture-app/
└── app/build/outputs/apk/
    ├── debug/
    │   └── app-debug.apk         # Debug build (~15-25 MB)
    └── release/
        └── app-release.apk       # Release build (~8-15 MB)
```

---

## Next Steps

After successful build and installation:

1. **Prepare Ground Truth Images**: Place barcode images in a folder on PC
2. **Configure PC App**: Load image folder, set save directory
3. **Set Camera Parameters**: On Android app, configure ISO, exposure, focus
4. **Set Sticky Metadata**: Enter persistent metadata (e.g., distance, lighting)
5. **Start Capture Session**: PC displays images, Android captures and transfers
6. **Verify Results**: Check saved images and JSON metadata files

For detailed usage instructions, see `README_CAPTURE_APPS.md` and `BLUETOOTH_PROTOCOL.md`.

---

## Support

If you encounter issues:
1. Check the detailed build guides:
   - `BUILD_PC_APP.md` - PC application detailed instructions
   - `BUILD_ANDROID_APP.md` - Android application detailed instructions
2. Review error messages in build output
3. Check GitHub Issues for similar problems
4. Ensure all prerequisites are met
