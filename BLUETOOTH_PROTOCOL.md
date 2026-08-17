# Bluetooth Communication Protocol Specification

## Overview

This document specifies the binary protocol used for communication between the PC (server) and Android phone (client) applications over Bluetooth RFCOMM (SPP).

## Connection Parameters

- **Profile**: RFCOMM / SPP (Serial Port Profile)
- **UUID**: `12345678-1234-1234-1234-123456789abc`
- **Pairing**: Manual pairing required before first connection
- **Max Clients**: 1 (single phone connection)

## Message Framing

All messages use a length-prefixed binary frame format:

```
+--------+--------+--------+--------+--------+--------+--------+
| Magic  | Type   |         Payload Length          | Payload |
| 0xBE   | 0xEF   |         (4 bytes, big-endian)   | (N bytes)|
+--------+--------+--------+--------+--------+--------+--------+
   1        1                    4                      N
```

### Frame Fields

| Field            | Size    | Description                                      |
|------------------|---------|--------------------------------------------------|
| Magic Byte 1     | 1 byte  | `0xBE` - Synchronization marker                  |
| Magic Byte 2     | 1 byte  | `0xEF` - Synchronization marker                  |
| Message Type     | 1 byte  | Code identifying the message type (see below)    |
| Payload Length   | 4 bytes | Big-endian unsigned 32-bit integer               |
| Payload          | N bytes | JSON text or binary data                         |

## Message Types

| Code | Name            | Direction      | Payload Content                              |
|------|-----------------|----------------|----------------------------------------------|
| 0x01 | HELLO           | Phone → PC     | JSON: device info, app version               |
| 0x02 | HELLO_ACK       | PC → Phone     | JSON: server version, current ID             |
| 0x03 | DISPLAY_IMAGE   | PC → Phone     | JSON: image ID, display timestamp, dimensions|
| 0x04 | CAPTURE_READY   | Phone → PC     | JSON: camera settings, ID                    |
| 0x05 | CAPTURE_DONE    | Phone → PC     | JSON: metadata, image size, checksum         |
| 0x06 | IMAGE_DATA      | Phone → PC     | Binary JPEG chunk                            |
| 0x07 | ACK             | PC → Phone     | JSON: status, acknowledged ID                |
| 0x08 | ERROR           | Both           | JSON: error code, message                    |
| 0x09 | CROP_REQUEST    | PC → Phone     | JSON: crop parameters                        |
| 0x0A | CROP_RESPONSE   | Phone → PC     | JSON: final crop points, homography flag     |
| 0x0B | REQUEST_NEXT    | Phone → PC     | JSON: request to advance to next image       |

## Command Workflow

### Initial Connection

```
Phone                                PC
  |                                    |
  |-------- HELLO (device info) ------>|
  |                                    |
  |<------ HELLO_ACK (current ID) -----|
  |                                    |
```

**HELLO Payload Example:**
```json
{
  "device_model": "Pixel 7",
  "android_version": "14",
  "app_version": "1.0.0"
}
```

**HELLO_ACK Payload Example:**
```json
{
  "version": "1.0.0",
  "current_id": 1,
  "capabilities": ["crop", "homography", "metadata"]
}
```

### Image Capture Cycle

```
Phone                                PC
  |                                    |
  |<----- DISPLAY_IMAGE (ID, ts) ------|
  |                                    |
  | (wait 200ms for screen settle)     |
  |                                    |
  | (capture photo with locked settings)|
  |                                    |
  | (auto-crop + homography)           |
  |                                    |
  |------ CAPTURE_DONE (metadata) ---->|
  |                                    |
  |<----------- ACK -------------------|
  |                                    |
  |------- IMAGE_DATA (chunk 0) ------>|
  |------- IMAGE_DATA (chunk 1) ------>|
  |         ...                        |
  |------- IMAGE_DATA (chunk N) ------>|
  |                                    |
  |<---------- ACK (final) ------------|
  |                                    |
  | (increment ID)                     |
  |                                    |
  |------- REQUEST_NEXT -------------->|
  |                                    |
  |<----- DISPLAY_IMAGE (ID+1) --------|
  |                                    |
```

**DISPLAY_IMAGE Payload Example:**
```json
{
  "id": 42,
  "timestamp": 1698765432100,
  "screen_width": 1920,
  "screen_height": 1080,
  "image_width": 800,
  "image_height": 600
}
```

