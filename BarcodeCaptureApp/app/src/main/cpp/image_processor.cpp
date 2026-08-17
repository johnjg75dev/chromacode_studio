#include "image_processor.h"
#include <algorithm>
#include <cmath>

std::vector<cv::Point2f> ImageProcessor::orderPoints(const std::vector<cv::Point2f>& points) {
    if (points.size() != 4) {
        return points;
    }

    std::vector<cv::Point2f> ordered(4);
    
    // Sort by y-coordinate to separate top and bottom
    std::vector<cv::Point2f> sortedByY = points;
    std::sort(sortedByY.begin(), sortedByY.end(), 
              [](const cv::Point2f& a, const cv::Point2f& b) {
                  return a.y < b.y;
              });

    // Top two points
    std::vector<cv::Point2f> topPoints = {sortedByY[0], sortedByY[1]};
    // Bottom two points
    std::vector<cv::Point2f> bottomPoints = {sortedByY[2], sortedByY[3]};

    // Sort top points by x-coordinate (left to right)
    std::sort(topPoints.begin(), topPoints.end(),
              [](const cv::Point2f& a, const cv::Point2f& b) {
                  return a.x < b.x;
              });
    
    // Sort bottom points by x-coordinate (left to right)
    std::sort(bottomPoints.begin(), bottomPoints.end(),
              [](const cv::Point2f& a, const cv::Point2f& b) {
                  return a.x < b.x;
              });

    ordered[0] = topPoints[0];     // Top-Left
    ordered[1] = topPoints[1];     // Top-Right
    ordered[2] = bottomPoints[1];  // Bottom-Right
    ordered[3] = bottomPoints[0];  // Bottom-Left

    return ordered;
}

float ImageProcessor::distanceSquared(const cv::Point2f& a, const cv::Point2f& b) {
    float dx = a.x - b.x;
    float dy = a.y - b.y;
    return dx * dx + dy * dy;
}

std::vector<cv::Point2f> ImageProcessor::detectFiducialCorners(const cv::Mat& image) {
    if (image.empty()) {
        return {};
    }

    cv::Mat gray, blurred, edges;
    
    // Convert to grayscale
    if (image.channels() == 3) {
        cv::cvtColor(image, gray, cv::COLOR_RGB2GRAY);
    } else {
        gray = image.clone();
    }

    // Apply Gaussian blur to reduce noise
    cv::GaussianBlur(gray, blurred, cv::Size(5, 5), 1.5);

    // Canny edge detection
    cv::Canny(blurred, edges, 75, 200);

    // Find contours
    std::vector<std::vector<cv::Point>> contours;
    std::vector<cv::Vec4i> hierarchy;
    cv::findContours(edges, contours, hierarchy, cv::RETR_EXTERNAL, cv::CHAIN_APPROX_SIMPLE);

    // Find the largest quadrilateral contour
    std::vector<cv::Point> largestQuad;
    double maxArea = 0;
    double imageArea = image.rows * image.cols;

    for (const auto& contour : contours) {
        // Approximate contour to polygon
        std::vector<cv::Point> approx;
        double epsilon = 0.02 * cv::arcLength(contour, true);
        cv::approxPolyDP(contour, approx, epsilon, true);

        // Check if it has 4 points and is convex
        if (approx.size() == 4 && cv::isContourConvex(approx)) {
            double area = cv::contourArea(approx);
            
            // Filter small contours and ensure it's significant portion of image
            if (area > imageArea * 0.05 && area > maxArea) {
                maxArea = area;
                largestQuad = approx;
            }
        }
    }

    if (largestQuad.empty()) {
        return {};
    }

    // Convert to Point2f and order them
    std::vector<cv::Point2f> points;
    for (const auto& pt : largestQuad) {
        points.push_back(cv::Point2f(static_cast<float>(pt.x), static_cast<float>(pt.y)));
    }

    return orderPoints(points);
}

cv::Mat ImageProcessor::applyHomography(const cv::Mat& image, 
                                        const std::vector<cv::Point2f>& srcPoints,
                                        int targetWidth, int targetHeight) {
    if (image.empty() || srcPoints.size() != 4) {
        return cv::Mat();
    }

    // Define destination points (rectangle)
    std::vector<cv::Point2f> dstPoints = {
        cv::Point2f(0, 0),
        cv::Point2f(static_cast<float>(targetWidth), 0),
        cv::Point2f(static_cast<float>(targetWidth), static_cast<float>(targetHeight)),
        cv::Point2f(0, static_cast<float>(targetHeight))
    };

    // Calculate homography matrix
    cv::Mat H = cv::getPerspectiveTransform(srcPoints, dstPoints);

    // Apply perspective transform
    cv::Mat warped;
    cv::warpPerspective(image, warped, H, cv::Size(targetWidth, targetHeight), 
                        cv::INTER_CUBIC, cv::BORDER_CONSTANT, cv::Scalar(0, 0, 0));

    return warped;
}
