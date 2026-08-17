# PC Application Build Instructions

## Prerequisites

1. **Windows 10/11** (required for Windows Forms)
2. **.NET SDK 6.0 or later** - Download from: https://dotnet.microsoft.com/download
3. **Visual Studio 2022** (recommended) or VS Code with C# extension
4. **32feet.NET NuGet package** (already referenced in project)

## Method 1: Command Line Build (Recommended)

### Step 1: Install .NET SDK
```powershell
# Download and install from https://dotnet.microsoft.com/download
# Or use winget:
winget install Microsoft.DotNet.SDK.8
```

### Step 2: Verify Installation
```powershell
dotnet --version
# Should show 6.0.x or higher
```

### Step 3: Navigate to Project Directory
```powershell
cd pc-capture-app
```

### Step 4: Restore NuGet Packages
```powershell
dotnet restore
```

### Step 5: Build Release Configuration
```powershell
dotnet build --configuration Release
```

### Step 6: Publish Self-Contained EXE (Optional - No .NET Runtime Required on Target Machine)
```powershell
# For Windows x64
dotnet publish --configuration Release --runtime win-x64 --self-contained true --output ./publish

# The executable will be at: ./publish/BarcodeCaptureApp.exe
```

### Step 7: Run the Application
```powershell
# From build output
dotnet run --configuration Release

# Or run the published executable directly
./publish/BarcodeCaptureApp.exe
```

## Method 2: Visual Studio Build

### Step 1: Open Solution
1. Launch Visual Studio 2022
2. Click "Open a project or solution"
3. Navigate to `pc-capture-app/BarcodeCaptureApp.csproj`
4. Click Open

### Step 2: Build
1. In the top menu, select **Build** → **Build Solution** (or press `Ctrl+Shift+B`)
2. Wait for build to complete

### Step 3: Find Output
- Debug build: `pc-capture-app/bin/Debug/net6.0-windows/BarcodeCaptureApp.exe`
- Release build: `pc-capture-app/bin/Release/net6.0-windows/BarcodeCaptureApp.exe`

### Step 4: Publish (Optional)
1. Right-click on project in Solution Explorer
2. Select **Publish**
3. Choose **Folder** profile
4. Configure:
   - Configuration: Release
   - Runtime: win-x64
   - Deployment Mode: Self-contained
5. Click **Publish**

## Build Script (Automated)

Save as `build-pc.bat` in the root directory:

```batch
@echo off
echo ========================================
echo PC Capture App Build Script
echo ========================================

cd pc-capture-app

echo [1/4] Checking .NET installation...
dotnet --version
if %errorlevel% neq 0 (
    echo ERROR: .NET SDK not found. Please install from https://dotnet.microsoft.com/download
    pause
    exit /b 1
)

echo [2/4] Restoring NuGet packages...
dotnet restore
if %errorlevel% neq 0 (
    echo ERROR: Package restore failed
    pause
    exit /b 1
)

echo [3/4] Building Release configuration...
dotnet build --configuration Release
if %errorlevel% neq 0 (
    echo ERROR: Build failed
    pause
    exit /b 1
)

echo [4/4] Publishing self-contained executable...
dotnet publish --configuration Release --runtime win-x64 --self-contained true --output ./publish
if %errorlevel% neq 0 (
    echo ERROR: Publish failed
    pause
    exit /b 1
)

echo.
echo ========================================
echo BUILD SUCCESSFUL!
echo ========================================
echo Executable location: pc-capture-app/publish/BarcodeCaptureApp.exe
echo.
pause
```

## Output Files

After successful build:
- **Debug**: `pc-capture-app/bin/Debug/net6.0-windows/`
  - `BarcodeCaptureApp.exe` (requires .NET runtime)
  - `BarcodeCaptureApp.dll`
  - Dependencies...

- **Release (Published)**: `pc-capture-app/publish/`
  - `BarcodeCaptureApp.exe` (standalone, no runtime needed)
  - All dependencies included
  - **~60-80 MB total size**

## Troubleshooting

### Error: "The current .NET SDK does not support targeting .NET 6.0"
**Solution**: Install .NET 6.0 SDK or update the target framework in `.csproj`

### Error: "Unable to find package 32feet.NET"
**Solution**: Run `dotnet restore` or check internet connection

### Error: "Windows Forms is not supported on this platform"
**Solution**: Ensure you're building on Windows. This app only runs on Windows.

### Application won't start
**Solution**: 
1. Check if .NET runtime is installed: `dotnet --list-runtimes`
2. Try the self-contained publish option
3. Check Windows Event Viewer for error details

## Testing the Application

1. Run `BarcodeCaptureApp.exe`
2. Click "Start Bluetooth Server"
3. Load a folder of barcode images
4. Click "Start Capture Session"
5. The app should display full-screen with fiducial borders

## Requirements for Target Machine

If using self-contained publish:
- Windows 10 version 1607 or later
- No additional software required

If using framework-dependent deployment:
- Windows 10 version 1607 or later
- .NET 6.0 Runtime (download from Microsoft)
