"""
Image Comparator Interface

Base interface for comparing images and detecting differences.
"""
from abc import ABC, abstractmethod
import numpy as np
from typing import Tuple, List, Dict, Any
from dataclasses import dataclass


@dataclass
class DifferenceRegion:
    """Represents a region where images differ."""
    x: int
    y: int
    width: int
    height: int
    difference_type: str  # "content", "layout", "color"
    severity: str  # "low", "medium", "high", "critical"
    confidence: float  # 0.0 to 1.0
    description: str


class IImageComparator(ABC):
    """
    Interface for image comparison operations.
    
    Computes similarity scores and identifies difference regions.
    """
    
    @abstractmethod
    def calculate_similarity(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[float, float]:
        """
        Calculate similarity between two images.
        
        Args:
            img1: First image (baseline)
            img2: Second image (current)
            
        Returns:
            Tuple of (ssim_score, pixel_diff_percentage)
        """
        pass
    
    @abstractmethod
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
        pass
    
    @abstractmethod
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
        pass

