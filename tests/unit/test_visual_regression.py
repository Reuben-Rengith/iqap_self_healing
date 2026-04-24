"""
Unit Tests for Visual Regression

Tests image processing, comparison, and anomaly detection.
"""
import pytest
from unittest.mock import Mock, patch
import numpy as np

from src.iqap.infrastructure.imaging import (
    VisualRegressionService,
    ImageProcessor,
    SSIMComparator,
    LayoutShiftDetector,
    OverlappingDetector,
    ColorChangeDetector
)
from src.iqap.infrastructure.imaging.interfaces import DifferenceRegion, VisualAnomaly


class TestImageProcessor:
    """Test Image Processor."""
    
    def test_decode_from_bytes_success(self):
        """Test decoding image from bytes."""
        processor = ImageProcessor()
        
        # Create a simple PNG image bytes (1x1 red pixel)
        from PIL import Image
        from io import BytesIO
        
        img = Image.new('RGB', (10, 10), color='red')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        result = processor.decode_from_bytes(img_bytes)
        
        assert isinstance(result, np.ndarray)
        assert result.shape == (10, 10, 3)
    
    def test_encode_to_bytes_success(self):
        """Test encoding image to bytes."""
        processor = ImageProcessor()
        
        # Create test image
        img_array = np.random.randint(0, 255, (10, 10, 3), dtype=np.uint8)
        
        result = processor.encode_to_bytes(img_array)
        
        assert isinstance(result, bytes)
        assert len(result) > 0
    
    def test_normalize_size_same_size(self):
        """Test normalizing images of same size."""
        processor = ImageProcessor()
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2 = np.zeros((100, 100, 3), dtype=np.uint8)
        
        norm1, norm2 = processor.normalize_size(img1, img2)
        
        assert norm1.shape == norm2.shape
        assert norm1.shape == (100, 100, 3)
    
    def test_normalize_size_different_sizes(self):
        """Test normalizing images of different sizes."""
        processor = ImageProcessor()
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2 = np.zeros((50, 50, 3), dtype=np.uint8)
        
        norm1, norm2 = processor.normalize_size(img1, img2)
        
        # Should both be resized to larger dimension
        assert norm1.shape == norm2.shape
        assert norm1.shape[0] == 100
        assert norm1.shape[1] == 100
    
    def test_generate_hash(self):
        """Test generating image hash."""
        processor = ImageProcessor()
        
        img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        hash1 = processor.generate_hash(img)
        hash2 = processor.generate_hash(img)
        
        # Same image should produce same hash
        assert hash1 == hash2
        assert isinstance(hash1, str)
        assert len(hash1) > 0


class TestSSIMComparator:
    """Test SSIM Comparator."""
    
    def test_calculate_similarity_identical_images(self):
        """Test similarity of identical images."""
        comparator = SSIMComparator()
        
        img = np.random.randint(0, 255, (100, 100), dtype=np.uint8)
        
        ssim, diff_pct = comparator.calculate_similarity(img, img)
        
        # Identical images should have SSIM = 1.0 and diff = 0%
        assert ssim == pytest.approx(1.0, rel=0.01)
        assert diff_pct == pytest.approx(0.0, rel=1.0)
    
    def test_calculate_similarity_different_images(self):
        """Test similarity of different images."""
        comparator = SSIMComparator()
        
        img1 = np.zeros((100, 100), dtype=np.uint8)
        img2 = np.ones((100, 100), dtype=np.uint8) * 255
        
        ssim, diff_pct = comparator.calculate_similarity(img1, img2)
        
        # Completely different images should have low SSIM and high diff
        assert ssim < 0.5
        assert diff_pct > 50.0
    
    def test_generate_difference_map(self):
        """Test generating difference map."""
        comparator = SSIMComparator()
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2 = np.zeros((100, 100, 3), dtype=np.uint8)
        # Add a white square in img2
        img2[25:75, 25:75] = 255
        
        annotated, regions = comparator.generate_difference_map(img1, img2)
        
        assert isinstance(annotated, np.ndarray)
        assert isinstance(regions, list)
        assert len(regions) > 0
        assert all(isinstance(r, DifferenceRegion) for r in regions)
    
    def test_find_difference_regions(self):
        """Test finding difference regions."""
        comparator = SSIMComparator()
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2[10:20, 10:20] = 255
        
        regions = comparator.find_difference_regions(img1, img2)
        
        assert isinstance(regions, list)
        assert all(isinstance(r, DifferenceRegion) for r in regions)


class TestLayoutShiftDetector:
    """Test Layout Shift Detector."""
    
    def test_detector_type(self):
        """Test getting detector type."""
        detector = LayoutShiftDetector()
        
        assert detector.get_detector_type() == "layout_shift"
    
    def test_detect_no_shifts(self):
        """Test detecting no shifts in identical images."""
        detector = LayoutShiftDetector()
        
        img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        anomalies = detector.detect(img, img)
        
        assert isinstance(anomalies, list)
        # Identical images should have no shifts
        assert len(anomalies) == 0
    
    def test_detect_returns_anomaly_list(self):
        """Test detect returns list of anomalies."""
        detector = LayoutShiftDetector(shift_threshold=5)
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2 = np.zeros((100, 100, 3), dtype=np.uint8)
        
        # Add some edges
        img1[30:40, 30:40] = 255
        img2[35:45, 35:45] = 255  # Shifted by 5 pixels
        
        anomalies = detector.detect(img1, img2)
        
        assert isinstance(anomalies, list)
        assert all(isinstance(a, VisualAnomaly) for a in anomalies)


