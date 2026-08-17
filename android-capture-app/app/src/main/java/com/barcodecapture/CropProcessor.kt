package com.barcodecapture

import android.graphics.Bitmap
import android.graphics.PointF
import org.opencv.core.*
import org.opencv.imgproc.Imgproc
import java.util.*

/**
 * Handles auto-crop detection and homography-based perspective correction.
 */
object CropProcessor {

    data class CropResult(
        val corners: List<PointF>,
        val homographyMatrix: Matrix,
        val targetWidth: Int,
        val targetHeight: Int
    )

    /**
     * Attempts to automatically detect the fiducial border and compute crop corners.
     * Returns null if detection fails.
     */
    fun autoCrop(bitmap: Bitmap): CropResult? {
        // Convert bitmap to OpenCV Mat
        val mat = bitmapToMat(bitmap)
        
        try {
            // Convert to grayscale
            val gray = Mat()
            Imgproc.cvtColor(mat, gray, Imgproc.COLOR_RGBA2GRAY)
            
            // Apply Gaussian blur
            val blurred = Mat()
            Imgproc.GaussianBlur(gray, blurred, Size(5.0, 5.0), 0.0)
            
            // Threshold to find bright border (assuming white border on dark background)
            val thresholded = Mat()
            Imgproc.threshold(blurred, thresholded, 200.0, 255.0, Imgproc.THRESH_BINARY)
            
            // Find contours
            val contours = ArrayList<MatOfPoint>()
            val hierarchy = Mat()
            Imgproc.findContours(
                thresholded, contours, hierarchy,
                Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE
            )
            
            // Find largest quadrilateral contour
            var bestContour: MatOfPoint? = null
            var bestArea = 0.0
            
            for (contour in contours) {
                val approx = MatOfPoint2f()
                val epsilon = 0.02 * Imgproc.arcLength(contour, true)
                Imgproc.approxPolyDP(MatOfPoint2f(contour.toArray()), approx, epsilon, true)
                
                if (approx.total() == 4L) {
                    val area = Imgproc.contourArea(approx)
                    if (area > bestArea && area > 10000) { // Minimum area threshold
                        bestArea = area
                        bestContour = contour
                    }
                }
            }
            
            if (bestContour == null) {
                gray.release()
                blurred.release()
                thresholded.release()
                hierarchy.release()
                contours.forEach { it.release() }
                return null
            }
            
            // Get corner points
            val approx = MatOfPoint2f()
            val epsilon = 0.02 * Imgproc.arcLength(bestContour, true)
            Imgproc.approxPolyDP(MatOfPoint2f(bestContour.toArray()), approx, epsilon, true)
            
            val points = sortCorners(approx.toArray().map { PointF(it.x.toFloat(), it.y.toFloat()) })
            
            // Compute homography matrix (identity for now, would be computed from screen dimensions)
            val homography = Mat.eye(3, 3, CvType.CV_64FC1)
            
            // Estimate target dimensions from side lengths
            val width1 = Math.hypot((points[1].x - points[0].x).toDouble(), (points[1].y - points[0].y).toDouble())
            val width2 = Math.hypot((points[2].x - points[3].x).toDouble(), (points[2].y - points[3].y).toDouble())
            val height1 = Math.hypot((points[3].x - points[0].x).toDouble(), (points[3].y - points[0].y).toDouble())
            val height2 = Math.hypot((points[2].x - points[1].x).toDouble(), (points[2].y - points[1].y).toDouble())
            
            val targetWidth = ((width1 + width2) / 2).toInt()
            val targetHeight = ((height1 + height2) / 2).toInt()
            
            gray.release()
            blurred.release()
            thresholded.release()
            hierarchy.release()
            approx.release()
            contours.forEach { it.release() }
            
            return CropResult(points, homography, targetWidth, targetHeight)
        } catch (e: Exception) {
            e.printStackTrace()
            mat.release()
            return null
        } finally {
            mat.release()
        }
    }

    /**
     * Applies homography transformation to warp the cropped quadrilateral to a rectangle.
     */
    fun applyHomography(bitmap: Bitmap, corners: List<PointF>, targetWidth: Int, targetHeight: Int): Bitmap {
        val srcMat = bitmapToMat(bitmap)
        
        try {
            // Source points (detected corners)
            val srcPoints = MatOfPoint2f(
                corners[0], corners[1], corners[2], corners[3]
            )
            
            // Destination points (rectangle)
            val dstPoints = MatOfPoint2f(
                PointF(0f, 0f),
                PointF(targetWidth.toFloat(), 0f),
                PointF(targetWidth.toFloat(), targetHeight.toFloat()),
                PointF(0f, targetHeight.toFloat())
            )
            
            // Compute homography matrix
            val homography = Imgproc.getPerspectiveTransform(srcPoints, dstPoints)
            
            // Apply perspective transform
            val dstMat = Mat()
            Imgproc.warpPerspective(srcMat, dstMat, homography, Size(targetWidth.toDouble(), targetHeight.toDouble()))
            
            // Convert back to bitmap
            val resultBitmap = matToBitmap(dstMat, targetWidth, targetHeight)
            
            srcPoints.release()
            dstPoints.release()
            homography.release()
            dstMat.release()
            
            return resultBitmap
        } catch (e: Exception) {
            e.printStackTrace()
            return bitmap
        } finally {
            srcMat.release()
        }
    }

    /**
     * Sorts four corner points in clockwise order starting from top-left.
     */
    private fun sortCorners(points: List<PointF>): List<PointF> {
        if (points.size != 4) return points
        
        // Sort by y-coordinate to find top two and bottom two
        val sortedByY = points.sortedBy { it.y }
        val topTwo = sortedByY.take(2).sortedBy { it.x }
        val bottomTwo = sortedByY.takeLast(2).sortedBy { it.x }
        
        return listOf(
            topTwo[0], // Top-left
            topTwo[1], // Top-right
            bottomTwo[1], // Bottom-right
            bottomTwo[0]  // Bottom-left
        )
    }

    private fun bitmapToMat(bitmap: Bitmap): Mat {
        val mat = Mat()
        Utils.bitmapToMat(bitmap, mat)
        return mat
    }

    private fun matToBitmap(mat: Mat, width: Int, height: Int): Bitmap {
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        Utils.matToBitmap(mat, bitmap)
        return bitmap
    }
}
