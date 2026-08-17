package com.barcode.capture

import android.util.Log

/**
 * Native library wrapper for high-performance image processing.
 * Handles auto-crop detection, homography correction, and JPEG encoding via OpenCV in C++.
 */
class NativeLib {

    companion object {
        private const val TAG = "NativeLib"

        // Load the native library
        init {
            System.loadLibrary("barcode-capture-native")
        }
    }

    /**
     * Processes a captured frame using native C++ code.
     * 
     * @param yuvData Byte array containing YUV (NV21) image data from Camera2 API
     * @param width Width of the input image
     * @param height Height of the input image
     * @param targetWidth Desired output width after cropping/warping
     * @param targetHeight Desired output height after cropping/warping
     * @param useAutoCrop Whether to attempt automatic fiducial border detection
     * @param manualCorners Optional float array [x1,y1,x2,y2,x3,y3,x4,y4] for manual crop override
     * @return JPEG encoded byte array, or null if processing failed
     */
    external fun processFrame(
        yuvData: ByteArray,
        width: Int,
        height: Int,
        targetWidth: Int,
        targetHeight: Int,
        useAutoCrop: Boolean,
        manualCorners: FloatArray? = null
    ): ByteArray?

    /**
     * Returns whether the last processFrame call successfully auto-detected the fiducial border.
     */
    external fun wasAutoDetected(): Boolean

    /**
     * Tests native library availability and OpenCV linkage.
     * @return Status string indicating success/failure
     */
    external fun testNativeLib(): String

    /**
     * Utility method to verify native library is working correctly.
     */
    fun verifyNativeLibrary(): Boolean {
        return try {
            val result = testNativeLib()
            Log.d(TAG, "Native library test: $result")
            result.startsWith("OpenCV OK")
        } catch (e: Exception) {
            Log.e(TAG, "Native library verification failed", e)
            false
        }
    }
}
