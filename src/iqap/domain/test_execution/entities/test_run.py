"""
Test Run Entity

Root aggregate for test execution.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List

from src.iqap.domain.shared.interfaces import Entity
from src.iqap.domain.shared.exceptions import InvalidDomainOperationException
from ..value_objects import TestStatus, TestStatusEnum
from .test_run_id import TestRunId
from .test_step import TestStep


@dataclass
class TestRun(Entity[TestRunId]):
    """
    Test Run aggregate root.
    
    Represents a complete test execution with its configuration and steps.
    
    Business Rules:
    - Test run must have a valid target URL
    - Status transitions must follow defined rules
    - Cannot modify completed/failed/cancelled test runs
    - Steps can only be added when status is pending
    """
    
    target_url: str
    natural_language_prompt: str
    status: TestStatus = field(default_factory=TestStatus.pending)
    steps: List[TestStep] = field(default_factory=list)
    
    # Framework settings
    automation_framework: str = "playwright"
    browser_type: str = "chromium"
    
    # Visual regression settings
    enable_visual_regression: bool = False
    auto_create_baselines: bool = False
    baseline_name_prefix: Optional[str] = None
    
    # Execution timestamps
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Error handling
    error_message: Optional[str] = None
    
    def start_execution(self) -> None:
        """
        Start test execution.
        
        Raises:
            InvalidDomainOperationException: If test cannot be started
        """
        if not self.status.can_transition_to(TestStatus.running()):
            raise InvalidDomainOperationException(
                f"Cannot start test in status: {self.status}",
                operation="start_execution"
            )
        
        self.status = TestStatus.running()
        self.started_at = datetime.now()
        self.mark_updated()
    
    def complete_execution(self) -> None:
        """Complete test execution successfully."""
        if not self.status.can_transition_to(TestStatus.completed()):
            raise InvalidDomainOperationException(
                f"Cannot complete test in status: {self.status}",
                operation="complete_execution"
            )
        
        self.status = TestStatus.completed()
        self.completed_at = datetime.now()
        self.mark_updated()
    
    def fail_execution(self, error_message: str) -> None:
        """Fail test execution with error message."""
        if not self.status.can_transition_to(TestStatus.failed()):
            raise InvalidDomainOperationException(
                f"Cannot fail test in status: {self.status}",
                operation="fail_execution"
            )
        
        self.status = TestStatus.failed()
        self.error_message = error_message
        self.completed_at = datetime.now()
        self.mark_updated()
    
    def cancel_execution(self) -> None:
        """Cancel test execution."""
        if not self.status.can_transition_to(TestStatus.cancelled()):
            raise InvalidDomainOperationException(
                f"Cannot cancel test in status: {self.status}",
                operation="cancel_execution"
            )
        
        self.status = TestStatus.cancelled()
        self.completed_at = datetime.now()
        self.mark_updated()
    
    def add_step(self, step: TestStep) -> None:
        """
        Add test step.
        
        Args:
            step: Test step to add
            
        Raises:
            InvalidDomainOperationException: If steps cannot be added
        """
        if self.status.value not in {TestStatusEnum.PENDING, TestStatusEnum.RUNNING}:
            raise InvalidDomainOperationException(
                "Cannot add steps to completed/failed/cancelled test",
                operation="add_step"
            )
        
        self.steps.append(step)
        self.mark_updated()
    
    def is_terminal(self) -> bool:
        """Check if test is in terminal state."""
        return self.status.is_terminal()
    
    def calculate_success_rate(self) -> float:
        """Calculate test success rate based on steps."""
        if not self.steps:
            return 0.0
        
        passed_steps = sum(1 for step in self.steps if step.status.is_success())
        return (passed_steps / len(self.steps)) * 100
    
    def get_total_execution_time_ms(self) -> int:
        """Get total execution time in milliseconds."""
        return sum(step.execution_time_ms or 0 for step in self.steps)

