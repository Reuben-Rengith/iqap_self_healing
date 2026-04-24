"""
SSIM Image Comparator

Uses Structural Similarity Index (SSIM) and contour detection to find differences.
"""
import logging
import numpy as np
import cv2
from typing import Tuple, List
from skimage import metrics, measure

from ..interfaces import IImageComparator, DifferenceRegion


logger = logging.getLogger(__name__)


class SSIMComparator(IImageComparator):
    """
    SSIM-based image comparator.
    
    Features:
    - SSIM (Structural Similarity Index) calculation
    - Pixel-level difference detection
    - Contour-based region identification
    - Annotated difference maps
    """
    
    def __init__(self, ssim_threshold: float = 0.95):
        """
        Initialize comparator.
        
        Args:
            ssim_threshold: SSIM threshold (0-1). Below this = different.
        """
        self.ssim_threshold = ssim_threshold
    
    def calculate_similarity(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[float, float]:
        """
        Calculate SSIM and pixel difference.
        
        Args:
            img1: Baseline image
            img2: Current image
            
        Returns:
            Tuple of (ssim_score, pixel_diff_percentage)
        """
        try:
            # Convert to grayscale for SSIM
            if len(img1.shape) == 3:
                gray1 = cv2.cvtColor(img1, cv2.COLOR_RGB2GRAY)
                gray2 = cv2.cvtColor(img2, cv2.COLOR_RGB2GRAY)
            else:
                gray1 = img1
                gray2 = img2
            
            # Calculate SSIM
            ssim_score = metrics.structural_similarity(
                gray1,
                gray2,
                full=False
            )
            
            # Calculate pixel difference
            diff = cv2.absdiff(gray1, gray2)
            diff_pixels = np.count_nonzero(diff > 10)  # Threshold of 10
            total_pixels = diff.size
            diff_percentage = (diff_pixels / total_pixels) * 100
            
            logger.info(f"SSIM: {ssim_score:.4f}, Diff: {diff_percentage:.2f}%")
            
            return ssim_score, diff_percentage
            
        except Exception as e:
            logger.error(f"Similarity calculation failed: {e}")
            return 0.0, 100.0
    
    def generate_difference_map(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[np.ndarray, List[DifferenceRegion]]:
        """
        Generate visual difference map with annotations.
        
        Args:
            img1: Baseline image
            img2: Current image
            
        Returns:
            Tuple of (annotated_image, difference_regions)
        """
        try:
            logger.info("Generating difference map...")
            
            # Convert to grayscale
            if len(img1.shape) == 3:
                gray1 = cv2.cvtColor(img1, cv2.COLOR_RGB2GRAY)
                gray2 = cv2.cvtColor(img2, cv2.COLOR_RGB2GRAY)
            else:
                gray1 = img1
                gray2 = img2
            
            # Compute SSIM difference map
            ssim_score, ssim_diff = metrics.structural_similarity(
                gray1, gray2, full=True
            )
            
            # Convert difference map to uint8
            ssim_diff = (ssim_diff * 255).astype(np.uint8)
            
            # Threshold to find significant differences
            _, thresh = cv2.threshold(255 - ssim_diff, 50, 255, cv2.THRESH_BINARY)
            
            # Find contours
            contours, _ = cv2.findContours(
                thresh,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            # Create annotated image (side-by-side comparison)
            h, w = img1.shape[:2]
            
            # Convert grayscale to RGB for visualization
            if len(img1.shape) == 2:
                img1_rgb = cv2.cvtColor(img1, cv2.COLOR_GRAY2RGB)
                img2_rgb = cv2.cvtColor(img2, cv2.COLOR_GRAY2RGB)
            else:
                img1_rgb = img1.copy()
                img2_rgb = img2.copy()
            
            # Create side-by-side view
            annotated = np.hstack([img1_rgb, img2_rgb])
            
            # Extract difference regions
            difference_regions = []
            
            for contour in contours:
                x, y, w_box, h_box = cv2.boundingRect(contour)
                area = cv2.contourArea(contour)
                
                # Filter small noise
                if area < 100:
                    continue
                
                # Draw rectangles on both images
                cv2.rectangle(annotated, (x, y), (x + w_box, y + h_box), (0, 255, 0), 2)
                cv2.rectangle(annotated, (w + x, y), (w + x + w_box, y + h_box), (255, 0, 0), 2)
                
                # Determine severity based on size
                if area > 10000:
                    severity = "critical"
                elif area > 5000:
                    severity = "high"
                elif area > 1000:
                    severity = "medium"
                else:
                    severity = "low"
                
                # Create difference region
                region = DifferenceRegion(
                    x=x,
                    y=y,
                    width=w_box,
                    height=h_box,
                    difference_type="content",
                    severity=severity,
                    confidence=0.9,
                    description=f"{severity.capitalize()} visual difference detected ({area} pixels)"
                )
                
                difference_regions.append(region)
            
            logger.info(f"Found {len(difference_regions)} difference regions")
            
            return annotated, difference_regions
            
        except Exception as e:
            logger.error(f"Failed to generate difference map: {e}")
            # Return original images side-by-side with no annotations
            h, w = img1.shape[:2]
            if len(img1.shape) == 2:
                img1_rgb = cv2.cvtColor(img1, cv2.COLOR_GRAY2RGB)
                img2_rgb = cv2.cvtColor(img2, cv2.COLOR_GRAY2RGB)
            else:
                img1_rgb = img1.copy()
                img2_rgb = img2.copy()
            
            return np.hstack([img1_rgb, img2_rgb]), []
    
    def find_difference_regions(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> List[DifferenceRegion]:
        """
        Find all regions where images differ.
        
        Args:
            img1: Baseline image
            img2: Current image
            
        Returns:
            List of difference regions
        """
        _, regions = self.generate_difference_map(img1, img2)
        return regions

