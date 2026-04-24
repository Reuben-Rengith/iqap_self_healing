"""
Color Change Detector

Detects significant color changes between baseline and current screenshots.
"""
import logging
import numpy as np
import cv2
from typing import List

from ..interfaces import IAnomalyDetector, VisualAnomaly


logger = logging.getLogger(__name__)


class ColorChangeDetector(IAnomalyDetector):
    """
    Detects color changes.
    
    Analyzes color histograms and finds regions with significant color shifts.
    """
    
    def __init__(self, color_threshold: float = 30.0):
        """
        Initialize detector.
        
        Args:
            color_threshold: Color difference threshold (0-255)
        """
        self.color_threshold = color_threshold
    
    def detect(
        self,
        baseline_image: np.ndarray,
        current_image: np.ndarray
    ) -> List[VisualAnomaly]:
        """
        Detect color changes.
        
        Args:
            baseline_image: Baseline screenshot
            current_image: Current screenshot
            
        Returns:
            List of detected color change anomalies
        """
        try:
            logger.info("Detecting color changes...")
            
            anomalies = []
            
            # Ensure RGB format
            if len(baseline_image.shape) == 2:
                baseline_rgb = cv2.cvtColor(baseline_image, cv2.COLOR_GRAY2RGB)
            else:
                baseline_rgb = baseline_image
            
            if len(current_image.shape) == 2:
                current_rgb = cv2.cvtColor(current_image, cv2.COLOR_GRAY2RGB)
            else:
                current_rgb = current_image
            
            # Calculate absolute color difference
            color_diff = cv2.absdiff(baseline_rgb, current_rgb)
            
            # Convert to LAB for perceptual color comparison
            lab1 = cv2.cvtColor(baseline_rgb, cv2.COLOR_RGB2LAB)
            lab2 = cv2.cvtColor(current_rgb, cv2.COLOR_RGB2LAB)
            
            # Calculate Delta E (color difference)
            delta_e = np.sqrt(np.sum((lab1.astype(float) - lab2.astype(float)) ** 2, axis=2))
            
            # Threshold to find significant changes
            mask = (delta_e > self.color_threshold).astype(np.uint8) * 255
            
            # Find contours of changed regions
            contours, _ = cv2.findContours(
                mask,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                area = w * h
                
                # Skip small changes
                if area < 500:
                    continue
                
                # Calculate average color in both images
                roi_baseline = baseline_rgb[y:y+h, x:x+w]
                roi_current = current_rgb[y:y+h, x:x+w]
                
                avg_color_baseline = np.mean(roi_baseline, axis=(0, 1))
                avg_color_current = np.mean(roi_current, axis=(0, 1))
                
                # Calculate mean delta E in this region
                roi_delta_e = delta_e[y:y+h, x:x+w]
                mean_delta_e = np.mean(roi_delta_e)
                
                # Determine severity
                if mean_delta_e > 80:
                    severity = "high"
                elif mean_delta_e > 50:
                    severity = "medium"
                else:
                    severity = "low"
                
                anomaly = VisualAnomaly(
                    anomaly_type="color_change",
                    severity=severity,
                    confidence=0.75,
                    bounding_box={
                        "x": int(x),
                        "y": int(y),
                        "width": int(w),
                        "height": int(h)
                    },
                    description=f"Significant color change detected (ΔE={mean_delta_e:.1f})",
                    expected_value=f"RGB({int(avg_color_baseline[0])}, {int(avg_color_baseline[1])}, {int(avg_color_baseline[2])})",
                    actual_value=f"RGB({int(avg_color_current[0])}, {int(avg_color_current[1])}, {int(avg_color_current[2])})",
                    suggested_fix="Review CSS color properties and theme variables"
                )
                
                anomalies.append(anomaly)
            
            logger.info(f"Found {len(anomalies)} color changes")
            return anomalies
            
        except Exception as e:
            logger.error(f"Color change detection failed: {e}")
            return []
    
    def get_detector_type(self) -> str:
        """Get detector type."""
        return "color_change"

