"""Imaging Interfaces"""

from .image_processor import IImageProcessor
from .image_comparator import IImageComparator, DifferenceRegion
from .anomaly_detector import IAnomalyDetector, VisualAnomaly

__all__ = [
    "IImageProcessor",
    "IImageComparator",
    "DifferenceRegion",
    "IAnomalyDetector",
    "VisualAnomaly",
]

