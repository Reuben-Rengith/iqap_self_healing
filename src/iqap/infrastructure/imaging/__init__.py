"""
Imaging Infrastructure

Visual regression testing, image processing, and anomaly detection.

Usage:
    from infrastructure.imaging import VisualRegressionService
    
    service = VisualRegressionService()
    
    # Compare images
    ssim, diff_pct = service.compare_images(baseline_bytes, current_bytes)
    
    # Detect anomalies
    anomalies = service.detect_anomalies(baseline_bytes, current_bytes)
    
    # Generate difference map
    diff_image, regions = service.generate_difference_map(
        baseline_bytes,
        current_bytes
    )
"""

from .visual_regression_service import VisualRegressionService
from .interfaces import (
    IImageProcessor,
    IImageComparator,
    IAnomalyDetector,
    DifferenceRegion,
    VisualAnomaly,
)
from .processors import ImageProcessor
from .comparators import SSIMComparator
from .detectors import LayoutShiftDetector, OverlappingDetector, ColorChangeDetector

__all__ = [
    "VisualRegressionService",
    "IImageProcessor",
    "IImageComparator",
    "IAnomalyDetector",
    "DifferenceRegion",
    "VisualAnomaly",
    "ImageProcessor",
    "SSIMComparator",
    "LayoutShiftDetector",
    "OverlappingDetector",
    "ColorChangeDetector",
]

