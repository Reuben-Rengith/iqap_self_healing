"""
Base Entity

All domain entities inherit from this base class.
Entities are objects with unique identity that persists over time.
"""
from abc import ABC
from dataclasses import dataclass, field
from datetime import datetime
from typing import Generic, TypeVar, Optional

from ..value_objects import Identifier


TId = TypeVar('TId', bound=Identifier)


@dataclass
class Entity(ABC, Generic[TId]):
    """
    Base class for all domain entities.
    
    Entities have:
    - Unique identity (id)
    - Lifecycle (created_at, updated_at)
    - Equality based on identity
    
    Example:
        @dataclass
        class TestRun(Entity[TestRunId]):
            target_url: str
            status: TestStatus
            # ... other fields
    """
    
    id: TId
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: Optional[datetime] = None
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Entity):
            return False
        return self.id == other.id
    
    def __hash__(self) -> int:
        return hash(self.id)
    
    def mark_updated(self) -> None:
        """Mark entity as updated with current timestamp."""
        self.updated_at = datetime.now()

