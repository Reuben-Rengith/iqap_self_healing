"""
Anomaly Detector Interface

Base interface for detecting visual anomalies.
"""
from abc import ABC, abstractmethod
import numpy as np
from typing import List
from dataclasses import dataclass
from typing import Optional, Dict


@dataclass
class VisualAnomaly:
    """Represents a detected visual anomaly."""
    anomaly_type: str  # "layout_shift", "overlapping", "color_change", "font_change"
    severity: str  # "low", "medium", "high", "critical"
    confidence: float  # 0.0 to 1.0
    bounding_box: Dict[str, int]  # {"x": int, "y": int, "width": int, "height": int}
    description: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    element_selector: Optional[str] = None
    suggested_fix: Optional[str] = None


class IAnomalyDetector(ABC):
    """
    Interface for visual anomaly detection.
    
    Detects specific types of anomalies (layout shifts, overlapping elements, etc.)
    """
    
    @abstractmethod
    def detect(
        self,
        baseline_image: np.ndarray,
        current_image: np.ndarray
    ) -> List[VisualAnomaly]:
        """
        Detect anomalies by comparing baseline and current images.
        
        Args:
            baseline_image: Baseline screenshot
            current_image: Current screenshot
            
        Returns:
            List of detected anomalies
        """
        pass
    
    @abstractmethod
    def get_detector_type(self) -> str:
        """
        Get the type of anomalies this detector finds.
        
        Returns:
            Detector type (e.g., "layout_shift", "overlapping")
        """
        pass

