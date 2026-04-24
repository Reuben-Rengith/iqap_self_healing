"""
Test Step Entity
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from src.iqap.domain.shared.interfaces import Entity
from src.iqap.domain.shared.value_objects import Identifier
from ..value_objects import StepStatus


@dataclass(frozen=True)
class TestStepId(Identifier[int]):
    """Unique identifier for TestStep entity."""
    pass


@dataclass
class TestStep(Entity[TestStepId]):
    """
    Test Step entity.
    
    Represents a single step in a test execution.
    """
    
    step_number: int
    action: str  # goto, click, type, assert, etc.
    description: Optional[str] = None
    selector: Optional[str] = None
    value: Optional[str] = None
    expected_result: Optional[str] = None
    
    # Execution state
    status: StepStatus = field(default_factory=StepStatus.pending)
    actual_result: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_ms: Optional[int] = None
    executed_at: Optional[datetime] = None
    
    # Test case grouping
    test_case_group: Optional[str] = None
    test_case_type: Optional[str] = None  # positive, negative, boundary
    
    def start_execution(self) -> None:
        """Mark step as running."""
        self.status = StepStatus.running()
        self.executed_at = datetime.now()
        self.mark_updated()
    
    def mark_passed(self, execution_time_ms: int, actual_result: Optional[str] = None) -> None:
        """Mark step as passed."""
        self.status = StepStatus.passed()
        self.execution_time_ms = execution_time_ms
        self.actual_result = actual_result or "Step passed successfully"
        self.mark_updated()
    
    def mark_failed(self, error_message: str, execution_time_ms: int) -> None:
        """Mark step as failed."""
        self.status = StepStatus.failed()
        self.error_message = error_message
        self.execution_time_ms = execution_time_ms
        self.mark_updated()
    
    def mark_skipped(self, reason: str) -> None:
        """Mark step as skipped."""
        self.status = StepStatus.skipped()
        self.error_message = reason
        self.mark_updated()

