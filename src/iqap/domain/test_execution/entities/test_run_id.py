"""Test Run Identifier"""
from dataclasses import dataclass
from src.iqap.domain.shared.value_objects import Identifier


@dataclass(frozen=True)
class TestRunId(Identifier[int]):
    """Unique identifier for TestRun entity."""
    pass

