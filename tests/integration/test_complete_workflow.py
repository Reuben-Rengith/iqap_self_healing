"""
Integration Test - Complete Workflow

Tests the entire system working together:
LLM Provider → Test Execution Service → Playwright Driver → Visual Regression
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch

from src.iqap.application.services import TestExecutionService
from src.iqap.infrastructure.ai import LLMProviderFactory
from src.iqap.infrastructure.automation.playwright import PlaywrightDriver
from src.iqap.infrastructure.imaging import VisualRegressionService


class TestCompleteWorkflow:
    """Integration tests for complete workflows."""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_generate_and_execute_workflow(self):
        """Test generating and executing test steps end-to-end."""
        # Use mock provider for testing
        service = TestExecutionService(
            llm_config={"provider": "mock"}
        )
        
        # Generate steps
        steps = await service.generate_test_steps(
            prompt="Navigate to example.com and click login",
            target_url="https://example.com"
        )
        
        # Verify steps were generated
        assert len(steps) > 0
        assert steps[0]["action"] == "goto"
        assert steps[0]["url"] == "https://example.com"
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_llm_to_playwright_integration(self):
        """Test LLM provider + Playwright driver integration."""
        # Generate steps with mock LLM
        llm = LLMProviderFactory.create("mock")
        response = await llm.generate_test_steps(
            prompt="Click button",
            target_url="https://example.com"
        )
        
        # Verify steps can be used by Playwright
        assert len(response.steps) > 0
        
        # Each step should have required fields for Playwright
        for step in response.steps:
            assert "action" in step
            assert "description" in step
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_visual_regression_workflow(self):
        """Test visual regression detection workflow."""
        service = VisualRegressionService()
        
        # Create test images
        from PIL import Image
        from io import BytesIO
        
        # Baseline
        img1 = Image.new('RGB', (200, 200), color='red')
        buffer1 = BytesIO()
        img1.save(buffer1, format='PNG')
        baseline_bytes = buffer1.getvalue()
        
        # Current (slightly different)
        img2 = Image.new('RGB', (200, 200), color='red')
        # Add a small change
        from PIL import ImageDraw
        draw = ImageDraw.Draw(img2)
        draw.rectangle([50, 50, 100, 100], fill='blue')
        buffer2 = BytesIO()
        img2.save(buffer2, format='PNG')
        current_bytes = buffer2.getvalue()
        
        # Compare
        ssim, diff_pct = service.compare_images(baseline_bytes, current_bytes)
        
        # Should detect difference
        assert ssim < 1.0
        assert diff_pct > 0
        
        # Generate difference map
        diff_image, regions = service.generate_difference_map(
            baseline_bytes,
            current_bytes
        )
        
        assert diff_image is not None
        assert isinstance(regions, list)
        
        # Detect anomalies
        anomalies = service.detect_anomalies(baseline_bytes, current_bytes)
        
        assert isinstance(anomalies, list)
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_test_execution_service_integration(self):
        """Test TestExecutionService integrating all components."""
        service = TestExecutionService(
            llm_config={"provider": "mock"}
        )
        
        # Check active executions tracking
        assert not service.is_test_running(999)
        
        # Generate steps
        steps = await service.generate_test_steps(
            prompt="Test workflow",
            target_url="https://example.com"
        )
        
        assert len(steps) > 0
        assert all("action" in step for step in steps)
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_adapter_integration(self):
        """Test adapter integrating old and new architecture."""
        from adapters import TestExecutorAdapter
        from unittest.mock import Mock
        
        # Create mock WebSocket manager
        mock_ws_manager = Mock()
        
        # Create adapter
        adapter = TestExecutorAdapter(mock_ws_manager)
        
        # Verify adapter has correct components
        assert adapter.service is not None
        assert adapter.websocket_manager is mock_ws_manager
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_all_detectors_integration(self):
        """Test all anomaly detectors working together."""
        from src.iqap.infrastructure.imaging.detectors import (
            LayoutShiftDetector,
            OverlappingDetector,
            ColorChangeDetector
        )
        
        # Create detectors
        detectors = [
            LayoutShiftDetector(),
            OverlappingDetector(),
            ColorChangeDetector()
        ]
        
        # Verify all have correct interface
        for detector in detectors:
            assert hasattr(detector, 'detect')
            assert hasattr(detector, 'get_detector_type')
            assert callable(detector.detect)
            assert callable(detector.get_detector_type)
        
        # Create service with all detectors
        service = VisualRegressionService(detectors=detectors)
        
        assert len(service.detectors) == 3
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_image_processing_pipeline(self):
        """Test complete image processing pipeline."""
        from src.iqap.infrastructure.imaging import ImageProcessor
        from PIL import Image
        from io import BytesIO
        
        processor = ImageProcessor()
        
        # Create test image
        img = Image.new('RGB', (150, 150), color='green')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        # Decode
        img_array = processor.decode_from_bytes(img_bytes)
        assert img_array.shape == (150, 150, 3)
        
        # Generate hash
        hash1 = processor.generate_hash(img_array)
        assert isinstance(hash1, str)
        
        # Encode back
        encoded_bytes = processor.encode_to_bytes(img_array)
        assert isinstance(encoded_bytes, bytes)
        
        # Decode again and verify hash matches
        img_array2 = processor.decode_from_bytes(encoded_bytes)
        hash2 = processor.generate_hash(img_array2)
        
        # Hashes should match (same image)
        assert hash1 == hash2


class TestErrorHandling:
    """Test error handling across integrated components."""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_llm_provider_error_handling(self):
        """Test LLM provider handles errors gracefully."""
        service = TestExecutionService(
            llm_config={"provider": "mock"}
        )
        
        # Should not crash with empty prompt
        steps = await service.generate_test_steps(
            prompt="",
            target_url="https://example.com"
        )
        
        assert isinstance(steps, list)
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_visual_regression_invalid_images(self):
        """Test visual regression handles invalid images."""
        service = VisualRegressionService()
        
        # Test with invalid bytes
        with pytest.raises(Exception):
            service.compare_images(b"not an image", b"also not an image")
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_test_execution_cancel(self):
        """Test cancelling test execution."""
        service = TestExecutionService(
            llm_config={"provider": "mock"}
        )
        
        # Try to cancel non-existent test
        result = service.cancel_test(9999)
        
        # Should return False (not running)
        assert result == False


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "integration"])

