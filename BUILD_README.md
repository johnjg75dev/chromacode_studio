# Build Scripts and Documentation

This directory contains build scripts and comprehensive documentation for compiling both applications.

## Files Included

### Build Scripts

| File | Platform | Purpose |
|------|----------|---------|
| `build-pc.bat` | Windows | Automated PC application build script |
| `build-android.bat` | Windows | Automated Android APK build script |
| `build-android.sh` | macOS/Linux | Automated Android APK build script |

### Documentation

| File | Description |
|------|-------------|
| `BUILD_QUICKSTART.md` | **Start here!** Quick guide to build both apps |
| `BUILD_PC_APP.md` | Detailed PC application build instructions |
| `BUILD_ANDROID_APP.md` | Detailed Android application build instructions |

---

## Quick Start

### Windows Users

1. **Build PC App**: Double-click `build-pc.bat`
2. **Build Android App**: Double-click `build-android.bat`

### macOS/Linux Users

1. **Build Android App**: Run `./build-android.sh`
2. **PC App**: Requires Windows; see `BUILD_PC_APP.md` for alternatives

---

## What You'll Get

After successful builds:

- **PC**: `pc-capture-app/publish/BarcodeCaptureApp.exe` (standalone executable)
- **Android**: 
  - `android-capture-app/app/build/outputs/apk/debug/app-debug.apk`
  - `android-capture-app/app/build/outputs/apk/release/app-release.apk`

---

## Prerequisites

Before running build scripts, ensure you have:

### For PC Application
- ✅ Windows 10/11
- ✅ .NET SDK 6.0+ ([Download](https://dotnet.microsoft.com/download))

### For Android Application
- ✅ JDK 17 ([Download](https://adoptium.net/))
- ✅ Android Studio OR Android SDK with build-tools

**Detailed setup instructions**: See `BUILD_QUICKSTART.md`

---

## Usage Examples

### Building PC Application Manually

```powershell
cd pc-capture-app
dotnet restore
dotnet build --configuration Release
dotnet publish --configuration Release --runtime win-x64 --self-contained true --output ./publish
```

### Building Android Application Manually

```bash
cd android-capture-app

# Windows
gradlew.bat assembleDebug

# macOS/Linux
./gradlew assembleDebug
```

---

## Troubleshooting

### Common Issues

**"dotnet: command not found"**
- Install .NET SDK from https://dotnet.microsoft.com/download
- Restart terminal/command prompt after installation

**"java: command not found"**
- Install JDK 17
- Set JAVA_HOME environment variable
- Add Java to PATH

**"SDK location not found" (Android)**
- Create `local.properties` in `android-capture-app/` folder
- Add: `sdk.dir=C:\\Android\\Sdk` (Windows) or appropriate path

**Build fails on first attempt**
- Clean and rebuild: `dotnet clean` then `dotnet build` (PC)
- Or: `gradlew clean` then `gradlew assembleDebug` (Android)

### Getting Help

1. Check detailed guides: `BUILD_PC_APP.md` or `BUILD_ANDROID_APP.md`
2. Review error messages in build output
3. Search GitHub Issues for similar problems
4. Verify all prerequisites are installed correctly

---

## Next Steps After Building

1. **Install PC App**: Copy `BarcodeCaptureApp.exe` to target Windows machine
2. **Install Android App**: Transfer APK to phone and install
3. **Pair Devices**: Follow Bluetooth pairing instructions in `README_CAPTURE_APPS.md`
4. **Start Capturing**: Load barcode images and begin synchronized capture!

For complete usage instructions, refer to:
- `README_CAPTURE_APPS.md` - Application usage guide
- `BLUETOOTH_PROTOCOL.md` - Communication protocol details

---

## Notes

- **First build takes longer**: Dependencies are downloaded automatically
- **Subsequent builds are faster**: Cached dependencies are reused
- **Debug vs Release**: Debug builds include symbols for development; Release builds are optimized
- **Self-contained EXE**: Larger file size but no .NET runtime required on target machine

---

## Support

If you encounter issues not covered in the documentation:

1. Check build output logs carefully
2. Verify all prerequisites are correctly installed
3. Try cleaning and rebuilding
4. Consult the detailed build guides
5. Open an issue on GitHub with:
   - Error messages
   - Your OS version
   - Installed SDK/tool versions
   - Steps to reproduce
