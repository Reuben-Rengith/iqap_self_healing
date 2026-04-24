"""
Layout Shift Detector

Detects visual layout shifts between baseline and current screenshots.
"""
import logging
import numpy as np
import cv2
from typing import List
from skimage import measure

from ..interfaces import IAnomalyDetector, VisualAnomaly


logger = logging.getLogger(__name__)


class LayoutShiftDetector(IAnomalyDetector):
    """
    Detects layout shifts (elements moving from their expected positions).
    
    Uses edge detection and contour matching to identify shifted elements.
    """
    
    def __init__(self, shift_threshold: int = 10):
        """
        Initialize detector.
        
        Args:
            shift_threshold: Minimum pixel shift to report (default: 10px)
        """
        self.shift_threshold = shift_threshold
    
    def detect(
        self,
        baseline_image: np.ndarray,
        current_image: np.ndarray
    ) -> List[VisualAnomaly]:
        """
        Detect layout shifts.
        
        Args:
            baseline_image: Baseline screenshot
            current_image: Current screenshot
            
        Returns:
            List of detected layout shift anomalies
        """
        try:
            logger.info("Detecting layout shifts...")
            
            anomalies = []
            
            # Convert to grayscale
            if len(baseline_image.shape) == 3:
                gray1 = cv2.cvtColor(baseline_image, cv2.COLOR_RGB2GRAY)
                gray2 = cv2.cvtColor(current_image, cv2.COLOR_RGB2GRAY)
            else:
                gray1 = baseline_image
                gray2 = current_image
            
            # Detect edges
            edges1 = cv2.Canny(gray1, 50, 150)
            edges2 = cv2.Canny(gray2, 50, 150)
            
            # Find contours in baseline
            contours1, _ = cv2.findContours(
                edges1,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            # Find contours in current
            contours2, _ = cv2.findContours(
                edges2,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            # Match contours and find shifts
            for c1 in contours1:
                x1, y1, w1, h1 = cv2.boundingRect(c1)
                area1 = w1 * h1
                
                # Skip small contours
                if area1 < 500:
                    continue
                
                # Find best matching contour in current image
                best_match = None
                best_shift = float('inf')
                
                for c2 in contours2:
                    x2, y2, w2, h2 = cv2.boundingRect(c2)
                    area2 = w2 * h2
                    
                    # Check if sizes are similar
                    if abs(area1 - area2) / area1 > 0.3:
                        continue
                    
                    # Calculate shift
                    shift_x = abs(x1 - x2)
                    shift_y = abs(y1 - y2)
                    total_shift = np.sqrt(shift_x**2 + shift_y**2)
                    
                    if total_shift < best_shift:
                        best_shift = total_shift
                        best_match = (x2, y2, w2, h2)
                
                # If shifted significantly, report anomaly
                if best_match and best_shift > self.shift_threshold:
                    x2, y2, w2, h2 = best_match
                    shift_x = x2 - x1
                    shift_y = y2 - y1
                    
                    # Determine severity
                    if best_shift > 50:
                        severity = "high"
                    elif best_shift > 20:
                        severity = "medium"
                    else:
                        severity = "low"
                    
                    anomaly = VisualAnomaly(
                        anomaly_type="layout_shift",
                        severity=severity,
                        confidence=0.85,
                        bounding_box={
                            "x": x1,
                            "y": y1,
                            "width": w1,
                            "height": h1
                        },
                        description=f"Element shifted by {int(best_shift)}px (dx={shift_x}, dy={shift_y})",
                        expected_value=f"Position ({x1}, {y1})",
                        actual_value=f"Position ({x2}, {y2})",
                        suggested_fix="Review CSS positioning and layout calculations"
                    )
                    
                    anomalies.append(anomaly)
            
            logger.info(f"Found {len(anomalies)} layout shifts")
            return anomalies
            
        except Exception as e:
            logger.error(f"Layout shift detection failed: {e}")
            return []
    
    def get_detector_type(self) -> str:
        """Get detector type."""
        return "layout_shift"

