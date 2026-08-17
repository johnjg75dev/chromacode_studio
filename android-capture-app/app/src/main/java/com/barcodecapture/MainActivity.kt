package com.barcodecapture

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.SharedPreferences
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Handler
import android.os.Looper
import android.util.Log
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.appcompat.app.AppCompatActivity
import android.os.Bundle
import android.view.View
import android.widget.*
import com.google.gson.Gson
import com.google.gson.JsonObject
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.*
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    companion object {
        private const val TAG = "BarcodeCapture"
        private val SPP_UUID = UUID.fromString("12345678-1234-1234-1234-123456789abc")
        private const val PREFS_NAME = "BarcodeCapturePrefs"
        private const val KEY_CURRENT_ID = "current_id"
        private const val KEY_STICKY_METADATA = "sticky_metadata"
        private const val KEY_CAMERA_SETTINGS = "camera_settings"
    }

    private lateinit var prefs: SharedPreferences
    private var bluetoothSocket: BluetoothSocket? = null
    private var isConnected = false
    private var currentId: Int = 1
    private var stickyMetadata: String = "{}"
    
    // Camera
    private var cameraProvider: ProcessCameraProvider? = null
    private var preview: Preview? = null
    private var imageCapture: ImageCapture? = null
    private lateinit var cameraExecutor: ExecutorService
    
    // UI Components
    private lateinit var previewView: PreviewView
    private lateinit var btnConnect: Button
    private lateinit var btnDisconnect: Button
    private lateinit var spinnerDevices: Spinner
    private lateinit var edtId: EditText
    private lateinit var edtMetadata: EditText
    private lateinit var lblStatus: TextView
    private lateinit var lblConnectionStatus: TextView
    private lateinit var imgCaptured: ImageView
    private lateinit var progressCapture: ProgressBar
    
    // Camera settings
    private var isoValue: Int = 400
    private var exposureTimeNs: Long = 33333333L // ~1/30s
    private var focusDistance: Float = 0.0f
    private var whiteBalanceMode: Int = 1 // AWB
    private var colorTemperature: Int = 5000
    private var flashMode: Int = 0 // OFF
    private var noiseReductionMode: Int = 1 // FAST
    private var edgeEnhancementMode: Int = 1 // FAST
    
    private val mainHandler = Handler(Looper.getMainLooper())
    private var pendingImageBytes: ByteArray? = null
    private var expectedImageSize: Int = 0
    private var receivedChunks: Int = 0
    private var totalChunks: Int = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        
        prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        currentId = prefs.getInt(KEY_CURRENT_ID, 1)
        stickyMetadata = prefs.getString(KEY_STICKY_METADATA, "{}") ?: "{}"
        
        initViews()
        loadCameraSettings()
        setupBluetoothSpinner()
        startCamera()
        
        cameraExecutor = Executors.newSingleThreadExecutor()
    }

    private fun initViews() {
        previewView = findViewById(R.id.previewView)
        btnConnect = findViewById(R.id.btnConnect)
        btnDisconnect = findViewById(R.id.btnDisconnect)
        spinnerDevices = findViewById(R.id.spinnerDevices)
        edtId = findViewById(R.id.edtId)
        edtMetadata = findViewById(R.id.edtMetadata)
        lblStatus = findViewById(R.id.lblStatus)
        lblConnectionStatus = findViewById(R.id.lblConnectionStatus)
        imgCaptured = findViewById(R.id.imgCaptured)
        progressCapture = findViewById(R.id.progressCapture)
        
        edtId.setText(currentId.toString())
        edtMetadata.setText(stickyMetadata)
        
        btnConnect.setOnClickListener { connectToDevice() }
        btnDisconnect.setOnClickListener { disconnect() }
        
        previewView.scaleType = PreviewView.ScaleType.FILL_CENTER
        previewView.previewStreamScaleHint = PreviewView.PreviewStreamScaleHint.MAXIMIZE_RESOLUTION
    }

    private fun startCamera() {
        val cameraProviderFuture = ProcessCameraProvider.getInstance(this)
        cameraProviderFuture.addListener({
            try {
                cameraProvider = cameraProviderFuture.get()
                
                preview = Preview.Builder().build().also {
                    it.setSurfaceProvider(previewView.surfaceProvider)
                }
                
                imageCapture = ImageCapture.Builder()
                    .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                    .setFlashMode(flashMode)
                    .build()
                
                bindCameraUseCases()
            } catch (e: Exception) {
                Log.e(TAG, "Camera initialization failed", e)
                runOnUiThread { lblStatus.text = "Camera error: ${e.message}" }
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun bindCameraUseCases() {
        val cameraProvider = cameraProvider ?: return
        
        try {
            val camera = cameraProvider.bindToLifecycle(
                this, CameraSelector.DEFAULT_BACK_CAMERA, preview, imageCapture
            )
            
            // Apply manual camera settings
            applyCameraSettings(camera.cameraControl)
        } catch (e: Exception) {
            Log.e(TAG, "Binding use cases failed", e)
        }
    }

    @SuppressLint("RestrictedApi")
    private fun applyCameraSettings(cameraControl: CameraControl) {
        val requestBuilder = CameraRequest.Builder()
        
        // ISO
        requestBuilder.addTargetRange(
            CaptureRequest.SENSOR_SENSITIVITY,
            isoValue
        )
        
        // Exposure time
        requestBuilder.addTargetRange(
            CaptureRequest.SENSOR_EXPOSURE_TIME,
            exposureTimeNs
        )
        
        // Focus distance
        requestBuilder.addTargetRange(
            CaptureRequest.LENS_FOCUS_DISTANCE,
            focusDistance
        )
        
        // White balance
        requestBuilder.addTarget(
            CaptureRequest.CONTROL_AWB_MODE,
            whiteBalanceMode
        )
        
        if (whiteBalanceMode == CaptureRequest.CONTROL_AWB_MODE_OFF) {
            requestBuilder.addTarget(
                CaptureRequest.CONTROL_AWB_COLOR_TEMPERATURE,
                colorTemperature
            )
        }
        
        // Noise reduction
        requestBuilder.addTarget(
            CaptureRequest.NOISE_REDUCTION_MODE,
            noiseReductionMode
        )
        
        // Edge enhancement
        requestBuilder.addTarget(
            CaptureRequest.EDGE_MODE,
            edgeEnhancementMode
        )
        
        cameraControl.submitCaptureRequest(requestBuilder.build())
    }

    private fun setupBluetoothSpinner() {
        val bluetoothAdapter = BluetoothAdapter.getDefaultAdapter()
        if (bluetoothAdapter == null) {
            lblConnectionStatus.text = "Bluetooth not supported"
            return
        }
        
        if (!bluetoothAdapter.isEnabled) {
            lblConnectionStatus.text = "Bluetooth disabled"
            return
        }
        
        val bondedDevices = bluetoothAdapter.bondedDevices
        val deviceList = mutableListOf<String>()
        val deviceMap = mutableMapOf<String, BluetoothDevice>()
        
        for (device in bondedDevices) {
            deviceList.add("${device.name} (${device.address})")
            deviceMap[deviceList.last()] = device
        }
        
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, deviceList)
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        spinnerDevices.adapter = adapter
        
        spinnerDevices.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                // Device selected
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
    }

    private fun connectToDevice() {
        val selectedDeviceString = spinnerDevices.selectedItem as? String ?: return
        val deviceMap = (spinnerDevices.adapter as ArrayAdapter<String>)
            .let { adapter ->
                BluetoothAdapter.getDefaultAdapter().bondedDevices
                    .map { it to "${it.name} (${it.address})" }
                    .toMap()
                    .entries
                    .associate { (device, name) -> name to device }
            }
        
        val device = deviceMap[selectedDeviceString] ?: return
        
        Thread {
            try {
                lblConnectionStatus.post { lblConnectionStatus.text = "Connecting..." }
                bluetoothSocket = device.createRfcommSocketToServiceRecord(SPP_UUID)
                bluetoothSocket?.connect()
                isConnected = true
                
                mainHandler.post {
                    lblConnectionStatus.text = "Connected"
                    lblConnectionStatus.setTextColor(getColor(android.R.color.holo_green_dark))
                    btnConnect.isEnabled = false
                    btnDisconnect.isEnabled = true
                }
                
                // Send HELLO
                sendHello()
                
                // Start listening for messages
                listenForMessages()
            } catch (e: Exception) {
                Log.e(TAG, "Connection failed", e)
                mainHandler.post {
                    lblConnectionStatus.text = "Connection failed: ${e.message}"
                    lblConnectionStatus.setTextColor(getColor(android.R.color.holo_red_dark))
                }
                isConnected = false
            }
        }.start()
    }

    private fun disconnect() {
        try {
            bluetoothSocket?.close()
        } catch (e: Exception) {
            Log.e(TAG, "Error closing socket", e)
        }
        
        bluetoothSocket = null
        isConnected = false
        
        mainHandler.post {
            lblConnectionStatus.text = "Disconnected"
            lblConnectionStatus.setTextColor(getColor(android.R.color.holo_red_dark))
            btnConnect.isEnabled = true
            btnDisconnect.isEnabled = false
        }
    }

    private fun sendHello() {
        val helloData = JsonObject().apply {
            addProperty("device_model", android.os.Build.MODEL)
            addProperty("android_version", android.os.Build.VERSION.RELEASE)
            addProperty("app_version", "1.0.0")
        }
        
        sendMessage(0x01, helloData.toString())
    }

    private fun listenForMessages() {
        Thread {
            val buffer = ByteArray(4096)
            val frameBuffer = mutableListOf<Byte>()
            
            try {
                while (isConnected) {
                    val bytesRead = bluetoothSocket?.inputStream?.read(buffer) ?: break
                    if (bytesRead <= 0) break
                    
                    frameBuffer.addAll(buffer.take(bytesRead).map { it })
                    
                    while (frameBuffer.size >= 7) {
                        if (frameBuffer[0] != 0xBE.toByte() || frameBuffer[1] != 0xEF.toByte()) {
                            frameBuffer.removeAt(0)
                            continue
                        }
                        
                        val messageType = frameBuffer[2].toInt() and 0xFF
                        val payloadLength = ((frameBuffer[3].toInt() and 0xFF) shl 24) or
                                           ((frameBuffer[4].toInt() and 0xFF) shl 16) or
                                           ((frameBuffer[5].toInt() and 0xFF) shl 8) or
                                           (frameBuffer[6].toInt() and 0xFF)
                        
                        if (frameBuffer.size < 7 + payloadLength) break
                        
                        val payload = frameBuffer.subList(7, 7 + payloadLength)
                            .toByteArray()
                        frameBuffer.subList(0, 7 + payloadLength).clear()
                        
                        handleMessage(messageType, payload)
                    }
                }
            } catch (e: Exception) {
                Log.e(TAG, "Receive error", e)
                mainHandler.post {
                    lblConnectionStatus.text = "Disconnected"
                    lblConnectionStatus.setTextColor(getColor(android.R.color.holo_red_dark))
                }
                isConnected = false
            }
        }.start()
    }

    private fun handleMessage(messageType: Int, payload: ByteArray) {
        val json = String(payload, Charsets.UTF_8)
        Log.d(TAG, "Received message type $messageType: $json")
        
        when (messageType) {
            0x02 -> handleHelloAck(json)
            0x03 -> handleDisplayImage(json)
            0x07 -> handleAck(json)
            0x08 -> handleError(json)
        }
    }

    private fun handleHelloAck(json: String) {
        val obj = Gson().fromJson(json, JsonObject::class.java)
        val serverId = obj.get("current_id")?.asInt ?: 1
        
        mainHandler.post {
            lblStatus.text = "Server ready, ID: $serverId"
            if (currentId != serverId) {
                currentId = serverId
                edtId.setText(currentId.toString())
                saveCurrentId()
            }
        }
    }

    private fun handleDisplayImage(json: String) {
        val obj = Gson().fromJson(json, JsonObject::class.java)
        val displayId = obj.get("id")?.asInt ?: currentId
        val screenWidth = obj.get("screen_width")?.asInt ?: 1920
        val screenHeight = obj.get("screen_height")?.asInt ?: 1080
        val imageWidth = obj.get("image_width")?.asInt ?: 800
        val imageHeight = obj.get("image_height")?.asInt ?: 600
        
        mainHandler.post {
            lblStatus.text = "Displaying ID $displayId - Capturing..."
        }
        
        // Wait a bit for screen to settle, then capture
        mainHandler.postDelayed({
            captureImage(displayId, screenWidth, screenHeight, imageWidth, imageHeight)
        }, 200)
    }

    private fun captureImage(displayId: Int, screenWidth: Int, screenHeight: Int, 
                            imageWidth: Int, imageHeight: Int) {
        val metadata = ImageCapture.Metadata()
        metadata.isReversedHorizontal = false
        
        val outputOptions = ImageCapture.OutputFileOptions.Builder(
            ByteArrayOutputStream()
        ).setMetadata(metadata).build()
        
        imageCapture?.takePicture(outputOptions, cameraExecutor, object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(output: ImageCapture.OutputFileResults) {
                val capturedBytes = (output.outputStream as ByteArrayOutputStream).toByteArray()
                processAndSendImage(capturedBytes, displayId, screenWidth, screenHeight, imageWidth, imageHeight)
            }

            override fun onError(exception: ImageCaptureException) {
                Log.e(TAG, "Capture failed", exception)
                mainHandler.post {
                    lblStatus.text = "Capture failed: ${exception.message}"
                }
                sendError("CAPTURE_FAILED", exception.message ?: "Unknown error")
            }
        })
    }

    private fun processAndSendImage(imageBytes: ByteArray, displayId: Int, 
                                   screenWidth: Int, screenHeight: Int,
                                   imageWidth: Int, imageHeight: Int) {
        cameraExecutor.execute {
            try {
                // Decode bitmap
                var bitmap = BitmapFactory.decodeByteArray(imageBytes, 0, imageBytes.size)
                
                // Auto-crop detection (simplified - would use OpenCV in production)
                val cropResult = CropProcessor.autoCrop(bitmap)
                if (cropResult != null) {
                    bitmap = CropProcessor.applyHomography(bitmap, cropResult.corners, imageWidth, imageHeight)
                }
                
                // Compress to JPEG
                val outputStream = ByteArrayOutputStream()
                bitmap.compress(Bitmap.CompressFormat.JPEG, 92, outputStream)
                val compressedBytes = outputStream.toByteArray()
                
                // Compute checksum
                val checksum = computeSHA256(compressedBytes)
                
                // Build metadata
                val metadataObj = buildMetadataJson(displayId, compressedBytes.size, checksum, 
                                                    screenWidth, screenHeight, imageWidth, imageHeight, cropResult)
                
                mainHandler.post {
                    progressCapture.visibility = View.VISIBLE
                    progressCapture.max = (compressedBytes.size + 4095) / 4096
                    progressCapture.progress = 0
                }
                
                // Send CAPTURE_DONE
                sendMessage(0x05, metadataObj.toString())
                
                // Send IMAGE_DATA in chunks
                sendImageInChunks(compressedBytes)
                
                // Save ID
                currentId = displayId + 1
                saveCurrentId()
                
                mainHandler.post {
                    imgCaptured.setImageBitmap(bitmap)
                    progressCapture.visibility = View.GONE
                    lblStatus.text = "Sent ID $displayId"
                }
                
                bitmap.recycle()
            } catch (e: Exception) {
                Log.e(TAG, "Processing failed", e)
                mainHandler.post {
                    lblStatus.text = "Processing error: ${e.message}"
                }
                sendError("PROCESSING_FAILED", e.message ?: "Unknown error")
            }
        }
    }

    private fun buildMetadataJson(id: Int, imageSize: Int, checksum: String,
                                 screenWidth: Int, screenHeight: Int,
                                 imageWidth: Int, imageHeight: Int,
                                 cropResult: CropProcessor.CropResult?): JsonObject {
        return JsonObject().apply {
            addProperty("id", id)
            addProperty("timestamp_ms", System.currentTimeMillis())
            
            // Sticky metadata
            try {
                val stickyObj = Gson().fromJson(stickyMetadata, JsonObject::class.java)
                add("sticky_metadata", stickyObj)
            } catch (e: Exception) {
                addProperty("sticky_metadata", stickyMetadata)
            }
            
            // Camera settings
            add("camera_settings", JsonObject().apply {
                addProperty("iso", isoValue)
                addProperty("exposure_time_ns", exposureTimeNs)
                addProperty("focus_distance_diopters", focusDistance)
                addProperty("white_balance_mode", if (whiteBalanceMode == CaptureRequest.CONTROL_AWB_MODE_OFF) "manual" else "auto")
                addProperty("color_temperature_k", colorTemperature)
                addProperty("noise_reduction_mode", noiseReductionMode)
                addProperty("edge_enhancement_mode", edgeEnhancementMode)
                addProperty("flash", if (flashMode == 0) "off" else "on")
            })
            
            // Crop info
            add("crop", JsonObject().apply {
                addProperty("auto_detected", cropResult != null)
                addProperty("applied", cropResult != null)
                addProperty("target_width", imageWidth)
                addProperty("target_height", imageHeight)
                
                if (cropResult != null) {
                    // Add corner points and homography matrix
                }
            })
            
            // Image info
            add("image", JsonObject().apply {
                addProperty("filename", "$id.jpg")
                addProperty("width", imageWidth)
                addProperty("height", imageHeight)
                addProperty("format", "jpeg")
                addProperty("quality", 92)
                addProperty("size_bytes", imageSize)
                addProperty("checksum_sha256", checksum)
            })
        }
    }

    private fun sendImageInChunks(imageBytes: ByteArray) {
        cameraExecutor.execute {
            val chunkSize = 4096
            val totalChunks = (imageBytes.size + chunkSize - 1) / chunkSize
            
            for (i in 0 until totalChunks) {
                val offset = i * chunkSize
                val length = minOf(chunkSize, imageBytes.size - offset)
                val chunk = imageBytes.copyOfRange(offset, offset + length)
                
                sendMessageRaw(0x06, chunk)
                
                mainHandler.post {
                    progressCapture.progress = i + 1
                }
                
                // Small delay between chunks
                Thread.sleep(10)
            }
        }
    }

    private fun handleAck(json: String) {
        val obj = Gson().fromJson(json, JsonObject::class.java)
        val status = obj.get("status")?.asString
        val ackId = obj.get("acknowledged_id")?.asInt
        
        mainHandler.post {
            if (status == "ok") {
                lblStatus.text = "ACK received for ID $ackId"
                // Request next image
                sendRequestNext()
            } else {
                lblStatus.text = "NACK received: ${obj.get("message")?.asString}"
            }
        }
    }

    private fun handleError(json: String) {
        val obj = Gson().fromJson(json, JsonObject::class.java)
        val errorMsg = obj.get("message")?.asString ?: "Unknown error"
        
        mainHandler.post {
            lblStatus.text = "Error: $errorMsg"
        }
    }

    private fun sendRequestNext() {
        val requestObj = JsonObject().apply {
            addProperty("request", "next")
        }
        sendMessage(0x0B, requestObj.toString())
    }

    private fun sendError(code: String, message: String) {
        val errorObj = JsonObject().apply {
            addProperty("error_code", code)
            addProperty("message", message)
        }
        sendMessage(0x08, errorObj.toString())
    }

    private fun sendMessage(messageType: Int, payload: String) {
        sendMessage(messageType, payload.toByteArray(Charsets.UTF_8))
    }

    private fun sendMessage(messageType: Int, payload: ByteArray) {
        if (!isConnected || bluetoothSocket == null) return
        
        Thread {
            try {
                val frame = ByteArrayOutputStream()
                frame.write(0xBE) // Magic
                frame.write(0xEF)
                frame.write(messageType)
                
                // Payload length (big-endian)
                val lengthBytes = ByteBuffer.allocate(4).apply {
                    putInt(payload.size)
                }.array()
                frame.write(lengthBytes)
                
                frame.write(payload)
                
                bluetoothSocket?.outputStream?.write(frame.toByteArray())
                bluetoothSocket?.outputStream?.flush()
            } catch (e: Exception) {
                Log.e(TAG, "Send failed", e)
            }
        }.start()
    }

    private fun sendMessageRaw(messageType: Int, payload: ByteArray) {
        if (!isConnected || bluetoothSocket == null) return
        
        Thread {
            try {
                val frame = ByteArrayOutputStream()
                frame.write(0xBE)
                frame.write(0xEF)
                frame.write(messageType)
                
                val lengthBytes = ByteBuffer.allocate(4).apply {
                    putInt(payload.size)
                }.array()
                frame.write(lengthBytes)
                
                frame.write(payload)
                
                bluetoothSocket?.outputStream?.write(frame.toByteArray())
                bluetoothSocket?.outputStream?.flush()
            } catch (e: Exception) {
                Log.e(TAG, "Send failed", e)
            }
        }.start()
    }

    private fun computeSHA256(data: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val hash = digest.digest(data)
        return hash.joinToString("") { "%02x".format(it) }
    }

    private fun saveCurrentId() {
        prefs.edit().putInt(KEY_CURRENT_ID, currentId).apply()
    }

    private fun loadCameraSettings() {
        val settingsJson = prefs.getString(KEY_CAMERA_SETTINGS, null)
        if (settingsJson != null) {
            try {
                val obj = Gson().fromJson(settingsJson, JsonObject::class.java)
                isoValue = obj.get("iso")?.asInt ?: 400
                exposureTimeNs = obj.get("exposure_time_ns")?.asLong ?: 33333333L
                focusDistance = obj.get("focus_distance")?.asFloat ?: 0.0f
                whiteBalanceMode = obj.get("wb_mode")?.asInt ?: 1
                colorTemperature = obj.get("color_temp")?.asInt ?: 5000
                flashMode = obj.get("flash")?.asInt ?: 0
                noiseReductionMode = obj.get("nr_mode")?.asInt ?: 1
                edgeEnhancementMode = obj.get("ee_mode")?.asInt ?: 1
            } catch (e: Exception) {
                Log.e(TAG, "Failed to load camera settings", e)
            }
        }
    }

    private fun saveCameraSettings() {
        val settingsObj = JsonObject().apply {
            addProperty("iso", isoValue)
            addProperty("exposure_time_ns", exposureTimeNs)
            addProperty("focus_distance", focusDistance)
            addProperty("wb_mode", whiteBalanceMode)
            addProperty("color_temp", colorTemperature)
            addProperty("flash", flashMode)
            addProperty("nr_mode", noiseReductionMode)
            addProperty("ee_mode", edgeEnhancementMode)
        }
        prefs.edit().putString(KEY_CAMERA_SETTINGS, settingsObj.toString()).apply()
    }

    override fun onDestroy() {
        super.onDestroy()
        cameraExecutor.shutdown()
        disconnect()
    }

    override fun onPause() {
        super.onPause()
        // Save sticky metadata
        stickyMetadata = edtMetadata.text.toString()
        prefs.edit().putString(KEY_STICKY_METADATA, stickyMetadata).apply()
    }
}
