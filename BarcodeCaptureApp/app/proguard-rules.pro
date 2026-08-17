# Add project specific ProGuard rules here.
# You can control the set of applied configuration files using the
# proguardFiles setting in build.gradle.kts.

# Keep native methods
-keepclassmembers class * {
    public native <methods>;
}

# Keep OpenCV classes
-keep class org.opencv.** { *; }
-dontwarn org.opencv.**

# Keep JNI classes
-keepclasseswithmembernames class * {
    native <methods>;
}

# Keep data classes used in Bluetooth communication
-keep class com.barcode.capture.model.** { *; }

# Standard Android optimizations
-optimizations !code/simplification/arithmetic,!field/*,!class/merging/*
