"""
Image Processor Interface

Base interface for image processing operations.
"""
from abc import ABC, abstractmethod
import numpy as np
from typing import Tuple


class IImageProcessor(ABC):
    """
    Interface for image processing operations.
    
    Handles encoding, decoding, normalization, and hashing.
    """
    
    @abstractmethod
    def decode_from_bytes(self, image_bytes: bytes) -> np.ndarray:
        """
        Decode image from bytes.
        
        Args:
            image_bytes: Raw image bytes
            
        Returns:
            NumPy array (H, W, C)
        """
        pass
    
    @abstractmethod
    def decode_from_base64(self, base64_data: str) -> np.ndarray:
        """
        Decode image from base64 string.
        
        Args:
            base64_data: Base64-encoded image
            
        Returns:
            NumPy array (H, W, C)
        """
        pass
    
    @abstractmethod
    def encode_to_bytes(self, image: np.ndarray) -> bytes:
        """
        Encode image to bytes.
        
        Args:
            image: NumPy array
            
        Returns:
            PNG-encoded bytes
        """
        pass
    
    @abstractmethod
    def normalize_size(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Normalize two images to the same size.
        
        Args:
            img1: First image
            img2: Second image
            
        Returns:
            Tuple of (normalized_img1, normalized_img2)
        """
        pass
    
    @abstractmethod
    def generate_hash(self, image: np.ndarray) -> str:
        """
        Generate perceptual hash of image.
        
        Args:
            image: NumPy array
            
        Returns:
            Hash string
        """
        pass

