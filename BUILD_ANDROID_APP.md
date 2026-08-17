# Android Application Build Instructions

## Prerequisites

1. **Windows 10/11, macOS, or Linux** (64-bit)
2. **Java Development Kit (JDK) 11 or 17** - Download from: https://adoptium.net/
3. **Android Studio** (recommended) - Download from: https://developer.android.com/studio
4. **Android SDK** (installed via Android Studio)
5. **Minimum Android SDK version**: API 26 (Android 8.0)
6. **Target SDK version**: API 34 (Android 14)

## Method 1: Android Studio Build (Recommended for Most Users)

### Step 1: Install Android Studio
1. Download from https://developer.android.com/studio
2. Run the installer
3. During installation, ensure these components are selected:
   - Android SDK
   - Android SDK Platform-tools
   - Android SDK Build-tools
   - Android Emulator (optional)

### Step 2: Open Project
1. Launch Android Studio
2. Click **Open** (or File → Open)
3. Navigate to `android-capture-app` folder
4. Click **OK**
5. Wait for Gradle sync to complete (may take several minutes on first open)

### Step 3: Configure SDK (if prompted)
If Android Studio asks to configure SDK:
1. Click **Cancel** if you already have SDK installed
2. Or follow the wizard to download required SDK components

### Step 4: Build APK
1. In the top menu, select **Build** → **Build Bundle(s) / APK(s)** → **Build APK(s)**
2. Wait for build to complete (first build may take 5-10 minutes)
3. When complete, a notification will appear: "APK(s) generated successfully"
4. Click **locate** in the notification to find the APK file

### Step 5: Find Output APK
Location: `android-capture-app/app/build/outputs/apk/debug/app-debug.apk`

### Step 6: Build Release APK (for Distribution)

#### Generate Keystore (First Time Only)
```bash
keytool -genkey -v -keystore barcode-capture.keystore -alias barcode-capture -keyalg RSA -keysize 2048 -validity 10000
```

Fill in the prompts with your information. **Keep this keystore file safe!** You'll need it for all future releases.

#### Configure Signing in build.gradle.kts
Edit `android-capture-app/app/build.gradle.kts`:
```kotlin
android {
    signingConfigs {
        create("release") {
            storeFile = file("../barcode-capture.keystore")
            storePassword = "your-store-password"
            keyAlias = "barcode-capture"
            keyPassword = "your-key-password"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName("release")
        }
    }
}
```

#### Build Release APK
1. **Build** → **Generate Signed Bundle / APK**
2. Select **APK**
3. Choose your keystore file
4. Enter passwords
5. Select **release** build variant
6. Click **Finish**

Output: `android-capture-app/app/build/outputs/apk/release/app-release.apk`

## Method 2: Command Line Build (For Advanced Users)

### Step 1: Install Required Tools

#### Windows (PowerShell as Administrator)
```powershell
# Install JDK 17
winget install Oracle.JavaRuntimeEnvironment.17

# Set JAVA_HOME
[System.Environment]::SetEnvironmentVariable('JAVA_HOME', 'C:\Program Files\Java\jdk-17', 'Machine')

# Download Android Command-line Tools from:
# https://developer.android.com/studio#command-tools
# Extract to C:\Android\cmdline-tools
```

#### macOS (using Homebrew)
```bash
brew install openjdk@17
echo 'export PATH="/opt/homebrew/opt/openjdk@17/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

#### Linux (Ubuntu/Debian)
```bash
sudo apt update
sudo apt install openjdk-17-jdk
```

### Step 2: Set Environment Variables

#### Windows
```batch
set JAVA_HOME=C:\Program Files\Java\jdk-17
set ANDROID_HOME=C:\Android
set PATH=%PATH%;%JAVA_HOME%\bin;%ANDROID_HOME%\tools;%ANDROID_HOME%\platform-tools;%ANDROID_HOME%\cmdline-tools\latest\bin
```

#### macOS/Linux
```bash
export JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-17.jdk/Contents/Home
export ANDROID_HOME=$HOME/Android/Sdk
export PATH=$PATH:$JAVA_HOME/bin:$ANDROID_HOME/tools:$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin
```

### Step 3: Install Android SDK Components
```bash
# Accept licenses
sdkmanager --licenses

# Install required components
sdkmanager "platform-tools" "platforms;android-34" "build-tools;34.0.0"
```

### Step 4: Navigate to Project
```bash
cd android-capture-app
```

### Step 5: Build Debug APK
```bash
# On Windows
gradlew.bat assembleDebug

# On macOS/Linux
./gradlew assembleDebug
```

Output: `app/build/outputs/apk/debug/app-debug.apk`

### Step 6: Build Release APK
```bash
# On Windows
gradlew.bat assembleRelease

# On macOS/Linux
./gradlew assembleRelease
```

Output: `app/build/outputs/apk/release/app-release.apk`

## Build Script (Automated)

Save as `build-android.bat` (Windows) or `build-android.sh` (macOS/Linux):

### Windows (build-android.bat)
```batch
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
```

### macOS/Linux (build-android.sh)
```bash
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
```

Make executable: `chmod +x build-android.sh`

## Installing APK on Device

### Method 1: USB Debugging
1. Enable Developer Options on Android device:
   - Settings → About Phone → Tap "Build Number" 7 times
2. Enable USB Debugging:
   - Settings → Developer Options → USB Debugging → ON
3. Connect phone to computer via USB
4. Install APK:
   ```bash
   adb install android-capture-app/app/build/outputs/apk/debug/app-debug.apk
   ```

### Method 2: Direct Transfer
1. Copy APK file to phone (via USB, email, cloud storage, etc.)
2. On phone, navigate to APK file using file manager
3. Tap to install
4. Allow installation from unknown sources if prompted

## Testing the Application

1. Launch "Barcode Capture" app on phone
2. Grant camera and Bluetooth permissions when prompted
3. Go to Bluetooth settings and pair with PC
4. In app, tap "Scan for Devices" and select your PC
5. Tap "Connect"
6. App should receive HELLO_ACK from PC

## Troubleshooting

### Error: "SDK location not found"
**Solution**: Create `local.properties` file in `android-capture-app/`:
```
sdk.dir=C:\\Android\\Sdk  # Windows
# or
sdk.dir=/Users/username/Library/Android/sdk  # macOS
# or
sdk.dir=/home/username/Android/Sdk  # Linux
```

### Error: "Java home is not set correctly"
**Solution**: Set JAVA_HOME environment variable to JDK installation path

### Error: "Build failed with error code 1"
**Solution**: 
1. Clean project: `gradlew clean`
2. Delete `.gradle` folder
3. Rebuild: `gradlew assembleDebug`

### Error: "Unable to detect ABIs"
**Solution**: Install NDK via Android Studio SDK Manager

### App crashes on launch
**Solution**:
1. Check logcat: `adb logcat | grep -i barcode`
2. Ensure all permissions are granted
3. Verify Bluetooth pairing

## Build Output Sizes

- **Debug APK**: ~15-25 MB (includes debug symbols)
- **Release APK**: ~8-15 MB (optimized and stripped)
- **With OpenCV**: May be larger (~30-50 MB)

## Requirements for Target Device

- Android 8.0 (API 26) or higher
- Camera with manual controls (Camera2 API support)
- Bluetooth capability
- Storage permission for saving images
- Minimum 2GB RAM recommended

## Dependencies

The project uses these main dependencies (configured in `build.gradle.kts`):
- AndroidX libraries
- Camera2 API
- OpenCV (for image processing)
- Kotlin coroutines
- Material Design components

All dependencies are automatically downloaded during first build.
