"""
Overlapping Elements Detector

Detects overlapping UI elements that may indicate rendering issues.
"""
import logging
import numpy as np
import cv2
from typing import List

from ..interfaces import IAnomalyDetector, VisualAnomaly


logger = logging.getLogger(__name__)


class OverlappingDetector(IAnomalyDetector):
    """
    Detects overlapping elements.
    
    Uses contour detection and overlap analysis to find elements that
    may be incorrectly overlapping.
    """
    
    def __init__(self, overlap_threshold: float = 0.3):
        """
        Initialize detector.
        
        Args:
            overlap_threshold: Minimum overlap ratio to report (0-1)
        """
        self.overlap_threshold = overlap_threshold
    
    def detect(
        self,
        baseline_image: np.ndarray,
        current_image: np.ndarray
    ) -> List[VisualAnomaly]:
        """
        Detect overlapping elements.
        
        Note: This analyzes the current image for overlaps.
        Baseline is provided for interface consistency but not used.
        
        Args:
            baseline_image: Baseline screenshot (not used)
            current_image: Current screenshot
            
        Returns:
            List of detected overlapping anomalies
        """
        try:
            logger.info("Detecting overlapping elements...")
            
            anomalies = []
            
            # Convert to grayscale
            if len(current_image.shape) == 3:
                gray = cv2.cvtColor(current_image, cv2.COLOR_RGB2GRAY)
            else:
                gray = current_image
            
            # Detect edges
            edges = cv2.Canny(gray, 50, 150)
            
            # Find contours
            contours, _ = cv2.findContours(
                edges,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            # Get bounding boxes
            boxes = []
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                area = w * h
                
                # Skip small areas
                if area < 500:
                    continue
                
                boxes.append((x, y, w, h))
            
            # Check for overlaps
            for i, box1 in enumerate(boxes):
                x1, y1, w1, h1 = box1
                
                for j, box2 in enumerate(boxes[i+1:], start=i+1):
                    x2, y2, w2, h2 = box2
                    
                    # Calculate overlap
                    overlap_ratio = self._calculate_overlap(box1, box2)
                    
                    if overlap_ratio > self.overlap_threshold:
                        # Determine severity based on overlap
                        if overlap_ratio > 0.7:
                            severity = "critical"
                        elif overlap_ratio > 0.5:
                            severity = "high"
                        else:
                            severity = "medium"
                        
                        # Create anomaly for the overlapping region
                        overlap_x = max(x1, x2)
                        overlap_y = max(y1, y2)
                        overlap_w = min(x1 + w1, x2 + w2) - overlap_x
                        overlap_h = min(y1 + h1, y2 + h2) - overlap_y
                        
                        anomaly = VisualAnomaly(
                            anomaly_type="overlapping_elements",
                            severity=severity,
                            confidence=0.8,
                            bounding_box={
                                "x": overlap_x,
                                "y": overlap_y,
                                "width": overlap_w,
                                "height": overlap_h
                            },
                            description=f"Elements overlap by {int(overlap_ratio * 100)}%",
                            suggested_fix="Review z-index and positioning CSS properties"
                        )
                        
                        anomalies.append(anomaly)
            
            logger.info(f"Found {len(anomalies)} overlapping elements")
            return anomalies
            
        except Exception as e:
            logger.error(f"Overlapping detection failed: {e}")
            return []
    
    def _calculate_overlap(
        self,
        box1: tuple,
        box2: tuple
    ) -> float:
        """
        Calculate overlap ratio between two bounding boxes.
        
        Args:
            box1: (x, y, width, height)
            box2: (x, y, width, height)
            
        Returns:
            Overlap ratio (0-1)
        """
        x1, y1, w1, h1 = box1
        x2, y2, w2, h2 = box2
        
        # Calculate intersection
        x_left = max(x1, x2)
        y_top = max(y1, y2)
        x_right = min(x1 + w1, x2 + w2)
        y_bottom = min(y1 + h1, y2 + h2)
        
        if x_right < x_left or y_bottom < y_top:
            return 0.0
        
        intersection_area = (x_right - x_left) * (y_bottom - y_top)
        
        # Calculate union
        area1 = w1 * h1
        area2 = w2 * h2
        union_area = area1 + area2 - intersection_area
        
        if union_area == 0:
            return 0.0
        
        return intersection_area / union_area
    
    def get_detector_type(self) -> str:
        """Get detector type."""
        return "overlapping_elements"

