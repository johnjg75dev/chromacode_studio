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
echo Executable location: pc-capture-app\publish\BarcodeCaptureApp.exe
echo.
pause
