"""
Base Identifier Value Object

All domain entity identifiers inherit from this base class.
"""
from dataclasses import dataclass
from typing import TypeVar, Generic


T = TypeVar('T', int, str)


@dataclass(frozen=True)
class Identifier(Generic[T]):
    """
    Base class for all entity identifiers.
    
    Identifiers are immutable value objects that uniquely identify entities.
    
    Example:
        class TestRunId(Identifier[int]):
            pass
            
        test_id = TestRunId(123)
    """
    value: T
    
    def __str__(self) -> str:
        return str(self.value)
    
    def __int__(self) -> int:
        if isinstance(self.value, int):
            return self.value
        raise TypeError(f"Cannot convert {type(self.value)} to int")
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Identifier):
            return False
        return self.value == other.value
    
    def __hash__(self) -> int:
        return hash(self.value)

