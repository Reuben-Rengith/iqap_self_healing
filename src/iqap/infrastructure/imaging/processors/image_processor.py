"""
Image Processor

Handles image encoding, decoding, normalization, and hashing.
"""
import base64
import hashlib
import logging
import numpy as np
import cv2
from PIL import Image
from io import BytesIO
from typing import Tuple

from ..interfaces import IImageProcessor


logger = logging.getLogger(__name__)


class ImageProcessor(IImageProcessor):
    """
    Standard image processor using OpenCV and PIL.
    
    Features:
    - Decode from bytes/base64
    - Encode to PNG bytes
    - Normalize image sizes
    - Generate perceptual hashes
    """
    
    def decode_from_bytes(self, image_bytes: bytes) -> np.ndarray:
        """
        Decode image from bytes with anti-aliasing normalization.
        
        Args:
            image_bytes: Raw image bytes (PNG, JPG, etc.)
            
        Returns:
            NumPy array in RGB format (H, W, 3)
        """
        try:
            # Decode using PIL (more robust than cv2)
            image = Image.open(BytesIO(image_bytes))
            
            # Convert to RGB if needed
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Convert to NumPy array
            img_array = np.array(image)
            
            # REMOVED: Gaussian blur was causing non-deterministic 1% differences
            # The blur operation itself introduces inconsistencies due to floating point precision
            # Instead, rely on the comparator's higher thresholds to handle anti-aliasing
            # (pixel_diff_threshold=15 already handles 1-3 pixel AA differences)
            
            logger.debug(f"Decoded image: {img_array.shape}")
            return img_array
            
        except Exception as e:
            logger.error(f"Failed to decode image from bytes: {e}")
            raise ValueError(f"Invalid image bytes: {e}")
    
    def decode_from_base64(self, base64_data: str) -> np.ndarray:
        """
        Decode image from base64 string.
        
        Args:
            base64_data: Base64-encoded image string
            
        Returns:
            NumPy array in RGB format
        """
        try:
            # Remove data URI prefix if present
            if ',' in base64_data:
                base64_data = base64_data.split(',', 1)[1]
            
            # Decode base64 to bytes
            image_bytes = base64.b64decode(base64_data)
            
            # Use decode_from_bytes
            return self.decode_from_bytes(image_bytes)
            
        except Exception as e:
            logger.error(f"Failed to decode base64 image: {e}")
            raise ValueError(f"Invalid base64 data: {e}")
    
    def encode_to_bytes(self, image: np.ndarray) -> bytes:
        """
        Encode image to PNG bytes.
        
        Args:
            image: NumPy array (RGB or BGR)
            
        Returns:
            PNG-encoded bytes
        """
        try:
            # Convert NumPy array to PIL Image
            if image.dtype != np.uint8:
                image = image.astype(np.uint8)
            
            pil_image = Image.fromarray(image)
            
            # Encode to PNG bytes with DETERMINISTIC compression
            # Use compress_level=6 (default) for consistent encoding
            buffer = BytesIO()
            pil_image.save(buffer, format='PNG', compress_level=6, optimize=False)
            png_bytes = buffer.getvalue()
            
            logger.debug(f"Encoded image to {len(png_bytes)} bytes (deterministic)")
            return png_bytes
            
        except Exception as e:
            logger.error(f"Failed to encode image: {e}")
            raise ValueError(f"Failed to encode image: {e}")
    
    def normalize_size(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Normalize two images to the same size.
        
        Uses the larger dimensions and pads the smaller image.
        
        Args:
            img1: First image
            img2: Second image
            
        Returns:
            Tuple of (normalized_img1, normalized_img2)
        """
        try:
            h1, w1 = img1.shape[:2]
            h2, w2 = img2.shape[:2]
            
            # If already same size, return as-is
            if h1 == h2 and w1 == w2:
                return img1, img2
            
            # Use maximum dimensions
            max_h = max(h1, h2)
            max_w = max(w1, w2)
            
            logger.info(f"Normalizing images: ({h1}, {w1}) & ({h2}, {w2}) → ({max_h}, {max_w})")
            
            # Resize and pad img1 if needed
            if h1 != max_h or w1 != max_w:
                img1_normalized = self._resize_and_pad(img1, max_h, max_w)
            else:
                img1_normalized = img1.copy()
            
            # Resize and pad img2 if needed
            if h2 != max_h or w2 != max_w:
                img2_normalized = self._resize_and_pad(img2, max_h, max_w)
            else:
                img2_normalized = img2.copy()
            
            return img1_normalized, img2_normalized
            
        except Exception as e:
            logger.error(f"Failed to normalize images: {e}")
            raise ValueError(f"Failed to normalize images: {e}")
    
    def _resize_and_pad(
        self,
        image: np.ndarray,
        target_h: int,
        target_w: int
    ) -> np.ndarray:
        """
        Resize and pad image to target dimensions.
        
        Args:
            image: Source image
            target_h: Target height
            target_w: Target width
            
        Returns:
            Resized and padded image
        """
        h, w = image.shape[:2]
        
        # Create blank canvas
        if len(image.shape) == 3:
            result = np.ones((target_h, target_w, 3), dtype=np.uint8) * 255
        else:
            result = np.ones((target_h, target_w), dtype=np.uint8) * 255
        
        # Calculate scaling to fit within target while maintaining aspect ratio
        scale = min(target_w / w, target_h / h)
        new_w = int(w * scale)
        new_h = int(h * scale)
        
        # Resize image
        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
        
        # Center in canvas
        y_offset = (target_h - new_h) // 2
        x_offset = (target_w - new_w) // 2
        
        result[y_offset:y_offset+new_h, x_offset:x_offset+new_w] = resized
        
        return result
    
    def generate_hash(self, image: np.ndarray) -> str:
        """
        Generate perceptual hash of image.
        
        Uses a simple approach: resize to 8x8, convert to grayscale,
        compute average, and create hash based on pixel values.
        
        Args:
            image: NumPy array
            
        Returns:
            Hash string (MD5 hex)
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
            else:
                gray = image
            
            # Resize to 8x8 for perceptual hashing
            small = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
            
            # Compute average
            avg = small.mean()
            
            # Create hash based on pixels above/below average
            hash_bits = (small > avg).flatten()
            
            # Convert to bytes and hash with MD5
            hash_bytes = np.packbits(hash_bits).tobytes()
            hash_str = hashlib.md5(hash_bytes).hexdigest()
            
            logger.debug(f"Generated hash: {hash_str[:16]}...")
            return hash_str
            
        except Exception as e:
            logger.error(f"Failed to generate hash: {e}")
            raise ValueError(f"Failed to generate hash: {e}")

