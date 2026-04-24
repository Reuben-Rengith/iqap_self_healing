"""
Test Status Value Object

Represents the status of a test run or test step.
"""
from enum import Enum
from dataclasses import dataclass


class TestStatusEnum(str, Enum):
    """Test status enumeration."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatusEnum(str, Enum):
    """Test step status enumeration."""
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class TestStatus:
    """
    Value object representing test status.
    
    Encapsulates the status and provides business logic for status transitions.
    """
    value: TestStatusEnum
    
    def __str__(self) -> str:
        return self.value.value
    
    def is_terminal(self) -> bool:
        """Check if this is a terminal status (no further transitions)."""
        return self.value in {
            TestStatusEnum.COMPLETED,
            TestStatusEnum.FAILED,
            TestStatusEnum.CANCELLED
        }
    
    def can_transition_to(self, new_status: 'TestStatus') -> bool:
        """Check if transition to new status is valid."""
        transitions = {
            TestStatusEnum.PENDING: {TestStatusEnum.RUNNING, TestStatusEnum.CANCELLED},
            TestStatusEnum.RUNNING: {TestStatusEnum.COMPLETED, TestStatusEnum.FAILED, TestStatusEnum.CANCELLED},
            TestStatusEnum.COMPLETED: set(),
            TestStatusEnum.FAILED: set(),
            TestStatusEnum.CANCELLED: set(),
        }
        return new_status.value in transitions.get(self.value, set())
    
    @classmethod
    def pending(cls) -> 'TestStatus':
        return cls(TestStatusEnum.PENDING)
    
    @classmethod
    def running(cls) -> 'TestStatus':
        return cls(TestStatusEnum.RUNNING)
    
    @classmethod
    def completed(cls) -> 'TestStatus':
        return cls(TestStatusEnum.COMPLETED)
    
    @classmethod
    def failed(cls) -> 'TestStatus':
        return cls(TestStatusEnum.FAILED)
    
    @classmethod
    def cancelled(cls) -> 'TestStatus':
        return cls(TestStatusEnum.CANCELLED)


@dataclass(frozen=True)
class StepStatus:
    """Value object representing test step status."""
    value: StepStatusEnum
    
    def __str__(self) -> str:
        return self.value.value
    
    def is_success(self) -> bool:
        return self.value == StepStatusEnum.PASSED
    
    def is_failure(self) -> bool:
        return self.value in {StepStatusEnum.FAILED, StepStatusEnum.SKIPPED}
    
    @classmethod
    def pending(cls) -> 'StepStatus':
        return cls(StepStatusEnum.PENDING)
    
    @classmethod
    def running(cls) -> 'StepStatus':
        return cls(StepStatusEnum.RUNNING)
    
    @classmethod
    def passed(cls) -> 'StepStatus':
        return cls(StepStatusEnum.PASSED)
    
    @classmethod
    def failed(cls) -> 'StepStatus':
        return cls(StepStatusEnum.FAILED)
    
    @classmethod
    def skipped(cls) -> 'StepStatus':
        return cls(StepStatusEnum.SKIPPED)

