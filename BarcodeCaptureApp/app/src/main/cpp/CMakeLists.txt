# Barcode Capture App - Native C++ Build Configuration

cmake_minimum_required(VERSION 3.22)

project("BarcodeCaptureNDK" VERSION 1.0 LANGUAGES CXX)

# Set C++ standard
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Enable position independent code for shared libraries
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# OpenCV Configuration
# Option 1: Use environment variable or gradle property
if(DEFINED ENV{OPENCV_DIR})
    set(OpenCV_DIR $ENV{OPENCV_DIR})
elseif(DEFINED OpenCV_DIR)
    # Already set from Gradle
else()
    # Default paths - adjust based on your installation
    if(ANDROID)
        set(OpenCV_DIR "${CMAKE_SOURCE_DIR}/../../../../OpenCV-android-sdk/sdk/native/jni")
    endif()
endif()

# Find OpenCV package
find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs)

if(OpenCV_FOUND)
    message(STATUS "OpenCV found: ${OpenCV_VERSION}")
    message(STATUS "OpenCV include dirs: ${OpenCV_INCLUDE_DIRS}")
    include_directories(${OpenCV_INCLUDE_DIRS})
else()
    message(FATAL_ERROR "OpenCV not found. Please:\n"
        "1. Download OpenCV Android SDK from https://opencv.org/releases/\n"
        "2. Set OPENCV_DIR environment variable or add to local.properties\n"
        "3. Or install via: implementation 'com.quickbirdstudios:opencv-contrib:4.8.0.0'")
endif()

# Add native library
add_library(
        barcode-capture-native
        SHARED
        native-lib.cpp
        image_processor.cpp
)

# Link libraries
target_link_libraries(
        barcode-capture-native
        ${OpenCV_LIBS}
        android
        log
        jnigraphics
)

# Include current directory for headers
target_include_directories(
        barcode-capture-native
        PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}
)

# Compiler flags for optimization and warnings
target_compile_options(
        barcode-capture-native
        PRIVATE
        -Wall
        -Wextra
        -O2
        -ffast-math
)

# ABI-specific optimizations
if(${ANDROID_ABI} STREQUAL "arm64-v8a")
    target_compile_options(barcode-capture-native PRIVATE -march=armv8-a+fp+simd)
    message(STATUS "Building for ARM64 with NEON/FP optimizations")
elseif(${ANDROID_ABI} STREQUAL "armeabi-v7a")
    target_compile_options(barcode-capture-native PRIVATE -mfpu=neon -mfloat-abi=softfp)
    message(STATUS "Building for ARMv7 with NEON optimizations")
endif()
