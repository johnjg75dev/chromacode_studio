# PC Barcode Capture Application

A Windows Forms application that displays ground truth barcode images and receives captured photos from an Android device over Bluetooth.

## Requirements

- Windows 10/11 with Bluetooth adapter
- .NET 8.0 SDK
- Visual Studio 2022 (optional, for development)

## Building

```bash
dotnet restore
dotnet build --configuration Release
```

## Usage

1. **Start Bluetooth Server**: Click "Start Bluetooth Server" to begin listening for Android connections.

2. **Load Ground Truth Images**: Select a folder containing your clean barcode images (PNG, JPG, BMP).

3. **Select Save Directory**: Choose where to save the captured photos from the phone.

4. **Pair Android Device**: Ensure your Android phone is paired with the PC via Bluetooth.

5. **Start Capture Session**: Once connected, click "Start Capture Session" to begin displaying images.

6. **View Log**: The bottom panel shows connection status, received messages, and errors.

## Bluetooth Configuration

- **UUID**: `12345678-1234-1234-1234-123456789abc`
- **Profile**: SPP (Serial Port Profile)
- **Port**: Auto-assigned by Windows

## Protocol

See the main specification document for the complete Bluetooth communication protocol details.

## File Naming

Captured images are saved as `<ID>.jpg` where ID matches the ground truth image being displayed. This ensures perfect pairing for training data.

## Troubleshooting

- **Cannot start Bluetooth server**: Ensure no other application is using the same UUID.
- **Phone cannot connect**: Verify Bluetooth pairing and that the phone has permission to access location (required for Bluetooth scanning on Android).
- **Checksum mismatch**: The phone will automatically retry sending the image.
