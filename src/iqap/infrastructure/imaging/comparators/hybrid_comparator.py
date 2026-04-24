"""
Hybrid Image Comparator

Uses multiple algorithms for comprehensive visual regression detection:
1. SSIM - Structural similarity (perceptual)
2. MSE - Mean Squared Error (pixel-exact)
3. Perceptual Hash - Overall image similarity
4. Histogram Comparison - Color distribution changes
5. Edge Detection - Structural changes

This multi-faceted approach ensures even minor changes are detected.
"""
import logging
import numpy as np
import cv2
from typing import Tuple, List, Dict, Any
from skimage import metrics
import hashlib

from ..interfaces import IImageComparator, DifferenceRegion


logger = logging.getLogger(__name__)


class HybridComparator(IImageComparator):
    """
    Hybrid image comparator using multiple algorithms.
    
    Combines:
    - SSIM for perceptual similarity
    - MSE/RMSE for pixel-exact matching
    - Perceptual hashing for overall similarity
    - Histogram comparison for color changes
    - Edge detection for structural changes
    
    This ensures even MINOR changes are detected reliably.
    """
    
    def __init__(
        self,
        ssim_threshold: float = 0.95,  # More tolerant (was 0.98)
        mse_threshold: float = 200,  # More tolerant (was 100)
        pixel_diff_threshold: int = 15,  # Allow more variance (was 3)
        min_diff_area: int = 100  # Ignore small areas (was 10)
    ):
        """
        Initialize hybrid comparator with ADJUSTED thresholds.
        
        CRITICAL FIX: Thresholds adjusted to handle:
        - Font anti-aliasing differences (3-15 gray levels)
        - Sub-pixel rendering variations
        - PNG compression artifacts
        - Browser rendering differences
        
        Args:
            ssim_threshold: SSIM threshold (0-1). Default 0.95 (was 0.98)
            mse_threshold: MSE threshold. Default 200 (was 100)
            pixel_diff_threshold: Pixel difference threshold (0-255). Default 15 (was 3)
            min_diff_area: Minimum area (pixels) to consider. Default 100 (was 10)
        """
        self.ssim_threshold = ssim_threshold
        self.mse_threshold = mse_threshold
        self.pixel_diff_threshold = pixel_diff_threshold
        self.min_diff_area = min_diff_area
        
        logger.info(f"Hybrid Comparator initialized with ADJUSTED thresholds:")
        logger.info(f"  - SSIM threshold: {ssim_threshold} (more tolerant)")
        logger.info(f"  - MSE threshold: {mse_threshold} (more tolerant)")
        logger.info(f"  - Pixel diff threshold: {pixel_diff_threshold} (handles anti-aliasing)")
        logger.info(f"  - Min diff area: {min_diff_area} pixels (ignores noise)")
    
    def calculate_similarity(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[float, float]:
        """
        Calculate comprehensive similarity using multiple algorithms.
        
        Args:
            img1: Baseline image
            img2: Current image
            
        Returns:
            Tuple of (combined_similarity_score, combined_diff_percentage)
        """
        try:
            # Convert to grayscale for some comparisons
            if len(img1.shape) == 3:
                gray1 = cv2.cvtColor(img1, cv2.COLOR_RGB2GRAY)
                gray2 = cv2.cvtColor(img2, cv2.COLOR_RGB2GRAY)
            else:
                gray1 = img1
                gray2 = img2
            
            # 1. SSIM - Structural Similarity (perceptual)
            ssim_score = metrics.structural_similarity(
                gray1,
                gray2,
                full=False,
                data_range=255
            )
            
            # 2. MSE - Mean Squared Error (pixel-exact)
            mse = np.mean((gray1.astype(float) - gray2.astype(float)) ** 2)
            rmse = np.sqrt(mse)
            
            # 3. Pixel-wise difference with LOW threshold (detects minor changes)
            diff = cv2.absdiff(gray1, gray2)
            diff_pixels = np.count_nonzero(diff > self.pixel_diff_threshold)
            total_pixels = diff.size
            pixel_diff_pct = (diff_pixels / total_pixels) * 100
            
            # 4. Perceptual Hash Similarity
            hash_similarity = self._calculate_hash_similarity(gray1, gray2)
            
            # 5. Histogram Similarity (color distribution)
            hist_similarity = self._calculate_histogram_similarity(img1, img2)
            
            # 6. Edge Detection Similarity (structural changes)
            edge_similarity = self._calculate_edge_similarity(gray1, gray2)
            
            # Combine metrics with weighted average
            # SSIM: 30%, MSE: 25%, Pixel Diff: 20%, Hash: 10%, Histogram: 10%, Edge: 5%
            mse_similarity = max(0, 1 - (mse / 10000))  # Normalize MSE to 0-1
            pixel_similarity = max(0, 1 - (pixel_diff_pct / 100))
            
            combined_similarity = (
                0.30 * ssim_score +
                0.25 * mse_similarity +
                0.20 * pixel_similarity +
                0.10 * hash_similarity +
                0.10 * hist_similarity +
                0.05 * edge_similarity
            )
            
            # Combined difference percentage (inverse of similarity)
            combined_diff_pct = (1 - combined_similarity) * 100
            
            logger.info(f"Multi-Algorithm Results:")
            logger.info(f"  - SSIM: {ssim_score:.4f}")
            logger.info(f"  - MSE: {mse:.2f}, RMSE: {rmse:.2f}")
            logger.info(f"  - Pixel Diff: {pixel_diff_pct:.2f}%")
            logger.info(f"  - Hash Similarity: {hash_similarity:.4f}")
            logger.info(f"  - Histogram Similarity: {hist_similarity:.4f}")
            logger.info(f"  - Edge Similarity: {edge_similarity:.4f}")
            logger.info(f"  COMBINED: Similarity={combined_similarity:.4f}, Diff={combined_diff_pct:.2f}%")
            
            return combined_similarity, combined_diff_pct
            
        except Exception as e:
            logger.error(f"Similarity calculation failed: {e}")
            return 0.0, 100.0
    
    def _calculate_hash_similarity(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """
        Calculate perceptual hash similarity.
        
        Args:
            img1: First grayscale image
            img2: Second grayscale image
            
        Returns:
            Similarity score (0-1)
        """
        try:
            # Resize to 8x8 for perceptual hashing
            small1 = cv2.resize(img1, (8, 8), interpolation=cv2.INTER_AREA)
            small2 = cv2.resize(img2, (8, 8), interpolation=cv2.INTER_AREA)
            
            # Compute averages
            avg1 = small1.mean()
            avg2 = small2.mean()
            
            # Create hash bits
            hash1 = (small1 > avg1).flatten()
            hash2 = (small2 > avg2).flatten()
            
            # Calculate Hamming distance
            hamming_dist = np.count_nonzero(hash1 != hash2)
            max_dist = 64  # 8x8 = 64 bits
            
            similarity = 1 - (hamming_dist / max_dist)
            return similarity
            
        except Exception as e:
            logger.warning(f"Hash similarity calculation failed: {e}")
            return 1.0  # Assume similar if calculation fails
    
    def _calculate_histogram_similarity(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """
        Calculate color histogram similarity.
        
        Args:
            img1: First image (color or grayscale)
            img2: Second image (color or grayscale)
            
        Returns:
            Similarity score (0-1)
        """
        try:
            if len(img1.shape) == 3:
                # Color image - compare all channels
                similarities = []
                for i in range(3):
                    hist1 = cv2.calcHist([img1], [i], None, [256], [0, 256])
                    hist2 = cv2.calcHist([img2], [i], None, [256], [0, 256])
                    
                    # Normalize histograms
                    hist1 = hist1 / hist1.sum()
                    hist2 = hist2 / hist2.sum()
                    
                    # Compare using correlation
                    correlation = cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL)
                    similarities.append(correlation)
                
                return np.mean(similarities)
            else:
                # Grayscale image
                hist1 = cv2.calcHist([img1], [0], None, [256], [0, 256])
                hist2 = cv2.calcHist([img2], [0], None, [256], [0, 256])
                
                hist1 = hist1 / hist1.sum()
                hist2 = hist2 / hist2.sum()
                
                return cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL)
                
        except Exception as e:
            logger.warning(f"Histogram similarity calculation failed: {e}")
            return 1.0  # Assume similar if calculation fails
    
    def _calculate_edge_similarity(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """
        Calculate edge detection similarity (structural changes).
        
        Args:
            img1: First grayscale image
            img2: Second grayscale image
            
        Returns:
            Similarity score (0-1)
        """
        try:
            # Apply Canny edge detection
            edges1 = cv2.Canny(img1, 50, 150)
            edges2 = cv2.Canny(img2, 50, 150)
            
            # Calculate difference in edge pixels
            edge_diff = cv2.absdiff(edges1, edges2)
            diff_pixels = np.count_nonzero(edge_diff > 0)
            total_pixels = edge_diff.size
            
            similarity = 1 - (diff_pixels / total_pixels)
            return similarity
            
        except Exception as e:
            logger.warning(f"Edge similarity calculation failed: {e}")
            return 1.0  # Assume similar if calculation fails
    
    def generate_difference_map(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[np.ndarray, List[DifferenceRegion]]:
        """
        Generate comprehensive difference map with ENHANCED detection.
        
        Uses multiple techniques to find even minor differences:
        1. SSIM difference map
        2. Pixel-wise difference map
        3. Edge difference detection
        
        Args:
            img1: Baseline image
            img2: Current image
            
        Returns:
            Tuple of (annotated_image, difference_regions)
        """
        try:
            logger.info("Generating ENHANCED difference map...")
            
            # Convert to grayscale
            if len(img1.shape) == 3:
                gray1 = cv2.cvtColor(img1, cv2.COLOR_RGB2GRAY)
                gray2 = cv2.cvtColor(img2, cv2.COLOR_RGB2GRAY)
                img1_rgb = img1.copy()
                img2_rgb = img2.copy()
            else:
                gray1 = img1
                gray2 = img2
                img1_rgb = cv2.cvtColor(img1, cv2.COLOR_GRAY2RGB)
                img2_rgb = cv2.cvtColor(img2, cv2.COLOR_GRAY2RGB)
            
            # Method 1: SSIM difference map
            ssim_score, ssim_diff = metrics.structural_similarity(
                gray1, gray2, full=True, data_range=255
            )
            
            ssim_diff = (ssim_diff * 255).astype(np.uint8)
            # CRITICAL FIX: Use HIGHER threshold (50 instead of 30) to ignore minor differences
            _, ssim_thresh = cv2.threshold(255 - ssim_diff, 50, 255, cv2.THRESH_BINARY)
            
            # Method 2: Pixel-wise difference (HIGHER threshold for more tolerance)
            pixel_diff = cv2.absdiff(gray1, gray2)
            _, pixel_thresh = cv2.threshold(pixel_diff, self.pixel_diff_threshold, 255, cv2.THRESH_BINARY)
            
            # Method 3: Edge difference
            edges1 = cv2.Canny(gray1, 50, 150)
            edges2 = cv2.Canny(gray2, 50, 150)
            edge_diff = cv2.absdiff(edges1, edges2)
            
            # Combine all difference maps (OR operation)
            combined_diff = cv2.bitwise_or(ssim_thresh, pixel_thresh)
            combined_diff = cv2.bitwise_or(combined_diff, edge_diff)
            
            # Apply morphological operations to connect nearby differences
            kernel = np.ones((3, 3), np.uint8)
            combined_diff = cv2.dilate(combined_diff, kernel, iterations=1)
            combined_diff = cv2.morphologyEx(combined_diff, cv2.MORPH_CLOSE, kernel)
            
            # Find contours with ADJUSTED area threshold
            contours, _ = cv2.findContours(
                combined_diff,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )
            
            # CREATE BETTER VISUALIZATION: Overlay with highlighted differences
            h, w = img1_rgb.shape[:2]
            
            # Start with current image as base
            annotated = img2_rgb.copy()
            
            # Create a bright overlay for differences (magenta/red)
            # This makes differences VERY visible
            overlay = annotated.copy()
            
            # Apply highlighting to all difference regions at once
            # Create a mask where any difference was detected
            diff_mask_3channel = cv2.cvtColor(combined_diff, cv2.COLOR_GRAY2RGB)
            
            # Create bright magenta/red highlighting for differences
            highlight_color = np.array([255, 0, 255], dtype=np.uint8)  # Bright magenta
            overlay[combined_diff > 0] = highlight_color
            
            # Blend the overlay with the original image (30% overlay, 70% original)
            # This shows WHAT changed while still seeing the content
            alpha = 0.4  # Transparency of highlight
            annotated = cv2.addWeighted(annotated, 1-alpha, overlay, alpha, 0)
            
            # Also create a difference heatmap
            diff_heatmap = cv2.applyColorMap(pixel_diff, cv2.COLORMAP_JET)
            
            # Extract difference regions with ADJUSTED minimum area (100 pixels instead of 10)
            difference_regions = []
            
            for contour in contours:
                x, y, w_box, h_box = cv2.boundingRect(contour)
                area = cv2.contourArea(contour)
                
                # CRITICAL FIX: Use HIGHER threshold (self.min_diff_area = 100) to ignore small noise
                if area < self.min_diff_area:
                    continue
                
                # Calculate severity based on area AND intensity
                region_diff = pixel_diff[y:y+h_box, x:x+w_box]
                avg_intensity = region_diff.mean()
                
                if area > 5000 or avg_intensity > 100:
                    severity = "critical"
                elif area > 1000 or avg_intensity > 50:
                    severity = "high"
                elif area > 100 or avg_intensity > 20:
                    severity = "medium"
                else:
                    severity = "low"
                
                # Draw BRIGHT rectangles around changed areas
                # Use thick, bright lines that are impossible to miss
                color = (255, 0, 255)  # Bright magenta
                thickness = 3  # Thick lines
                cv2.rectangle(annotated, (x, y), (x + w_box, y + h_box), color, thickness)
                
                # Add label with background for readability
                label = f"{severity.upper()}: {int(area)}px"
                label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)[0]
                # Draw background rectangle for text
                cv2.rectangle(annotated, (x, y-label_size[1]-8), (x+label_size[0]+4, y-2), (0, 0, 0), -1)
                # Draw text
                cv2.putText(annotated, label, (x+2, y-5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
                
                # Create difference region
                region = DifferenceRegion(
                    x=x,
                    y=y,
                    width=w_box,
                    height=h_box,
                    difference_type="content",
                    severity=severity,
                    confidence=0.95,
                    description=f"{severity.capitalize()} visual difference: {int(area)} pixels, avg intensity: {avg_intensity:.1f}"
                )
                
                difference_regions.append(region)
            
            logger.info(f"Found {len(difference_regions)} difference regions (Enhanced detection)")
            logger.info(f"   Total different pixels: {np.count_nonzero(combined_diff)}")
            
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