**CAPTURE_DONE Payload Example:**
```json
{
  "id": 42,
  "timestamp_ms": 1698765432500,
  "sticky_metadata": {
    "distance_cm": 50,
    "light": "LED"
  },
  "camera_settings": {
    "iso": 400,
    "exposure_time_ns": 33333333,
    "focus_distance_diopters": 0.0,
    "white_balance_mode": "auto",
    "color_temperature_k": 5000,
    "noise_reduction_mode": 1,
    "edge_enhancement_mode": 1,
    "flash": "off"
  },
  "crop": {
    "auto_detected": true,
    "applied": true,
    "target_width": 800,
    "target_height": 600
  },
  "image": {
    "filename": "42.jpg",
    "width": 800,
    "height": 600,
    "format": "jpeg",
    "quality": 92,
    "size_bytes": 245678,
    "checksum_sha256": "a1b2c3d4e5f6..."
  }
}
```

**ACK Payload Example:**
```json
{
  "status": "ok",
  "acknowledged_id": 42
}
```

**REQUEST_NEXT Payload Example:**
```json
{
  "request": "next"
}
```

### Error Handling

```
Phone                                PC
  |                                    |
  | (detect capture failure)           |
  |                                    |
  |-------- ERROR (code, msg) -------->|
  |                                    |
  | (PC may retry or skip)             |
  |                                    |
```

**ERROR Payload Example:**
```json
{
  "error_code": "CAPTURE_FAILED",
  "message": "Image too dark"
}
```

**Error Codes:**
- `CAPTURE_FAILED`: Camera failed to capture image
- `CHECKSUM_MISMATCH`: Received image checksum doesn't match
- `TIMEOUT`: Operation timed out
- `INVALID_ID`: ID mismatch between devices
- `PROCESSING_FAILED`: Crop/homography processing failed

## Image Data Transfer

Large images are split into chunks of 4096 bytes:

```
Frame: [Magic][Type=0x06][Length][Binary JPEG data...]
```

The receiving side reassembles chunks based on:
1. Expected total size from CAPTURE_DONE message
2. Sequential chunk order
3. Checksum verification after all chunks received

### Chunk Calculation

```
total_chunks = ceil(image_size_bytes / 4096)
chunk_n_size = min(4096, remaining_bytes)
```

## Checksum Verification

The sender computes SHA-256 of the complete JPEG byte array and includes it in CAPTURE_DONE metadata. The receiver:
1. Reassembles all IMAGE_DATA chunks
2. Computes SHA-256 of reassembled data
3. Compares with expected checksum
4. Sends ACK on match, ERROR on mismatch

## ID Synchronization

- IDs start at 1 by default
- PC can force sync via HELLO_ACK `current_id` field
- After successful ACK, both sides increment ID by 1
- On error, ID is NOT incremented (retry same ID)
- User can manually override ID on phone if needed

## Timeout Values

| Operation              | Timeout  |
|------------------------|----------|
| Bluetooth connection   | 30 sec   |
| Message receive        | 10 sec   |
| Image chunk transfer   | 5 sec/chunk |
| Full image assembly    | 30 sec   |
| ACK wait               | 5 sec    |

## Implementation Notes

### Byte Order
All multi-byte integers are transmitted in **big-endian** (network byte order).

### Character Encoding
All JSON payloads are UTF-8 encoded.

### Threading
- Bluetooth I/O should run on background threads
- UI updates must be marshaled to main thread
- Use thread-safe queues for message passing

### Resource Management
- Close streams on disconnection
- Release bitmaps promptly to avoid OOM
- Handle partial frames in receive buffer

## Security Considerations

- Bluetooth pairing provides basic authentication
- No encryption beyond Bluetooth's built-in security
- For sensitive data, consider adding application-layer encryption
- Validate all incoming JSON to prevent injection attacks

## Performance Optimization

1. **Chunk sizing**: 4096 bytes balances overhead vs. throughput
2. **Inter-chunk delay**: 10ms prevents buffer overflow
3. **JPEG quality**: 85-92 provides good quality/size tradeoff
4. **Target resolution**: Match ground truth dimensions when possible

## Debugging Tips

1. Log all sent/received frames with timestamps
2. Verify magic bytes alignment on receive
3. Check payload length matches actual data
4. Monitor Bluetooth signal strength
5. Test with small images first
