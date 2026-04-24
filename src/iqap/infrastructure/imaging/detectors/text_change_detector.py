"""
Text Change Detector

Detects text modifications between baseline and current screenshots.
Uses edge detection and pattern analysis to identify text regions and changes.
"""
import logging
import numpy as np
import cv2
from typing import List

from ..interfaces import IAnomalyDetector, VisualAnomaly


logger = logging.getLogger(__name__)


class TextChangeDetector(IAnomalyDetector):
    """
    Detects text content changes.
    
    Uses advanced edge detection and pattern analysis to identify text-like regions
    and detect modifications without requiring OCR.
    
    Text regions are characterized by:
    - High horizontal edge density (letters have horizontal strokes)
    - Sharp contrast boundaries
    - Regular patterns
    - Small, repeated structures
    """
    
    def __init__(
        self, 
        min_text_confidence: float = 0.6,
        edge_threshold: int = 50,
        min_text_area: int = 100
    ):
        """
        Initialize detector.
        
        Args:
            min_text_confidence: Minimum confidence to classify as text (0-1)
            edge_threshold: Edge detection sensitivity
            min_text_area: Minimum area in pixels to consider as text region
        """
        self.min_text_confidence = min_text_confidence
        self.edge_threshold = edge_threshold
        self.min_text_area = min_text_area
        
        logger.info(f"Text Change Detector initialized")
        logger.info(f"   Min confidence: {min_text_confidence}")
        logger.info(f"   Edge threshold: {edge_threshold}")
        logger.info(f"   Min text area: {min_text_area}px")
    
    def detect(
        self,
        baseline_image: np.ndarray,
        current_image: np.ndarray
    ) -> List[VisualAnomaly]:
        """
        Detect text content changes.
        
        Args:
            baseline_image: Baseline screenshot
            current_image: Current screenshot
            
        Returns:
            List of detected text change anomalies
        """
        try:
            logger.info("Detecting text changes...")
            
            anomalies = []
            
            # Convert to grayscale for analysis
            if len(baseline_image.shape) == 3:
                gray_baseline = cv2.cvtColor(baseline_image, cv2.COLOR_RGB2GRAY)
                gray_current = cv2.cvtColor(current_image, cv2.COLOR_RGB2GRAY)
            else:
                gray_baseline = baseline_image
                gray_current = current_image
            
            # Detect text regions in both images
            text_regions_baseline = self._find_text_regions(gray_baseline)
            text_regions_current = self._find_text_regions(gray_current)
            
            logger.info(f"   Found {len(text_regions_baseline)} text regions in baseline")
            logger.info(f"   Found {len(text_regions_current)} text regions in current")
            
            # Find the pixel-wise difference
            diff = cv2.absdiff(gray_baseline, gray_current)
            
            # Analyze all text regions for changes
            all_text_regions = self._merge_overlapping_regions(
                text_regions_baseline + text_regions_current
            )
            
            for region in all_text_regions:
                x, y, w, h = region
                
                # Extract the difference in this text region
                roi_diff = diff[y:y+h, x:x+w]
                
                # Calculate change percentage in this region
                diff_pixels = np.count_nonzero(roi_diff > 10)
                total_pixels = roi_diff.size
                change_pct = (diff_pixels / total_pixels) * 100
                
                # Only report if significant change detected
                if change_pct < 5:  # Less than 5% changed
                    continue
                
                # Get text content from both images (for comparison)
                roi_baseline = gray_baseline[y:y+h, x:x+w]
                roi_current = gray_current[y:y+h, x:x+w]
                
                # Calculate text similarity score
                text_similarity = self._calculate_text_similarity(roi_baseline, roi_current)
                
                # Determine severity based on change percentage
                if change_pct > 50:
                    severity = "high"
                elif change_pct > 25:
                    severity = "medium"
                else:
                    severity = "low"
                
                # Determine confidence based on text-likeness and change magnitude
                confidence = min(0.95, 0.6 + (change_pct / 100) * 0.35)
                
                anomaly = VisualAnomaly(
                    anomaly_type="text_change",
                    severity=severity,
                    confidence=confidence,
                    bounding_box={
                        "x": int(x),
                        "y": int(y),
                        "width": int(w),
                        "height": int(h)
                    },
                    description=f"Text content modified ({change_pct:.1f}% pixels changed, {text_similarity:.0f}% similar)",
                    expected_value="Original text content",
                    actual_value="Modified text content",
                    suggested_fix="Review text content changes - may indicate typos, translation issues, or intentional updates"
                )
                
                anomalies.append(anomaly)
            
            logger.info(f"Found {len(anomalies)} text changes")
            return anomalies
            
        except Exception as e:
            logger.error(f"Text change detection failed: {e}")
            return []
    
    def _find_text_regions(self, gray_image: np.ndarray) -> List[tuple]:
        """
        Find text-like regions in an image.
        
        Args:
            gray_image: Grayscale image
            
        Returns:
            List of bounding boxes (x, y, w, h) for detected text regions
        """
        # Apply bilateral filter to reduce noise while preserving edges
        filtered = cv2.bilateralFilter(gray_image, 9, 75, 75)
        
        # Detect edges using Canny
        edges = cv2.Canny(filtered, 50, 150)
        
        # Create a horizontal kernel to detect text-like horizontal patterns
        # Text typically has horizontal strokes
        horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3))
        vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 15))
        
        # Detect horizontal and vertical features
        horizontal = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, horizontal_kernel)
        vertical = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, vertical_kernel)
        
        # Combine horizontal and vertical (text has both)
        text_mask = cv2.bitwise_or(horizontal, vertical)
        
        # Dilate to connect nearby text
        dilate_kernel = np.ones((5, 5), np.uint8)
        text_mask = cv2.dilate(text_mask, dilate_kernel, iterations=2)
        
        # Find contours
        contours, _ = cv2.findContours(
            text_mask,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )
        
        text_regions = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            area = w * h
            
            # Filter by area
            if area < self.min_text_area:
                continue
            
            # Text usually has certain aspect ratios
            # Width should be greater than height (horizontal text)
            # or within reasonable bounds
            aspect_ratio = w / h if h > 0 else 0
            
            # Accept horizontal text (wider than tall) or roughly square elements
            if aspect_ratio < 0.2 or aspect_ratio > 20:
                continue  # Too extreme aspect ratio
            
            text_regions.append((x, y, w, h))
        
        return text_regions
    
    def _merge_overlapping_regions(self, regions: List[tuple]) -> List[tuple]:
        """
        Merge overlapping or nearby text regions.
        
        Args:
            regions: List of bounding boxes (x, y, w, h)
            
        Returns:
            Merged list of regions
        """
        if not regions:
            return []
        
        # Sort by x coordinate
        regions = sorted(regions, key=lambda r: r[0])
        
        merged = [regions[0]]
        
        for current in regions[1:]:
            x1, y1, w1, h1 = merged[-1]
            x2, y2, w2, h2 = current
            
            # Check if regions overlap or are very close
            if (x2 <= x1 + w1 + 10 and  # Horizontal overlap with 10px margin
                abs(y2 - y1) < max(h1, h2)):  # Vertical alignment
                # Merge regions
                new_x = min(x1, x2)
                new_y = min(y1, y2)
                new_w = max(x1 + w1, x2 + w2) - new_x
                new_h = max(y1 + h1, y2 + h2) - new_y
                merged[-1] = (new_x, new_y, new_w, new_h)
            else:
                merged.append(current)
        
        return merged
    
    def _calculate_text_similarity(
        self, 
        text_roi_baseline: np.ndarray, 
        text_roi_current: np.ndarray
    ) -> float:
        """
        Calculate similarity between two text regions.
        
        Args:
            text_roi_baseline: Baseline text region
            text_roi_current: Current text region
            
        Returns:
            Similarity score (0-100)
        """
        # Use SSIM for text comparison
        from skimage import metrics
        
        # Ensure same size
        if text_roi_baseline.shape != text_roi_current.shape:
            # Resize to match
            h, w = text_roi_baseline.shape
            text_roi_current = cv2.resize(text_roi_current, (w, h))
        
        # Calculate SSIM
        ssim = metrics.structural_similarity(
            text_roi_baseline,
            text_roi_current,
            data_range=255
        )
        
        return ssim * 100
    
    def get_detector_type(self) -> str:
        """Get detector type."""
        return "text_change"

