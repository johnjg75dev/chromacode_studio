#ifndef IMAGE_PROCESSOR_H
#define IMAGE_PROCESSOR_H

#include <opencv2/opencv.hpp>
#include <vector>

/**
 * Native Image Processor for Barcode Capture App
 * Handles auto-crop detection, homography application, and image encoding.
 */
class ImageProcessor {
public:
    /**
     * Detects the four corners of the fiducial border in the image.
     * Uses OpenCV contour approximation to find the largest quadrilateral.
     * 
     * @param image Input RGB image (cv::Mat, CV_8UC3)
     * @return Vector of 4 corner points (TopLeft, TopRight, BottomRight, BottomLeft)
     *         Returns empty vector if detection fails.
     */
    static std::vector<cv::Point2f> detectFiducialCorners(const cv::Mat& image);

    /**
     * Applies perspective transform (homography) to warp the source quadrilateral
     * into a perfect rectangle of target dimensions.
     * 
     * @param image Input RGB image
     * @param srcPoints 4 source points defining the quadrilateral
     * @param targetWidth Desired output width
     * @param targetHeight Desired output height
     * @return Warped and cropped image (cv::Mat, CV_8UC3)
     */
    static cv::Mat applyHomography(const cv::Mat& image, 
                                   const std::vector<cv::Point2f>& srcPoints,
                                   int targetWidth, int targetHeight);

private:
    /**
     * Orders the detected points into a consistent order:
     * Top-Left, Top-Right, Bottom-Right, Bottom-Left
     */
    static std::vector<cv::Point2f> orderPoints(const std::vector<cv::Point2f>& points);

    /**
     * Calculates the squared Euclidean distance between two points.
     */
    static float distanceSquared(const cv::Point2f& a, const cv::Point2f& b);
};

#endif // IMAGE_PROCESSOR_H
