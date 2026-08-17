#include <jni.h>
#include <string>
#include <vector>
#include <android/log.h>
#include <opencv2/opencv.hpp>
#include "image_processor.h"

#define LOG_TAG "BarcodeCaptureNDK"
#define LOGD(...) __android_log_print(ANDROID_LOG_DEBUG, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

// Global flag to track last auto-detection status
static bool g_lastAutoDetected = false;

extern "C" {

/**
 * Native method to process a captured frame.
 * Receives YUV data (NV21 format usually from Camera2 ImageReader), performs detection,
 * crops, applies homography, and returns a JPEG byte array.
 *
 * @param env JNI Environment
 * @param obj This object
 * @param yuvData jbyteArray containing YUV image data
 * @param width int image width
 * @param height int image height
 * @param targetWidth int desired output width
 * @param targetHeight int desired output height
 * @param useAutoCrop boolean whether to attempt automatic fiducial detection
 * @param manualCorners jfloatArray optional 8-float array [x1,y1,x2,y2,x3,y3,x4,y4] for manual override
 * @return jbyteArray containing JPEG encoded image, or null if failed
 */
JNIEXPORT jbyteArray JNICALL
Java_com_barcode_capture_NativeLib_processFrame(
        JNIEnv *env,
        jobject /* this */,
        jbyteArray yuvData,
        jint width,
        jint height,
        jint targetWidth,
        jint targetHeight,
        jboolean useAutoCrop,
        jfloatArray manualCorners) {

    g_lastAutoDetected = false;

    // 1. Convert JNI YUV data to cv::Mat
    jbyte* yuvBytes = env->GetByteArrayElements(yuvData, nullptr);
    if (yuvBytes == nullptr) {
        LOGE("Failed to get YUV byte array elements");
        return nullptr;
    }

    int frameSize = width * height;
    cv::Mat yuvMat(height + height / 2, width, CV_8UC1, yuvBytes);
    cv::Mat rgbMat;

    // Convert NV21 (Android standard) to RGB
    cv::cvtColor(yuvMat, rgbMat, cv::COLOR_YUV2RGB_NV21);

    env->ReleaseByteArrayElements(yuvData, yuvBytes, JNI_ABORT);

    // 2. Prepare corners for homography
    std::vector<cv::Point2f> srcPoints(4);

    if (useAutoCrop == JNI_TRUE) {
        // Attempt auto-detection of fiducial border
        srcPoints = ImageProcessor::detectFiducialCorners(rgbMat);
        if (!srcPoints.empty()) {
            g_lastAutoDetected = true;
            LOGD("Auto-crop successful: [%f,%f], [%f,%f], [%f,%f], [%f,%f]",
                 srcPoints[0].x, srcPoints[0].y, srcPoints[1].x, srcPoints[1].y,
                 srcPoints[2].x, srcPoints[2].y, srcPoints[3].x, srcPoints[3].y);
        } else {
            LOGD("Auto-crop failed, will use full image or manual points");
        }
    }

    // If auto failed and manual points provided, use them
    if (srcPoints.empty() && manualCorners != nullptr) {
        jfloat* corners = env->GetFloatArrayElements(manualCorners, nullptr);
        if (corners != nullptr) {
            srcPoints[0] = cv::Point2f(corners[0], corners[1]);
            srcPoints[1] = cv::Point2f(corners[2], corners[3]);
            srcPoints[2] = cv::Point2f(corners[4], corners[5]);
            srcPoints[3] = cv::Point2f(corners[6], corners[7]);
            env->ReleaseFloatArrayElements(manualCorners, corners, JNI_ABORT);
            LOGD("Using manual crop points");
        }
    }

    // If still empty, default to full image bounds
    if (srcPoints.empty()) {
        srcPoints[0] = cv::Point2f(0, 0);
        srcPoints[1] = cv::Point2f((float)width, 0);
        srcPoints[2] = cv::Point2f((float)width, (float)height);
        srcPoints[3] = cv::Point2f(0, (float)height);
        LOGD("Using full image bounds");
    }

    // 3. Apply Homography and Crop
    cv::Mat croppedImage = ImageProcessor::applyHomography(rgbMat, srcPoints, targetWidth, targetHeight);

    if (croppedImage.empty()) {
        LOGE("Homography application failed");
        return nullptr;
    }

    // 4. Encode to JPEG
    std::vector<uchar> jpegBuffer;
    std::vector<int> params = {cv::IMWRITE_JPEG_QUALITY, 95};
    
    if (!cv::imencode(".jpg", croppedImage, jpegBuffer, params)) {
        LOGE("JPEG encoding failed");
        return nullptr;
    }

    LOGD("JPEG encoded size: %zu bytes", jpegBuffer.size());

    // 5. Convert std::vector<uchar> to jbyteArray
    jbyteArray jpegResult = env->NewByteArray(jpegBuffer.size());
    if (jpegResult == nullptr) {
        LOGE("Failed to allocate result byte array");
        return nullptr;
    }
    
    env->SetByteArrayRegion(jpegResult, 0, jpegBuffer.size(), reinterpret_cast<const jbyte*>(jpegBuffer.data()));

    return jpegResult;
}

/**
 * Returns whether the last processFrame call successfully auto-detected the fiducial.
 */
JNIEXPORT jboolean JNICALL
Java_com_barcode_capture_NativeLib_wasAutoDetected(JNIEnv *env, jobject thiz) {
    return g_lastAutoDetected ? JNI_TRUE : JNI_FALSE;
}

/**
 * Utility method to test OpenCV availability and basic functionality.
 * Returns a simple string indicating success.
 */
JNIEXPORT jstring JNICALL
Java_com_barcode_capture_NativeLib_testNativeLib(JNIEnv *env, jobject thiz) {
    std::string version = cv::getVersionString();
    return env->NewStringUTF(("OpenCV OK: " + version).c_str());
}

} // extern "C"