class TestOverlappingDetector:
    """Test Overlapping Detector."""
    
    def test_detector_type(self):
        """Test getting detector type."""
        detector = OverlappingDetector()
        
        assert detector.get_detector_type() == "overlapping_elements"
    
    def test_detect_returns_anomaly_list(self):
        """Test detect returns list of anomalies."""
        detector = OverlappingDetector(overlap_threshold=0.3)
        
        img = np.zeros((100, 100, 3), dtype=np.uint8)
        
        anomalies = detector.detect(img, img)
        
        assert isinstance(anomalies, list)
        assert all(isinstance(a, VisualAnomaly) for a in anomalies)


class TestColorChangeDetector:
    """Test Color Change Detector."""
    
    def test_detector_type(self):
        """Test getting detector type."""
        detector = ColorChangeDetector()
        
        assert detector.get_detector_type() == "color_change"
    
    def test_detect_no_changes(self):
        """Test detecting no changes in identical images."""
        detector = ColorChangeDetector()
        
        img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        anomalies = detector.detect(img, img)
        
        assert isinstance(anomalies, list)
    
    def test_detect_color_changes(self):
        """Test detecting color changes."""
        detector = ColorChangeDetector(color_threshold=20.0)
        
        img1 = np.zeros((100, 100, 3), dtype=np.uint8)
        img1[:, :] = [255, 0, 0]  # Red
        
        img2 = np.zeros((100, 100, 3), dtype=np.uint8)
        img2[:, :] = [0, 0, 255]  # Blue
        
        anomalies = detector.detect(img1, img2)
        
        assert isinstance(anomalies, list)
        assert len(anomalies) > 0
        assert all(a.anomaly_type == "color_change" for a in anomalies)


class TestVisualRegressionService:
    """Test Visual Regression Service."""
    
    def test_initialization(self):
        """Test service initialization."""
        service = VisualRegressionService()
        
        assert service.processor is not None
        assert service.comparator is not None
        assert len(service.detectors) > 0
    
    def test_initialization_with_custom_components(self):
        """Test initialization with custom components."""
        custom_processor = ImageProcessor()
        custom_comparator = SSIMComparator()
        custom_detectors = [LayoutShiftDetector()]
        
        service = VisualRegressionService(
            processor=custom_processor,
            comparator=custom_comparator,
            detectors=custom_detectors
        )
        
        assert service.processor is custom_processor
        assert service.comparator is custom_comparator
        assert len(service.detectors) == 1
    
    def test_compare_images(self):
        """Test comparing images."""
        service = VisualRegressionService()
        
        # Create simple test images
        from PIL import Image
        from io import BytesIO
        
        img = Image.new('RGB', (100, 100), color='red')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        ssim, diff_pct = service.compare_images(img_bytes, img_bytes)
        
        # Same image should be identical
        assert ssim >= 0.99
        assert diff_pct < 5.0
    
    def test_generate_difference_map(self):
        """Test generating difference map."""
        service = VisualRegressionService()
        
        from PIL import Image
        from io import BytesIO
        
        # Create baseline
        img1 = Image.new('RGB', (100, 100), color='red')
        buffer1 = BytesIO()
        img1.save(buffer1, format='PNG')
        bytes1 = buffer1.getvalue()
        
        # Create current (slightly different)
        img2 = Image.new('RGB', (100, 100), color='blue')
        buffer2 = BytesIO()
        img2.save(buffer2, format='PNG')
        bytes2 = buffer2.getvalue()
        
        diff_bytes, regions = service.generate_difference_map(bytes1, bytes2)
        
        assert isinstance(diff_bytes, bytes)
        assert isinstance(regions, list)
    
    def test_detect_anomalies(self):
        """Test detecting anomalies."""
        service = VisualRegressionService()
        
        from PIL import Image
        from io import BytesIO
        
        img = Image.new('RGB', (100, 100), color='green')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        anomalies = service.detect_anomalies(img_bytes, img_bytes)
        
        assert isinstance(anomalies, list)
        assert all(isinstance(a, VisualAnomaly) for a in anomalies)
    
    def test_detect_anomalies_with_specific_detectors(self):
        """Test detecting anomalies with specific detector types."""
        service = VisualRegressionService()
        
        from PIL import Image
        from io import BytesIO
        
        img = Image.new('RGB', (100, 100), color='white')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        # Only run layout shift detector
        anomalies = service.detect_anomalies(
            img_bytes,
            img_bytes,
            detector_types=["layout_shift"]
        )
        
        assert isinstance(anomalies, list)
    
    def test_generate_image_hash(self):
        """Test generating image hash."""
        service = VisualRegressionService()
        
        from PIL import Image
        from io import BytesIO
        
        img = Image.new('RGB', (100, 100), color='yellow')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        hash_str = service.generate_image_hash(img_bytes)
        
        assert isinstance(hash_str, str)
        assert len(hash_str) > 0


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v"])

